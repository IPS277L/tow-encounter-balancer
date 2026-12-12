"""The PG1.4 VIII165 elemental fire ward and actual enchanted weapons."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition, ConditionApplicationRequest, ConditionState
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_give_ground_models import PcAfterGiveGroundProof
from towr.domain.pc_fire_spell_models import (
    FIERY_AEGIS_RULE_ID, FLAMING_SWORD_RULE_ID, exposed_fire_rating, fire_immunities, fire_ward_potency,
    spell_damage_after_fire_ward,
)
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof, PcPettyHazardExposure
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.rules.condition_effect_resolution import resolve_condition_application


def heat(when='turn_end', zone=0):
    return dict(id='furnace', zone=zone, gm_confirmation_id='gm:furnace',
        hazard=dict(avoidance_skill='endurance', rating=1, inflicts_wound=False,
            triggers=[when], failure_conditions=['prone']))


class ElementalFireSpellTests(PcPreparedAssertions, TestCase):
    def test_stronger_second_cast_keeps_the_first_battle_source(self):
        from tests.integration.test_casting_window_native import PrefixDice

        source = scenario_for(command_for(PcSpellId.FIERY_AEGIS,initial_range='close',count=1,fire_zones=[heat()]))
        caster = source.party[0]
        enemy = mage(champion=True)
        enemy = replace(enemy,willpower=10,reason=3,endurance=6,wizard=replace(enemy.wizard,
            memorised_spells=(PcSpellId.FIRE_BREATH,)))
        source = replace(source,max_rounds=2,party=(replace(caster,pc=replace(caster.pc,willpower=7)),),
            enemies=(enemy.participant('generated-npc:1'),))
        result = run_pc_melee_scenario(source,PrefixDice((1,10,10)+(1,)*65))
        live = [effect for row in pc_cast_spell_lifetimes(result.state) for effect in row.active_effects]
        self.assertEqual([(effect.target_id,effect.potency) for effect in live],[('pc',1),('pc',3)])
        self.assertEqual(fire_ward_potency(result.state,'pc'),3)

    def test_aegis_blocks_ambient_heat_and_reduces_actual_fire_breath(self):
        source = scenario_for(command_for(PcSpellId.FIERY_AEGIS,count=1,fire_zones=[heat()]))
        enemy = mage(champion=True)
        enemy = replace(enemy,willpower=10,reason=3,wizard=replace(enemy.wizard,
            memorised_spells=(PcSpellId.FIRE_BREATH,)))
        source = replace(source,enemies=(enemy.participant('generated-npc:1'),))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        battle = run_pc_melee_scenario(restored,Constant(1))
        ward, breath = completed_casting_proofs(battle.state.history)
        self.assertEqual((ward.targets.selected_target_id, ward.targets.follow_ups[0].potency), ('pc',3))
        self.assertIs(breath.spell_id,PcSpellId.FIRE_BREATH)
        self.assertIsNone(breath.fate_decline)
        exposure, = [proof for proof in battle.state.history if type(proof) is PcPettyHazardExposure]
        immune, damage = [proof for proof in battle.state.history if type(proof) is PcMagicEffectProof]
        self.assertIsNone(exposure.cast_id)
        self.assertEqual(exposure.task.ambient_hazard_id,'furnace')
        self.assertEqual(immune.task,exposure.task)
        self.assertIsNone(immune.result)
        self.assertIsNone(immune.fate_decline)
        self.assertIs(damage.task.kind,PcMagicTaskKind.DAMAGE)
        self.assertEqual(damage.task.value,1)
        self.assert_same(restored,factory=lambda seed:Constant(1))

    def test_aegis_suppresses_only_ordinary_ignition_and_hazard(self):
        source = scenario_for(command_for(PcSpellId.FIERY_AEGIS,count=1,
            initial_range='close',allies=1,ally_willpower=8,fire_zones=[heat()]))
        first, ally = source.party
        ally = replace(ally,talents=first.talents,wizard=first.wizard)
        battle = run_pc_melee_scenario(replace(source,party=(first,ally)),Constant(1))
        state = battle.state
        wards = tuple(row for row in pc_cast_spell_lifetimes(state) if row.active)
        self.assertEqual([(effect.target_id,effect.potency) for row in wards for effect in row.active_effects],
            [('pc',3),('ally:1',3)])
        self.assertEqual(fire_ward_potency(state,'pc'),3)
        ordinary = ConditionState().with_condition(Condition.ABLAZE,fire_hazard_rating=6)
        result = resolve_condition_application(ConditionApplicationRequest('magic',ordinary,Condition.ABLAZE,
            FLAMING_SWORD_RULE_ID,immunities=fire_immunities(state,'pc')))
        self.assertEqual(result.state.ablaze_rating,6)
        self.assertEqual(exposed_fire_rating(state,'pc',result.state),2)
        blocked = resolve_condition_application(ConditionApplicationRequest('oil',result.state,Condition.ABLAZE,
            'RULE-EQUIPMENT-005:oil-flask-ablaze',immunities=fire_immunities(state,'pc')))
        self.assertEqual(blocked.blocked_by_rule_id,FIERY_AEGIS_RULE_ID)
        self.assertEqual(exposed_fire_rating(state,'pc',ordinary),0)
        self.assertEqual(spell_damage_after_fire_ward(state,PcSpellId.FIRE_BREATH,'pc',2),0)
        self.assertEqual(spell_damage_after_fire_ward(state,PcSpellId.LIGHTNING_BLAST,'pc',2),2)

    def test_dispel_requires_matching_access_and_ends_the_actual_ward(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof

        actor = 'generated-npc:1'
        spell = PcSpellId.FIERY_AEGIS
        source = scenario_for(command_for(spell,initial_range='close',count=1,allies=1,
            runtime_dispel_access=[dict(caster_id='ally:1',spell=spell.value,accessible_actor_ids=[actor],
                gm_confirmation_id='gm:recognised-ward')]))
        first, ally = source.party
        enemy = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=10,reason=6,endurance=6)
        source = replace(source,party=(first,replace(ally,talents=first.talents,wizard=first.wizard)),
            enemies=(enemy.participant(actor),))
        denied = replace(source,battlefield=replace(source.battlefield,runtime_dispel_access=()))
        rolls = (1,10,10)+(1,)*65
        self.assertEqual(fire_ward_potency(run_pc_melee_scenario(denied,PrefixDice(rolls)).state,'pc'),3)
        result = run_pc_melee_scenario(source,PrefixDice(rolls))
        dispel, = (step for step in result.steps if type(step.proof) is PcOngoingDispelCommitProof)
        self.assertTrue(dispel.proof.result.ended)
        self.assertEqual(fire_ward_potency(dispel.source,'pc'),3)
        self.assertEqual(fire_ward_potency(dispel.state,'pc'),0)

    def test_aegis_blocks_only_the_bonus_damage_of_a_real_enchanted_arrow(self):
        from tests.integration.test_battle_object_spells import ammunition_command, arrows_fired, enchantment

        source = scenario_for(ammunition_command(shots=2,rounds=3))
        enemy = mage(champion=True)
        enemy = replace(enemy,willpower=10,reason=3,wizard=replace(enemy.wizard,
            memorised_spells=(PcSpellId.FIERY_AEGIS,)))
        result = run_pc_melee_scenario(replace(source,enemies=(enemy.participant('generated-npc:1'),)),Constant(1))
        shots = arrows_fired(result)
        self.assertEqual([enchantment(shot) for shot in shots],[(1,),(1,),()])
        self.assertEqual([shot.execution.resolution.attack.damage for shot in shots],[7,6,6])
        self.assertEqual(shots[1].execution.resolution.target_state.conditions.magical_fire_hazard_rating,2)

    def test_heat_without_a_wizard_and_dynamic_replay(self):
        from towr.adapters.dynamic_encounter_json import encode_dynamic_encounter_result, execute_dynamic_encounter
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        command = command_for(PcSpellId.FIERY_AEGIS,initial_range='close',count=1,fire_zones=[heat()])
        source = scenario_for(command)
        caster = replace(source.party[0],wizard=None,talents=())
        battle = run_pc_melee_scenario(replace(source,party=(caster,)),Constant(1))
        exposures = [proof for proof in battle.state.history if type(proof) is PcPettyHazardExposure]
        self.assertEqual([proof.task.target_id for proof in exposures],['pc','generated-npc:1'])
        tests = [proof for proof in battle.state.history if type(proof) is PcMagicEffectProof]
        self.assertEqual([proof.task for proof in tests],[proof.task for proof in exposures])
        self.assertTrue(all(proof.result is not None for proof in tests))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = report['explored'][0]['replay']
        self.assertEqual(replay['scenario']['battlefield']['fire_zones'][0]['id'],'furnace')
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(run_pc_melee_simulation(request),
            run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))

    def test_entering_the_furnace_zone_uses_the_actual_entry(self):
        source = scenario_for(command_for(PcSpellId.FIERY_AEGIS,initial_range='extreme',
            count=1,fire_zones=[heat('entry',2)]))
        battle = run_pc_melee_scenario(source,Constant(1))
        step, = [step for step in battle.steps if type(step.proof) is PcPettyHazardExposure]
        actor = step.proof.task.target_id
        self.assertEqual(actor,'generated-npc:1')
        self.assertIn(':entry:',step.proof.id)
        self.assertEqual(step.source.battlefield.spatial.placement_for(actor).zone_id,'arena:zone:2')

    def test_aegis_blocks_oil_on_the_primary_or_splash_victim(self):
        from tests.integration.test_throwing_weapon_execution import battle, Threes
        from towr.domain.pc_weapon_area_models import PcWeaponAreaConditionProof

        source = battle('oil_flask',npc_throws=True,rounds=1,players=2)
        magic = scenario_for(command_for(PcSpellId.FIERY_AEGIS,count=1,fire_zones=[heat()]))
        spellcaster, ally = source.party
        spellcaster = replace(spellcaster,pc=replace(spellcaster.pc,reason=3,willpower=10),
            wizard=magic.party[0].wizard,talents=magic.party[0].talents)
        source = replace(source,party=(spellcaster,ally),facts=replace(source.facts,daylight_confirmed=True),
            battlefield=replace(source.battlefield,fire_zones=magic.battlefield.fire_zones))
        for primary, other in (('pc','ally:1'),('ally:1','pc')):
            with self.subTest(primary=primary):
                result = run_pc_melee_scenario(replace(source,enemy_target_priority=(primary,other)),Threes())
                attack, = [proof for proof in result.state.history if type(proof) is PcAttackProof
                    and proof.request.actor_id=='generated-npc:1']
                self.assertEqual(attack.request.target_id,primary)
                impact, = attack.execution.resolution.condition_applications
                splash, = [proof for proof in result.state.history if type(proof) is PcWeaponAreaConditionProof]
                self.assertEqual(splash.actor_id,other)
                self.assertEqual((impact.blocked,splash.application.blocked),(primary=='pc',other=='pc'))

    def test_flaming_sword_follows_a_physical_unit_and_uses_its_own_clock(self):
        source = scenario_for(command_for(PcSpellId.FLAMING_SWORD,initial_range='close',count=1))
        caster = source.party[0]
        source = replace(source,max_rounds=4,party=(replace(caster,
            pc=replace(caster.pc,strength=5,weapon_skill=5,melee=6)),))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        result = run_pc_melee_scenario(restored,Constant(1))
        cast, = completed_casting_proofs(result.state.history)
        attacks = [proof for proof in result.state.history if type(proof) is PcAttackProof
            and proof.request.actor_id=='pc']
        self.assertEqual(len(attacks),3)
        for proof in attacks:
            self.assertEqual(cast.targets.selected_target_id,proof.weapon_intent.attack_use.primary_item_id)
            self.assertEqual(proof.request.kernel_request.attack.impact_spec.damage_modifiers,())
        ignitions = [proof for proof in result.state.history if type(proof) is PcAfterGiveGroundProof
            and proof.request.rule_id==FLAMING_SWORD_RULE_ID]
        self.assertEqual([proof.attack for proof in ignitions],attacks)
        self.assertTrue(all(proof.result.state.conditions.magical_fire_hazard_rating==2 for proof in ignitions))
        lifetime, = pc_cast_spell_lifetimes(result.state)
        self.assertEqual((lifetime.future_turn_ends,lifetime.active),(3,False))
        self.assertEqual(result.state.enemy('generated-npc:1').state.injury.conditions.magical_fire_hazard_rating,2)
        self.assert_same(restored,factory=lambda seed:Constant(1))
