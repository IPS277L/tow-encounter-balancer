"""Native terrain, confirmed burial and forced-retreat fear from PG1.4 VIII172."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_frightening_native import raw, source as melee_source
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.talent_sources import paid_talent
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition, EffectClassification, EffectImmunity
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_ally_recover_models import pc_recover_removable
from towr.domain.pc_battlefield_models import with_actor_placement
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_give_ground_models import PcAfterGiveGroundProof, PcGiveGroundProof
from towr.domain.pc_magic_source_models import PcWizardProfile
from towr.domain.pc_melee_result_models import PcMeleeScenarioResult
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_necromancy_battlefield_models import (
    DWELLERS, FACE, FACE_OF_DEATH_RULE_ID, PcDwellersBurial, buried_by_dwellers, dwellers_in_zone,
    dwellers_prevent_standing, face_of_death_effects, face_potency,
)
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
from towr.domain.pc_scene_feature_models import scene_zone_features
from towr.domain.pc_terrain_models import PcTerrainTraversalProof
from towr.domain.recover_models import RecoverConditionRemovalChoice, RecoverConditionTarget
from towr.domain.resolution_models import ConditionAfterGiveGroundRequest
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill, TestProfile, TestRequest
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.rules.condition_effect_resolution import resolve_condition_after_give_ground
from towr.rules.recover_resolution import _complete_condition_removal_after_test
from towr.rules.test_resolution import resolve_test


def ground_battle(disposition):
    source = scenario_for(command_for(DWELLERS, count=1, allies=1, initial_range='medium'))
    caster, fighter = source.party
    fighter = replace(fighter, pc=replace(fighter.pc, weapon_skill=8, melee=8,
        strength=10, agility=6, athletics=6))
    enemy = replace(mage(), wizard=None, talents=(), toughness=3, weapon_skill=1,
        defence=2, agility=1, athletics=2).participant('generated-npc:1')
    party = tuple(replace(member, defeat_decisions=tuple(replace(decision, disposition=disposition)
        for decision in member.defeat_decisions)) for member in (caster, fighter))
    return replace(source, party=party, enemies=(enemy,))


class NecromancyBattlefieldTests(PcPreparedAssertions, TestCase):
    def test_dwellers_uses_normal_terrain_and_buries_only_a_confirmed_death(self):
        source = ground_battle(NpcDefeatDisposition.KILLED)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        battle = run_pc_melee_scenario(restored, Constant(1))
        terrain = next(step for step in battle.steps if type(raw(step)) is PcTerrainTraversalProof)
        burial, = (step for step in battle.steps if type(raw(step)) is PcDwellersBurial)
        fact = raw(burial)
        self.assertEqual(fact.actor_id, 'generated-npc:1')
        self.assertEqual(fact.zone_id, source.facts.zone_id + ':zone:1')
        self.assertLess(battle.steps.index(terrain), battle.steps.index(burial))
        self.assertTrue(scene_zone_features(terrain.source, fact.zone_id).difficult_terrain)
        self.assertTrue(buried_by_dwellers(burial.state, fact.actor_id))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(burial.source, replace(fact, zone_id=source.facts.zone_id + ':zone:0'))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(burial.state, fact)
        with self.assertRaisesRegex(ValueError, 'confirmed burial'):
            PcMeleeScenarioResult(source, battle.steps[:battle.steps.index(burial)], battle.outcome)
        self.assert_same(restored, factory=lambda seed: Constant(1))

        knockout = run_pc_melee_scenario(ground_battle(NpcDefeatDisposition.KNOCKED_OUT), Constant(1))
        self.assertTrue(knockout.state.enemy(fact.actor_id).state.injury.defeated)
        self.assertFalse(buried_by_dwellers(knockout.state, fact.actor_id))

    def test_dwellers_blocks_already_prone_body_in_zone_and_releases_at_expiry(self):
        source = scenario_for(command_for(DWELLERS, count=1, initial_range='medium'))
        enemy = replace(mage(), wizard=None, talents=(), toughness=20).participant('generated-npc:1')
        caster, = source.party
        caster = replace(caster, pc=replace(caster.pc, willpower=6))
        source = replace(source, party=(caster,), enemies=(enemy,), max_rounds=2)
        result = run_pc_melee_scenario(source, PrefixDice((1, 10, 10)))
        cast_step = next(step for step in result.steps
            if any(row.spell_id is DWELLERS for row in completed_casting_proofs((raw(step),))))
        cast, = completed_casting_proofs((raw(cast_step),))
        self.assertEqual(cast.targets.follow_ups[0].potency, 1)
        zone = cast.ongoing_origin.instance.preflight.selected_target_id
        active = cast_step.state
        body = active.participant('pc')
        prone = replace(body, injury=replace(body.injury, conditions=body.injury.conditions.with_condition(Condition.PRONE)))
        self.assertTrue(pc_recover_removable(prone, Condition.PRONE, state=active))
        carried = MorrPhysicalView(active, {'party': (prone,),
            'battlefield': with_actor_placement(active.battlefield, 'pc', zone)})
        self.assertFalse(pc_recover_removable(prone, Condition.PRONE, state=carried))
        self.assertTrue(dwellers_prevent_standing(carried, 'pc'))
        self.assertFalse(dwellers_in_zone(result.state, zone))

    def test_dwellers_can_be_dispelled_through_real_access(self):
        actor = 'generated-npc:1'
        access = dict(caster_id='pc', spell=DWELLERS.value, accessible_actor_ids=[actor], gm_confirmation_id='gm:terrain')
        source = scenario_for(command_for(DWELLERS, count=1, initial_range='medium', runtime_dispel_access=[access]))
        enemy = replace(mage(champion=True), wizard=None, talents=(free_dispeller(),),
            willpower=8, reason=6, endurance=6).participant(actor)
        result = run_pc_melee_scenario(replace(source, enemies=(enemy,)), PrefixDice((1,) * 3 + (10,) * 6 + (1,) * 45))
        dispel, = (step for step in result.steps if type(raw(step)) is PcOngoingDispelCommitProof)
        self.assertTrue(raw(dispel).result.ended)
        zone = raw(dispel).result.source.instance.preflight.selected_target_id
        self.assertTrue(dwellers_in_zone(dispel.source, zone))
        self.assertFalse(dwellers_in_zone(dispel.state, zone))

    def test_dynamic_search_replay_preserves_both_necromancy_spell_ids(self):
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        for spell in (DWELLERS, FACE):
            with self.subTest(spell=spell):
                command = command_for(spell, count=1, initial_range='medium')
                result = execute_dynamic_encounter(command)
                replay = json.loads(encode_dynamic_encounter_result(command, result))['explored'][0]['replay']
                request = parse_pc_melee_simulation_request(json.dumps(replay)).request
                self.assertEqual(request.scenario.party[0].wizard.memorised_spells, (spell,))
                self.assertEqual(run_pc_melee_simulation(request),
                    run_pc_melee_simulation_parallel(request, workers=2, batch_size=1))

    def test_face_only_applies_after_actual_retreat_and_preserves_its_cast_potency(self):
        source = melee_source()
        caster, fighter = source.party
        caster = replace(caster, wizard=PcWizardProfile('human', 1, ('necromancy',), (FACE,), True),
            talents=(paid_talent(TalentId.WIZARD),),
            pc=replace(caster.pc, reason=6, willpower=8, weapon_skill=2))
        fighter = replace(fighter, talents=(), pc=replace(fighter.pc, weapon_skill=1, melee=2))
        source = replace(source, party=(caster, fighter), max_rounds=2,
            facts=replace(source.facts, daylight_confirmed=True))
        result = run_pc_melee_scenario(source, Constant(1))
        effect, = (step for step in result.steps if type(raw(step)) is PcAfterGiveGroundProof)
        self.assertIs(type(effect.source.history[-1]), PcGiveGroundProof)
        self.assertFalse(raw(effect).previous.conditions.has(Condition.BROKEN))
        self.assertEqual(raw(effect).request.rule_id, FACE_OF_DEATH_RULE_ID)
        self.assertEqual(raw(effect).result.state.conditions.broken_recovery_threshold, 6)
        self.assertEqual(face_potency(effect.source, 'pc1'), 6)
        self.assertEqual(face_of_death_effects(effect.source, 'pc1', Skill.BRAWN)[0].broken_recovery_threshold, 6)
        self.assertFalse(face_of_death_effects(effect.source, 'pc1', Skill.SHOOTING))

    def test_face_keeps_maximum_threshold_and_respects_immunity_and_both_recovery_skills(self):
        initial = ground_battle(NpcDefeatDisposition.KILLED).enemies[0].state.injury
        source = ConditionAfterGiveGroundRequest('retreat:face', Condition.BROKEN,
            FACE_OF_DEATH_RULE_ID, EffectClassification.PSYCHOLOGICAL, broken_recovery_threshold=3)
        blocked = replace(source, target_effect_immunities=(
            EffectImmunity(EffectClassification.PSYCHOLOGICAL, 'gm:psychological'),))
        self.assertTrue(resolve_condition_after_give_ground(blocked, initial).application.blocked)
        first = resolve_condition_after_give_ground(source, initial).state
        second = resolve_condition_after_give_ground(replace(source, resolution_id='retreat:second',
            broken_recovery_threshold=2), first).state
        self.assertEqual(second.conditions.broken_recovery_threshold, 3)
        for skill in (Skill.WILLPOWER, Skill.LEADERSHIP):
            with self.subTest(skill=skill):
                choice = RecoverConditionRemovalChoice(RecoverConditionTarget('recipient', second.conditions,
                    True if skill is Skill.LEADERSHIP else None), Condition.BROKEN,
                    TestRequest('recover:' + skill.value, TestProfile(3, 5)), skill, True)
                partial = resolve_test(choice.test, PrefixDice((1, 1, 10)))
                self.assertFalse(_complete_condition_removal_after_test(choice, partial).removed)
                success = _complete_condition_removal_after_test(choice, resolve_test(choice.test, Constant(1)))
                self.assertTrue(success.removed)
                self.assertEqual(success.conditions.broken_recovery_threshold, 1)
