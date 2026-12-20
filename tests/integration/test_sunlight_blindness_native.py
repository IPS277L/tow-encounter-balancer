"""Player's Guide 1.4 VIII159 through native Miscast and battlefield sight."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_bilocation_combat import scenario as bilocation_scenario
from tests.integration.test_spatial_miscast_native import BattleDice, effects, scene
from tests.support.magic_weapon_battles import magic_battle, native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.perception_sources import perception_source
from tests.support.talent_sources import free_talent, paid_talent
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.attack_models import ResilienceProfile
from towr.domain.condition_models import Condition
from towr.domain.faith_healing_prayer_models import FaithHealingBoundary, FaithHealingMoment
from towr.domain.faith_scene_models import FaithSceneContext
from towr.domain.miscast_effect_models import MiscastIlluminationKind as Light
from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import pc_melee_proof_event, prepare_pc_weapon_kernel
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_perception_models import attainable_perception
from towr.domain.pc_prayer_healing_lifecycle_models import PcFaithHealingBoundaryProof, pc_prayer_current_period
from towr.domain.pc_scene_feature_models import PcVisibilityFact, scene_attack_visibility, scene_sight_clear
from towr.domain.pc_sunlight_blindness_models import PcZoneIllumination, pc_sunlight_blindness
from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill, TestQuality
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


KIND = PcMagicTaskKind.SUNLIGHT_BLINDNESS


def bow_wizard(*, lights=(), blocked=False, night_dweller=False):
    source = scene()
    wizard, = source.party
    archer, = magic_battle('warbow',distance='long').party
    member = replace(wizard, pc=replace(archer.pc, reason=3,willpower=10,
        ranged=replace(archer.pc.ranged,shooting=1)), combat_equipment=archer.combat_equipment,
        initial_weapon_hand=archer.initial_weapon_hand,
        wizard=replace(wizard.wizard,memorised_spells=(PcSpellId.LIGHTNING_BLAST,)))
    if night_dweller:
        member = replace(member,talents=(*member.talents,paid_talent(TalentId.NIGHT_DWELLER)))
    enemy, = source.enemies
    protection, = enemy.definition.protection
    resilience = ResilienceProfile(20)
    enemy = replace(enemy, definition=replace(enemy.definition, resilience=resilience,
        protection=(replace(protection,skill=Skill.ATHLETICS),)),
        state=replace(enemy.state,current_resilience=resilience))
    visibility = (PcVisibilityFact('pc1','minion1',False),) if blocked else ()
    return replace(source, party=(member,), enemies=(enemy,),
        facts=replace(source.facts,all_opponents_close=False),
        battlefield=replace(source.battlefield,initial_range=Range.LONG,illumination=lights,visibility=visibility))


class SunlightBlindnessTests(PcPreparedAssertions, TestCase):
    def test_long_target_needs_usable_light_in_its_zone_for_observation_and_shooting(self):
        natural = (Light.SUNLIGHT,Light.OTHER_NATURAL_LIGHT)
        usable = (Light.TORCHLIGHT,Light.OTHER_ARTIFICIAL_LIGHT,Light.ARCANE_ILLUMINATION)
        cases = (
            ((),False),
            ((PcZoneIllumination(0,Light.TORCHLIGHT,'gm:near'),),False),
            *(((PcZoneIllumination(2,kind,'gm:target'),),kind in usable) for kind in (*natural,*usable)),
        )
        for lights,visible in cases:
            with self.subTest(lights=lights):
                result = run_pc_melee_scenario(bow_wizard(lights=lights),BattleDice((4,5,5,5)))
                step, = effects(result,KIND)
                self.assertTrue(scene_sight_clear(step.source,'pc1','minion1'))
                self.assertEqual(scene_sight_clear(step.state,'pc1','minion1'),visible)
                self.assertTrue(scene_sight_clear(step.state,'minion1','pc1'))
                intent = build_pc_explicit_attack_weapon_intent(step.state,'pc1','minion1','test:shot')
                kernel,_ = prepare_pc_weapon_kernel(step.state,intent,'test:shot')
                self.assertIs(intent.attack_skill,Skill.SHOOTING)
                self.assertEqual(any(row.quality is TestQuality.GRIM
                    for row in kernel.attack.attacker_test.quality_modifiers),not visible)

    def test_night_dweller_walls_and_real_blinded_keep_their_own_rules(self):
        light = PcZoneIllumination(2,Light.TORCHLIGHT,'gm:target')
        walled, = effects(run_pc_melee_scenario(bow_wizard(lights=(light,),blocked=True),
            BattleDice((4,5,5,5))),KIND)
        self.assertFalse(scene_sight_clear(walled.state,'pc1','minion1'))

        nocturnal, = effects(run_pc_melee_scenario(bow_wizard(night_dweller=True),
            BattleDice((4,5,5,5))),KIND)
        self.assertTrue(scene_sight_clear(nocturnal.state,'pc1','minion1'))

        lit, = effects(run_pc_melee_scenario(bow_wizard(lights=(light,)),BattleDice((4,5,5,5))),KIND)
        member, = lit.state.party
        injury = replace(member.injury,conditions=member.injury.conditions.with_condition(Condition.BLINDED))
        view = MorrPhysicalView(lit.state,{'party':(replace(member,injury=injury),)})
        self.assertFalse(scene_attack_visibility(view,'pc1','minion1',Skill.SHOOTING).visible)

    def test_explicit_visual_opportunity_still_needs_usable_sight_after_miscast(self):
        for lights in ((),(PcZoneIllumination(2,Light.ARCANE_ILLUMINATION,'gm:target'),)):
            with self.subTest(lights=lights):
                source = bow_wizard(lights=lights)
                member, = source.party
                member = replace(member,talents=(*member.talents,free_talent(TalentId.KEEN_EYED)),
                    perception=perception_source('minion1',opposed=False))
                result = run_pc_melee_scenario(source,BattleDice((4,5,5,5)))
                step, = effects(result,KIND)
                source = replace(source,party=(member,))
                before = MorrPhysicalView(step.source,{'source':source,'magic_pending':None})
                after = MorrPhysicalView(step.state,{'source':source,'magic_pending':None})
                self.assertIsNotNone(attainable_perception(before,'pc1',cost=None))
                self.assertEqual(attainable_perception(after,'pc1',cost=None) is not None,bool(lights))

    def test_hostile_generated_wizard_keeps_its_own_sight_restriction(self):
        source = scene()
        member, = source.party
        enemy = mage(champion=True)
        talent, = enemy.talents
        enemy = replace(enemy,reason=3,willpower=10,wizard=replace(enemy.wizard,wizard_level=1),
            talents=(replace(talent,acquisitions=talent.acquisitions[:1]),))
        source = replace(source, party=(replace(member,wizard=None,talents=()),),
            enemies=(enemy.participant('minion1'),),facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        step, = effects(run_pc_melee_scenario(source,BattleDice((4,5,5,5))),KIND)
        self.assertIsNone(pc_sunlight_blindness(step.state,'pc1'))
        self.assertEqual(pc_sunlight_blindness(step.state,'minion1'),step.proof.result.blindness)

    def test_actual_downtime_expires_the_effect_but_an_ordinary_night_does_not(self):
        source = scene()
        context = FaithSceneContext('gm:scene',(),())
        source = replace(source,battlefield=replace(source.battlefield,faith_context=context))
        result = run_pc_melee_scenario(source,BattleDice((5,5,5,5)))
        active = result.state
        (effect,actual), = ((step,proof) for step in result.steps
            if type(proof:=pc_melee_proof_event(step.proof)) is PcMagicEffectProof and proof.task.kind is KIND)
        self.assertEqual(pc_sunlight_blindness(active,'pc1'),actual.result.blindness)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(effect.source,replace(actual,
                result=replace(actual.result,request_id='unrelated:roll')))
        for moment in (FaithHealingMoment.NIGHT,FaithHealingMoment.DOWNTIME):
            boundary = FaithHealingBoundary(f'gm:boundary:{moment.value}','gm:calendar',
                pc_prayer_current_period(active),f'after:{moment.value}',moment)
            proof = PcFaithHealingBoundaryProof(active,boundary,context.gm_confirmation_id)
            active = complete_pc_melee_step(active,proof).state
            self.assertEqual(pc_sunlight_blindness(active,'pc1') is not None,moment is FaithHealingMoment.NIGHT)

    def test_one_bilocation_roll_registers_each_body_and_survives_the_end(self):
        source = bilocation_scenario(Range.CLOSE,reason=7)
        dice = [1]*5+[9,9]+[6,6,7]
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        first,second = effects(result,KIND)
        placements = bilocation_targets_by_placement(second.state)
        self.assertEqual({first.proof.task.bilocation_target,second.proof.task.bilocation_target},
            set(placements.values()))
        for placement,body in bilocation_targets_by_placement(first.state).items():
            self.assertEqual(pc_sunlight_blindness(first.state,placement) is not None,
                body == first.proof.task.bilocation_target)
        for placement in placements:
            self.assertIsNotNone(pc_sunlight_blindness(second.state,placement))
        self.assertIsNotNone(pc_sunlight_blindness(result.state,'pc1'))
        self.assert_same(source,factory=lambda seed:PrefixDice(dice))

    def test_both_json1_families_keep_the_light_and_reject_bad_scene_sources(self):
        row = dict(zone=2,kind='arcane_illumination',gm_confirmation_id='gm:target')
        command = command_for(PcSpellId.LIGHTNING_BLAST,count=1,initial_range='long',illumination=[row])
        source = scenario_for(command)
        document = native_document(source)
        restored = parse_pc_melee_simulation_request(json.dumps(document)).request.scenario
        self.assertEqual(restored,source)
        self.assertEqual(restored.battlefield.illumination,(PcZoneIllumination(2,Light.ARCANE_ILLUMINATION,'gm:target'),))
        for invalid in ([row,dict(row,gm_confirmation_id='gm:duplicate')], [dict(row,zone=99)]):
            with self.subTest(invalid=invalid):
                document['scenario']['battlefield']['illumination'] = invalid
                with self.assertRaisesRegex(ValueError,'Zone'):
                    parse_pc_melee_simulation_request(json.dumps(document))

    def test_seeded_process_execution_reproduces_the_miscast(self):
        document = native_document(bow_wizard(lights=(PcZoneIllumination(0,Light.TORCHLIGHT,'gm:near'),)))
        document['simulation']['master_seed'] = '351'
        request = parse_pc_melee_simulation_request(json.dumps(document)).request
        result = run_pc_melee_scenario(request.scenario,Random(request.seed_for(0)))
        self.assertTrue(effects(result,KIND))
        sequential = run_pc_melee_simulation(request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
