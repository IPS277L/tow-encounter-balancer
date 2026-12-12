"""Casting through native movement, Willpower, treatment and replay."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_miracle_revival import settle
from tests.integration.test_pc_morr_combat import Constant, finish_turn, incoming_attack, paid_patient, start_attack, strike
from tests.integration.test_pc_morr_recover import description, next_patient_turn
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState, WoundEffectRequest, WoundRecord
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import pc_melee_action_declaration, pc_melee_action_id
from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
from towr.domain.pc_staunch_models import PcStaunchWound
from towr.domain.turn_models import ActionSlotGrant, CombatActionSlotRequest
from towr.engine.pc_action_execution import resolve_reserved_pc_step
from towr.engine.pc_melee_runner import _Decisions, complete_pc_melee_step, run_pc_melee_scenario
from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
from towr.rules.turn_resolution import reserve_combat_action_slot
from towr.rules.wound_effect_resolution import resolve_wound_effect
from towr.rules.wound_table import lookup_wound


class CurseAndStaunchTests(PcPreparedAssertions, TestCase):
    def test_curse_moves_all_targets_before_resistance_and_does_not_cap_the_zone(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.support.pc_tactics_fixtures import tactical_snapshot
        from towr.domain.pc_countercasting_models import completed_casting_proofs
        from towr.domain.pc_magic_models import spell_plan

        spell = PcSpellId.CURSE_OF_COWARDLY_FLIGHT
        source = scenario_for(command_for(spell, count=2, initial_range='long'))
        self.assertEqual(len(spell_plan(tactical_snapshot(source, 'pc'), 'pc', 1, only_spell=spell).targets), 2)
        dice = (1,) * source.party[0].pc.reason
        result = run_pc_melee_scenario(source, PrefixDice(dice))
        cast, = completed_casting_proofs(result.state.history)
        self.assertIs(cast.spell_id, spell)
        self.assertEqual(len(cast.targets.follow_ups), 2)
        retreats = [index for index, step in enumerate(result.steps) if type(step.proof) is PcPortalGiveGroundProof]
        tests = [(index,step) for index, step in enumerate(result.steps) if type(step.proof) is PcMagicEffectProof
            and step.proof.task.kind is PcMagicTaskKind.CURSE_RESISTANCE]
        self.assertEqual(len(tests), 2)
        self.assertTrue(retreats)
        self.assertLess(max(retreats), tests[0][0])
        for _, step in tests:
            actor = step.proof.task.target_id
            self.assertFalse(step.proof.fate_decline)
            self.assertTrue(step.state.enemy(actor).state.injury.conditions.has(Condition.BROKEN))

    def test_curse_round_trips_search_and_prepared_execution(self):
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        command = command_for(PcSpellId.CURSE_OF_COWARDLY_FLIGHT, count=1, initial_range='long')
        report = json.loads(encode_dynamic_encounter_result(command, execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertIsNotNone(replay.scenario.enemies[0].definition.generated_components.willpower_profile)
        self.assertEqual(run_pc_melee_simulation(replay), run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
        self.assert_same(replay.scenario, factory=lambda seed: Constant(1))

    def test_curse_skips_retreat_for_prone_targets_but_they_resist(self):
        source = scenario_for(command_for(PcSpellId.CURSE_OF_COWARDLY_FLIGHT, count=1, initial_range='long',
            toxin_exposures=[dict(id='effect', gm_confirmation_id='gm:effect', round_number=1,
                phase='before_turn', anchor_actor_id='pc', target_id='generated-npc:1', kind='alcohol',
                avoidance_skill='endurance', rating=6, failure_causes_wound=False, failure_conditions=['prone'])]))
        from tests.integration.test_casting_window_native import PrefixDice
        prefix = (10,) * 10
        result = run_pc_melee_scenario(source, PrefixDice(prefix))
        retreat, resistance = (step for step in result.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.task.kind in (PcMagicTaskKind.CURSE_RETREAT, PcMagicTaskKind.CURSE_RESISTANCE))
        self.assertIsNone(retreat.proof.result)
        self.assertTrue(retreat.source.enemy('generated-npc:1').state.injury.conditions.has(Condition.PRONE))
        self.assertIsNotNone(resistance.proof.result)

    def test_curse_does_not_queue_either_phase_for_the_skeletal_steed(self):
        from tests.unit.test_companion_broken_movement import CompanionBrokenMovementTests
        from towr.domain.magic_models import SpellEffectApplicationRequest
        from towr.domain.pc_cowardly_flight_models import CURSE_RULE_ID, cowardly_flight_tasks
        from towr.domain.pc_mount_models import CombatMount

        state, actor = CompanionBrokenMovementTests().prepared(kind=CombatMount.SKELETAL_STEED, broken=False)
        effect = SpellEffectApplicationRequest('curse:steed', 'curse:cast', 'enemy',
            CURSE_RULE_ID, 'battle_magic', actor, 3, CURSE_RULE_ID)
        self.assertEqual(cowardly_flight_tasks(state, (effect,)), ())

    def test_opposing_wizard_curses_pc_using_their_own_willpower(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
        from towr.domain.turn_models import CombatSide

        source = magic_scenario(reason=2, willpower=5, enemies=1, spells=(), lores=('battle_magic',))
        target = replace(source.party[0], talents=(), wizard=None)
        npc = mage()
        npc = replace(npc, willpower=10, wizard=replace(npc.wizard, lores=('battle_magic',),
            memorised_spells=(PcSpellId.CURSE_OF_COWARDLY_FLIGHT,)))
        source = replace(source, party=(target,), enemies=(npc.participant('minion1'),),
            facts=replace(source.facts, no_ambush=False, all_opponents_close=False, can_leave_zone=True),
            battlefield=PcBattlefieldSpec(Range.LONG, Range.LONG, ambushing_side=CombatSide.OPPOSITION))
        result = run_pc_melee_scenario(source, PrefixDice((1,1,1)))
        step, = (step for step in result.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.task.kind is PcMagicTaskKind.CURSE_RESISTANCE)
        self.assertEqual(step.proof.task.target_id, 'pc1')
        self.assertEqual(step.proof.result.trace.initial_values, (10,10))
        self.assertTrue(step.state.participant('pc1').injury.conditions.has(Condition.BROKEN))
        self.assertIsNotNone(step.proof.fate_decline)

    def test_staunch_cast_restores_a_profile_brute_after_an_actual_wound(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.support.pc_melee_fixtures import with_pc_melee_brute
        from tests.unit.test_ingestion_models import exposure
        from towr.domain.iron_gut_models import IngestionKind
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
        from towr.domain.test_models import InlineProfile, Skill

        source = magic_scenario(reason=3, willpower=10, level=3, enemies=1, spells=(PcSpellId.STAUNCH,),
            lores=('battle_magic',))
        brute = with_pc_melee_brute(source, 'minion1').enemies[0]
        protection = replace(brute.definition.protection[0], skill=Skill.ATHLETICS, test_profile=InlineProfile(1, 5))
        brute = replace(brute, definition=replace(brute.definition, protection=(protection,)))
        from tests.integration.test_c26_npc_magic_native import mage
        wizard = mage()
        wizard = replace(wizard, willpower=10, wizard=replace(wizard.wizard, lores=('battle_magic',),
            memorised_spells=(PcSpellId.STAUNCH,)))
        # A generated Wizard allies with a profile Brute in the opposition.
        participants = (brute, wizard.participant('minion2'))
        caster = source.party[0]
        caster = replace(caster, target_priority=('minion1', 'minion2'),
            defeat_decisions=(*caster.defeat_decisions, replace(caster.defeat_decisions[0], target_id='minion2')))
        toxin = exposure(target='minion1', kind=IngestionKind.OTHER_POISON, failure_causes_wound=True,
            avoidance_skill=Skill.ATHLETICS, rating=1, profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT)
        source = replace(source, enemies=participants, enemy_activation_order=('minion2','minion1'),
            party=(caster,), facts=replace(source.facts, all_opponents_close=False, can_leave_zone=True),
            battlefield=PcBattlefieldSpec(Range.LONG, Range.LONG, toxin_exposures=(toxin,)))
        result = run_pc_melee_scenario(source, PrefixDice((10,10)+(1,)*25))
        step = next(step for step in result.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.task.kind is PcMagicTaskKind.STAUNCH)
        self.assertEqual(step.proof.task.target_id, 'minion1')
        self.assertEqual(step.proof.result.before.wounds, 1)
        self.assertEqual(step.proof.result.state.wounds, 0)

    def test_staunch_cast_heals_a_real_wound_under_morr(self):
        from towr.domain.faith_morr_magic_models import MorrStaunchWound

        source = description()
        priest, patient = source.party
        wizard = magic_scenario(reason=3, willpower=10, level=3, spells=(PcSpellId.STAUNCH,),
            lores=('battle_magic',)).party[0]
        patient = replace(patient, talents=wizard.talents, wizard=wizard.wizard,
            pc=replace(patient.pc, reason=3, willpower=10))
        source = replace(source, party=(priest, patient), facts=replace(source.facts, daylight_confirmed=True))
        state = settle(incoming_attack(paid_patient(source), (10,)))
        while state.round_state.active_turn.actor_id != state.source.enemy_activation_order[-1]:
            state = settle(strike(start_attack(finish_turn(state)), attacker_value=10))
        state = next_patient_turn(finish_turn(state))
        slot = CombatActionSlotRequest(pc_melee_action_id(state, 'patient')+':reserve', state.round_state,
            'patient', pc_melee_action_declaration(state), ActionSlotGrant.STANDARD)
        state = complete_pc_melee_step(state, reserve_combat_action_slot(slot)).state
        rng = Constant(1)
        decisions = _Decisions()
        state = complete_pc_melee_step(state, resolve_reserved_pc_step(state, rng, decisions)).state
        while state.casting_window is not None or state.magic_pending is not None:
            state = complete_pc_melee_step(state, resolve_pc_reaction_step(state, rng, decisions)).state
        body = state.participant('patient')
        wound, = body.injury.wounds
        self.assertTrue(wound.healed)
        self.assertTrue(wound.treated)
        self.assertEqual(len(body.daily_wounds.receipts), 1)
        protection = next(row for row in state.morr_protections if row.target_id == 'patient')
        receipt, = (row for row in protection.entries if type(row) is MorrStaunchWound)
        self.assertEqual(receipt.state, body.injury)

    def test_staunch_treats_surgical_wounds_and_preserves_independent_critical_status(self):
        entry = lookup_wound(21).id
        body = CharacterInjuryState(wounds=(WoundRecord(1, entry, 21, (7,7,7)),))
        injured = resolve_wound_effect(WoundEffectRequest('wound', 1, entry, 'RULE-WOUND:severed_leg'), body).state
        result = PcStaunchWound('patient', 3, injured, frozenset((Condition.CRITICALLY_INJURED,)))
        self.assertTrue(result.state.wounds[0].treated)
        self.assertFalse(result.healed)
        self.assertTrue(result.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertFalse(result.state.conditions.has(Condition.DEFENCELESS))

    def test_staunch_changes_profile_wounds_only_above_the_current_count(self):
        before = ProfileInjuryState(2, 4, ConditionState().with_condition(Condition.DRAINED))
        result = PcStaunchWound('monster', 2, before, frozenset())
        self.assertEqual(result.state, before)
        result = PcStaunchWound('monster', 3, before, frozenset(), profile_drained_before=True)
        self.assertEqual(result.state.wounds, 1)
        self.assertFalse(result.state.conditions.has(Condition.DRAINED))
        retained = PcStaunchWound('monster', 3, before, frozenset((Condition.DRAINED,)), profile_drained_before=True)
        self.assertTrue(retained.state.conditions.has(Condition.DRAINED))
