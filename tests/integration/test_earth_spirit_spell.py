"""The formal Earth Spirit uses actual native Casting and ground Zones."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.pc_tactics_fixtures import tactical_snapshot
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_battlefield_models import PcAirspaceSpec
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_earth_spirit_models import (
    EARTH_SPIRIT, EARTH_SPIRIT_RULE_ID, EarthSpiritOrderKind, PcEarthSpiritOrder, PcEarthSpiritOrderProof,
    destroyed_earth_spirit_objects, live_earth_spirits,
)
from towr.domain.pc_improvised_spell_models import PettyHazardTrigger
from towr.domain.pc_magic_models import PcMagicEffectProof, PcPettyHazardExposure, spell_plan
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_scene_feature_models import scene_zone_features
from towr.domain.pc_ongoing_spell_models import PcOngoingBattleEndProof
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


def order(round_number,kind,**facts):
    return PcEarthSpiritOrder('pc',round_number,kind,f'gm:earth:{round_number}',**facts)


def command_steps(battle):
    return tuple(step for step in battle.steps if type(step.proof) is PcEarthSpiritOrderProof)


def earth_battle(*orders,fellowship=10,initial_range='long',**scene):
    source = scenario_for(command_for(EARTH_SPIRIT,count=1,initial_range=initial_range))
    caster, = source.party
    caster = replace(caster,pc=replace(caster.pc,reason=10,fellowship=fellowship,leadership=4),talent_facts=None)
    return replace(source,party=(caster,),max_rounds=max(row.round_number for row in orders),
        battlefield=replace(source.battlefield,earth_spirit_orders=orders,**scene))


class EarthSpiritSpellTests(PcPreparedAssertions, TestCase):
    def test_long_range_targets_one_ground_zone_and_retains_potency(self):
        source = scenario_for(command_for(EARTH_SPIRIT, initial_range='long', count=1))
        source = replace(source,max_rounds=3,battlefield=replace(source.battlefield,airspace=PcAirspaceSpec()))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        opening = tactical_snapshot(restored,'pc')
        zone_ids = restored.facts.zone_id + ':zone:'
        plan = spell_plan(opening,'pc',8,only_spell=EARTH_SPIRIT)
        self.assertEqual(plan.targets,(zone_ids+'2',))
        self.assertIsNone(spell_plan(opening,'pc',8,only_spell=EARTH_SPIRIT,
            available_successes=4).spell)
        self.assertIsNone(spell_plan(opening,'pc',8,only_spell=EARTH_SPIRIT,
            target_priority=(zone_ids+'3',)).spell)
        self.assertIsNone(spell_plan(opening,'pc',8,only_spell=EARTH_SPIRIT,
            target_priority=(opening.battlefield.air_to_ground[0][0],)).spell)

        battle = run_pc_melee_scenario(restored,Constant(1))
        cast, = [row for row in completed_casting_proofs(battle.state.history) if row.targets is not None]
        spirit, = live_earth_spirits(battle.state)
        self.assertEqual(spirit.zone_id,cast.targets.selected_target_id)
        self.assertEqual(spirit.instance_id,cast.ongoing_origin.instance.id)
        self.assertEqual(spirit.potency,3)
        self.assertEqual(spirit.caster_id,'pc')

    def test_battle_end_removes_the_summon(self):
        source = scenario_for(command_for(EARTH_SPIRIT,count=1,allies=1,initial_range='close'))
        caster, ally = source.party
        # A large first Casting pool funds CV 5 before the ally attacks.
        caster = replace(caster,pc=replace(caster.pc,reason=10),talent_facts=None)
        ally = replace(ally,pc=replace(ally.pc,strength=10,weapon_skill=6,melee=6),talent_facts=None)
        battle = run_pc_melee_scenario(replace(source,party=(caster,ally),max_rounds=2),Constant(1))
        ending = next(step for step in battle.steps if type(step.proof) is PcOngoingBattleEndProof)
        self.assertTrue(live_earth_spirits(ending.source))
        self.assertFalse(live_earth_spirits(ending.state))

    def test_paid_move_carries_cover_and_later_order_replaces_it(self):
        source = earth_battle(order(1,EarthSpiritOrderKind.COVER),
            order(2,EarthSpiritOrderKind.MOVE,destination_zone=2,rebellion_zone=-1),
            order(3,EarthSpiritOrderKind.DIFFICULT_TERRAIN))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        battle = run_pc_melee_scenario(restored,Constant(1))
        cover, move, terrain = command_steps(battle)
        self.assertIsNone(cover.proof.execution)
        self.assertTrue(scene_zone_features(cover.state,'arena:zone:1').cover)
        self.assertTrue(move.proof.execution.test_result.succeeded)
        self.assertTrue(move.state.round_state.active_turn.action_slots[-1].executed)
        self.assertEqual(move.proof.zone_id,'arena:zone:2')
        self.assertIsNone(scene_zone_features(move.state,'arena:zone:1'))
        self.assertTrue(scene_zone_features(move.state,'arena:zone:2').cover)
        change = scene_zone_features(terrain.state,'arena:zone:2')
        self.assertTrue(change.difficult_terrain)
        self.assertFalse(change.cover)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(move.source,replace(move.proof,zone_id='arena:zone:3'))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(terrain.state,terrain.proof)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_failed_leadership_moves_to_gm_zone_and_can_take_a_later_order(self):
        source = earth_battle(order(1,EarthSpiritOrderKind.COVER),
            order(2,EarthSpiritOrderKind.MOVE,destination_zone=2,rebellion_zone=-2),
            order(3,EarthSpiritOrderKind.DIFFICULT_TERRAIN),fellowship=1)
        battle = run_pc_melee_scenario(source,Constant(5))
        _, failed, later = command_steps(battle)
        self.assertFalse(failed.proof.execution.test_result.succeeded)
        self.assertEqual(failed.proof.zone_id,'arena:zone:-2')
        self.assertTrue(scene_zone_features(failed.state,'arena:zone:-2').cover)
        self.assertTrue(scene_zone_features(later.state,'arena:zone:-2').difficult_terrain)

    def test_appearance_hazard_hits_current_occupants_with_cast_potency(self):
        source = earth_battle(order(1,EarthSpiritOrderKind.HAZARD,
            hazard_triggers=(PettyHazardTrigger.APPEARANCE,),
            profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT))
        battle = run_pc_melee_scenario(source,Constant(1))
        spell_orders = command_steps(battle)
        command, = spell_orders
        self.assertEqual(command.proof.appearance_subjects,('generated-npc:1',))
        exposure, = [step.proof for step in battle.steps if type(step.proof) is PcPettyHazardExposure]
        spirit, = live_earth_spirits(command.state)
        self.assertEqual(exposure.task.hazard_rule_id,EARTH_SPIRIT_RULE_ID)
        self.assertEqual(exposure.task.spell_hazard.rating,spirit.potency)
        avoidance, = [step.proof for step in battle.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.task.kind is PcMagicTaskKind.SPELL_HAZARD]
        self.assertEqual(avoidance.task.target_id,'generated-npc:1')
        self.assertIsNotNone(avoidance.result)

    def test_end_hazard_and_entry_use_separate_actual_exposures(self):
        from towr.domain.resolution_models import TargetInjuryPolicy
        source = earth_battle(order(1,EarthSpiritOrderKind.HAZARD,
            hazard_triggers=(PettyHazardTrigger.ENTRY,PettyHazardTrigger.TURN_END),
            profile_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT),
            order(2,EarthSpiritOrderKind.MOVE,destination_zone=1,rebellion_zone=-2))
        enemy, = source.enemies
        caster, = source.party
        caster = replace(caster,pc=replace(caster.pc,agility=10,athletics=10),talent_facts=None)
        components = replace(enemy.definition.generated_components,agility=10,athletics=6,toughness=10,
            injury_policy=TargetInjuryPolicy.CHAMPION,endurance=6)
        source = replace(source,party=(caster,),max_rounds=4,enemies=(components.participant(enemy.state.actor_id),))
        battle = run_pc_melee_scenario(source,Constant(1))
        exposures = [step.proof for step in battle.steps if type(step.proof) is PcPettyHazardExposure]
        self.assertTrue(any(':turn-end:' in row.id for row in exposures))
        self.assertTrue(any(':entry:' in row.id for row in exposures))
        self.assertEqual(len({row.id for row in exposures}),len(exposures))
        self.assertTrue(all(':appearance:' not in row.id for row in exposures))

    def test_paid_other_command_applies_prone_to_the_actual_npc(self):
        from towr.domain.condition_models import Condition
        source = earth_battle(order(2,EarthSpiritOrderKind.KNOCK_PRONE,
            target_id='generated-npc:1',rebellion_zone=-2),initial_range='close')
        battle = run_pc_melee_scenario(source,Constant(1))
        command, = command_steps(battle)
        self.assertEqual(command.proof.condition.condition,Condition.PRONE)
        self.assertTrue(command.state.enemy('generated-npc:1').state.injury.conditions.has(Condition.PRONE))

    def test_summoned_terrain_uses_the_actual_traversal_test(self):
        from towr.domain.pc_terrain_models import PcTerrainTraversalProof
        source = earth_battle(order(1,EarthSpiritOrderKind.DIFFICULT_TERRAIN))
        battle = run_pc_melee_scenario(source,Constant(1))
        traversal, = [step.proof for step in battle.steps if type(step.proof) is PcTerrainTraversalProof]
        self.assertEqual(traversal.request.traversal.actor_id,'generated-npc:1')

    def test_summoned_boulders_impede_an_actual_shot(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.pc_scene_feature_models import SCENE_COVER_RULE_ID
        from towr.domain.turn_models import CombatSide

        actor = 'generated-npc:1'
        source = magic_battle('longbow',distance='long')
        caster = mage(champion=True)
        caster = replace(caster,reason=10,willpower=10,
            wizard=replace(caster.wizard,memorised_spells=(EARTH_SPIRIT,)))
        cover = replace(order(1,EarthSpiritOrderKind.COVER),actor_id=actor)
        source = replace(source,enemies=(caster.participant(actor),),
            facts=replace(source.facts,daylight_confirmed=True,no_ambush=False),
            battlefield=replace(source.battlefield,earth_spirit_orders=(cover,),ambushing_side=CombatSide.OPPOSITION))
        battle = run_pc_melee_scenario(source,Constant(1))
        cover_step, = command_steps(battle)
        shot, = [step for step in battle.steps if type(step.proof) is PcAttackProof]
        self.assertEqual(cover_step.proof.zone_id,shot.source.battlefield.spatial.placement_for(actor).zone_id)
        self.assertIn((SCENE_COVER_RULE_ID,-1),[(row.rule_id,row.amount)
            for row in shot.proof.request.kernel_request.attack.attacker_test.dice_modifiers])

    def test_dispel_removes_the_live_zone_effect(self):
        from tests.integration.test_casting_window_native import PrefixDice
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_formal_spell_scene_models import PcRuntimeDispelAccess
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof

        actor = 'generated-npc:1'
        access = PcRuntimeDispelAccess('pc',EARTH_SPIRIT,(actor,),'gm:dispel')
        source = earth_battle(order(1,EarthSpiritOrderKind.COVER),initial_range='close',
            runtime_dispel_access=(access,))
        wizard = mage(champion=True)
        dispeller = replace(wizard,talents=(*wizard.talents,free_dispeller()),
            wizard=replace(wizard.wizard,memorised_spells=()),willpower=8,reason=10)
        caster, = source.party
        caster = replace(caster,pc=replace(caster.pc,reason=7,willpower=5),talent_facts=None)
        battle = run_pc_melee_scenario(replace(source,party=(caster,),enemies=(dispeller.participant(actor),)),
            PrefixDice((1,)*7+(10,)*10+(1,)*10+(10,)*15))
        dispel, = [step for step in battle.steps if type(step.proof) is PcOngoingDispelCommitProof]
        self.assertTrue(dispel.proof.result.ended)
        self.assertTrue(scene_zone_features(dispel.source,'arena:zone:0').cover)
        self.assertIsNone(scene_zone_features(dispel.state,'arena:zone:0'))

    def test_gm_approved_object_command_changes_the_actual_object(self):
        from towr.domain.pc_rust_models import PcRustObject, RustObjectKind
        scene_object = PcRustObject('gate',RustObjectKind.MECHANISM,'gm:gate',zone=0)
        source = earth_battle(order(2,EarthSpiritOrderKind.DESTROY_OBJECT,target_id='gate',rebellion_zone=-2),
            initial_range='close',rust_objects=(scene_object,))
        battle = run_pc_melee_scenario(source,Constant(1))
        command, = command_steps(battle)
        self.assertTrue(command.proof.execution.test_result.succeeded)
        self.assertEqual(command.proof.destroyed_object_id,'gate')
        self.assertEqual(destroyed_earth_spirit_objects(battle.state),{'gate'})

    def test_npc_caster_executes_its_own_paid_order(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.turn_models import CombatSide

        actor = 'generated-npc:1'
        source = earth_battle(order(1,EarthSpiritOrderKind.COVER),initial_range='close')
        player, = source.party
        player = replace(player,wizard=None,talents=(),talent_facts=None)
        npc = mage(champion=True)
        npc = replace(npc,reason=10,willpower=10,fellowship=10,leadership=4,
            wizard=replace(npc.wizard,memorised_spells=(EARTH_SPIRIT,)))
        move = replace(order(2,EarthSpiritOrderKind.MOVE,destination_zone=-1,rebellion_zone=1),actor_id=actor)
        source = replace(source,party=(player,),enemies=(npc.participant(actor),),max_rounds=2,
            facts=replace(source.facts,daylight_confirmed=True,no_ambush=False),
            battlefield=replace(source.battlefield,earth_spirit_orders=(move,),ambushing_side=CombatSide.OPPOSITION))
        battle = run_pc_melee_scenario(source,Constant(1))
        command, = command_steps(battle)
        self.assertEqual(command.proof.actor_id,actor)
        self.assertEqual(command.proof.zone_id,'arena:zone:-1')
        self.assertTrue(command.proof.execution.test_result.succeeded)
        self.assertIsNone(command.proof.glorious)

    def test_dynamic_search_replay_preserves_orders_in_process(self):
        from pathlib import Path
        from towr.adapters.dynamic_encounter_json import (
            encode_dynamic_encounter_result,execute_dynamic_encounter,parse_dynamic_encounter_request,
        )
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        raw = json.loads(Path('docs/examples/dynamic/elemental-mage.request.json').read_text(encoding='utf-8'))
        raw['party'][0]['magic']['memorised_spells'] = [EARTH_SPIRIT.value]
        raw['party'][0]['characteristics'].update(reason=10,fellowship=10)
        raw['party'][0]['skills'].update(willpower=10,leadership=4)
        raw['scene']['earth_spirit_orders'] = [dict(actor_id='pc',round_number=1,kind='cover',
            gm_confirmation_id='gm:cover'),dict(actor_id='pc',round_number=2,kind='move',
            destination_zone=1,rebellion_zone=-2,gm_confirmation_id='gm:move')]
        raw['npc_count'] = dict(minimum=1,maximum=1)
        raw['max_rounds'] = 2
        raw['targets']['started_rounds'] = dict(numerator=2,denominator=1)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = report['explored'][0]['replay']
        self.assertEqual(replay['scenario']['battlefield']['earth_spirit_orders'],raw['scene']['earth_spirit_orders'])
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(run_pc_melee_simulation(request),
            run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
