"""Prepared policy queries and aggregate budgets include real session-game credit."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace

from tests.helpers import SequenceRandom
from tests.integration.test_pc_initial_morr_prayer import source as priest_source
from tests.unit.test_faith_fate_grant import luck
from tests.unit.test_pc_combat_talent_advice import talented
from tests.support.pc_tactics_fixtures import tactical_snapshot
from tests.support.pc_hochland_scenarios import make_pc_hochland_scenario
from towr.domain.faith_fate_models import RanaldFateGrantResult
from towr.domain.faith_world_context_models import FaithWorldContext
from towr.domain.faith_world_models import WorldSessionStart, RanaldGameFact, RanaldGameOutcome
from towr.domain.pc_fate_test_models import build_pc_glorious_spend
from towr.domain.pc_melee_models import PcGloriousPolicy, PcFatePolicy
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_ranald_luck_models import scenario_pc_fate_source
from towr.domain.pc_ranged_advice import initial_fate_budget, pc_fate_branches
from towr.domain.pc_talent_advice import pc_test_distribution
from towr.domain.talent_models import DeityId
from towr.domain.test_models import Skill, TestRequest, TestProfile
from towr.rules.fate_resolution import spend_fate_for_glorious
from towr.rules.test_resolution import roll_test_initial
from towr.simulation.pc_melee_models import (
    glorious_spend_budget, validate_glorious_counts, near_miss_burn_budget,
    PcGloriousSpendCount, validate_aim_counts, PcAimCounts, PcAimCount,
)
from towr.simulation.pc_oath_statistics import PcOathCount, validate_oath_fate_budget


def real_game_source(*, outcome=RanaldGameOutcome.WON, reserve=0):
    scenario = priest_source(held=True, rank=3, deity=DeityId.RANALD)
    member = scenario.party[0]
    member = replace(member, fate=replace(member.fate, rating=0, session_spend_limit=0),
        glorious_policy=PcGloriousPolicy((Skill.MELEE,), 2, reserve), fate_policy=PcFatePolicy.CONFIGURED)
    session=WorldSessionStart('start', 'gm:start', member.fate.session_id, (member.actor_id,))
    game=RanaldGameFact('game', 'gm:game', session.id, session.session_id, member.actor_id, outcome)
    context=scenario.battlefield.faith_context
    world=FaithWorldContext(context.gm_confirmation_id, (member.actor_id,), session_start=session, ranald_games=(game,))
    return replace(scenario, party=(member,), battlefield=replace(scenario.battlefield,
        faith_context=replace(context, world=world)))


def prepared_game_state(*, reserve=0):
    scenario=real_game_source(reserve=reserve)
    state=prepare_pc_melee_state(scenario)
    member=replace(state.party[0], fate=scenario_pc_fate_source(scenario, state.party[0].actor_id))
    # Preparation-only policy view. The root-owned native prelude proves actual replay.
    return SimpleNamespace(source=scenario, party=(member,), participant=lambda actor:member)


class PcTemporaryFatePolicyTests(TestCase):
    def test_actual_aim_window_can_choose_second_action_with_zero_rating_credit(self):
        from tests.unit.test_m70_pc_hochland import execute, AIM_ZERO, SHOT_MISS, NPC_MISS, steps
        from towr.domain.pc_aim_models import PcAimProof, build_pc_aim_second_action
        from towr.rules.fate_resolution import spend_fate_for_second_action
        battle=execute(make_pc_hochland_scenario(max_rounds=1,npc_toughness=20),
            AIM_ZERO+SHOT_MISS+NPC_MISS)
        actual=steps(battle,PcAimProof)[0].state
        original=actual.party[0]
        empty=replace(original.fate,rating=0,session_spend_limit=0)
        grant=RanaldFateGrantResult(luck(actor=original.actor_id,session=empty.session_id),empty)
        member=replace(original,fate=grant.state)

        class PreparedFateView:
            # Policy query over a genuine Aim prefix and independently proved
            # resource alternative; this is not an admitted native history.
            def __getattr__(self,name):return getattr(actual,name)
            def participant(self,actor):
                return member if actor==member.actor_id else actual.participant(actor)

        request=build_pc_aim_second_action(PreparedFateView())
        self.assertIsNotNone(request)
        result=spend_fate_for_second_action(request)
        self.assertEqual(result.spend.temporary_credit_id,grant.credit.id)
        self.assertEqual(result.spend.session_cost,0)
        self.assertFalse(result.state.can_spend)

    def test_zero_rating_actual_credit_selects_glorious_and_preserves_funding(self):
        state=prepared_game_state()
        test=TestRequest('actual:initial', TestProfile(2, 5))
        initial=roll_test_initial(test, SequenceRandom((10,10)))
        request=build_pc_glorious_spend(state, 'pc', Skill.MELEE, initial)
        self.assertIsNotNone(request)
        result=spend_fate_for_glorious(request)
        self.assertEqual(result.spend.temporary_credit_id, 'game')
        self.assertEqual(result.spend.session_cost, 0)
        member=replace(state.party[0],fate=result.state)
        spent=SimpleNamespace(source=state.source,participant=lambda actor:member)
        self.assertIsNone(build_pc_glorious_spend(spent, 'pc', Skill.MELEE,
            roll_test_initial(replace(test,id='another'), SequenceRandom((10,10)))))
        self.assertIsNone(build_pc_glorious_spend(prepared_game_state(reserve=1), 'pc', Skill.MELEE, initial))

    def test_forecast_includes_credit_and_consumes_it_in_each_branch_once(self):
        state=prepared_game_state()
        self.assertEqual(initial_fate_budget(state,'pc'), (1, False))
        test=TestRequest('forecast', TestProfile(2, 5))
        rows=pc_fate_branches(state,'pc',Skill.MELEE,test,initial_fate_budget(state,'pc'))
        self.assertAlmostEqual(sum(chance for _,_,chance in rows), 1)
        self.assertTrue(any(budget==(0,False) for _,budget,_ in rows))
        self.assertTrue(all(type(budget[0]) is int and budget[0]>=0 for _,budget,_ in rows))
        self.assertEqual(state.party[0].fate.remaining_temporary_spends,1)
        self.assertEqual(pc_test_distribution(state,'pc',Skill.MELEE,test,include_policy=True),
            (0.0625,0.375,0.5625))

    def test_talent_advice_uses_current_credit_without_granting_another(self):
        state=tactical_snapshot(talented(fate=True))
        member=state.party[0]
        fate=replace(member.fate,rating=0,session_spend_limit=0)
        game=luck(actor=member.actor_id,session=fate.session_id)
        member=replace(member,fate=RanaldFateGrantResult(game,fate).state)
        state=SimpleNamespace(source=state.source,participant=lambda actor:member)
        self.assertEqual(pc_test_distribution(state,member.actor_id,Skill.MELEE,
            TestRequest('forecast',TestProfile(2,5))), (0.0625,0.375,0.5625))
        self.assertEqual(member.fate.rating,0)
        self.assertEqual(member.fate.remaining_temporary_spends,1)

    def test_scenario_budgets_use_actual_won_game_without_increasing_burn_budget(self):
        scenario=real_game_source()
        actual=scenario_pc_fate_source(scenario,'pc')
        self.assertEqual(glorious_spend_budget(scenario.party[0]),0)
        self.assertEqual(glorious_spend_budget(scenario.party[0],fate=actual),1)
        self.assertEqual(near_miss_burn_budget(scenario.party[0]),0)
        validate_glorious_counts((PcGloriousSpendCount('pc',1),),scenario,trials=1,spend_trials=1)
        with self.assertRaises(ValueError):
            validate_glorious_counts((PcGloriousSpendCount('pc',2),),scenario,trials=1,spend_trials=1)
        for outcome in (RanaldGameOutcome.LOST,RanaldGameOutcome.DRAW):
            with self.subTest(outcome=outcome),self.assertRaises(ValueError):
                validate_glorious_counts((PcGloriousSpendCount('pc',1),),
                    real_game_source(outcome=outcome),trials=1,spend_trials=1)

    def test_joint_oath_budget_cannot_reuse_temporary_credit_for_glorious(self):
        scenario=real_game_source()
        rows=(PcOathCount('pc',unmitigated_activations=1,fate_spends=1,fate_session_cost=0),)
        validate_oath_fate_budget(rows,scenario,(PcGloriousSpendCount('pc',0),),None,trials=1)
        with self.assertRaises(ValueError):
            validate_oath_fate_budget(rows,scenario,(PcGloriousSpendCount('pc',1),),None,trials=1)

    def test_no_world_budget_path_does_not_build_faith_sources(self):
        scenario=make_pc_hochland_scenario(max_rounds=1)
        with patch('towr.domain.pc_faith_models.initial_pc_faith',side_effect=AssertionError('unneeded source rebuild')):
            self.assertIs(scenario_pc_fate_source(scenario,scenario.party[0].actor_id),scenario.party[0].fate)

    def test_aim_second_action_budget_counts_real_source_credit_once(self):
        scenario=real_game_source()
        # Aggregate Aim validation remains source-based and requires the actual ranged loadout.
        hochland=make_pc_hochland_scenario(max_rounds=1,fate_rating=0)
        member=hochland.party[0]
        priest=scenario.party[0]
        member=replace(priest,pc=member.pc,initial_weapon_hand=member.initial_weapon_hand,
            combat_equipment=member.combat_equipment,backup_weapon_policy=member.backup_weapon_policy,
            aim_second_action_policy=member.aim_second_action_policy)
        scenario=replace(scenario,party=(member,))
        counts=PcAimCounts((PcAimCount('pc',1),),(PcAimCount('pc',1),))
        validate_aim_counts(counts,scenario,trials=1,actions=2,started_rounds=1,
            glorious_counts=(PcGloriousSpendCount('pc',0),))
        with self.assertRaises(ValueError):
            validate_aim_counts(counts,scenario,trials=1,actions=3,started_rounds=1,
                glorious_counts=(PcGloriousSpendCount('pc',1),))
