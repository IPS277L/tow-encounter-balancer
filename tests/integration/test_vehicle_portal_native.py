"""PG V125, VII145: actual collective dry vehicle crossing, with its own prices."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_morr_combat import commit, finish_turn, Constant, start_attack
from tests.integration.test_pc_portal_manoeuvres import NoRoll
from tests.support.portal_manoeuvre_scenarios import portal_manoeuvre_source
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_scene_models import FaithCreatureFact
from towr.domain.faith_undead_prayer_models import UndeadMind, PortalSide, FaithUndeadCreatureFact
from towr.domain.faith_portal_scene_models import PortalRouteFact, PortalRouteRelation
from towr.domain.pc_melee_result_models import prepare_pc_melee_state, pc_melee_action_id
from towr.domain.pc_mount_models import CombatMount
from towr.domain.pc_portal_prayer_models import prepare_pc_portal_effect, pc_portal_sides, pc_portal_histories
from towr.domain.pc_prayer_action_models import build_pc_prayer_action, execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_vehicle_source_models import (
    PcCombatVehicleSource, CombatVehicleKind, VehicleTractionAnimal, VehicleDriveMode, PcVehicleDrive,
)
from towr.domain.pc_vehicle_drive_models import execute_vehicle_free_move, current_vehicle_charge
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.turn_models import CombatTurnStartRequest
from towr.engine.pc_action_execution import resolve_reserved_pc_step
from towr.engine.pc_melee_runner import _Decisions
from towr.rules.turn_resolution import start_combat_turn


def vehicle_scene(*, mount=CombatMount.SKELETAL_STEED, mode=VehicleDriveMode.FREE, long=False,
        undead='passenger'):
    source = portal_manoeuvre_source(mover='pc', distance=RangedWeaponRange.LONG if long else RangedWeaponRange.MEDIUM)
    driver = source.party[0]
    driver = replace(driver, pc=replace(driver.pc, initiative=3, dexterity=4))
    passenger = replace(driver, actor_id='passenger', fate=replace(driver.fate, actor_id='passenger'),
        defeat_decisions=tuple(replace(row, attacker_id='passenger') for row in driver.defeat_decisions))
    vehicle = PcCombatVehicleSource('cart', 'gm:cart', CombatVehicleKind.TRADE_CART, 'pc', ('passenger',),
        1, 1, traction_animals=(VehicleTractionAnimal('horse', mount),))
    drive = PcVehicleDrive('drive', 'cart', 1, 'pc', 2 if long else 1, mode,
        target_id='minion1' if mode is VehicleDriveMode.RAM else None, intermediate_zone=1 if long else None)
    context = source.battlefield.faith_context
    from tests.support.faith_terminal_facts import terminal_facts
    context = replace(context,terminal_wounds=(*context.terminal_wounds,
        *(replace(row,id='passenger:'+row.id) for row in terminal_facts('passenger'))))
    portal = context.portal_scene
    side = replace(portal.initial_sides[0], actor_id='horse')
    offer = portal.boundaries[0]
    if long:
        origin, middle, end = ('arena:zone:'+str(index) for index in range(3))
        offer = replace(offer, shape=replace(offer.shape, zone_ids=(middle,)), routes=(
            PortalRouteFact('clear', 'gm:clear', origin, middle, PortalRouteRelation.CLEAR),
            PortalRouteFact('cross', 'gm:cross', middle, end, PortalRouteRelation.CROSSING,
                middle, PortalSide.FIRST, PortalSide.SECOND, 1)))
    minds = () if undead is None else (FaithUndeadCreatureFact('gm:undead', undead, UndeadMind.SENTIENT),)
    portal = replace(portal, boundaries=(offer,), initial_sides=(side,), undead_minds=minds)
    context = replace(context, portal_scene=portal, creatures=tuple(FaithCreatureFact(actor, actor==undead)
        for actor in ('pc', 'passenger', 'ally', 'minion1')))
    return replace(source, party=(driver, passenger), pc_activation_order=('pc', 'passenger'),
        player_side_activation_order=('ally', 'pc', 'passenger'), enemy_target_priority=('ally','pc','passenger'),
        battlefield=replace(source.battlefield, faith_context=context, combat_vehicles=(vehicle,), vehicle_drives=(drive,)))


def paid_drive(source):
    initial = prepare_pc_melee_state(source)
    action = execute_pc_prayer_action(build_pc_prayer_action(initial, 'ally', PrayerId.PORTALS_THRESHOLD,
        ('actual:manoeuvre-line',)))
    state = finish_turn(commit(initial, PcPrayerEffectProof(action, prepare_pc_portal_effect(initial, action))))
    if source.battlefield.vehicle_drives[0].mode is not VehicleDriveMode.FREE:
        return start_attack(state)
    return commit(state, start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,'pc')+':start', state.round_state,'pc')))


class VehiclePortalNativeTests(TestCase):
    def test_same_side_driver_leaves_and_new_passenger_boards_empty_cart(self):
        import json
        from tests.support.magic_weapon_battles import native_document
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.pc_vehicle_models import PcVehicleBoarding, PcVehicleBoardingProof, VehicleBoardingMode
        from towr.domain.pc_melee_result_models import validate_pc_melee_state_source
        from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee

        source = vehicle_scene(mount=CombatMount.HORSE, undead=None)
        scene = source.battlefield
        vehicle = replace(scene.combat_vehicles[0], passenger_ids=(), traction_animals=())
        portal = scene.faith_context.portal_scene
        initial = portal.initial_sides[0]
        portal = replace(portal, initial_sides=(replace(initial, actor_id='pc'),
            replace(initial, id='passenger:side', actor_id='passenger')))
        source = replace(source, battlefield=replace(scene, combat_vehicles=(vehicle,), vehicle_drives=(),
            vehicle_boardings=(PcVehicleBoarding('leave','cart',1,'pc',VehicleBoardingMode.LEAVE,'gm:leave'),
                PcVehicleBoarding('board','cart',1,'passenger',VehicleBoardingMode.BOARD,'gm:board')),
            faith_context=replace(scene.faith_context, portal_scene=portal)))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        seen = []
        class Boarded(Exception):
            pass
        def observe(prior,event,current):
            if type(event) is PcVehicleBoardingProof:
                seen.append((prior,event,current))
                if event.offer.mode is VehicleBoardingMode.BOARD:
                    raise Boarded
        with self.assertRaises(Boarded):
            run_prepared_pc_melee(prepare_pc_melee_scenario(restored),Constant(10),on_transition=observe)
        (_,left,empty),(prior,board,after) = seen
        self.assertEqual(left.after.occupant_ids,())
        self.assertIsNone(left.after.driver_id)
        self.assertIn('pc',empty.battlefield.spatial.free_move_used_entity_ids)
        self.assertEqual(left.after.portal_sides,left.before.portal_sides)
        self.assertEqual(board.before.portal_sides,left.after.portal_sides)
        self.assertEqual(board.after.occupant_ids,('passenger',))
        self.assertTrue(board.result.slot.executed)
        self.assertEqual(board.after.portal_sides,board.before.portal_sides)
        with self.assertRaises(ValueError):
            commit(prior,replace(board,after=replace(board.after,portal_sides=())))
        validate_pc_melee_state_source(replace(after))

    def test_boarding_requires_actual_same_side_then_separate_local_crossing(self):
        from towr.domain.pc_vehicle_models import PcVehicleBoarding, VehicleBoardingMode
        from towr.domain.pc_vehicle_boarding_models import selected_vehicle_boarding
        from towr.domain.pc_portal_prayer_models import (PcPortalLocalMoveIntent,
            build_pc_portal_movement, execute_pc_portal_movement)
        from towr.domain.pc_melee_result_models import pc_melee_action_declaration
        from towr.domain.turn_models import CombatActionSlotRequest, ActionSlotGrant
        from towr.rules.turn_resolution import reserve_combat_action_slot

        source = vehicle_scene(mount=CombatMount.HORSE, undead='pc')
        scene = source.battlefield
        # PC stays on foot; passenger is the actual driver.
        vehicle = replace(scene.combat_vehicles[0], driver_id='passenger', passenger_ids=())
        portal = scene.faith_context.portal_scene
        initial = portal.initial_sides[0]
        offer = PcVehicleBoarding('board','cart',1,'pc',VehicleBoardingMode.BOARD,'gm:board')
        for side,chassis_side in ((None,PortalSide.SECOND),(PortalSide.SECOND,None),
                (PortalSide.SECOND,PortalSide.SECOND),(PortalSide.FIRST,PortalSide.SECOND)):
            with self.subTest(side=side,chassis_side=chassis_side):
                sides = () if side is None else (replace(initial, id='pc:side', actor_id='pc', side=side),)
                if chassis_side is not None:
                    sides = (*sides,replace(initial,side=chassis_side))
                context = replace(scene.faith_context,portal_scene=replace(portal,initial_sides=sides))
                variant = replace(source,battlefield=replace(scene,combat_vehicles=(vehicle,),
                    vehicle_boardings=(offer,),vehicle_drives=(),faith_context=context))
                initial_state = prepare_pc_melee_state(variant)
                prayer = execute_pc_prayer_action(build_pc_prayer_action(initial_state,'ally',PrayerId.PORTALS_THRESHOLD,
                    ('actual:manoeuvre-line',)))
                ready = finish_turn(commit(initial_state,PcPrayerEffectProof(prayer,prepare_pc_portal_effect(initial_state,prayer))))
                before = commit(ready,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(ready,'pc')+':start',ready.round_state,'pc')))
                if side is not PortalSide.SECOND or chassis_side is None:
                    self.assertIsNone(selected_vehicle_boarding(before))
                if side is None or chassis_side is None:
                    continue
                if side is PortalSide.FIRST:
                    intent = PcPortalLocalMoveIntent(pc_melee_action_id(before,'pc')+':portal-move:'+str(len(before.history))+':local',
                        'pc',initial.boundary_id,initial.zone_id,PortalSide.FIRST,PortalSide.SECOND)
                    crossing = execute_pc_portal_movement(build_pc_portal_movement(before,intent),
                        SequenceRandom([1]*3+[10]*3),_Decisions())
                    before = commit(before,crossing)
                    self.assertTrue(before.participant('pc').injury.conditions.has(Condition.DRAINED))
                self.assertIsNotNone(selected_vehicle_boarding(before))
                reserved = commit(before,reserve_combat_action_slot(CombatActionSlotRequest(
                    pc_melee_action_id(before,'pc')+':reserve',before.round_state,'pc',
                    pc_melee_action_declaration(before),ActionSlotGrant.STANDARD)))
                proof = resolve_reserved_pc_step(reserved,NoRoll(),_Decisions())
                after = commit(reserved,proof)
                self.assertEqual(proof.after.occupant_ids,('passenger','pc'))
                self.assertEqual(pc_portal_histories(after),pc_portal_histories(before))
                self.assertEqual(after.participant('pc').injury.conditions.has(Condition.DRAINED),side is PortalSide.FIRST)

    def test_skeletal_traction_refuses_after_passenger_success_without_drained(self):
        before = paid_drive(vehicle_scene())
        proof = execute_vehicle_free_move(before, SequenceRandom([1]*3+[10]*3), _Decisions())
        after = commit(before, proof)
        self.assertTrue(proof.portal.blocked)
        self.assertEqual(tuple(row.request.creature.actor_id for row in proof.portal.crossings), ('passenger','horse'))
        self.assertTrue(proof.portal.crossings[0].passed)
        self.assertFalse(proof.portal.crossings[1].passed)
        self.assertFalse(pc_portal_histories(after)[0].drained_causes)
        self.assertFalse(after.participant('passenger').injury.conditions.has(Condition.DRAINED))
        self.assertEqual(proof.after.zone_id, proof.before.zone_id)
        self.assertEqual(tuple(row.side for row in proof.after.portal_sides),(PortalSide.FIRST,))
        self.assertIn('pc', after.battlefield.spatial.free_move_used_entity_ids)
        self.assertIsNone(execute_vehicle_free_move(after, NoRoll(), _Decisions()))

    def test_living_team_and_sentient_passenger_cross_together(self):
        before = paid_drive(vehicle_scene(mount=CombatMount.HORSE))
        proof = execute_vehicle_free_move(before, SequenceRandom([1]*3+[10]*3), _Decisions())
        after = commit(before, proof)
        self.assertFalse(proof.portal.blocked)
        self.assertEqual(proof.traversed_zone_ids, ('arena:zone:1',))
        for actor in ('pc','passenger'):
            self.assertEqual(after.battlefield.spatial.placement_for(actor).zone_id, proof.after.zone_id)
        self.assertEqual({row.actor_id:row.side for row in pc_portal_sides(after)},
            {actor:PortalSide.SECOND for actor in ('pc','passenger','horse')})
        self.assertEqual(tuple(row.side for row in proof.after.portal_sides),(PortalSide.SECOND,))
        self.assertTrue(after.participant('passenger').injury.conditions.has(Condition.DRAINED))
        self.assertFalse(after.participant('pc').injury.conditions.has(Condition.DRAINED))

    def test_paid_ram_stops_at_second_edge_and_spends_action(self):
        before = paid_drive(vehicle_scene(mode=VehicleDriveMode.RAM,long=True,undead=None))
        proof = resolve_reserved_pc_step(before, Constant(1), _Decisions())
        after = commit(before, proof)
        self.assertTrue(proof.portal.blocked)
        self.assertEqual(proof.traversed_zone_ids, ('arena:zone:1',))
        self.assertEqual(proof.after.zone_id, 'arena:zone:1')
        self.assertIsNone(current_vehicle_charge(after,'pc'))
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        self.assertFalse(after.participant('pc').injury.conditions.has(Condition.STAGGERED))

    def test_paid_ram_completes_and_executes_its_actual_attack(self):
        before = paid_drive(vehicle_scene(mode=VehicleDriveMode.RAM,long=True,mount=CombatMount.HORSE,undead='pc'))
        proof = resolve_reserved_pc_step(before, Constant(1), _Decisions())
        after = commit(before, proof)
        self.assertFalse(proof.portal.blocked)
        self.assertEqual(proof.traversed_zone_ids, ('arena:zone:1','arena:zone:2'))
        self.assertIsNotNone(current_vehicle_charge(after,'pc'))
        attack = resolve_reserved_pc_step(after, Constant(10), _Decisions())
        self.assertEqual(attack.weapon_intent.vehicle_ram,'cart')
        self.assertEqual(attack.request.charge_movement,proof.charge)
        commit(after,attack)

    def test_paid_manoeuvre_refuses_and_spends_action(self):
        before = paid_drive(vehicle_scene(mode=VehicleDriveMode.MANOEUVRE,undead=None))
        proof = resolve_reserved_pc_step(before, NoRoll(), _Decisions())
        after = commit(before,proof)
        self.assertTrue(proof.portal.blocked)
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(proof.after.zone_id, proof.before.zone_id)

    def test_sentient_passenger_spends_own_fate_before_collective_refusal(self):
        from towr.domain.pc_melee_models import PcFatePolicy, PcGloriousPolicy
        from towr.domain.test_models import Skill
        source=vehicle_scene()
        passenger=replace(source.party[1],fate_policy=PcFatePolicy.CONFIGURED,
            glorious_policy=PcGloriousPolicy((Skill.WILLPOWER,),0,0))
        before=paid_drive(replace(source,party=(source.party[0],passenger)))
        proof=execute_vehicle_free_move(before,Constant(10),_Decisions())
        after=commit(before,proof)
        self.assertTrue(proof.portal.blocked)
        self.assertEqual(len(after.participant('passenger').fate.spends),1)
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertFalse(after.participant('passenger').injury.conditions.has(Condition.DRAINED))

    def test_return_clears_only_the_passengers_actual_portal_debt(self):
        from towr.domain.pc_melee_result_models import pc_melee_action_declaration
        from towr.domain.turn_models import CombatActionSlotRequest, ActionSlotGrant
        from towr.rules.turn_resolution import reserve_combat_action_slot

        source=vehicle_scene(mount=CombatMount.HORSE)
        context=source.battlefield.faith_context
        portal=context.portal_scene
        offer=portal.boundaries[0]
        path=PortalRouteFact('return','gm:return','arena:zone:1','arena:zone:0',PortalRouteRelation.CROSSING,
            'arena:zone:0',PortalSide.SECOND,PortalSide.FIRST,1)
        context=replace(context,portal_scene=replace(portal,boundaries=(replace(offer,routes=(*offer.routes,path)),)))
        drive=PcVehicleDrive('return-drive','cart',1,'pc',0,VehicleDriveMode.MANOEUVRE)
        source=replace(source,battlefield=replace(source.battlefield,faith_context=context,
            vehicle_drives=(*source.battlefield.vehicle_drives,drive)))
        before=paid_drive(source)
        crossed=commit(before,execute_vehicle_free_move(before,Constant(1),_Decisions()))
        self.assertTrue(crossed.participant('passenger').injury.conditions.has(Condition.DRAINED))
        reserved=commit(crossed,reserve_combat_action_slot(CombatActionSlotRequest(
            pc_melee_action_id(crossed,'pc')+':reserve',crossed.round_state,'pc',
            pc_melee_action_declaration(crossed),ActionSlotGrant.STANDARD)))
        proof=resolve_reserved_pc_step(reserved,Constant(1),_Decisions())
        after=commit(reserved,proof)
        self.assertEqual(proof.after.zone_id,'arena:zone:0')
        self.assertFalse(after.participant('passenger').injury.conditions.has(Condition.DRAINED))
        self.assertFalse(pc_portal_histories(after)[0].drained_causes)
        self.assertEqual({row.side for row in pc_portal_sides(after)},{PortalSide.FIRST})
        self.assertEqual(tuple(row.side for row in proof.after.portal_sides),(PortalSide.FIRST,))

    def test_incomplete_traction_or_geometry_does_not_prepare_a_drive(self):
        source=vehicle_scene()
        vehicle=replace(source.battlefield.combat_vehicles[0],traction_animals=())
        context=source.battlefield.faith_context
        portal=context.portal_scene
        side=replace(portal.initial_sides[0],actor_id='pc')
        variants=(replace(source,battlefield=replace(source.battlefield,combat_vehicles=(vehicle,),
            faith_context=replace(context,portal_scene=replace(portal,initial_sides=(side,))))),
            replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,
                portal_scene=replace(portal,boundaries=(replace(portal.boundaries[0],routes=()),))))))
        for variant in variants:
            before=paid_drive(variant)
            self.assertIsNone(execute_vehicle_free_move(before,NoRoll(),_Decisions()))

    def test_driver_cannot_cross_by_ordinary_personal_portal_move(self):
        from towr.domain.pc_portal_prayer_models import PcPortalLocalMoveIntent, build_pc_portal_movement
        before=paid_drive(vehicle_scene())
        intent=PcPortalLocalMoveIntent('solo','pc','actual:manoeuvre-line','arena:zone:0',
            PortalSide.FIRST,PortalSide.SECOND)
        with self.assertRaisesRegex(ValueError, 'collective driving phase'):
            build_pc_portal_movement(before,intent)

    def test_driver_moves_while_protected_by_morr_and_settles_contact(self):
        from tests.unit.test_faith_sources import faith_talents
        from towr.domain.faith_battle_source_models import FaithBattleSource
        from towr.domain.faith_scene_models import FaithConsciousnessFact
        from towr.domain.talent_models import DeityId, TalentOwnerFacts
        from towr.domain.talent_catalog import TalentOrigin
        from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer, execute_pc_morr_prayer

        source=vehicle_scene(mount=CombatMount.HORSE,undead='pc')
        context=source.battlefield.faith_context
        portal=context.portal_scene
        passenger=replace(source.party[1],talents=faith_talents(3,deity=DeityId.MORR),
            faith=FaithBattleSource('gm:passenger-faith',True,0),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
        context=replace(context,consciousness=(*context.consciousness,FaithConsciousnessFact('awake:passenger','passenger',True)),
            portal_scene=replace(portal,boundaries=(replace(portal.boundaries[0],accessible_actor_ids=('passenger',)),)))
        source=replace(source,party=(source.party[0],passenger),player_side_activation_order=('ally','passenger','pc'),
            battlefield=replace(source.battlefield,faith_context=context))
        initial=prepare_pc_melee_state(source)
        ward=execute_pc_morr_prayer(build_pc_morr_prayer(initial,'ally','pc'))
        protected=finish_turn(commit(initial,ward))
        action=execute_pc_prayer_action(build_pc_prayer_action(protected,'passenger',PrayerId.PORTALS_THRESHOLD,
            ('actual:manoeuvre-line',)))
        ready=finish_turn(commit(protected,PcPrayerEffectProof(action,prepare_pc_portal_effect(protected,action))))
        before=commit(ready,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(ready,'pc')+':start',ready.round_state,'pc')))
        proof=execute_vehicle_free_move(before,SequenceRandom([1]*3+[10]*3),_Decisions())
        after=commit(before,proof)
        ledger,=after.morr_protections
        self.assertEqual(ledger.state,after.participant('pc').injury)
        self.assertTrue(ledger.state.conditions.has(Condition.DRAINED))
        self.assertFalse(ledger.current_contact.active)

    def test_native_json_prepared_and_cold_admission(self):
        import json
        from tests.support.magic_weapon_battles import native_document
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.pc_vehicle_drive_models import PcVehicleDriveProof
        from towr.domain.pc_melee_result_models import validate_pc_melee_state_source
        from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee

        source = replace(vehicle_scene(mount=CombatMount.HORSE,mode=VehicleDriveMode.RAM,long=True),max_rounds=1)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored, source)
        # Compare actual first drive receipts before pursuing a long Faith history.
        before = paid_drive(restored)
        proof = resolve_reserved_pc_step(before, Constant(1), _Decisions())
        after = commit(before, proof)
        validate_pc_melee_state_source(replace(after))
        with self.assertRaises((ValueError,TypeError)):
            commit(before, replace(proof,portal=None))
        seen = []
        class DriveObserved(Exception):
            pass
        def observe(prior,event,current):
            if type(event) is PcVehicleDriveProof:
                seen.append(event)
                raise DriveObserved
        with self.assertRaises(DriveObserved):
            run_prepared_pc_melee(prepare_pc_melee_scenario(restored),Constant(1),on_transition=observe)
        actual, = seen
        self.assertEqual(actual.traversed_zone_ids, proof.traversed_zone_ids)
        self.assertEqual(actual.after,proof.after)
        self.assertEqual(actual.portal.crossings[0].passed, proof.portal.crossings[0].passed)

    def test_dynamic_generated_driver_and_process_replay(self):
        import json
        from tests.integration.test_generated_talents_json import talent_request
        from tests.unit.test_generated_faith_sources import faith_source
        from tests.support.faith_terminal_facts import terminal_facts
        from towr.adapters._faith_json import faith_battle_source_document, faith_scene_context_document
        from towr.adapters._talent_json import acquired_talents_document, talent_owner_facts_document
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.faith_scene_models import FaithSceneContext, FaithConsciousnessFact
        from towr.domain.faith_portal_scene_models import FaithPortalScene, PortalBoundaryOffer, PortalActorSideFact
        from towr.domain.faith_undead_prayer_models import PortalThresholdShape, PortalShapeKind
        from towr.domain.talent_models import DeityId
        from towr.domain.pc_vehicle_drive_models import PcVehicleDriveProof
        from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee

        raw=talent_request()
        member=raw['party'][0]
        faith=faith_source(DeityId.MORR)
        member['talents']=acquired_talents_document(faith.talents)
        member['talent_facts']=talent_owner_facts_document(faith.talent_facts)
        member['faith']=faith_battle_source_document(faith.faith)
        member['characteristics'].update(reason=3,toughness=20)
        member['skills']['willpower']=4
        member['resources']['fate']=0
        raw['search_space'].update(allowed_talents=[],mount=[None],initiative=[3],dexterity=[4])
        raw['scene']['range']='medium'
        driver='generated-npc:1'
        shape=PortalThresholdShape('line','gm:line',PortalShapeKind.LINE,('arena:zone:0',))
        path=PortalRouteFact('cross','gm:path','arena:zone:1','arena:zone:0',PortalRouteRelation.CROSSING,
            'arena:zone:0',PortalSide.FIRST,PortalSide.SECOND,1)
        scene=FaithPortalScene('gm:cart',(PortalBoundaryOffer(shape,('pc',),(path,)),),(),(
            PortalActorSideFact('side','gm:side','line','horse','arena:zone:1',PortalSide.FIRST),))
        context=FaithSceneContext('gm:cart',(FaithConsciousnessFact('awake','pc',True),),terminal_facts('pc'),
            portal_scene=scene,creatures=(FaithCreatureFact('pc',False),FaithCreatureFact(driver,False)))
        raw['scene']['faith_context']=faith_scene_context_document(context)
        raw['scene']['combat_vehicles']=[dict(id='cart',kind='trade_cart',gm_confirmation_id='gm:cart',driver_id=driver,
            traction_required=1,traction_present=1,traction_animals=[dict(id='horse',kind='skeletal_steed')])]
        raw['scene']['vehicle_drives']=[dict(id='ram',vehicle_id='cart',round_number=1,driver_id=driver,
            destination_zone=0,mode='ram',target_id='pc')]
        raw['scene']['trained_pets']=[dict(owner_id=driver,kind='dog',gm_confirmation_id='gm:driver-dog')]
        command=parse_dynamic_encounter_request(json.dumps(raw))
        result=execute_dynamic_encounter(command)
        document=json.loads(encode_dynamic_encounter_result(command,result))
        replay=parse_pc_melee_simulation_request(json.dumps(document['explored'][0]['replay'])).request
        drives=[]
        def observe(prior,event,current):
            if type(event) is PcVehicleDriveProof:
                drives.append(event)
                from towr.domain.pc_trained_pet_models import pc_pet,dog_close_to_owner
                dog=pc_pet(current,driver+':pet:dog')
                self.assertEqual(dog,pc_pet(prior,dog.actor_id))
                self.assertEqual(dog.portal_sides[0].side,PortalSide.FIRST)
                self.assertTrue(dog_close_to_owner(current,dog))
        replayed=run_prepared_pc_melee(prepare_pc_melee_scenario(replay.scenario),Constant(1),on_transition=observe)
        try:
            self.assertIsNone(replayed.unsupported)
            drive,=drives
            self.assertTrue(drive.portal.blocked)
            self.assertEqual(drive.portal.crossings[-1].request.creature.actor_id,'horse')
            self.assertIsNone(drive.charge)
        finally:
            replayed.close()
        raw['execution']=dict(mode='process',workers=1)
        self.assertEqual(execute_dynamic_encounter(parse_dynamic_encounter_request(json.dumps(raw))),result)

    def test_dynamic_generated_passenger_boards_on_confirmed_side(self):
        import json
        from tests.integration.test_generated_talents_json import talent_request
        from tests.unit.test_generated_faith_sources import faith_source
        from tests.support.faith_terminal_facts import terminal_facts
        from towr.adapters._faith_json import faith_battle_source_document, faith_scene_context_document
        from towr.adapters._talent_json import acquired_talents_document, talent_owner_facts_document
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.domain.faith_scene_models import FaithSceneContext, FaithConsciousnessFact
        from towr.domain.faith_portal_scene_models import FaithPortalScene, PortalBoundaryOffer, PortalActorSideFact
        from towr.domain.faith_undead_prayer_models import PortalThresholdShape, PortalShapeKind
        from towr.domain.talent_models import DeityId
        from towr.domain.pc_vehicle_models import PcVehicleBoardingProof
        from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee

        raw=talent_request()
        member=raw['party'][0]
        faith=faith_source(DeityId.MORR)
        member['talents']=acquired_talents_document(faith.talents)
        member['talent_facts']=talent_owner_facts_document(faith.talent_facts)
        member['faith']=faith_battle_source_document(faith.faith)
        member['characteristics'].update(reason=3,toughness=20)
        member['skills']['willpower']=4
        member['resources']['fate']=0
        raw['npc_count']=dict(minimum=2,maximum=2)
        raw['search_space'].update(allowed_talents=[],mount=[None],initiative=[3],dexterity=[4])
        raw['scene']['range']='medium'
        driver,passenger='generated-npc:1','generated-npc:2'
        shape=PortalThresholdShape('line','gm:line',PortalShapeKind.LINE,('arena:zone:1',))
        scene=FaithPortalScene('gm:cart',(PortalBoundaryOffer(shape,('pc',),()),),(),(
            PortalActorSideFact('driver-side','gm:side','line',driver,'arena:zone:1',PortalSide.FIRST),
            PortalActorSideFact('passenger-side','gm:side','line',passenger,'arena:zone:1',PortalSide.FIRST)))
        context=FaithSceneContext('gm:cart',(FaithConsciousnessFact('awake','pc',True),),terminal_facts('pc'),
            portal_scene=scene,creatures=tuple(FaithCreatureFact(actor,False) for actor in ('pc',driver,passenger)))
        raw['scene']['faith_context']=faith_scene_context_document(context)
        raw['scene']['combat_vehicles']=[dict(id='cart',kind='trade_cart',gm_confirmation_id='gm:cart',driver_id=driver,
            traction_required=1,traction_present=1)]
        raw['scene']['vehicle_boardings']=[dict(id='board',vehicle_id='cart',round_number=1,actor_id=passenger,
            mode='board',gm_confirmation_id='gm:board')]
        command=parse_dynamic_encounter_request(json.dumps(raw))
        result=execute_dynamic_encounter(command)
        document=json.loads(encode_dynamic_encounter_result(command,result))
        replay=parse_pc_melee_simulation_request(json.dumps(document['explored'][0]['replay'])).request
        boards=[]
        def observe(prior,event,current):
            if type(event) is PcVehicleBoardingProof:boards.append(event)
        replayed=run_prepared_pc_melee(prepare_pc_melee_scenario(replay.scenario),Constant(10),on_transition=observe)
        try:
            self.assertIsNone(replayed.unsupported)
            board,=boards
            self.assertEqual(board.after.occupant_ids,(driver,passenger))
            self.assertEqual(tuple(row.side for row in board.after.portal_sides),(PortalSide.FIRST,))
        finally:
            replayed.close()
        raw['execution']=dict(mode='process',workers=1)
        self.assertEqual(execute_dynamic_encounter(parse_dynamic_encounter_request(json.dumps(raw))),result)
