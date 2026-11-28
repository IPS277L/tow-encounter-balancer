"""Paid ongoing Prayer activation, PG1.4 VII138/140–141/148–149.

This owner executes the already reserved action for prepared ongoing Prayers. It
does not grant slots, infer scene eligibility, spend Fate or open full Faith
admission. The native scene owner still proves the actual selected target,
range, current held item and observance prefix.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.faith_morr_contact_models import MorrContactSnapshot

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_catalog import PrayerId,prayer_definition
from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_prayer_models import PrayerInstance,_instances
from towr.domain.turn_models import (
    ActionExecutionReceipt,ActionSlotGrant,CombatActionDeclaration,CombatActionKind,
    CombatActionSlot,CombatRoundState,CombatSide,CombatTurnParticipant,
    CombatTurnState,CombatTurnStartResult,CombatTurnStartRequest,ImproviseKind,
)
from towr.rules.turn_resolution import start_combat_turn


FAITH_PRAYER_ACTION_RULE_ID='RULE-FAITH-003:prayer-action'
_PRAYERS=frozenset((PrayerId.WINTERS_BITE,PrayerId.SHIELD_OF_MYRMIDIA,
    PrayerId.STAGS_LEAP,PrayerId.MARTYR,PrayerId.STAY_MORRS_HAND))


def _id(value,label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


def faith_prayer_declaration(prayer_id:PrayerId)->CombatActionDeclaration:
    if type(prayer_id) is not PrayerId:
        raise TypeError('Prayer declaration requires its exact typed Prayer')
    if prayer_id not in _PRAYERS:
        raise ValueError('this paid Prayer owner is not connected to the chosen Prayer')
    return CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=ImproviseKind.ABILITY,
        improvise_approach_id=prayer_definition(prayer_id).rule_id)


def _clock(clock):
    if type(clock) is not CombatRoundState or type(clock.round_number) is not int:
        raise TypeError('Prayer requires its exact actual round source')
    if type(clock.active_turn) is not CombatTurnState:
        raise ValueError('Prayer requires an actual active turn')
    turn=clock.active_turn
    if type(turn.side) is not CombatSide or type(turn.action_slots) is not tuple:
        raise TypeError('Prayer retains its exact typed side and immutable slots')
    for name in ('participants','side_order','completed_turn_entity_ids','excluded_turn_entity_ids'):
        if type(getattr(clock,name)) is not tuple:
            raise TypeError('Prayer retains immutable round histories')
    for participant in clock.participants:
        if type(participant) is not CombatTurnParticipant or type(participant.side) is not CombatSide:
            raise TypeError('Prayer retains exact actual turn participants')
        replace(participant)
    if any(type(side) is not CombatSide for side in clock.side_order):
        raise TypeError('Prayer retains exact acting sides')
    for slot in turn.action_slots:
        if type(slot) is not CombatActionSlot or type(slot.index) is not int or type(slot.grant) is not ActionSlotGrant:
            raise TypeError('Prayer retains exact actual action slots')
        if type(slot.declaration) is not CombatActionDeclaration:
            raise TypeError('Prayer retains exact action declarations')
        replace(slot.declaration)
        if slot.execution is not None:
            if type(slot.execution) is not ActionExecutionReceipt:
                raise TypeError('Prayer retains exact executed-slot receipts')
            replace(slot.execution.declaration)
            replace(slot.execution)
        if replace(slot)!=slot:
            raise ValueError('Prayer slot changed its canonical source')
    if replace(turn)!=turn or replace(clock)!=clock:
        raise ValueError('Prayer round changed its canonical source')


@dataclass(frozen=True,slots=True)
class FaithPrayerActionRequest:
    id:str
    observance:FaithObservanceLedger
    round_state:CombatRoundState
    turn_start:CombatTurnStartResult
    actor_conditions:ConditionState
    slot_index:int
    activation:PrayerInstance
    previous_prayers:tuple[PrayerInstance,...]
    morr_contact:MorrContactSnapshot|None=field(default=None,kw_only=True)

    def __post_init__(self):
        _id(self.id,'Prayer action')
        if type(self.observance) is not FaithObservanceLedger:
            raise TypeError('Prayer requires its actual current Faith ledger')
        if replace(self.observance)!=self.observance:
            raise ValueError('Prayer Faith ledger differs from its actual receipt prefix')
        if not self.observance.benefits_active:
            raise ValueError('suspended or permanently lost Faith cannot perform a Prayer')
        _clock(self.round_state)
        actor=self.observance.source.actor_id
        if self.round_state.active_turn.actor_id!=actor:
            raise ValueError('Prayer must use its actual owner\'s turn')
        if type(self.turn_start) is not CombatTurnStartResult:
            raise TypeError('Prayer requires its exact actual TurnStart receipt')
        _id(self.turn_start.request_id,'Prayer TurnStart')
        _clock(self.turn_start.state)
        if type(self.turn_start.applied_rule_ids) is not tuple:
            raise TypeError('Prayer retains exact immutable TurnStart rules')
        if (type(self.turn_start.turn) is not CombatTurnState or self.turn_start.turn.action_slots
                or self.turn_start.turn!=self.turn_start.state.active_turn):
            raise ValueError('Prayer requires the original action-free TurnStart')
        canonical_start=start_combat_turn(CombatTurnStartRequest(self.turn_start.request_id,
            replace(self.turn_start.state,active_turn=None),actor))
        initial_excluded=self.turn_start.state.excluded_turn_entity_ids
        # Earlier actions can defeat another participant before a paid second
        # Prayer. The native owner proves those ACKs; this action retains the
        # current canonical clock and must never roll exclusions backwards.
        if (canonical_start!=self.turn_start
                or self.round_state.excluded_turn_entity_ids[:len(initial_excluded)]!=initial_excluded
                or replace(self.round_state,active_turn=self.turn_start.turn,
                    excluded_turn_entity_ids=initial_excluded)!=self.turn_start.state):
            raise ValueError('Prayer TurnStart does not match the actual current round and actor')
        if type(self.actor_conditions) is not ConditionState or type(self.actor_conditions.conditions) is not frozenset:
            raise TypeError('Prayer requires exact actual immutable Conditions')
        if any(type(condition) is not Condition for condition in self.actor_conditions.conditions):
            raise TypeError('Prayer retains exact typed Conditions')
        replace(self.actor_conditions)
        if any(self.actor_conditions.has(condition) for condition in (Condition.DEFENCELESS,Condition.BROKEN)):
            raise ValueError('Defenceless or compulsory fleeing cannot perform an ordinary Prayer')
        if type(self.activation) is not PrayerInstance:
            raise TypeError('Prayer action requires its exact prepared activation')
        replace(self.activation)
        if (self.activation.actor_id!=actor or self.activation.battle_id!=self.observance.source.battle_id
                or self.activation.source!=self.observance.miracles.access
                or self.activation.activation_round!=self.round_state.round_number
                or self.activation.activation_turn_id!=self.turn_start.request_id
                or self.activation.activation_action_id!=self.id):
            raise ValueError('Prayer activation replaced its actual owner, battle, current access or action source')
        declaration=faith_prayer_declaration(self.activation.prayer_id)
        if type(self.slot_index) is not int:
            raise TypeError('Prayer slot index requires an exact integer')
        slots=self.round_state.active_turn.action_slots
        if self.slot_index not in (1,2) or self.slot_index>len(slots):
            raise ValueError('Prayer must execute its actual reserved action slot')
        slot=slots[self.slot_index-1]
        if (slot.declaration!=declaration or slot.grant not in (ActionSlotGrant.STANDARD,ActionSlotGrant.FATE)
                or slot.executed or any(not previous.executed for previous in slots[:self.slot_index-1])):
            raise ValueError('Prayer must execute its declared unused ordinary action in order')
        if self.activation.prayer_id is PrayerId.STAY_MORRS_HAND:
            from towr.domain.faith_morr_contact_models import MorrContactSnapshot
            if type(self.morr_contact) is not MorrContactSnapshot:
                raise TypeError('Stay Morr\u2019s Hand requires its complete physical contact preparation')
            contact=self.morr_contact
            if replace(contact)!=contact:raise ValueError('Morr contact differs from its canonical preparation')
            if (contact.observance!=self.observance or contact.actor_id!=actor
                    or self.activation.target_ids!=(contact.target_id,)
                    or contact.contact_source_id!=self.id
                    or contact.battlefield.spatial.round_number!=self.round_state.round_number):
                raise ValueError('Morr contact must retain this exact Prayer owner, target, action and current round')
            if not contact.protection_active:
                raise ValueError('Morr Prayer requires actual conscious contact with two free usable hands')
        elif self.morr_contact is not None:
            raise ValueError('this Prayer cannot borrow an unrelated Morr contact source')
        _instances(self.previous_prayers)
        for previous in self.previous_prayers:
            if previous.battle_id!=self.activation.battle_id or previous.activation_round>self.activation.activation_round:
                raise ValueError('Prayer bank cannot borrow another battle or a future activation')
            if previous.actor_id==actor and previous.activation_round==self.activation.activation_round:
                if previous.activation_turn_id!=self.turn_start.request_id:
                    raise ValueError('own current-round Prayer must retain this actual TurnStart')
                if not any(value.execution is not None
                        and value.execution.executor_rule_id==FAITH_PRAYER_ACTION_RULE_ID
                        and value.execution.source_request_id==previous.activation_action_id
                        and value.execution.declaration==faith_prayer_declaration(previous.prayer_id)
                        for value in slots[:self.slot_index-1]):
                    raise ValueError('own earlier Prayer must precede this action in the actual executed slots')
        _instances((*self.previous_prayers,self.activation))


def _values(request):
    if type(request) is not FaithPrayerActionRequest:
        raise TypeError('Prayer execution requires its exact complete request')
    replace(request)
    turn=request.round_state.active_turn
    slot=turn.action_slots[request.slot_index-1]
    execution=ActionExecutionReceipt(request.id,FAITH_PRAYER_ACTION_RULE_ID,request.id,request.id,
        request.activation.actor_id,request.round_state.round_number,request.slot_index,slot.declaration)
    executed=replace(slot,execution=execution)
    slots=tuple(executed if value.index==request.slot_index else value for value in turn.action_slots)
    clock=replace(request.round_state,active_turn=replace(turn,action_slots=slots))
    return clock,executed,(*request.previous_prayers,request.activation),request.observance


@dataclass(frozen=True,slots=True)
class FaithPrayerActionResult:
    source_request:FaithPrayerActionRequest
    round_state:CombatRoundState
    slot:CombatActionSlot
    prayers:tuple[PrayerInstance,...]
    observance:FaithObservanceLedger
    applied_rule_ids:tuple[str,...]

    def __post_init__(self):
        expected=_values(self.source_request)
        _clock(self.round_state)
        _instances(self.prayers)
        if type(self.slot) is not CombatActionSlot or type(self.observance) is not FaithObservanceLedger:
            raise TypeError('Prayer result retains its exact slot and unchanged Faith ledger')
        if (type(self.applied_rule_ids) is not tuple
                or self.applied_rule_ids!=(FAITH_PRAYER_ACTION_RULE_ID,
                    prayer_definition(self.source_request.activation.prayer_id).rule_id)
                or (self.round_state,self.slot,self.prayers,self.observance)!=expected):
            raise ValueError('Prayer result replaced its paid action, activation or current Faith source')


def execute_faith_prayer(request:FaithPrayerActionRequest)->FaithPrayerActionResult:
    """No RNG/Test: execute precisely the prepared already-paid action."""
    values=_values(request)
    return FaithPrayerActionResult(request,*values,(FAITH_PRAYER_ACTION_RULE_ID,
        prayer_definition(request.activation.prayer_id).rule_id))
