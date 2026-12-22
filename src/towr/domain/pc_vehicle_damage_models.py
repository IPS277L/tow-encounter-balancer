"""Unopposed chassis Attacks and their literal structural Fault consequences."""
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

from towr.domain.pc_vehicle_source_models import (
    VEHICLE_RULE_ID,VEHICLE_FAULT_RULE_ID,VEHICLE_FALL_RULE_ID,CombatVehicleKind,
    PcVehicleAttack,PcVehicleLuggageFact,PcCombatVehicleState,VehicleFaultKind,
    _sources,_events,_ready,_eligible_actor,vehicle_state,vehicle_profile,vehicle_fault_kind,
)


def selected_vehicle_attack(state,*,paid=False):
    scene=state.source.battlefield;turn=state.round_state.active_turn
    if not _sources(state) or turn is None or not _ready(state):return None
    from towr.domain.turn_models import CombatActionKind
    if paid:
        if not turn.action_slots or turn.action_slots[-1].closed or turn.action_slots[-1].declaration.kind is not CombatActionKind.ATTACK:return None
    elif turn.action_slots:return None
    actor=turn.actor_id
    if not _eligible_actor(state,actor):return None
    used={row.offer.id for row in _events(state) if type(row) is PcVehicleAttackProof and row.offer is not None}
    for offer in scene.vehicle_attacks:
        if offer.id in used or offer.attacker_id!=actor or offer.round_number!=state.round_state.round_number:continue
        vehicle=vehicle_state(state,offer.vehicle_id)
        if vehicle is None or vehicle.wrecked:continue
        from towr.domain.pc_spatial_illusion_models import scene_target_visible,scene_target_attack_use
        from towr.domain.pc_platter_models import platter_prevents_violence
        if any(platter_prevents_violence(state,actor,occupant) for occupant in vehicle.occupant_ids):continue
        if not scene_target_visible(state,actor,vehicle):continue
        use=_vehicle_attack_use(state,actor,vehicle)
        if use is not None:return offer,vehicle,use
    return None



def _vehicle_attack_use(state,actor,vehicle):
    from towr.domain.pc_spatial_illusion_models import scene_target_attack_use,scene_target_distance
    from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
    from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
    from towr.domain.pc_oath_models import oath_allows_attack
    from towr.domain.test_models import Skill
    from towr.domain.weapon_range_models import assess_weapon_attack_range,WeaponRangeContext
    from towr.domain.pc_morr_body_models import morr_strength
    from towr.domain.weapon_catalog import WeaponKind
    use=(pc_attack_weapon_use(state,actor) if actor in state.source.pc_activation_order else npc_attack_weapon_use(state,actor))
    if use is None:return None
    if use.skill is not Skill.THROWING:return scene_target_attack_use(state,actor,vehicle)
    if use.kind is WeaponKind.WEIGHTED_NET or not oath_allows_attack(state,actor,use.skill,weapon_use=use):return None
    return use if assess_weapon_attack_range(use.kind,WeaponRangeContext(scene_target_distance(state,actor,vehicle),
        strength=morr_strength(state,actor))).allowed else None



@dataclass(frozen=True,slots=True)
class PcVehicleAttackProof:
    offer: PcVehicleAttack
    before: PcCombatVehicleState
    after: PcCombatVehicleState
    test: TestRequest
    result: TestResult
    damage: int
    fault: bool
    decline: PcFateDecline|None
    glorious: FateGloriousSpendResult|None
    weapon_id: str|None
    previous_reload: object|None
    reload: object|None
    receipt: ActionExecutionReceipt
    ammunition_rule_id: str|None
    battlefield_before: PcBattlefieldState
    battlefield_after: PcBattlefieldState
    thrown_inventory: object|None=None
    dropped_weapon: object|None=None
    weapon_area: object|None=None

    @property
    def vehicle_id(self):return self.offer.vehicle_id
    @property
    def actor_id(self):return self.offer.attacker_id
    @property
    def id(self):return self.receipt.id
    @property
    def tests(self):return ((self.actor_id,self.test,self.result),)
    @property
    def applied_rule_ids(self):return (VEHICLE_RULE_ID+':attack',)



@dataclass(frozen=True,slots=True)
class PcVehicleDepartureProof:
    before: PcCombatVehicleState
    after: PcCombatVehicleState
    actor_id: str
    battlefield_before: PcBattlefieldState
    battlefield_after: PcBattlefieldState

    @property
    def vehicle_id(self):return self.before.source.id
    @property
    def id(self):return self.vehicle_id+':departure:'+self.actor_id



@dataclass(frozen=True,slots=True)
class PcVehicleFireProof:
    before: PcCombatVehicleState
    after: PcCombatVehicleState
    round_number: int
    actor_id: str
    fault: bool
    battlefield_before: PcBattlefieldState
    battlefield_after: PcBattlefieldState

    @property
    def vehicle_id(self):return self.before.source.id
    @property
    def id(self):return f'{self.vehicle_id}:r{self.round_number}:fire'



@dataclass(frozen=True,slots=True)
class PcVehicleFaultProof:
    before: PcCombatVehicleState
    after: PcCombatVehicleState
    source_id: str
    die: int|None
    kind: VehicleFaultKind
    affected_actor_ids: tuple[str,...]
    fallen_actor_id: str|None
    tests: tuple[tuple[str,TestRequest,TestResult],...]
    fates: tuple[tuple[PcFateDecline|None,FateGloriousSpendResult|None],...]
    luggage: PcVehicleLuggageFact|None
    dropped_weapon: object|None
    battlefield_before: PcBattlefieldState
    battlefield_after: PcBattlefieldState
    hazard_actor_ids: tuple[str,...]=()

    @property
    def vehicle_id(self):return self.before.source.id
    @property
    def id(self):return self.source_id+':fault'
    @property
    def applied_rule_ids(self):return (VEHICLE_FAULT_RULE_ID+':'+self.kind.value,)



def _wrecked_field(field,before,after):
    if after.wrecked and before.source.kind is CombatVehicleKind.PUMP_WAGON:
        return replace(field,vehicle_swarm_actor_ids=tuple(actor for actor in field.vehicle_swarm_actor_ids
            if actor!=before.source.driver_id))
    return field



def _add_fault(vehicle):
    limit=vehicle_profile(vehicle.source.kind).maximum_faults
    if vehicle.faults+1==limit:
        return replace(vehicle,faults=limit,occupant_ids=(),driver_id=None,moving_at_speed=False,ablaze_rating=0)
    return replace(vehicle,faults=vehicle.faults+1)



def _vehicle_attack_test(state,selected):
    from towr.domain.pc_spatial_illusion_models import scene_target_attack_test
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    offer,vehicle,use=selected
    return scene_target_attack_test(state,offer.attacker_id,vehicle,use,
        pc_melee_action_id(state,offer.attacker_id)+':vehicle-attack:'+offer.id)



def _complete_vehicle_attack(state,selected,test,result,decline,glorious):
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_spatial_illusion_models import scene_target_attack_resources,apply_scene_target_attack
    from towr.domain.attack_models import ResilienceProfile,DamageImpactSpec,ConditionImpactSpec,HazardImpactSpec,effective_damage_modifiers,effective_ignores_armour
    from towr.domain.condition_models import Condition
    from towr.domain.weapon_impact_preparation import prepare_weapon_impact
    from towr.domain.pc_prayer_effect_models import pc_prayer_enchanted_item_ids
    from towr.domain.pc_morr_body_models import morr_strength,MorrPhysicalView
    from towr.domain.turn_models import CombatActionKind
    from towr.domain.pc_mount_models import pc_is_mounted
    offer,vehicle,use=selected;actor=offer.attacker_id;updates={}
    actual=project_distract_test(state,updates,actor,use.skill,test,result,decline,glorious,action=CombatActionKind.ATTACK,
        hands=use.used_hands,allow_honour=False)
    profile=vehicle_profile(vehicle.source.kind)
    resilience=ResilienceProfile(profile.resilience,armoured=profile.armoured)
    prepared=prepare_weapon_impact(use,morr_strength(state,actor),resilience,actor_mounted=pc_is_mounted(state,actor),
        enchanted_item_ids=pc_prayer_enchanted_item_ids(state,use))
    impact=prepared.impact_spec
    damage=0;fault=False;ablaze=vehicle.ablaze_rating
    if result.effective_successes>0:
        if type(impact) is DamageImpactSpec:
            damage=impact.damage.base+impact.damage.success_multiplier*result.effective_successes+sum(row.amount for row in effective_damage_modifiers(impact))
            if effective_ignores_armour(impact) and profile.armoured:damage+=1
            fault=damage>profile.resilience
        elif type(impact) is ConditionImpactSpec and impact.condition is Condition.ABLAZE:
            ablaze=max(ablaze,2)
        elif type(impact) is HazardImpactSpec:
            # A chassis cannot roll an Endurance Test. An actual blast in
            # its Zone compromises one Fault; the creature exposures use
            # the ordinary Hazard owner below.
            fault=True
        from towr.domain.pc_formal_buff_models import active_formal_effects
        from towr.domain.pc_magic_source_models import PcSpellId
        if use.primary is not None and active_formal_effects(state,PcSpellId.FLAMING_SWORD,use.primary_item_id):
            ablaze=max(ablaze,2)
    damaged=replace(vehicle,ablaze_rating=ablaze)
    after=_add_fault(damaged) if fault else damaged
    previous,current,receipt,ammunition=scene_target_attack_resources(state,actor,use,actual,VEHICLE_RULE_ID+':attack',actual.id+':execute')
    if ammunition is not None and result.effective_successes>0 and not after.wrecked:
        damage+=1
        if not fault and damage>profile.resilience:after=_add_fault(after);fault=True
        if not after.wrecked:after=replace(after,ablaze_rating=max(after.ablaze_rating,2))
    field=_wrecked_field(state.battlefield,vehicle,after)
    from towr.domain.pc_throwing_inventory_models import _after_inventory,FINITE_THROWING_WEAPONS,RECOVERABLE_THROWING_WEAPONS
    from towr.domain.weapon_catalog import WeaponKind
    from towr.domain.pc_briarroot_weapon_models import PcBriarrootDroppedWeapon,PcBriarrootWeaponGround,_add_marker,_set_item
    thrown=None;drop=None;area=None
    if use.kind in (*FINITE_THROWING_WEAPONS,WeaponKind.THROWING_KNIVES):
        thrown=_after_inventory(use)
        if use.kind in RECOVERABLE_THROWING_WEAPONS:
            available=() if actor in state.source.pc_activation_order else state.enemy(actor).state.available_attack_ids
            drop=PcBriarrootDroppedWeapon(actor,use.primary_item_id,PcBriarrootWeaponGround(vehicle.zone_id,()),available)
            field=_add_marker(field,drop)
    if use.kind in (WeaponKind.OIL_FLASK,WeaponKind.BLASTING_CHARGE):
        from towr.domain.pc_weapon_area_models import PcWeaponAreaSnapshot
        from towr.domain.pc_trained_pet_models import physical_area_targets,area_target_zone,area_target_range
        from towr.domain.pc_actor_models import pc_active_actor_ids
        from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement
        from towr.domain.pc_platter_models import platter_violent_targets
        hit=result.effective_successes>0
        centre=vehicle.zone_id if hit else state.battlefield.spatial.placement_for(actor).zone_id
        targets=tuple(target for target in physical_area_targets(state,pc_active_actor_ids(state))
            if (use.kind is WeaponKind.BLASTING_CHARGE and area_target_zone(state,target)==centre
                or use.kind is WeaponKind.OIL_FLASK and hit and (
                    target in vehicle.occupant_ids or any(area_target_range(state,occupant,target).value=='close'
                        for occupant in vehicle.occupant_ids))))
        targets=platter_violent_targets(state,actor,targets);bodies=bilocation_targets_by_placement(state)
        area=PcWeaponAreaSnapshot(receipt.id,actor,vehicle.source.id,use.kind,hit,state.battlefield,targets,
            tuple((target,bodies[target]) for target in targets if target in bodies))
    proof=PcVehicleAttackProof(offer,vehicle,after,actual,result,damage,fault,decline,glorious,
        use.primary_item_id,previous,current,receipt,ammunition,state.battlefield,field,thrown,drop,area)
    updates=apply_scene_target_attack(state,updates,actor,use,proof)
    if result.effective_successes==0:
        from towr.domain.pc_spatial_illusion_models import scene_target_distance
        from towr.domain.test_models import Skill
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        if use.skill in (Skill.MELEE,Skill.BRAWN) and scene_target_distance(state,actor,vehicle,melee=True) is RangedWeaponRange.CLOSE:
            _put_condition(state,updates,actor,Condition.STAGGERED,proof.id+':miss')
    if thrown is not None:
        from towr.domain.pc_magic_weapon_models import replace_actor_inventory
        updates=replace_actor_inventory(MorrPhysicalView(state,updates),actor,thrown,updates)
    if drop is not None:updates['briarroot_dropped_weapons']=_set_item(state.briarroot_dropped_weapons,drop)
    updates['battlefield']=field
    return proof,updates



def _pending_fault(state):
    if not _sources(state):return None
    events=tuple(_events(state))
    used={row.source_id for row in events if type(row) is PcVehicleFaultProof}
    return next((row for row in events if type(row) in (PcVehicleAttackProof,PcVehicleFireProof) and row.fault and row.id not in used),None)



def _dismounted_vehicle(state):
    if not _sources(state):return None
    from towr.domain.pc_actor_models import pc_actor_injury,pc_active_actor_ids
    from towr.domain.condition_models import Condition
    from towr.domain.pc_gullet_models import pending_gullet_capture
    capture=pending_gullet_capture(state)
    live=set(pc_active_actor_ids(state))
    for source in _sources(state):
        vehicle=vehicle_state(state,source.id)
        if vehicle.wrecked:continue
        for actor in vehicle.occupant_ids:
            injury=pc_actor_injury(state,actor)
            if (actor not in live or state.battlefield.spatial.placement_for(actor).zone_id!=vehicle.zone_id
                    or capture is not None and capture.actor_id==actor
                    or injury.conditions.has(Condition.PRONE) and actor not in source.secure_passenger_ids):
                field=state.battlefield
                if source.kind is CombatVehicleKind.PUMP_WAGON:
                    field=replace(field,vehicle_swarm_actor_ids=tuple(value for value in field.vehicle_swarm_actor_ids if value!=actor))
                after=replace(vehicle,occupant_ids=tuple(value for value in vehicle.occupant_ids if value!=actor),
                    driver_id=None if vehicle.driver_id==actor else vehicle.driver_id)
                return PcVehicleDepartureProof(vehicle,after,actor,state.battlefield,field)
    return None



def _expected_fire(state):
    from towr.domain.pc_water_hazard_models import _end_phase_ready
    if not _sources(state):return None
    turn=state.round_state.active_turn
    if turn is None:
        if not state.round_state.round_complete:return None
    elif not _end_phase_ready(state):return None
    from towr.domain.pc_actor_models import pc_active_actor_ids
    living=set(pc_active_actor_ids(state))
    for source in _sources(state):
        vehicle=vehicle_state(state,source.id)
        current_owner=vehicle.driver_id if vehicle.driver_id in living else None
        if (vehicle.wrecked or not vehicle.ablaze_rating or current_owner!=(None if turn is None else turn.actor_id)
                or any(type(row) is PcVehicleFireProof and row.vehicle_id==source.id and row.round_number==state.round_state.round_number for row in _events(state))):continue
        after=_add_fault(vehicle)
        return PcVehicleFireProof(vehicle,after,state.round_state.round_number,source.driver_id if turn is None else turn.actor_id,True,state.battlefield,
            _wrecked_field(state.battlefield,vehicle,after))
    return None



def _fault_test(state,actor,skill,identifier):
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.pc_swarm_environment_models import swarm_environment_skill_profile
    profile=None
    if actor not in state.source.pc_activation_order:
        source=pc_npc_creature_source(state,actor)
        if source is not None:profile=swarm_environment_skill_profile(source,skill)
        else:
            snapshot=pc_actor_npc_snapshot(state,actor)
            option=next((row for row in snapshot.definition.protection if row.skill is skill),None)
            if option is None:raise ValueError('vehicle Fault requires actual occupant Skill source')
            profile=option.test_profile
    return _social_test(state,actor,identifier,skill,None,sight_required=skill.value=='dexterity',profile_override=profile)



def _put_condition(state,updates,actor,condition,identifier):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.condition_models import ConditionApplicationRequest
    from towr.rules.condition_effect_resolution import resolve_condition_application
    injury=pc_actor_injury(MorrPhysicalView(state,updates),actor)
    applied=resolve_condition_application(ConditionApplicationRequest(identifier,injury.conditions,condition,VEHICLE_FAULT_RULE_ID))
    _put_injury(state,updates,actor,replace(injury,conditions=applied.state))



def _fault_roll(state,cause,die,passenger_die,rng=None,decisions=None,retained=None):
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_magic_models import consume_magic_modifiers
    from towr.domain.pc_oath_models import advance_oath_test_resources
    from towr.domain.pc_actor_models import pc_actor_injury,pc_active_actor_ids
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.test_models import Skill
    from towr.domain.condition_models import Condition
    before=cause.before;after=cause.after;kind=VehicleFaultKind.WRECK if after.wrecked else vehicle_fault_kind(die)
    if after.wrecked and die is not None:raise ValueError('wreck does not roll a Fault table')
    affected=();fallen=None;luggage=None;drop=None;hazards=();tests=[];fates=[];updates={};field=state.battlefield
    live=set(pc_active_actor_ids(state));occupants=tuple(actor for actor in before.occupant_ids if actor in live)
    def check(actor,skill):
        view=MorrPhysicalView(state,updates)
        test=_fault_test(view,actor,skill,cause.id+':fault:'+skill.value+':'+actor)
        decline=glorious=None
        if retained is None:
            if actor in state.source.pc_activation_order:
                from towr.rules.pc_test_resolution import resolve_pc_test
                result,decline,glorious,_=resolve_pc_test(view,actor,skill,test,rng,decisions)
            else:
                from towr.rules.test_resolution import resolve_test
                result=resolve_test(test,rng,decisions=decisions)
        else:
            _,_,result=retained.tests[len(tests)]
            decline,glorious=retained.fates[len(tests)]
        effective=project_distract_test(view,updates,actor,skill,test,result,decline,glorious)
        updates.update(advance_oath_test_resources(MorrPhysicalView(state,updates),actor,effective,result))
        updates['magic_modifiers']=consume_magic_modifiers(view.magic_modifiers,result)
        tests.append((actor,effective,result));fates.append((decline,glorious))
        return result.succeeded
    if kind is VehicleFaultKind.WRECK:
        if before.source.kind is CombatVehicleKind.PUMP_WAGON:
            actor=before.source.driver_id
            if actor in occupants:
                from towr.domain.swarm_models import swarm_direct_defeat,SwarmDefeatKind
                injury=pc_actor_injury(state,actor)
                _put_injury(state,updates,actor,swarm_direct_defeat(injury,cause.id,SwarmDefeatKind.VEHICLE_WRECK))
                from towr.domain._pc_warped_form_projection import _exclude
                updates['round_state']=_exclude(state.round_state,actor)
                affected=(actor,)
        else:affected=occupants
    elif kind is VehicleFaultKind.ROUGH_RIDE:
        for actor in occupants:
            if before.source.kind is not CombatVehicleKind.PUMP_WAGON and not check(actor,Skill.ENDURANCE):
                affected=(*affected,actor)
    elif kind is VehicleFaultKind.LOST_LUGGAGE:
        from towr.domain.pc_magic_weapon_models import actor_inventory,replace_actor_inventory
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        from towr.domain.pc_hand_use_models import pc_actor_free_hands
        from towr.domain.pc_briarroot_weapon_models import PcBriarrootDroppedWeapon,PcBriarrootWeaponGround,_add_marker,_set_item
        offered=next((row for row in state.source.battlefield.vehicle_luggage if row.vehicle_id==before.source.id
            and row.round_number==state.round_state.round_number and row.owner_id in occupants),None)
        if offered is not None:
            inventory=actor_inventory(state,offered.owner_id)
            item=None if inventory is None else next((row for row in inventory.items if row.id==offered.weapon_id
                and row.location in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED)),None)
            if item is not None:
                luggage=offered
                caught=(offered.catcher_id in occupants and bool(pc_actor_free_hands(state,offered.catcher_id))
                    and check(offered.catcher_id,Skill.DEXTERITY))
                if not caught:
                    available=() if offered.owner_id in state.source.pc_activation_order else state.enemy(offered.owner_id).state.available_attack_ids
                    zone=before.previous_zone_id or before.zone_id
                    drop=PcBriarrootDroppedWeapon(offered.owner_id,item.id,PcBriarrootWeaponGround(zone,()),available)
                    field=_add_marker(field,drop)
                    inventory=inventory.with_item(replace(item,location=WeaponItemLocation.DROPPED,grip=None))
                    updates=replace_actor_inventory(MorrPhysicalView(state,updates),offered.owner_id,inventory,updates)
                    updates['briarroot_dropped_weapons']=_set_item(state.briarroot_dropped_weapons,drop)
    elif kind is VehicleFaultKind.FALLEN_PASSENGER:
        if occupants and before.source.kind is not CombatVehicleKind.PUMP_WAGON:
            if type(passenger_die) is not int or not 1<=passenger_die<=len(occupants):raise ValueError('fall requires one actual random passenger')
            fallen=occupants[passenger_die-1];affected=(fallen,)
            after=replace(after,occupant_ids=tuple(actor for actor in after.occupant_ids if actor!=fallen),
                driver_id=None if after.driver_id==fallen else after.driver_id)
    elif kind is VehicleFaultKind.LOCOMOTIVE_FAILURE:
        after=replace(after,speed_loss=after.speed_loss+1)
        from towr.domain.pc_vehicle_traction_models import vehicle_traction_loss
        after=vehicle_traction_loss(state,after)
    for actor in affected:
        if before.source.kind is CombatVehicleKind.PUMP_WAGON:continue
        _put_condition(state,updates,actor,Condition.STAGGERED,cause.id+':fault:stagger:'+actor)
        if kind in (VehicleFaultKind.WRECK,VehicleFaultKind.FALLEN_PASSENGER):
            _put_condition(state,updates,actor,Condition.PRONE,cause.id+':fault:prone:'+actor)
    if before.moving_at_speed and kind in (VehicleFaultKind.WRECK,VehicleFaultKind.FALLEN_PASSENGER) and before.source.kind is not CombatVehicleKind.PUMP_WAGON:
        hazards=affected
    proof=PcVehicleFaultProof(before,after,cause.id,die,kind,affected,fallen,tuple(tests),tuple(fates),luggage,drop,state.battlefield,field,hazards)
    updates['battlefield']=field
    if drop is not None:
        from towr.domain._pc_projection_common import _inventory_conditions
        updates=_inventory_conditions(state,updates)
    return proof,updates



def expected_vehicle_hazard(state):
    if not _sources(state) or not _ready(state):return None
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof,_hazard_request
    from towr.domain.pc_actor_models import pc_active_actor_ids
    live=set(pc_active_actor_ids(state))
    for event in _events(state):
        if type(event) is not PcVehicleFaultProof or not event.hazard_actor_ids:continue
        used={row.request.actor_id for row in state.history if type(row) is PcWeaponHazardProof and row.request.event_id==event.id}
        actor=next((actor for actor in event.hazard_actor_ids if actor in live and actor not in used),None)
        if actor is not None:return _hazard_request(state,actor,event.id,2,VEHICLE_FALL_RULE_ID)
    return None



def vehicle_hazard_disposition(state,request,result):
    if result.profile_wound is None or not result.state.defeated:return None
    cause=next(row for row in _events(state) if type(row) is PcVehicleFaultProof and row.id==request.event_id)
    return cause.before.source.profile_defeat_disposition



def expected_vehicle_consequence(state):
    if not _sources(state) or not _ready(state):return None
    pending=_pending_fault(state)
    if pending is not None:return pending
    return _dismounted_vehicle(state) or _expected_fire(state)



def execute_vehicle_consequence(state,rng,decisions):
    consequence=expected_vehicle_consequence(state)
    if type(consequence) in (PcVehicleAttackProof,PcVehicleFireProof) and _pending_fault(state) is consequence:
        die=None if consequence.after.wrecked else rng.randint(1,10)
        passenger_die=None
        if die in (8,9) and consequence.before.source.kind is not CombatVehicleKind.PUMP_WAGON:
            from towr.domain.pc_actor_models import pc_active_actor_ids
            count=sum(actor in pc_active_actor_ids(state) for actor in consequence.before.occupant_ids)
            if count:passenger_die=rng.randint(1,count)
        return _fault_roll(state,consequence,die,passenger_die,rng,decisions)[0]
    return consequence
