"""Paid destruction of an actual owned physical item, PG74/110/116.

CarriedInventoryState has ownership, but no held/ground custody or reach model.
This K1 boundary therefore admits only the active actor's own carried object;
its position follows that actor's actual spatial placement. A foreign object
requires a real transfer/pickup owner before this boundary can accept it. No
GM boolean grants access, and this is not a native encounter inventory bank.
Weapon sources retain a complete real unit and the current inventory owner;
the unit's initial_actor_id records origin, not present custody. The native
owner must bind the supplied inventory and custodian to its actual actor bank.
"""
from __future__ import annotations

from dataclasses import dataclass,field,fields,is_dataclass,replace
from enum import Enum

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.exacting_test_models import ExactingTestProgress,ExactingTestContributionResult
from towr.domain.inventory_models import CarriedInventoryState,TrappingSnapshot
from towr.domain.ongoing_spell_models import BoundSpellObjectReference
from towr.domain.spatial_models import SpatialBattleState
from towr.domain.test_models import TestRequest,TestResult
from towr.domain.turn_models import (
    ActionExecutionReceipt,ActionSlotGrant,CombatActionKind,CombatRoundState,ImproviseKind,
)
from towr.domain.weapon_inventory_models import (
    WeaponInventoryState,WeaponItemLocation,WeaponUnitState,
)


BOUND_OBJECT_DESTRUCTION_RULE_ID='RULE-MAGIC-004:bound-object-destruction'


class BoundSpellObjectDestructionMethod(str,Enum):
    OBVIOUS='obvious'
    BRAWN='brawn'
    EXACTING_BRAWN='exacting_brawn'

    @property
    def improvise_kind(self):
        return ImproviseKind.ABILITY if self is self.OBVIOUS else ImproviseKind.SKILL


@dataclass(frozen=True,slots=True)
class BoundSpellCarriedObjectSource:
    id:str
    reference:BoundSpellObjectReference
    trapping:TrappingSnapshot

    def __post_init__(self):
        _id(self.id)
        if type(self.reference) is not BoundSpellObjectReference or type(self.trapping) is not TrappingSnapshot:
            raise TypeError('bound object requires its exact physical reference and complete trapping')
        replace(self.reference)
        _id(self.reference.item_id);_id(self.reference.physical_source_id)
        _trapping(self.trapping)
        if self.id!=self.reference.physical_source_id or self.reference.item_id!=self.trapping.id:
            raise ValueError('bound object reference differs from its actual physical source/item')


@dataclass(frozen=True,slots=True)
class BoundSpellWeaponObjectSource:
    id:str
    reference:BoundSpellObjectReference
    inventory_owner_actor_id:str
    weapon:WeaponUnitState

    def __post_init__(self):
        _id(self.id);_id(self.inventory_owner_actor_id)
        if type(self.reference) is not BoundSpellObjectReference or type(self.weapon) is not WeaponUnitState:
            raise TypeError('bound weapon requires its exact physical reference and complete unit')
        replace(self.reference)
        _id(self.reference.item_id);_id(self.reference.physical_source_id)
        if not _same(self.weapon,replace(self.weapon)):
            raise ValueError('bound weapon retains its complete canonical physical state')
        if self.id!=self.reference.physical_source_id or self.reference.item_id!=self.weapon.id:
            raise ValueError('bound weapon reference must identify the actual physical unit, not its stock source')
        if self.weapon.location not in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED):
            raise ValueError('bound weapon requires actual held/carried custody before destruction')


@dataclass(frozen=True,slots=True)
class BoundSpellObjectDestructionPermission:
    id:str
    object_source:BoundSpellCarriedObjectSource|BoundSpellWeaponObjectSource
    gm_confirmation_id:str
    method:BoundSpellObjectDestructionMethod
    required_successes:int|None=None

    def __post_init__(self):
        _id(self.id);_id(self.gm_confirmation_id)
        if type(self.object_source) not in (BoundSpellCarriedObjectSource,BoundSpellWeaponObjectSource):
            raise TypeError('destruction permission requires its complete physical source')
        replace(self.object_source)
        if type(self.method) is not BoundSpellObjectDestructionMethod:
            raise TypeError('destruction permission requires its exact GM-selected method')
        if self.method is BoundSpellObjectDestructionMethod.OBVIOUS:
            if self.required_successes is not None:
                raise ValueError('obvious destruction has no invented Test target')
        elif type(self.required_successes) is not int or self.required_successes<1:
            raise ValueError('Brawn destruction requires its explicit positive GM success target')


@dataclass(frozen=True,slots=True)
class BoundSpellObjectDestructionRequest:
    id:str
    battle_id:str
    permission:BoundSpellObjectDestructionPermission
    inventory:CarriedInventoryState|WeaponInventoryState
    round_state:CombatRoundState
    slot_index:int
    actor_conditions:ConditionState
    spatial:SpatialBattleState
    test:TestRequest|None=None
    previous_attempts:tuple[BoundSpellObjectDestructionResult,...]=()

    def __post_init__(self):
        _validate_request(self)


@dataclass(frozen=True,slots=True)
class BoundSpellObjectDestructionResult:
    source:BoundSpellObjectDestructionRequest
    test_result:TestResult|None=None
    destroyed:bool=field(init=False)
    destroyed_object:TrappingSnapshot|WeaponUnitState|None=field(init=False)
    previous_inventory:CarriedInventoryState|WeaponInventoryState=field(init=False)
    inventory:CarriedInventoryState|WeaponInventoryState=field(init=False)
    action:ActionExecutionReceipt=field(init=False)
    round_state:CombatRoundState=field(init=False)
    exacting:ExactingTestContributionResult|None=field(init=False)
    progress:ExactingTestProgress|None=field(init=False)

    def __post_init__(self):
        _validate_request(self.source)
        for name,value in _derive(self.source,self.test_result).items():
            object.__setattr__(self,name,value)

    @property
    def request_id(self):return self.source.id+':result'

    @property
    def battle_id(self):return self.source.battle_id

    @property
    def reference(self):return self.source.permission.object_source.reference

    @property
    def actor_id(self):return self.source.round_state.active_turn.actor_id


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('bound-object evidence requires exact nonempty identifiers')


def _trapping(item):
    if type(item) is not TrappingSnapshot:
        raise TypeError('bound destruction requires the exact trapping snapshot')
    for value in (item.id,item.definition_id,item.owner_actor_id):_id(value)
    if type(item.is_valuable) is not bool:
        raise TypeError('trapping value retains its actual GM boolean assessment')
    replace(item)


def _same(first,second):
    if type(first) is not type(second):return False
    if first is second:return True
    if is_dataclass(first):return all(_same(getattr(first,f.name),getattr(second,f.name)) for f in fields(first))
    if type(first) is tuple:return len(first)==len(second) and all(_same(a,b) for a,b in zip(first,second))
    return first==second


def _attempt_ids(source):
    return (source.id,source.id+':action',source.id+':result',
        *((source.test.id,source.id+':contribution') if source.test is not None else ()))


def _same_permission_binding(first,second):
    """The GM method and physical origin stay fixed; current grip may change.

    Each attempt still validates its full current inventory. Actual intervening
    movements/Reload/charges must come from the native owner's journal, rather
    than freezing a mutable unit inside the identity of Exacting progress.
    """
    left,right=first.object_source,second.object_source
    if type(left) is not BoundSpellWeaponObjectSource or type(right) is not BoundSpellWeaponObjectSource:
        return _same(first,second)
    if (first.id!=second.id or first.gm_confirmation_id!=second.gm_confirmation_id
            or first.method is not second.method or first.required_successes!=second.required_successes
            or left.id!=right.id or not _same(left.reference,right.reference)
            or left.inventory_owner_actor_id!=right.inventory_owner_actor_id):
        return False
    return all(_same(getattr(left.weapon,name),getattr(right.weapon,name))
        for name in ('source','id','initial_actor_id','source_item_id','unit_index'))


def _validate_request(source,*,history=True):
    if type(source) is not BoundSpellObjectDestructionRequest:
        raise TypeError('object destruction requires its complete exact action/inventory source')
    _id(source.id);_id(source.battle_id)
    if type(source.permission) is not BoundSpellObjectDestructionPermission:
        raise TypeError('object destruction requires its explicit actual GM permission')
    replace(source.permission)
    physical=source.permission.object_source
    if type(physical) is BoundSpellCarriedObjectSource:
        if type(source.inventory) is not CarriedInventoryState or type(source.inventory.trappings) is not tuple:
            raise TypeError('object destruction requires the exact complete carried inventory')
        _id(source.inventory.owner_actor_id)
        for item in source.inventory.trappings:_trapping(item)
    elif type(source.inventory) is not WeaponInventoryState:
        raise TypeError('weapon destruction requires the exact complete weapon inventory')
    if not _same(source.inventory,replace(source.inventory)):
        raise ValueError('object destruction retains the complete canonical physical inventory')
    if type(source.round_state) is not CombatRoundState or type(source.spatial) is not SpatialBattleState:
        raise TypeError('object destruction requires its actual action clock and spatial snapshot')
    if (not _same(source.round_state,replace(source.round_state))
            or not _same(source.spatial,replace(source.spatial))
            or not _same(source.spatial.graph,replace(source.spatial.graph))):
        raise ValueError('object destruction retains canonical immutable clock and position snapshots')
    if source.spatial.round_number!=source.round_state.round_number:
        raise ValueError('object position and paid action must use the same actual combat round')
    for placement in source.spatial.placements:replace(placement)
    turn=source.round_state.active_turn
    if turn is None:raise ValueError('object destruction requires an active actor turn')
    if not _same(turn,replace(turn)):
        raise ValueError('object destruction changed the canonical active turn')
    actor=turn.actor_id
    if type(physical) is BoundSpellCarriedObjectSource:
        item=physical.trapping
        if actor!=source.inventory.owner_actor_id or actor!=item.owner_actor_id:
            raise ValueError('foreign carried/held objects require an actual custody transfer, not a GM access flag')
        if not _same(source.inventory.trapping(item.id),item):
            raise ValueError('the complete actual bound object is not in this actor\'s carried inventory')
    else:
        item=physical.weapon
        if actor!=physical.inventory_owner_actor_id:
            raise ValueError('weapon destruction requires the actual current inventory owner, not initial origin')
        actual=next((unit for unit in source.inventory.items if unit.id==item.id),None)
        if not _same(actual,item):
            raise ValueError('the complete actual bound weapon is not in this actor\'s weapon inventory')
    placement=source.spatial.placement_for(actor)
    participant=next(p for p in source.round_state.participants if p.entity_id==actor)
    if placement.side_id!=participant.side.value:
        raise ValueError('carried object position must follow its actual owner and current combat side')
    if type(source.actor_conditions) is not ConditionState:
        raise TypeError('object action requires the actual actor Conditions')
    if not _same(source.actor_conditions,replace(source.actor_conditions)):
        raise ValueError('object destruction retains immutable canonical actor Conditions')
    if source.actor_conditions.has(Condition.DEFENCELESS):raise ValueError('Defenceless actors cannot destroy an object')
    if type(source.slot_index) is not int or not 1<=source.slot_index<=len(turn.action_slots):
        raise ValueError('object destruction requires its reserved ordinary action slot')
    for slot in turn.action_slots:
        replace(slot);replace(slot.declaration)
    slot=turn.action_slots[source.slot_index-1]
    declaration=slot.declaration
    if (slot.grant not in (ActionSlotGrant.STANDARD,ActionSlotGrant.FATE) or slot.executed
            or any(not earlier.executed for earlier in turn.action_slots[:source.slot_index-1])):
        raise ValueError('object destruction must consume one unused ordinary action without skipping another')
    if (declaration.kind is not CombatActionKind.IMPROVISE
            or declaration.improvise_kind is not source.permission.method.improvise_kind
            or declaration.improvise_approach_id!=BOUND_OBJECT_DESTRUCTION_RULE_ID
            or declaration.improvise_produces_attack):
        raise ValueError('object destruction requires its actual paid non-Attack item/Skill Improvise')
    if source.permission.method is BoundSpellObjectDestructionMethod.OBVIOUS:
        if source.test is not None:raise ValueError('obvious physical destruction does not invent a Test')
    else:
        if type(source.test) is not TestRequest:raise TypeError('Brawn destruction requires its real prepared Test')
        replace(source.test)
    if type(source.previous_attempts) is not tuple:raise TypeError('object history retains an exact ordered tuple')
    if len(set(_attempt_ids(source)))!=len(_attempt_ids(source)):
        raise ValueError('object action and Test identifiers must be distinct')
    if not history:return
    identifiers=set(_attempt_ids(source))
    slots={(actor,source.round_state.round_number,source.slot_index)}
    for index,previous in enumerate(source.previous_attempts):
        if type(previous) is not BoundSpellObjectDestructionResult:
            raise TypeError('object progress requires complete prior destruction attempts')
        old=previous.source
        _validate_request(old,history=False)
        if (not _same(old.previous_attempts,source.previous_attempts[:index])
                or old.battle_id!=source.battle_id or not _same_permission_binding(old.permission,source.permission)):
            raise ValueError('object history changed its complete prefix, battle or physical permission/source')
        canonical=_derive(old,previous.test_result)
        if any(not _same(getattr(previous,name),value) for name,value in canonical.items()):
            raise ValueError('object history contains a forged destruction/action/inventory result')
        if previous.destroyed:raise ValueError('an already destroyed object cannot receive more actions')
        if (old.round_state.round_number>source.round_state.round_number
                or index and old.round_state.round_number<source.previous_attempts[index-1].source.round_state.round_number):
            raise ValueError('object destruction history contains future or nonchronological actions')
        if old.round_state.round_number==source.round_state.round_number:
            if old.slot_index>=source.slot_index or not _same(turn.action_slots[old.slot_index-1].execution,previous.action):
                raise ValueError('object progress lost its actual earlier paid action in this turn')
        used_ids=set(_attempt_ids(old))
        used_slot=(old.round_state.active_turn.actor_id,old.round_state.round_number,old.slot_index)
        if identifiers.intersection(used_ids) or used_slot in slots:
            raise ValueError('object action, Test or ordinary slot was already consumed')
        identifiers.update(used_ids);slots.add(used_slot)


def _derive(source,test):
    from towr.domain.exacting_test_models import ExactingTestContributionRequest
    from towr.domain.talent_test_source import validate_completed_talent_test
    from towr.domain.honour_bound_models import validate_honour_bound_test_source
    from towr.rules.exacting_test_resolution import complete_exacting_test_contribution
    method=source.permission.method
    progress=exacting=None
    if method is BoundSpellObjectDestructionMethod.OBVIOUS:
        if test is not None:raise ValueError('obvious destruction cannot retain unrelated dice')
        destroyed=True
    else:
        if type(test) is not TestResult:raise TypeError('Brawn destruction requires its actual completed Test')
        validate_completed_talent_test(source.test,test)
        validate_honour_bound_test_source(source.test,test,actor_id=source.round_state.active_turn.actor_id)
        if method is BoundSpellObjectDestructionMethod.EXACTING_BRAWN:
            progress=(source.previous_attempts[-1].progress if source.previous_attempts else
                ExactingTestProgress(source.battle_id+':'+source.permission.id+':destruction-progress',
                    source.permission.required_successes))
            exacting=complete_exacting_test_contribution(ExactingTestContributionRequest(
                source.id+':contribution',progress,source.round_state.active_turn.actor_id,source.test),test)
            progress=exacting.progress
            destroyed=progress.completed
        else:
            destroyed=test.effective_successes>=source.permission.required_successes
    turn=source.round_state.active_turn
    slot=turn.action_slots[source.slot_index-1]
    action=ActionExecutionReceipt(source.id+':action',BOUND_OBJECT_DESTRUCTION_RULE_ID,source.id,
        source.id+':result',turn.actor_id,source.round_state.round_number,slot.index,slot.declaration)
    updated=replace(source.round_state,active_turn=replace(turn,action_slots=tuple(
        replace(item,execution=action) if item.index==source.slot_index else item for item in turn.action_slots)))
    physical=source.permission.object_source
    item=physical.trapping if type(physical) is BoundSpellCarriedObjectSource else physical.weapon
    inventory=source.inventory
    if destroyed:
        if type(physical) is BoundSpellCarriedObjectSource:
            inventory=CarriedInventoryState(inventory.owner_actor_id,tuple(
                trapping for trapping in inventory.trappings if trapping.id!=item.id))
        else:
            inventory=inventory.with_item(replace(item,location=WeaponItemLocation.SPENT,grip=None))
            if inventory.active_item_id==item.id:
                inventory=replace(inventory,active_item_id=None)
    return dict(destroyed=destroyed,destroyed_object=item if destroyed else None,
        previous_inventory=source.inventory,inventory=inventory,action=action,round_state=updated,
        exacting=exacting,progress=progress)
