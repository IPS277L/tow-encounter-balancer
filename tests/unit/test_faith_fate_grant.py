"""Ranald's real session game funds spending, never permanent Fate or burns."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_faith_favour_components import favour
from tests.unit.test_honour_bound import unmitigated
from tests.unit.test_k1_fate_resolution import second_action_request
from towr.domain.faith_fate_models import RanaldFateGrantResult, validate_ranald_fate_grant
from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_world_models import WorldSessionStart, RanaldGameFact, RanaldGameOutcome
from towr.domain.faith_world_prayer_models import RanaldLuckResult
from towr.domain.fate_models import (
    FateSessionState, FateSpendFunding, FateGloriousSpendRequest, FateNearMissBurnRequest,
    FateRefreshRequest, FateSecondActionSpendRequest, FATE_NEAR_MISS_RULE_ID,
    FATE_RANALD_LUCK_RULE_ID,
)
from towr.domain.honour_bound_models import activate_honour_bound_unmitigated
from towr.domain.resolution_models import ConsumeWoundNegationRequest
from towr.domain.talent_models import DeityId
from towr.domain.test_models import TestRequest, TestProfile
from towr.rules.fate_resolution import spend_fate_for_glorious, spend_fate_for_second_action, burn_fate, refresh_fate


def luck(actor='pc', session='session', outcome=RanaldGameOutcome.WON):
    return RanaldLuckResult(FaithObservanceLedger(favour(DeityId.RANALD, actor=actor)),
        WorldSessionStart('start', 'gm:start', session, (actor,)),
        RanaldGameFact('game', 'gm:game', 'start', session, actor, outcome))


def granted(rating=0, *, actor='pc', lucky=False):
    return RanaldFateGrantResult(luck(actor),
        FateSessionState('session', actor, rating, rating, has_lucky=lucky))


def spend(state, identifier='spend'):
    return spend_fate_for_glorious(FateGloriousSpendRequest(identifier, state,
        TestRequest(identifier+':test', TestProfile(2, 5))))


def burn(state, identifier='burn'):
    return burn_fate(FateNearMissBurnRequest(identifier, state,
        ConsumeWoundNegationRequest(identifier+':wound', FATE_NEAR_MISS_RULE_ID)))


class FaithFateGrantTests(TestCase):
    def test_zero_rating_credit_can_spend_but_never_burn(self):
        grant = granted()
        self.assertEqual((grant.state.rating, grant.state.session_spend_limit), (0, 0))
        self.assertTrue(grant.state.can_spend)
        self.assertFalse(grant.state.can_burn)
        self.assertEqual(grant.state.total_remaining_spends, 1)
        result = spend(grant.state)
        self.assertEqual(result.spend.funding, FateSpendFunding.TEMPORARY_CREDIT)
        self.assertEqual(result.spend.temporary_credit_id, grant.luck.game.id)
        self.assertIn(FATE_RANALD_LUCK_RULE_ID, result.applied_rule_ids)
        self.assertEqual(result.state.remaining_spends, 0)
        self.assertFalse(result.state.can_spend)
        with self.assertRaises(ValueError): burn(grant.state)
        with self.assertRaises(ValueError): spend(result.state, 'second')

    def test_existing_lucky_then_ordinary_then_temporary_order(self):
        state = granted(1, lucky=True).state
        result = spend(state, 'lucky')
        self.assertIs(result.spend.funding, FateSpendFunding.LUCKY_FREE)
        self.assertEqual(result.state.total_remaining_spends, 2)
        result = spend(result.state, 'ordinary')
        self.assertIs(result.spend.funding, FateSpendFunding.SESSION_POOL)
        self.assertEqual(result.state.remaining_temporary_spends, 1)
        result = spend(result.state, 'temporary')
        self.assertIs(result.spend.funding, FateSpendFunding.TEMPORARY_CREDIT)
        self.assertFalse(result.state.can_spend)

    def test_ordinary_burn_leaves_temporary_credit_intact(self):
        result = burn(granted(1).state)
        self.assertEqual((result.state.rating, result.state.remaining_spends), (0, 0))
        self.assertEqual(result.state.remaining_temporary_spends, 1)
        self.assertTrue(result.burn.current_session_allowance_reduced)
        self.assertTrue(result.state.can_spend)
        self.assertFalse(result.state.can_burn)
        self.assertIs(spend(result.state).spend.funding, FateSpendFunding.TEMPORARY_CREDIT)

    def test_deferred_burn_does_not_consume_or_restore_credit(self):
        state = spend(granted(1).state, 'ordinary').state
        state = burn(state).state
        self.assertFalse(state.burns[-1].current_session_allowance_reduced)
        state = spend(state, 'temporary').state
        restored = refresh_fate(FateRefreshRequest('refresh', state, 'break', 'gm:refresh')).state
        self.assertEqual(restored.rating, 0)
        self.assertEqual(restored.remaining_spends, 1)
        self.assertEqual(restored.remaining_temporary_spends, 0)
        self.assertEqual(restored.temporary_credits, state.temporary_credits)

    def test_refresh_restores_only_ordinary_pool(self):
        state = spend(granted(1).state, 'ordinary').state
        restored = refresh_fate(FateRefreshRequest('refresh', state, 'break', 'gm:refresh')).state
        self.assertEqual((restored.remaining_spends, restored.remaining_temporary_spends), (1, 1))
        self.assertEqual(restored.total_remaining_spends, 2)
        self.assertIs(spend(restored, 'after:refresh').spend.funding, FateSpendFunding.SESSION_POOL)
        with self.assertRaises(ValueError):
            FateRefreshRequest('zero', granted().state, 'zero:break', 'gm:zero')

    def test_actual_second_action_uses_credit_and_reserves_its_slot(self):
        state = granted(actor='hero').state
        result = spend_fate_for_second_action(FateSecondActionSpendRequest('second', state,
            second_action_request()))
        self.assertIs(result.spend.funding, FateSpendFunding.TEMPORARY_CREDIT)
        self.assertFalse(result.state.can_spend)
        self.assertEqual(result.proof.slot_index, 2)

    def test_honour_bound_spends_the_same_real_credit(self):
        result = activate_honour_bound_unmitigated(unmitigated(fate=granted().state))
        self.assertIs(result.spend.funding, FateSpendFunding.TEMPORARY_CREDIT)
        self.assertEqual(result.spend.temporary_credit_id, 'game')
        self.assertFalse(result.fate_state.can_spend)

    def test_grant_once_per_session_even_if_game_is_renamed(self):
        grant = granted()
        with self.assertRaises(ValueError): RanaldFateGrantResult(grant.luck, grant.state)
        renamed = replace(grant.luck, game=replace(grant.luck.game, id='another:game'))
        with self.assertRaises(ValueError): RanaldFateGrantResult(renamed, grant.state)
        spent = spend(grant.state).state
        with self.assertRaises(ValueError): RanaldFateGrantResult(grant.luck, spent)

    def test_no_lost_drawn_or_foreign_actor_session_grants(self):
        state = granted().previous_state
        for outcome in (RanaldGameOutcome.LOST, RanaldGameOutcome.DRAW):
            with self.assertRaises(ValueError): RanaldFateGrantResult(luck(outcome=outcome), state)
        with self.assertRaises(ValueError): RanaldFateGrantResult(luck('other'), state)
        with self.assertRaises(ValueError): RanaldFateGrantResult(luck(session='next'), state)
        # The full session-game source, not this Fate adapter, establishes actual PC membership.
        source = luck()
        with self.assertRaises(ValueError):
            replace(source, session=replace(source.session, pc_actor_ids=()))

    def test_next_session_cannot_inherit_unspent_credit(self):
        state = granted().state
        with self.assertRaises(ValueError): replace(state, session_id='next')
        next_session = FateSessionState('next', 'pc', state.rating, state.rating)
        self.assertFalse(next_session.can_spend)
        self.assertEqual(next_session.temporary_credits, ())

    def test_spends_cannot_forge_duplicate_or_foreign_credit(self):
        result = spend(granted().state)
        with self.assertRaises(TypeError): replace(result.spend, temporary_credit_id=None)
        with self.assertRaises(ValueError):
            replace(result.state, spends=(replace(result.spend, temporary_credit_id='missing'),))
        with self.assertRaises(ValueError):
            replace(result.state, spends=(*result.state.spends,
                replace(result.spend, id='alias', subject_id='other:test')))
        with self.assertRaises(ValueError): replace(result.state, temporary_credits=())
        with self.assertRaises(ValueError):
            replace(result.spend, funding=FateSpendFunding.SESSION_POOL)

    def test_cold_copy_and_derived_result_tampering(self):
        grant = granted()
        validate_ranald_fate_grant(deepcopy(grant))
        damaged = deepcopy(grant)
        object.__setattr__(damaged, 'state', grant.previous_state)
        with self.assertRaises(TypeError): validate_ranald_fate_grant(damaged)
        credit = deepcopy(grant.credit)
        object.__setattr__(credit, 'amount', 2)
        with self.assertRaises(ValueError): replace(grant.state, temporary_credits=(credit,))
        object.__setattr__(credit, 'amount', True)
        with self.assertRaises(ValueError): replace(grant.state, temporary_credits=(credit,))

    def test_actual_spend_burn_and_refresh_cannot_replay(self):
        original = granted(1)
        result = spend(original.state)
        with self.assertRaises(ValueError): spend(result.state)
        burned = burn(result.state)
        with self.assertRaises(ValueError): burn(burned.state)
        refreshed = refresh_fate(FateRefreshRequest('refresh', result.state, 'break', 'gm:refresh'))
        with self.assertRaises(ValueError):
            FateRefreshRequest('refresh:alias', refreshed.state, 'break', 'gm:refresh')
