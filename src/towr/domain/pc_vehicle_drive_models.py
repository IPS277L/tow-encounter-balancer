"""Actual ground vehicle movement and Ram Charge, PG V125–126."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.charge_models import ChargeMovementResult
    from towr.domain.test_models import TestRequest, TestResult
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.turn_models import ActionExecutionReceipt
    from towr.domain.pc_portal_prayer_models import PortalRouteSegmentResult

from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_vehicle_source_models import (
    VEHICLE_RULE_ID,PcVehicleDrive,PcCombatVehicleState,VehicleDriveMode,
    _sources,_events,_ready,_eligible_actor,_zone,vehicle_state,vehicle_profile,
)


def _drive_declaration(drive):
    from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind,ManoeuvreKind
    if drive.mode is VehicleDriveMode.FREE:return None
    return CombatActionDeclaration(CombatActionKind.MANOEUVRE,manoeuvre=(ManoeuvreKind.CHARGE
        if drive.mode is VehicleDriveMode.RAM else ManoeuvreKind.RUN))



def _drive_route(state,drive,vehicle):
    from towr.domain.pc_battlefield_models import battlefield_range,battlefield_is_midair
    from towr.domain.pc_battlefield_movement_models import battlefield_path_available,_enemies
    from towr.domain.pc_battlefield_manoeuvre_models import _began_close
    from towr.domain.pc_portal_prayer_models import pc_portal_touches_route
    from towr.domain.pc_water_movement_models import dry_vehicle_path
    from towr.domain.condition_models import Condition
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    actor=drive.driver_id
    speed=vehicle.speed
    if speed is None or not vehicle.dry_position:return None
    conditions=pc_actor_injury(state,actor).conditions
    if conditions.has(Condition.PRONE) or drive.mode is not VehicleDriveMode.FREE and (speed is MovementSpeed.SLOW or conditions.has(Condition.BURDENED)):
        return None
    field=state.battlefield;spatial=field.spatial
    origin=vehicle.zone_id;destination=_zone(state,drive.destination_zone)
    if not spatial.graph.contains(destination):return None
    route=tuple(_zone(state,index) for index in (drive.intermediate_zone,drive.destination_zone) if index is not None)
    if origin==destination:
        route=()
        if drive.mode is not VehicleDriveMode.RAM:return None
    elif len(route)!=len(set(route)) or origin in route or any(not spatial.graph.are_adjacent(start,end)
        for start,end in zip((origin,*route),route)):return None
    if any(battlefield_is_midair(field,zone,zone=True) for zone in route):return None
    if drive.mode is VehicleDriveMode.FREE:
        if actor in spatial.free_move_used_entity_ids or len(route)>speed.free_move_zone_limit:return None
    elif drive.mode is VehicleDriveMode.MANOEUVRE:
        if not route:return None
    else:
        target=drive.target_id
        if target not in _enemies(state,actor) or _began_close(state,actor):return None
        if spatial.placement_for(target).zone_id!=destination:return None
        distance=battlefield_range(field,actor,target)
        if distance not in (RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG):return None
        if len(route)!=(0 if distance is RangedWeaponRange.SHORT else 1 if distance is RangedWeaponRange.MEDIUM else 2):return None
        from towr.domain.pc_platter_models import platter_prevents_violence
        if platter_prevents_violence(state,actor,target):return None
    from towr.domain.pc_terrain_models import terrain_test_required_for_route
    terrain=terrain_test_required_for_route(state,actor,route)
    if len(route)>1 and drive.mode is not VehicleDriveMode.FREE and actor in spatial.difficult_terrain_tested_entity_ids:return None
    if terrain and len(route)>1 and drive.mode is not VehicleDriveMode.FREE:return None
    for occupant in vehicle.occupant_ids:
        if spatial.placement_for(occupant).zone_id!=origin:return None
        if not battlefield_path_available(state,occupant,route,close_to_ids=(drive.target_id,) if drive.mode is VehicleDriveMode.RAM else ()):
            return None
        if not dry_vehicle_path(state,occupant,route):return None
    if pc_portal_touches_route(state,actor,route,include_water=False):
        from towr.domain.pc_vehicle_portal_models import vehicle_portal_route_known
        if not vehicle_portal_route_known(state,drive,route):return None
    return route,terrain



def selected_vehicle_drive(state,*,free=False,paid=False):
    turn=state.round_state.active_turn
    scene=state.source.battlefield
    if not _sources(state) or turn is None or not _ready(state):return None
    actor=turn.actor_id
    if not _eligible_actor(state,actor):return None
    if free and turn.action_slots:return None
    candidates=(row for row in scene.vehicle_drives if row.driver_id==actor and row.round_number==state.round_state.round_number
        and (row.mode is VehicleDriveMode.FREE)==free)
    used={row.drive.id for row in _events(state) if type(row) is PcVehicleDriveProof}
    for drive in candidates:
        if drive.id in used:continue
        if paid and (not turn.action_slots or turn.action_slots[-1].closed
                or turn.action_slots[-1].declaration!=_drive_declaration(drive)):continue
        if not paid and not free and turn.action_slots:continue
        vehicle=vehicle_state(state,drive.vehicle_id)
        if vehicle is None or vehicle.wrecked or actor not in vehicle.occupant_ids:continue
        route=_drive_route(state,drive,vehicle)
        if route is not None:return drive,vehicle,*route
    return None



@dataclass(frozen=True,slots=True)
class PcVehicleDriveProof:
    drive: PcVehicleDrive
    before: PcCombatVehicleState
    after: PcCombatVehicleState
    battlefield_before: PcBattlefieldState
    battlefield_after: PcBattlefieldState
    traversed_zone_ids: tuple[str,...]
    test: TestRequest|None
    result: TestResult|None
    decline: PcFateDecline|None
    glorious: FateGloriousSpendResult|None
    receipt: ActionExecutionReceipt|None
    charge: ChargeMovementResult|None
    portal: PortalRouteSegmentResult|None=None

    @property
    def vehicle_id(self):return self.drive.vehicle_id
    @property
    def actor_id(self):return self.drive.driver_id
    @property
    def id(self):return self.drive.id+':drive'
    @property
    def tests(self):
        tests=() if self.test is None else ((self.actor_id,self.test,self.result),)
        if self.portal is None:return tests
        from towr.domain.faith_undead_prayer_models import PortalCasterStatus
        frozen={cross.caster_test.source.test.id for cross in self.portal.crossings
            if cross.request.caster_presence.status is not PortalCasterStatus.PRESENT and cross.caster_test is not None}
        return (*tests, *((row.result.source.actor_id,row.result.source.test,row.result.test)
            for row in self.portal.ordered_test_fates if row.result.source.test.id not in frozen))
    @property
    def applied_rule_ids(self):
        from towr.domain.faith_undead_prayer_models import PORTAL_RULE_ID
        return (VEHICLE_RULE_ID+':drive',) if self.portal is None else (VEHICLE_RULE_ID+':drive',PORTAL_RULE_ID)



def _drive_test(state,selected):
    drive,vehicle,route,terrain=selected
    from towr.domain.pc_vehicle_traction_models import traction_control_for_drive
    _,control=traction_control_for_drive(state,drive,vehicle)
    if control is not None and not control.result.succeeded:return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    if not terrain and not (len(route)>1 and drive.mode is not VehicleDriveMode.FREE):return None
    identifier=pc_melee_action_id(state,drive.driver_id)+':vehicle-drive:'+drive.id
    return _vehicle_dexterity_test(state,drive.driver_id,identifier,None,
        assisted=bool(state.source.battlefield.control_help))


def _vehicle_dexterity_test(state,actor,identifier,target,*,assisted):
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.test_models import Skill
    from towr.domain.pc_swarm_environment_models import swarm_environment_skill_profile
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    profile=None if actor in state.source.pc_activation_order else swarm_environment_skill_profile(
        pc_npc_creature_source(state,actor),Skill.DEXTERITY)
    return _social_test(state,actor,identifier,Skill.DEXTERITY,target,assisted=assisted,profile_override=profile)



def _close_field(field,vehicle,destination,target=None):
    from itertools import combinations
    from towr.domain.pc_battlefield_models import with_actor_placement
    for occupant in vehicle.occupant_ids:
        field=with_actor_placement(field,occupant,destination,
            close_to_ids=() if target is None else (target,))
    return replace(field,close_pairs=tuple(dict.fromkeys((*field.close_pairs,*tuple(combinations(vehicle.occupant_ids,2))))))



def _drive_allowance(state,selected,test,result,decline,glorious):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_magic_models import consume_magic_modifiers
    from towr.domain.condition_models import Condition,ConditionApplicationRequest
    from towr.domain.test_models import Skill
    from towr.domain.turn_models import ActionExecutionReceipt,CombatActionKind
    from towr.domain.charge_models import ChargeMovementRequest
    from towr.rules.charge_action_execution import _complete_charge_movement_after_test
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.rules.condition_effect_resolution import resolve_condition_application
    drive,vehicle,route,terrain=selected
    actor=drive.driver_id;updates={};turn=state.round_state.active_turn
    before=state.battlefield;clock=state.round_state;charge=None;receipt=None
    actual=None
    if test is not None:
        actual=project_distract_test(state,updates,actor,Skill.DEXTERITY,test,result,decline,glorious,
            action=None if drive.mode is VehicleDriveMode.FREE else CombatActionKind.MANOEUVRE)
        updates['magic_modifiers']=consume_magic_modifiers(state.magic_modifiers,result)
    elif drive.mode is not VehicleDriveMode.FREE:
        from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
        _put_injury(state,updates,actor,pc_injury_after_hand_use(state,actor,CombatActionKind.MANOEUVRE,()))
    from towr.domain.pc_vehicle_traction_models import traction_control_for_drive
    _,control=traction_control_for_drive(state,drive,vehicle)
    control_failed=control is not None and not control.result.succeeded
    succeeded=not control_failed and (result is None or result.succeeded)
    completed=route if succeeded else () if terrain or control_failed else route[:1]
    destination=vehicle.zone_id if not completed else completed[-1]
    conditions=pc_actor_injury(MorrPhysicalView(state,updates),actor).conditions
    if drive.mode is VehicleDriveMode.RAM and not control_failed and (succeeded or len(route)>1 and not terrain):
        request=ChargeMovementRequest(drive.id+':charge',clock,before.spatial,actor,drive.target_id,len(turn.action_slots),
            vehicle.speed,conditions,battlefield_range(before,actor,drive.target_id),False,
            actual if len(route)>1 else None,route[0] if len(route)>1 else None,
            crosses_difficult_terrain=terrain,terrain_resolution_deferred=terrain)
        charge=_complete_charge_movement_after_test(request,result if len(route)>1 else None)
        receipt=None if charge.attack_allowed else charge.round_state.active_turn.action_slots[-1].execution
        clock=charge.round_state
        if charge.conditions!=conditions:
            injury=pc_actor_injury(MorrPhysicalView(state,updates),actor)
            _put_injury(state,updates,actor,replace(injury,conditions=charge.conditions))
    elif drive.mode is not VehicleDriveMode.FREE:
        slot=turn.action_slots[-1]
        receipt=ActionExecutionReceipt(drive.id+':drive',VEHICLE_RULE_ID+':drive',drive.id,drive.id,
            actor,clock.round_number,slot.index,slot.declaration)
        clock=replace(clock,active_turn=replace(turn,action_slots=(*turn.action_slots[:-1],replace(slot,execution=receipt))))
        if not succeeded and not terrain and not control_failed and not conditions.has(Condition.STAGGERED):
            injury=pc_actor_injury(MorrPhysicalView(state,updates),actor)
            application=resolve_condition_application(ConditionApplicationRequest(drive.id+':stagger',conditions,Condition.STAGGERED,VEHICLE_RULE_ID+':drive'))
            _put_injury(state,updates,actor,replace(injury,conditions=application.state))
    field=_close_field(before,vehicle,destination,drive.target_id if charge is not None and charge.attack_allowed else None) if completed or charge is not None and charge.attack_allowed else before
    from towr.domain.pc_water_movement_models import set_dry_water_position
    if completed:field=set_dry_water_position(state,field,vehicle.occupant_ids,destination,dry=True)
    if drive.mode is VehicleDriveMode.FREE:
        field=replace(field,spatial=replace(field.spatial,free_move_used_entity_ids=tuple(dict.fromkeys((*field.spatial.free_move_used_entity_ids,actor)))))
    if terrain and not control_failed:
        field=replace(field,spatial=replace(field.spatial,difficult_terrain_tested_entity_ids=tuple(dict.fromkeys((*field.spatial.difficult_terrain_tested_entity_ids,actor)))))
    after=replace(vehicle,driver_id=actor,zone_id=destination,previous_zone_id=vehicle.zone_id if completed else vehicle.previous_zone_id,
        moving_at_speed=bool(completed) or vehicle.moving_at_speed)
    updates.update(round_state=clock,battlefield=field)
    return PcVehicleDriveProof(drive,vehicle,after,before,field,completed,actual,result,decline,glorious,receipt,charge),updates


def _complete_drive(state,selected,test,result,decline,glorious,*,portal=None,roll_portal=None):
    from towr.domain.pc_portal_prayer_models import pc_portal_touches_route, PortalRouteSegmentResult
    from towr.domain.pc_vehicle_portal_models import vehicle_portal_request, vehicle_portal_chassis_after
    from towr.domain.faith_prayer_test_models import _same
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.turn_models import ActionExecutionReceipt
    allowance,updates=_drive_allowance(state,selected,test,result,decline,glorious)
    drive,vehicle,route,terrain=selected
    actor=drive.driver_id
    close=allowance.charge is not None and allowance.charge.attack_allowed
    if not ((allowance.traversed_zone_ids or close) and pc_portal_touches_route(state,actor,route,include_water=False)):
        if portal is not None:raise ValueError('vehicle drive cannot retain an unused Portal phase')
        return allowance,updates

    # The driver has already paid the actual driving Test and body price.
    # Only the permitted route prefix may now be attempted at the boundary.
    if state.morr_protections:
        from towr.domain.faith_morr_battlefield_models import MorrBattlefieldAction
        from towr.domain.faith_morr_death_models import append_morr_mortality
        from towr.domain.pc_actor_models import pc_actor_injury
        view=MorrPhysicalView(state,updates)
        updates['morr_protections']=tuple(append_morr_mortality(ledger,
            MorrBattlefieldAction(state,allowance,vehicle_price_only=True))
            if ledger.target_id==actor and ledger.state!=pc_actor_injury(view,actor) else ledger
            for ledger in state.morr_protections)
    updates['battlefield']=state.battlefield
    updates['round_state']=state.round_state
    if test is not None:
        from towr.domain.pc_oath_models import advance_oath_test_resources
        updates.update(advance_oath_test_resources(MorrPhysicalView(state,updates),actor,allowance.test,result))
    request=vehicle_portal_request(state,drive,allowance.traversed_zone_ids,dict(updates),close=close)
    if roll_portal is not None:
        portal=roll_portal(request)
    if type(portal) is not PortalRouteSegmentResult or not _same(portal.request,request):
        raise ValueError('vehicle drive requires its actual collective Portal route')
    checked=replace(portal)
    if (not _same(checked,portal) or portal.updates.keys()!=checked.updates.keys()
            or any(not _same(portal.updates[key],checked.updates[key]) for key in checked.updates)):
        raise ValueError('vehicle Portal phase changed its canonical physical result')
    updates.update(checked.updates)
    field=checked.battlefield
    clock=updates.get('round_state',state.round_state)
    charge=allowance.charge
    receipt=allowance.receipt
    from towr.domain.pc_battlefield_movement_models import _enemies
    if close and (checked.blocked or checked.interrupted or drive.target_id not in _enemies(MorrPhysicalView(state,updates),actor)):
        charge=None
        turn=clock.active_turn
        slot=turn.action_slots[-1]
        receipt=ActionExecutionReceipt(drive.id+':drive',VEHICLE_RULE_ID+':drive',drive.id,drive.id,
            actor,clock.round_number,slot.index,slot.declaration)
    if receipt is not None:
        turn=clock.active_turn
        slot=turn.action_slots[-1]
        clock=replace(clock,active_turn=replace(turn,action_slots=(*turn.action_slots[:-1],replace(slot,execution=receipt))))
    if charge is not None and not charge.attack_allowed and (checked.blocked or checked.interrupted):
        charge=None
    spatial=field.spatial
    if drive.mode is VehicleDriveMode.FREE:
        spatial=replace(spatial,free_move_used_entity_ids=tuple(dict.fromkeys((*spatial.free_move_used_entity_ids,actor))))
    if terrain:
        spatial=replace(spatial,difficult_terrain_tested_entity_ids=tuple(dict.fromkeys((*spatial.difficult_terrain_tested_entity_ids,actor))))
    field=replace(field,spatial=spatial)
    destination=field.spatial.placement_for(actor).zone_id
    after=replace(allowance.after,zone_id=destination,
        previous_zone_id=vehicle.zone_id if checked.moved else vehicle.previous_zone_id,
        moving_at_speed=checked.moved or vehicle.moving_at_speed,
        portal_sides=vehicle_portal_chassis_after(vehicle,drive,checked.sides))
    updates.update(battlefield=field,round_state=clock)
    return replace(allowance,after=after,battlefield_after=field,traversed_zone_ids=checked.completed_zone_ids,
        receipt=receipt,charge=charge,portal=checked),updates


def execute_vehicle_free_move(state,rng,decisions):
    selected=selected_vehicle_drive(state,free=True)
    return _execute_drive(state,selected,rng,decisions)



def _execute_drive(state,selected,rng,decisions):
    if selected is None:return None
    test=_drive_test(state,selected)
    result=decline=glorious=None
    if test is not None:
        actor=selected[0].driver_id
        from towr.domain.test_models import Skill
        if actor in state.source.pc_activation_order:
            from towr.engine.pc_test_execution import resolve_pc_test
            result,decline,glorious,_=resolve_pc_test(state,actor,Skill.DEXTERITY,test,rng,decisions)
        else:
            from towr.rules.test_resolution import resolve_test
            result=resolve_test(test,rng,decisions=decisions)
    from towr.domain.pc_portal_prayer_models import execute_pc_portal_segment
    return _complete_drive(state,selected,test,result,decline,glorious,
        roll_portal=lambda request:execute_pc_portal_segment(request,rng,decisions))[0]



def current_vehicle_charge(state,actor):
    if not _sources(state):return None
    from towr.domain.charge_models import charge_movement_clock_matches
    for proof in reversed(tuple(_events(state))):
        if type(proof) is PcVehicleDriveProof and proof.actor_id==actor and proof.charge is not None:
            return proof.charge if proof.charge.attack_allowed and charge_movement_clock_matches(proof.charge,state.round_state) else None
    return None



def current_vehicle_ram(state,actor):
    phase=current_vehicle_charge(state,actor)
    if phase is None:return None
    proof=next(row for row in reversed(tuple(_events(state))) if type(row) is PcVehicleDriveProof and row.charge==phase)
    return proof.before.source



def build_vehicle_ram_intent(state,actor):
    from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.test_models import Skill
    charge=current_vehicle_charge(state,actor)
    source=current_vehicle_ram(state,actor)
    if charge is None or source is None:raise ValueError('Ram requires its actual successful Charge')
    target=charge.target_id;action=pc_melee_action_id(state,actor)
    turn=state.round_state.active_turn
    if len(turn.action_slots)>1:action+=f':attack{len(turn.action_slots)}'
    skill,use,profile=vehicle_attack_protection_intent(state,actor,target,action)
    return PcAttackWeaponIntent(action,actor,target,Skill.DEXTERITY,None,skill,use,profile,vehicle_ram=source.id)


def vehicle_attack_protection_intent(state,actor,target,action):
    from towr.domain.pc_melee_result_models import pc_protection_skill
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_opening_models import pc_attack_surprises,pc_reflex_athletics
    from towr.domain.condition_models import Condition
    from towr.domain.test_models import Skill
    body=pc_actor_injury(state,target)
    surprised=pc_attack_surprises(state,actor,target);reflex=pc_reflex_athletics(state,target,body.conditions)
    from towr.domain.swarm_models import swarm_paid_attack
    from towr.domain.pc_pit_of_despair_models import pit_burial
    burial=pit_burial(state,target)
    skill=use=profile=None
    if not (body.conditions.has(Condition.DEFENCELESS) or surprised and not reflex
            or burial is not None and not burial.monstrosity or swarm_paid_attack(state,actor,target,action)):
        if target in state.source.pc_activation_order:
            from towr.domain.pc_weapon_inventory import pc_protection_weapon_use
            member=state.participant(target)
            skill=Skill.ATHLETICS if surprised else pc_protection_skill(member,Skill.MELEE)
            use=pc_protection_weapon_use(member,skill,Skill.MELEE)
        else:
            from towr.domain.pc_generated_equipment import npc_protection_test,npc_reflex_athletics_profile
            from towr.domain.pc_npc_weapon_inventory import npc_protection_weapon_use
            profile,_=npc_protection_test(state,target,actor,action+':protection',
                npc_reflex_athletics_profile(state,target) if surprised else None,attack_skill=Skill.MELEE)
            skill=profile.skill;use=npc_protection_weapon_use(state,target,skill,Skill.MELEE)
    return skill,use,profile



def prepare_vehicle_ram_kernel(state,intent,action_id,charge):
    from towr.domain._pc_projection_common import _same
    from towr.domain.attack_models import DamageProfile
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.condition_models import Condition
    actor,target=intent.actor_id,intent.target_id
    source=current_vehicle_ram(state,actor)
    _same(intent,build_vehicle_ram_intent(state,actor),'Ram changed its actual committed vehicle or protection')
    if source is None or charge!=current_vehicle_charge(state,actor) or intent.action_id!=action_id:
        raise ValueError('Ram requires actual successful current Charge and its chassis')
    test=_vehicle_dexterity_test(state,actor,action_id+':attack',target,assisted=True)
    return prepare_vehicle_attack_kernel(state,intent,action_id,test,DamageProfile(vehicle_profile(source.kind).ram_damage),
        pc_actor_injury(state,actor).conditions.has(Condition.STAGGERED),vehicle_ram=source.id)


def prepare_vehicle_attack_kernel(state,intent,action_id,test,damage,attacker_is_staggered,*,vehicle_ram=None):
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
    from towr.domain.test_models import Skill
    from towr.domain.attack_models import AttackRequest,DamageImpactSpec,DamageProfile
    from towr.domain.protection_models import ProtectionPreparationRequest,ProtectionTestOption,_expected_protection,halfling_stealth_permission
    from towr.domain.resolution_models import KernelAttackRequest,TargetInjuryPolicy
    from towr.domain.pc_shield_models import pc_shield_resilience,pc_has_working_shield
    from towr.domain.condition_models import Condition
    from towr.domain.pc_magic_models import _magic_resilience
    from towr.domain.pc_melee_result_models import _pc_test,pc_after_test
    from towr.domain.pc_oath_models import pc_oath_wound_options
    from towr.domain.pc_musician_effect_models import pc_attack_tie_break
    from towr.domain.pc_platter_models import platter_attack_test
    from towr.domain.pc_give_ground_models import pc_give_ground_context
    from towr.domain.pc_monstrosity_models import monstrosity_reaction_spec,mounted_reaction_source
    from towr.domain.pc_npc_wound_models import brute_must_choose_wound
    from towr.domain.pc_briarroot_models import briarroot_allows_give_ground
    from towr.domain.pc_npc_ability_models import pc_npc_stagger_defeat_spec
    from towr.domain.pc_flagellant_models import pc_flagellant_first_stagger_spec
    from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities
    from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
    from towr.domain.talent_actor_models import actor_acquired_talents
    actor,target=intent.actor_id,intent.target_id
    test=platter_attack_test(state,actor,target,test)
    injury=pc_actor_injury(state,target)
    skill=intent.protection_skill;defender=None
    pc=target in state.source.pc_activation_order
    target_snapshot=None if pc else pc_actor_npc_snapshot(state,target)
    if skill is not None:
        if pc:
            from towr.domain.pc_help_models import build_pc_test_help
            defender=_pc_test(state,target,action_id+':protection',skill,oppose_attack=True,
                incoming_attack_skill=Skill.MELEE,weapon_use=intent.protection_use,focus_actor_id=actor)
            defender,_=build_pc_test_help(state,target,skill,defender)
            from towr.domain.pc_heavy_wound_models import critical_for_hand
            from towr.domain.pc_weapon_intent_models import weapon_use_hand
            injury=pc_after_test(state,target,critical_for_hand(state.participant(target),weapon_use_hand(intent.protection_use)))
        else:
            from towr.domain.pc_generated_equipment import npc_protection_test
            _,defender=npc_protection_test(state,target,actor,action_id+':protection',intent.npc_protection,
                attack_skill=Skill.MELEE,weapon_use=intent.protection_use)
    from towr.domain.swarm_models import swarm_paid_attack,SwarmExterminationImpactSpec,SWARM_EXTERMINATION_RULE_ID
    extermination=swarm_paid_attack(state,actor,target,action_id)
    impact=(SwarmExterminationImpactSpec(actor,target) if extermination else
        DamageImpactSpec(damage,_magic_resilience(state,target)))
    attack=AttackRequest(action_id+':attack-request',test,None,impact,True,attacker_is_staggered,
        tie_break=None if extermination else pc_attack_tie_break(state,actor,target,attack_skill=Skill.MELEE,protection_skill=skill))
    from towr.domain.pc_opening_models import pc_protection_aware
    from towr.domain.pc_pit_of_despair_models import pit_burial
    burial=pit_burial(state,target);buried=burial is not None and not burial.monstrosity
    aware=pc_protection_aware(state,actor,target,skill)
    opposed=skill is not None
    if pc:
        from towr.domain.pc_weapon_inventory import pc_protection_weapon_use
        member=state.participant(target)
        armed=pc_protection_weapon_use(member,Skill.DEFENCE,Skill.MELEE) is not None
        shield=pc_has_working_shield(member)
    else:armed=target_snapshot.state.wields_weapon;shield=target_snapshot.state.holds_shield
    protection=ProtectionPreparationRequest(action_id+':prepare-protection',target,attack,intent.attack_skill,
        aware,injury.conditions.has(Condition.DEFENCELESS),armed,shield,skill,
        (ProtectionTestOption(target,skill,defender),) if opposed else (),
        vehicle_ram=vehicle_ram,buried=buried,unopposed_rule_id=SWARM_EXTERMINATION_RULE_ID if extermination else None,
        halfling_stealth_permission=halfling_stealth_permission(state,target,target_snapshot.definition) if skill is Skill.STEALTH else None)
    policy=TargetInjuryPolicy.PLAYER if pc else target_snapshot.definition.injury_policy
    ground=pc_give_ground_context(state,target,actor)
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    kernel=KernelAttackRequest(action_id+':kernel',target,_expected_protection(protection)[0],policy,injury,
        ground.can_leave and briarroot_allows_give_ground(state,target),ground.given_this_round,physical_attack=True,
        must_choose_wound=brute_must_choose_wound(state,target),
        minion_stagger_defeat=None if pc else pc_npc_stagger_defeat_spec(target_snapshot.definition),
        first_stagger_wound=None if pc else pc_flagellant_first_stagger_spec(state,target),
        wound_negation_options=pc_oath_wound_options(state,target),
        wound_dice_modifiers=actor_wound_dice_modifiers(state,target,actor_acquired_talents(state,target)) if policy in (TargetInjuryPolicy.PLAYER,TargetInjuryPolicy.CHAMPION) else (),
        target_effect_immunities=pc_undead_psychological_immunities(state,target),bilocation_target=current_bilocation_target(state,target),
        monstrosity_reaction=monstrosity_reaction_spec(state,target),mounted_monstrosity=mounted_reaction_source(state,target))
    return kernel,protection
