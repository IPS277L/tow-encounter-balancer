"""Declared ground boarding, departure and water dousing (PG V116/118/122/124–125)."""
from __future__ import annotations

from dataclasses import dataclass,replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.pc_vehicle_source_models import (PcCombatVehicleState,CombatVehicleKind,VEHICLE_RULE_ID,
    _identifier,_integer,_sources,_events,_ready,_eligible_actor,vehicle_state,vehicle_profile,actor_combat_vehicle)

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_models import PcBattlefieldState
    from towr.domain.turn_models import ActionExecutionReceipt
    from towr.domain.recover_models import RecoverActionExecutionResult
    from towr.domain.weapon_inventory_models import WeaponGrip


class VehicleBoardingMode(str,Enum):
    BOARD='board'
    LEAVE='leave'


@dataclass(frozen=True,slots=True)
class PcVehicleBoarding:
    id: str
    vehicle_id: str
    round_number: int
    actor_id: str
    mode: VehicleBoardingMode
    gm_confirmation_id: str

    def __post_init__(self):
        for value in (self.id,self.vehicle_id,self.actor_id,self.gm_confirmation_id):_identifier(value)
        _integer(self.round_number,1)
        if type(self.mode) is not VehicleBoardingMode:raise TypeError('vehicle boarding requires actual board or leave choice')


@dataclass(frozen=True,slots=True)
class PcVehicleDouse:
    id: str
    vehicle_id: str
    round_number: int
    actor_id: str
    gm_confirmation_id: str

    def __post_init__(self):
        for value in (self.id,self.vehicle_id,self.actor_id,self.gm_confirmation_id):_identifier(value)
        _integer(self.round_number,1)


@dataclass(frozen=True,slots=True)
class PcVehicleBoardingProof:
    offer: PcVehicleBoarding
    before: PcCombatVehicleState
    after: PcCombatVehicleState
    battlefield_before: PcBattlefieldState
    battlefield_after: PcBattlefieldState
    result: RecoverActionExecutionResult|None=None

    @property
    def vehicle_id(self):return self.offer.vehicle_id
    @property
    def actor_id(self):return self.offer.actor_id
    @property
    def id(self):return self.offer.id+':'+self.offer.mode.value
    @property
    def receipt(self):return None if self.result is None else self.result.slot.execution
    @property
    def applied_rule_ids(self):return (VEHICLE_RULE_ID+':'+self.offer.mode.value,)


@dataclass(frozen=True,slots=True)
class PcVehicleDouseProof:
    offer: PcVehicleDouse
    before: PcCombatVehicleState
    after: PcCombatVehicleState
    battlefield_before: PcBattlefieldState
    battlefield_after: PcBattlefieldState
    receipt: ActionExecutionReceipt
    used_hand: WeaponGrip

    @property
    def vehicle_id(self):return self.offer.vehicle_id
    @property
    def actor_id(self):return self.offer.actor_id
    @property
    def id(self):return self.offer.id+':douse'
    @property
    def applied_rule_ids(self):return (VEHICLE_RULE_ID+':douse',)


def _recover_slot(state,paid):
    from towr.domain.turn_models import CombatActionKind
    slots=state.round_state.active_turn.action_slots
    return (bool(slots) and not slots[-1].closed and slots[-1].declaration.kind is CombatActionKind.RECOVER) if paid else not slots


def _boarding_contact(state,actor,vehicle):
    from towr.domain.pc_water_movement_models import dry_water_position
    from towr.domain.pc_vehicle_portal_models import vehicle_boarding_portal_permitted
    return (state.battlefield.spatial.placement_for(actor).zone_id==vehicle.zone_id
        and vehicle.dry_position and dry_water_position(state,actor)
        and vehicle_boarding_portal_permitted(state,vehicle,actor))


def selected_vehicle_boarding(state,*,leaving=False,paid=False):
    if not _sources(state) or not _ready(state):return None
    scene=state.source.battlefield
    if not getattr(scene,'vehicle_boardings',()):return None
    turn=state.round_state.active_turn
    if turn is None or not _recover_slot(state,paid):return None
    actor=turn.actor_id
    if not _eligible_actor(state,actor):return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_mount_models import pc_is_mounted
    if pc_actor_injury(state,actor).conditions.has(Condition.PRONE) or pc_is_mounted(state,actor):return None
    used={row.offer.id for row in _events(state) if type(row) is PcVehicleBoardingProof}
    current=actor_combat_vehicle(state,actor)
    for offer in getattr(scene,'vehicle_boardings',()):
        if (offer.id in used or offer.actor_id!=actor or offer.round_number!=state.round_state.round_number
                or (offer.mode is VehicleBoardingMode.LEAVE)!=leaving):continue
        vehicle=vehicle_state(state,offer.vehicle_id)
        if vehicle is None or vehicle.wrecked or not _boarding_contact(state,actor,vehicle):continue
        if leaving:
            if current!=vehicle or actor in state.battlefield.spatial.free_move_used_entity_ids:continue
        elif current is not None or len(vehicle.occupant_ids)>=vehicle_profile(vehicle.source.kind).occupants:
            continue
        return offer,vehicle
    return None


def selected_vehicle_douse(state,*,paid=False):
    if not _sources(state) or not _ready(state):return None
    scene=state.source.battlefield
    if not getattr(scene,'vehicle_douses',()):return None
    turn=state.round_state.active_turn
    if turn is None or not _recover_slot(state,paid):return None
    actor=turn.actor_id
    if not _eligible_actor(state,actor):return None
    from towr.domain.pc_hand_use_models import pc_actor_free_hands
    hands=pc_actor_free_hands(state,actor)
    if not hands:return None
    used={row.offer.id for row in _events(state) if type(row) is PcVehicleDouseProof}
    for offer in scene.vehicle_douses:
        if offer.id in used or offer.actor_id!=actor or offer.round_number!=state.round_state.round_number:continue
        vehicle=vehicle_state(state,offer.vehicle_id)
        if vehicle is None or vehicle.wrecked or not vehicle.ablaze_rating or not _boarding_contact(state,actor,vehicle):continue
        return offer,vehicle,hands[0]
    return None


def _boarding_field(field,vehicle,actor,leaving,after):
    if leaving:
        field=replace(field,spatial=replace(field.spatial,free_move_used_entity_ids=(
            *field.spatial.free_move_used_entity_ids,actor)))
    else:
        from towr.domain.pc_battlefield_models import _close_key
        pairs={_close_key(*pair) for pair in field.close_pairs}
        occupants=tuple(row for row in vehicle.occupant_ids if _close_key(actor,row) not in pairs)
        field=replace(field,close_pairs=(*field.close_pairs,*tuple((actor,row) for row in occupants)))
    if vehicle.source.kind is CombatVehicleKind.PUMP_WAGON:
        field=replace(field,vehicle_swarm_actor_ids=tuple(dict.fromkeys((
            *(row for row in field.vehicle_swarm_actor_ids if row!=actor),*after.occupant_ids))))
    return field


def complete_vehicle_boarding(state,selected):
    offer,vehicle=selected;actor=offer.actor_id
    leaving=offer.mode is VehicleBoardingMode.LEAVE
    occupants=tuple(row for row in vehicle.occupant_ids if row!=actor) if leaving else (*vehicle.occupant_ids,actor)
    driver=None if leaving and actor==vehicle.driver_id else vehicle.driver_id
    after=replace(vehicle,occupant_ids=occupants,driver_id=driver)
    before=state.battlefield
    field=_boarding_field(before,vehicle,actor,leaving,after)
    result=None;updates={'battlefield':field}
    if not leaving:
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
        from towr.domain.pc_battlefield_movement_models import battlefield_recovered_injury
        from towr.domain.pc_magic_actor_models import actor_magic_state,actor_magic_capable,actor_magic_update
        from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
        from towr.domain.pc_magic_models import external_magic_conditions
        from towr.domain.pc_heavy_wound_models import has_ongoing_condition,merge_effective_critical_consequences
        from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
        from towr.domain.pc_drowned_prayer_models import _put_injury
        from towr.domain.pc_broken_battlefield_models import recover_enemy_zone_source
        from towr.domain.pc_short_opening_models import pc_has_close_enemy
        from towr.domain.recover_models import (RecoverConditionTarget,RecoverStandardChoice,RecoverMountFollowUp,
            RecoverActionExecutionRequest,RecoverMode)
        from towr.domain.turn_models import CombatActionKind
        from towr.domain.injury_models import CharacterInjuryState
        from towr.domain.magic_models import WizardMagicState
        injury=pc_actor_injury(state,actor);conditions=injury.conditions
        independent=pc_prayer_ongoing_conditions(state,actor)|external_magic_conditions(state,actor)
        remove_stagger=conditions.has(Condition.STAGGERED) and Condition.STAGGERED not in independent and (
            type(injury) is not CharacterInjuryState or not has_ongoing_condition(injury,Condition.STAGGERED))
        choice=RecoverStandardChoice(actor_magic_state(state,actor) if actor_magic_capable(state,actor) else WizardMagicState(),
            staggered_target=RecoverConditionTarget(actor,conditions,None) if remove_stagger else None,
            mount=RecoverMountFollowUp(offer.id+':board',actor,offer.vehicle_id,True,rule_id=VEHICLE_RULE_ID+':board'))
        occupied,valour=recover_enemy_zone_source(state,actor,conditions,pc_has_close_enemy(state,actor))
        request=RecoverActionExecutionRequest(offer.id+':recover',state.round_state,actor,conditions,occupied,
            len(state.round_state.active_turn.action_slots),RecoverMode.STANDARD,choice,valour=valour)
        result=expected_pc_standard_recover(request)
        recovered=battlefield_recovered_injury(injury,result)
        price=pc_injury_after_hand_use(state,actor,CombatActionKind.RECOVER,())
        if type(injury) is CharacterInjuryState:
            recovered=merge_effective_critical_consequences(recovered,price)
        if actor_magic_capable(state,actor):updates.update(actor_magic_update(state,actor,result.resolution.magic_state,prior_updates=updates))
        _put_injury(state,updates,actor,recovered)
        updates['round_state']=result.round_state
    return PcVehicleBoardingProof(offer,vehicle,after,before,field,result),updates


def complete_vehicle_douse(state,selected):
    from towr.domain.turn_models import ActionExecutionReceipt,CombatActionKind
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_drowned_prayer_models import _put_injury
    offer,vehicle,hand=selected
    turn=state.round_state.active_turn;slot=turn.action_slots[-1]
    receipt=ActionExecutionReceipt(offer.id+':douse',VEHICLE_RULE_ID+':douse',offer.id,offer.id,
        offer.actor_id,state.round_state.round_number,slot.index,slot.declaration)
    clock=replace(state.round_state,active_turn=replace(turn,action_slots=(*turn.action_slots[:-1],replace(slot,execution=receipt))))
    after=replace(vehicle,ablaze_rating=0)
    updates={'round_state':clock,'battlefield':state.battlefield}
    _put_injury(state,updates,offer.actor_id,pc_injury_after_hand_use(state,offer.actor_id,CombatActionKind.RECOVER,(hand,)))
    return PcVehicleDouseProof(offer,vehicle,after,state.battlefield,state.battlefield,receipt,hand),updates

