"""The actual session game enters native resources without an action or NPC Fate."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source,allied_source
from towr.domain.faith_world_context_models import FaithWorldContext
from towr.domain.faith_world_models import WorldSessionStart,RanaldGameFact,RanaldGameOutcome
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
from towr.domain.pc_ranald_luck_models import PcRanaldLuckPreludeProof,scenario_pc_fate_source
from towr.domain.talent_models import DeityId


def description(outcome=RanaldGameOutcome.WON,*,rating=0):
    scene=source(deity=DeityId.RANALD)
    member=scene.party[0]
    member=replace(member,fate=replace(member.fate,rating=rating,session_spend_limit=rating))
    session=WorldSessionStart('actual:session-start','gm:game',member.fate.session_id,('pc',))
    game=RanaldGameFact('actual:game','gm:game',session.id,session.session_id,'pc',outcome)
    world=FaithWorldContext(scene.battlefield.faith_context.gm_confirmation_id,('pc',),
        session_start=session,ranald_games=(game,))
    return replace(scene,party=(member,),battlefield=replace(scene.battlefield,
        faith_context=replace(scene.battlefield.faith_context,world=world)))


class PcRanaldLuckTests(TestCase):
    def test_real_won_game_supplies_one_spend_only_point_without_a_combat_turn_or_rating(self):
        initial=prepare_pc_melee_state(description())
        proof=PcRanaldLuckPreludeProof(initial)
        after=PcMeleeStep(initial,proof).state
        fate=after.participant('pc').fate
        self.assertEqual((fate.rating,fate.session_spend_limit,fate.remaining_spends),(0,0,0))
        self.assertEqual(fate.remaining_temporary_spends,1)
        self.assertTrue(fate.can_spend)
        self.assertFalse(fate.can_burn)
        self.assertEqual(fate,scenario_pc_fate_source(initial.source,'pc'))
        self.assertEqual(after.round_state,initial.round_state)
        self.assertEqual(after.battlefield,initial.battlefield)
        self.assertEqual(after.participant('pc').injury,initial.participant('pc').injury)
        self.assertEqual(after.enemies,initial.enemies)
        self.assertEqual(after.history,(proof,))
        self.assertEqual(replace(deepcopy(after)),after)
        with self.assertRaises(ValueError):PcMeleeStep(after,proof)
        with self.assertRaises(ValueError):PcRanaldLuckPreludeProof(after)

    def test_actual_loss_or_draw_is_recorded_once_and_grants_no_point(self):
        for outcome in (RanaldGameOutcome.LOST,RanaldGameOutcome.DRAW):
            with self.subTest(outcome=outcome):
                initial=prepare_pc_melee_state(description(outcome))
                proof=PcRanaldLuckPreludeProof(initial)
                after=PcMeleeStep(initial,proof).state
                self.assertEqual(len(proof.results),1)
                self.assertEqual(proof.grants,())
                self.assertEqual(after.party,initial.party)
                self.assertEqual(after.round_state,initial.round_state)

    def test_actual_unprocessed_game_cannot_be_skipped_but_an_initial_credit_is_not_granted_again(self):
        from tests.integration.test_pc_faith_journal import judgement
        from towr.domain.faith_observance_models import FaithObservanceKind
        from towr.domain.pc_ranald_luck_models import expected_pc_ranald_prelude
        from towr.domain.fate_models import FateTemporaryCredit
        initial=prepare_pc_melee_state(description())
        with self.assertRaisesRegex(ValueError,'session-start game must settle'):
            PcMeleeStep(initial,judgement(initial,FaithObservanceKind.BREACH))
        scene=description();member=scene.party[0];world=scene.battlefield.faith_context.world
        credit=FateTemporaryCredit(world.ranald_games[0].id,member.fate.session_id,'pc')
        scene=replace(scene,party=(replace(member,fate=replace(member.fate,temporary_credits=(credit,))),))
        before=prepare_pc_melee_state(scene)
        self.assertIsNone(expected_pc_ranald_prelude(before))
        self.assertIs(scenario_pc_fate_source(scene,'pc'),scene.party[0].fate)

    def test_native_before_session_game_and_credit_sources_cannot_be_aliased_or_borrowed(self):
        initial=prepare_pc_melee_state(description())
        proof=PcRanaldLuckPreludeProof(initial)
        forged=deepcopy(proof)
        object.__setattr__(forged.grants[0].state,'rating',True)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(initial,forged)
        base=description();world=base.battlefield.faith_context.world
        wrong=replace(world,session_start=replace(world.session_start,session_id='other'),
            ranald_games=(replace(world.ranald_games[0],session_id='other'),))
        scene=replace(base,battlefield=replace(base.battlefield,faith_context=replace(base.battlefield.faith_context,world=wrong)))
        with self.assertRaises(ValueError):PcRanaldLuckPreludeProof(prepare_pc_melee_state(scene))
        npc_session=WorldSessionStart('npc:session','gm:game','session',('ally',))
        world=FaithWorldContext('gm:ally-scene',('ally',),session_start=npc_session,
            ranald_games=(RanaldGameFact('npc:game','gm:game',npc_session.id,'session','ally',RanaldGameOutcome.WON),))
        scene=allied_source()
        scene=replace(scene,battlefield=replace(scene.battlefield,faith_context=replace(scene.battlefield.faith_context,world=world)))
        with self.assertRaisesRegex(ValueError,'NPC'):PcRanaldLuckPreludeProof(prepare_pc_melee_state(scene))
