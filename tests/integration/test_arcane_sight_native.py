"""Arcane Sight follows real Miscast sources, test purposes and the calendar."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_bilocation_combat import scenario as bilocation_scenario
from tests.integration.test_spatial_miscast_native import BattleDice, effects, scene
from tests.integration.test_sunlight_blindness_native import bow_wizard
from tests.integration.test_throwing_weapon_execution import battle as throwing_battle
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_aim_models import pc_aim_awareness_test
from towr.domain.pc_arcane_sight_models import pc_arcane_sight
from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement
from towr.domain.pc_elemental_weather_models import EnvironmentMoment, PcEnvironmentBoundary
from towr.domain.pc_investigation_models import InvestigationKind, PcInvestigationOpportunity, investigation_test
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import prepare_pc_weapon_kernel
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_scene_feature_models import scene_attack_visibility, scene_sight_clear
from towr.domain.pc_scrutiny_models import _social_test
from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.domain.test_models import Skill, TestQuality
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


KIND = PcMagicTaskKind.ARCANE_SIGHT
RULE = 'RULE-MISCAST-TABLE:arcane_sight'


class ArcaneSightTests(PcPreparedAssertions, TestCase):
    def test_only_confirmed_purposes_change_test_quality(self):
        source = bow_wizard()
        step, = effects(run_pc_melee_scenario(source,BattleDice((7,7,7,6))),KIND)
        actor = 'pc1'
        visual = PcInvestigationOpportunity('search',actor,1,InvestigationKind.LORE_TEST,0,
            Skill.AWARENESS,sight_required=True)
        before = investigation_test(step.source,visual)
        after = investigation_test(step.state,visual)
        self.assertEqual(after.profile,before.profile)
        self.assertEqual(tuple((q.rule_id,q.quality) for q in after.quality_modifiers),((RULE,TestQuality.GRIM),))
        audible = replace(visual,id='listen',sight_required=False)
        self.assertFalse(investigation_test(step.state,audible).quality_modifiers)
        aim = pc_aim_awareness_test(step.state,actor,'minion1')
        self.assertEqual(tuple(q.rule_id for q in aim.quality_modifiers),(RULE,))
        self.assertIs(aim.quality_modifiers[0].quality,TestQuality.GRIM)
        magic = _social_test(step.state,actor,'inspect:magic',Skill.AWARENESS,None,
            detects_magic=True,sight_required=False)
        self.assertEqual(tuple((q.rule_id,q.quality) for q in magic.quality_modifiers),((RULE,TestQuality.GLORIOUS),))
        member, = step.state.party
        injury = replace(member.injury,conditions=member.injury.conditions.with_condition(Condition.DRAINED))
        drained = MorrPhysicalView(step.state,{'party':(replace(member,injury=injury),)})
        self.assertFalse(_social_test(drained,actor,'inspect:magic',Skill.AWARENESS,None,
            detects_magic=True,sight_required=False).quality_modifiers)
        self.assertIs(investigation_test(drained,visual).quality_modifiers[0].quality,TestQuality.GRIM)

    def test_shooting_uses_unseen_target_without_changing_melee_or_visual_awareness(self):
        step, = effects(run_pc_melee_scenario(bow_wizard(),BattleDice((7,7,7,7))),KIND)
        actor,target = 'pc1','minion1'
        self.assertTrue(scene_sight_clear(step.state,actor,target))
        self.assertTrue(scene_attack_visibility(step.state,actor,target,Skill.MELEE).visible)
        self.assertFalse(scene_attack_visibility(step.state,actor,target,Skill.THROWING).visible)
        self.assertTrue(scene_attack_visibility(step.state,target,actor,Skill.SHOOTING).visible)
        intent = build_pc_explicit_attack_weapon_intent(step.state,actor,target,'test:shot')
        shot,_ = prepare_pc_weapon_kernel(step.state,intent,'test:shot')
        self.assertIn((RULE,TestQuality.GRIM),
            tuple((q.rule_id,q.quality) for q in shot.attack.attacker_test.quality_modifiers))
        self.assertFalse(step.state.participant(actor).injury.conditions.has(Condition.BLINDED))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.source,replace(step.proof,result=replace(step.proof.result,round_number=2)))

    def test_throwing_uses_the_same_unseen_target_rule(self):
        source = bow_wizard()
        wizard, = source.party
        thrower, = throwing_battle('throwing_spear',distance='medium').party
        member = replace(wizard,pc=replace(thrower.pc,reason=3,willpower=10),
            combat_equipment=thrower.combat_equipment,initial_weapon_hand=thrower.initial_weapon_hand)
        source = replace(source,party=(member,),battlefield=replace(source.battlefield,initial_range=Range.MEDIUM))
        step, = effects(run_pc_melee_scenario(source,BattleDice((7,7,7,6))),KIND)
        intent = build_pc_explicit_attack_weapon_intent(step.state,'pc1','minion1','test:throw')
        attack,_ = prepare_pc_weapon_kernel(step.state,intent,'test:throw')
        self.assertIs(intent.attack_skill,Skill.THROWING)
        self.assertIn((RULE,TestQuality.GRIM),
            tuple((q.rule_id,q.quality) for q in attack.attack.attacker_test.quality_modifiers))

    def test_full_moon_starts_the_round_before_any_new_roll_and_visibility_alone_does_not_expire(self):
        dice = [9,9,9,7,7,7,7,10,10,9,9,9,7,7,7,7]
        for moment in (EnvironmentMoment.MORRSLIEB_FULL,EnvironmentMoment.MORRSLIEB_VISIBLE,
                EnvironmentMoment.MORRSLIEB_HIDDEN):
            with self.subTest(moment=moment):
                source = scene()
                boundary = PcEnvironmentBoundary('moon','gm:moon',2,moment)
                member, = source.party
                member = replace(member,pc=replace(member.pc,initiative=2,awareness=5))
                source = replace(source,max_rounds=2,party=(member,),
                    battlefield=replace(source.battlefield,environment_boundaries=(boundary,)))
                battle = run_pc_melee_scenario(source,PrefixDice(dice))
                first,second = effects(battle,KIND)
                at_boundary = next(step.state for step in battle.steps if step.state.round_state.round_number == 2)
                self.assertEqual(pc_arcane_sight(at_boundary,'pc1') is None,moment is EnvironmentMoment.MORRSLIEB_FULL)
                first_id = first.proof.result.observation.arcane_sight.resolution_id
                second_id = second.proof.result.observation.arcane_sight.resolution_id
                self.assertNotEqual(first_id,second_id)
                self.assertEqual(pc_arcane_sight(battle.state,'pc1').resolution_id,second_id)
                test = _social_test(second.state,'pc1','test:search',Skill.AWARENESS,None)
                self.assertEqual(tuple(q.rule_id for q in test.quality_modifiers),(RULE,))

    def test_each_body_has_its_own_receipt_and_keeps_it_after_revelation(self):
        source = bilocation_scenario(Range.CLOSE,reason=7)
        dice = [1]*5+[9,9]+[9,9,9]
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        first,second = effects(result,KIND)
        self.assertEqual(len(result.state.magic_notes),2)
        for placement,body in bilocation_targets_by_placement(first.state).items():
            self.assertEqual(pc_arcane_sight(first.state,placement) is not None,body==first.proof.task.bilocation_target)
        self.assertEqual({pc_arcane_sight(second.state,actor).resolution_id
            for actor in bilocation_targets_by_placement(second.state)},
            {step.proof.result.observation.arcane_sight.resolution_id for step in (first,second)})
        self.assertIsNotNone(pc_arcane_sight(result.state,'pc1'))
        self.assert_same(source,factory=lambda seed:PrefixDice(dice))

    def test_generated_wizard_keeps_arcane_sight_only_for_its_actor(self):
        source = scene()
        member, = source.party
        enemy = mage(champion=True)
        talent, = enemy.talents
        enemy = replace(enemy,reason=3,willpower=10,wizard=replace(enemy.wizard,wizard_level=1),
            talents=(replace(talent,acquisitions=talent.acquisitions[:1]),))
        source = replace(source, party=(replace(member,wizard=None,talents=()),),
            enemies=(enemy.participant('minion1'),),facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        step, = effects(run_pc_melee_scenario(source,BattleDice((7,7,7,6))),KIND)
        effect = step.proof.result.observation.arcane_sight
        self.assertEqual(pc_arcane_sight(step.state,'minion1'),effect)
        self.assertIsNone(pc_arcane_sight(step.state,'pc1'))

    def test_json1_full_moon_and_seeded_process_execution(self):
        raw = dict(id='full-moon',gm_confirmation_id='gm:full-moon',round_number=2,moment='morrslieb_full')
        command = command_for(PcSpellId.LIGHTNING_BLAST,count=1,initial_range='long',environment_boundaries=[raw])
        source = scenario_for(command)
        document = native_document(source)
        replay = parse_pc_melee_simulation_request(json.dumps(document)).request.scenario
        self.assertEqual(replay,source)
        boundary, = replay.battlefield.environment_boundaries
        self.assertIs(boundary.moment,EnvironmentMoment.MORRSLIEB_FULL)
        source = bow_wizard()
        source = replace(source,max_rounds=2,
            battlefield=replace(source.battlefield,environment_boundaries=(boundary,)))
        document = native_document(source)
        document['simulation']['master_seed'] = '2685'
        request = parse_pc_melee_simulation_request(json.dumps(document)).request
        result = run_pc_melee_scenario(request.scenario,Random(request.seed_for(0)))
        self.assertTrue(effects(result,KIND))
        self.assertIsNone(pc_arcane_sight(result.state,'pc1'))
        sequential = run_pc_melee_simulation(request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
