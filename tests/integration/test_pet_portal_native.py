"""Trained Dogs retain independent physical Portal sides (GM VII134, PG VII145)."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_portal_prayer import scene, local
from tests.integration.test_pc_morr_combat import commit
from tests.integration.test_vehicle_portal_native import vehicle_scene, paid_drive
from tests.integration.test_pc_portal_manoeuvres import NoRoll
from towr.domain.faith_undead_prayer_models import PortalSide, UndeadMind
from towr.domain.pc_trained_pet_models import TrainedPet, TrainedPetKind, pc_pet, dog_close_to_owner, dog_prevents_give_ground
from towr.domain.pc_melee_result_models import validate_pc_melee_state_source
from towr.domain.pc_mount_models import CombatMount
from towr.domain.pc_vehicle_models import execute_vehicle_free_move
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import _Decisions


def with_dog(source, actor='pc', *, body=None):
    dog=TrainedPet(actor,TrainedPetKind.DOG,'gm:dog',body=body)
    return replace(source,battlefield=replace(source.battlefield,trained_pets=(dog,)))


class PetPortalTests(TestCase):
    def test_local_crossing_and_refusal_move_only_real_sides(self):
        for mind in (UndeadMind.SENTIENT,UndeadMind.MINDLESS):
            with self.subTest(mind=mind):
                before=scene(mind=mind,source_transform=with_dog)
                dog=before.pets[0]
                self.assertEqual(dog.portal_sides[0].side,PortalSide.FIRST)
                proof=local(before,dice=(1,1,1,10,10,10) if mind is UndeadMind.SENTIENT else ())
                after=commit(before,proof)
                actual=pc_pet(after,dog.actor_id)
                self.assertEqual(actual.zone_id,dog.zone_id)
                self.assertEqual(actual.portal_sides[0].side,PortalSide.SECOND if mind is UndeadMind.SENTIENT else PortalSide.FIRST)
                self.assertTrue(dog_close_to_owner(after,actual))
                self.assertEqual(actual.snapshot,dog.snapshot)
                self.assertEqual(actual.entries,())
                validate_pc_melee_state_source(replace(after))
                if mind is UndeadMind.SENTIENT:
                    with self.assertRaises(ValueError):
                        replace(after,pets=(replace(actual,portal_sides=dog.portal_sides),))

    def test_partial_crossing_moves_dog_until_refused_second_line(self):
        from tests.integration.test_pc_portal_prayer import ordered_scene
        from tests.helpers import SequenceRandom
        from towr.domain.pc_faith_movement_models import build_pc_faith_free_move
        from towr.domain.pc_portal_prayer_models import build_pc_portal_movement,execute_pc_portal_movement
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from tests.integration.test_pc_morr_combat import finish_turn
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.domain.pc_portal_prayer_models import prepare_pc_portal_effect
        original,destination=ordered_scene()
        before=prepare_pc_melee_state(with_dog(original.source))
        for actor,boundary in (('ally','line:1'),('pc','line:2')):
            action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.PORTALS_THRESHOLD,(boundary,)))
            before=commit(before,PcPrayerEffectProof(action,prepare_pc_portal_effect(before,action)))
            if actor=='ally':before=finish_turn(before)
        request=build_pc_portal_movement(before,build_pc_faith_free_move(before,'pc',(destination,)))
        proof=execute_pc_portal_movement(request,SequenceRandom((1,1,1,10,10,10,10,10,10,1,1,1)))
        after=commit(before,proof)
        self.assertTrue(proof.result.blocked)
        self.assertEqual(after.pets[0].zone_id,destination)
        self.assertEqual({row.boundary_id:row.side for row in after.pets[0].portal_sides},
            {'line:1':PortalSide.SECOND,'line:2':PortalSide.FIRST})
        self.assertTrue(dog_close_to_owner(after,after.pets[0]))

    def test_dog_follows_actual_vehicle_passenger_at_portal(self):
        for mount in (CombatMount.HORSE,CombatMount.SKELETAL_STEED):
            with self.subTest(mount=mount):
                source=with_dog(vehicle_scene(mount=mount,undead=None),'passenger')
                before=paid_drive(source)
                dog=before.pets[0]
                proof=execute_vehicle_free_move(before,NoRoll(),_Decisions())
                after=commit(before,proof)
                actual=after.pets[0]
                self.assertEqual(actual.zone_id,after.battlefield.spatial.placement_for('passenger').zone_id)
                self.assertEqual(actual.portal_sides[0].side,PortalSide.SECOND if mount is CombatMount.HORSE else PortalSide.FIRST)
                self.assertTrue(dog_close_to_owner(after,actual))
                self.assertEqual(actual.snapshot,dog.snapshot)
                validate_pc_melee_state_source(replace(after))

    def test_manann_forced_crossing_separates_dog_until_owner_returns(self):
        from tests.integration.test_pc_water_rescue import rescue_source,active
        from tests.helpers import SequenceRandom
        from towr.domain.faith_portal_scene_models import FaithPortalScene, PortalBoundaryOffer, PortalRouteFact, PortalRouteRelation, PortalActorSideFact
        from towr.domain.faith_undead_prayer_models import PortalThresholdShape, PortalShapeKind
        from towr.domain.pc_water_rescue_models import expected_pc_water_rescue,execute_pc_water_rescue
        from towr.domain.pc_faith_movement_models import build_pc_faith_free_move
        from towr.domain.pc_portal_prayer_models import build_pc_portal_movement,execute_pc_portal_movement
        from towr.domain.water_scene_models import WaterPassageFact
        source=rescue_source();water=source.battlefield.water;event=water.rescues[0]
        origin=event.origin_zone_id;destination=event.destination_zone_ids[-1]
        context=source.battlefield.faith_context
        shape=PortalThresholdShape('line','gm:line',PortalShapeKind.LINE,(origin,))
        routes=(PortalRouteFact('out','gm:out',origin,destination,PortalRouteRelation.CROSSING,origin,PortalSide.FIRST,PortalSide.SECOND,1),
            PortalRouteFact('back','gm:back',destination,origin,PortalRouteRelation.CLEAR),
            PortalRouteFact('local','gm:local',origin,origin,PortalRouteRelation.CROSSING,origin,PortalSide.SECOND,PortalSide.FIRST,1))
        portal=FaithPortalScene(context.gm_confirmation_id,(PortalBoundaryOffer(shape,('pc',),routes),),(),(
            PortalActorSideFact('side','gm:side','line','pc',origin,PortalSide.FIRST),))
        water=replace(water,passages=(WaterPassageFact('swim','gm:swim',destination,origin,origin,True),))
        source=with_dog(replace(source,battlefield=replace(source.battlefield,water=water,faith_context=replace(context,portal_scene=portal))))
        before=active(source);dog=before.pets[0]
        forced=execute_pc_water_rescue(expected_pc_water_rescue(before),SequenceRandom(()))
        after=commit(before,forced)
        self.assertEqual(after.pets[0],dog)
        self.assertFalse(dog_close_to_owner(after,dog))
        back=execute_pc_portal_movement(build_pc_portal_movement(after,build_pc_faith_free_move(after,'pc',(origin,))),SequenceRandom(()))
        returned=commit(after,back)
        self.assertEqual(returned.pets[0],dog)
        self.assertFalse(dog_close_to_owner(returned,dog))
        self.assertFalse(dog_prevents_give_ground(returned,'pc',Skill.MELEE))
        validate_pc_melee_state_source(replace(returned))

    def test_local_forced_crossing_and_actual_reunion(self):
        from tests.integration.test_pc_water_rescue import rescue_source,active
        from tests.helpers import SequenceRandom
        from towr.domain.faith_portal_scene_models import FaithPortalScene, PortalBoundaryOffer, PortalRouteFact, PortalRouteRelation, PortalActorSideFact
        from towr.domain.faith_undead_prayer_models import PortalThresholdShape, PortalShapeKind
        from towr.domain.pc_water_rescue_models import expected_pc_water_rescue,execute_pc_water_rescue
        from towr.domain.pc_portal_prayer_models import PcPortalLocalMoveIntent,build_pc_portal_movement,execute_pc_portal_movement
        source=rescue_source();field=source.battlefield;context=field.faith_context
        event=field.water.rescues[0];zone=event.origin_zone_id
        shape=PortalThresholdShape('line','gm:line',PortalShapeKind.LINE,(zone,))
        routes=(PortalRouteFact('out','gm:out',zone,zone,PortalRouteRelation.CROSSING,zone,PortalSide.FIRST,PortalSide.SECOND,1),
            PortalRouteFact('back','gm:back',zone,zone,PortalRouteRelation.CROSSING,zone,PortalSide.SECOND,PortalSide.FIRST,1))
        portal=FaithPortalScene(context.gm_confirmation_id,(PortalBoundaryOffer(shape,('pc',),routes),),(),(
            PortalActorSideFact('side','gm:side','line','pc',zone,PortalSide.FIRST),))
        world=replace(context.world,manann_water=(replace(context.world.manann_water[0],nearest_rescue_destination_id=zone),))
        water=replace(field.water,rescues=(replace(event,destination_zone_ids=(zone,),destination_path_ids=('out',)),))
        before=active(with_dog(replace(source,battlefield=replace(field,water=water,
            faith_context=replace(context,world=world,portal_scene=portal)))))
        dog=before.pets[0]
        separated=commit(before,execute_pc_water_rescue(expected_pc_water_rescue(before),SequenceRandom(())))
        self.assertEqual(separated.pets[0],dog)
        self.assertFalse(dog_close_to_owner(separated,dog))
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        identifier=pc_melee_action_id(separated,'pc')+':portal-move:'+str(len(separated.history))
        intent=PcPortalLocalMoveIntent(identifier+':local','pc','line',zone,PortalSide.SECOND,PortalSide.FIRST)
        returned=commit(separated,execute_pc_portal_movement(build_pc_portal_movement(separated,intent),SequenceRandom(())))
        self.assertEqual(returned.pets[0],dog)
        self.assertTrue(dog_close_to_owner(returned,dog))
        self.assertTrue(dog_prevents_give_ground(returned,'pc',Skill.MELEE))
        validate_pc_melee_state_source(replace(returned))

    def test_second_bilocation_body_retains_its_dog_through_focus(self):
        import json
        from tests.integration.test_initial_bilocation import (declaration,seed,with_spells,unmemorised,scenario_for,
            command_for,SPELL,Constant,steps,PcBilocationAppearance,PcBilocationChannelEnd,BilocationBody)
        from tests.support.magic_weapon_battles import native_document
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.pc_trained_pet_models import pet_owner_placement
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        zone='arena:zone:0';boundary='line'
        context=dict(gm_confirmation_id='gm:portal',consciousness=[],terminal_wounds=[],
            portal_scene=dict(gm_confirmation_id='gm:portal',boundaries=[dict(shape=dict(boundary_id=boundary,
                gm_confirmation_id='gm:line',kind='line',zone_ids=[zone]),accessible_actor_ids=['pc'],routes=[])],
                initial_sides=[dict(id='gm:side:first',gm_confirmation_id='gm:side',boundary_id=boundary,
                    actor_id='pc',zone_id=zone,side='first')]))
        fact=dict(declaration(body='second'),second_portal_sides=[dict(boundary_id=boundary,side='second')])
        source=unmemorised(scenario_for(command_for(SPELL,count=1,initial_range='close',bilocations=[fact],faith_context=context)))
        source=with_dog(with_spells(source,seed('pc')),body=BilocationBody.SECOND)
        restored=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        battle=run_pc_melee_scenario(restored,Constant(1))
        appearance,=steps(battle,PcBilocationAppearance)
        closing,=steps(battle,PcBilocationChannelEnd)
        dog=appearance.state.pets[0]
        self.assertIsNone(appearance.source.pets[0].zone_id)
        self.assertEqual(dog.portal_sides[0].side,PortalSide.SECOND)
        self.assertTrue(dog_close_to_owner(appearance.state,dog))
        self.assertEqual(closing.state.pets[0],dog)
        self.assertEqual(pet_owner_placement(closing.state,dog),'pc')
        self.assertTrue(dog_close_to_owner(closing.state,dog))

    def test_teleport_keeps_dog_at_original_position(self):
        from tests.integration.test_spatial_miscast_native import scene as magic_scene, BattleDice,effects
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        source=with_dog(magic_scene(),'pc1')
        battle=run_pc_melee_scenario(source,BattleDice((4,4,4,5),destination=1))
        step,=effects(battle,PcMagicTaskKind.MISCAST_TRANSPORT)
        self.assertEqual(step.state.pets,step.source.pets)
        self.assertFalse(dog_close_to_owner(step.state,step.state.pets[0]))
