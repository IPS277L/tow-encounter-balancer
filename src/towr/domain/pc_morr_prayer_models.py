"""A paid Morr Prayer at an actual native prefix, PG1.4 VII138/145.

This component prepares/executes one available action. The native mortality
owner adds its contact to the patient's body and reconciles other contacts;
this result neither fabricates an after-frame nor opens whole Faith admission.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_morr_contact_models import MorrContactSnapshot,MorrContactLedger
from towr.domain.faith_prayer_action_models import FaithPrayerActionResult
from towr.domain.fate_models import FateSecondActionSpendResult,FateSessionState
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_inventory,pc_actor_character_body
from towr.domain.pc_faith_models import actor_faith
from towr.domain.pc_hand_use_models import pc_actor_usable_hands,pc_injury_after_hand_use
from towr.domain.pc_terminal_body_models import terminal_body_allows_actions
from towr.domain.pc_tool_models import actor_tools
from towr.domain.turn_models import (
    CombatTurnStartResult,CombatActionSlotResult,
)

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('native Morr Prayer requires exact nonempty identifiers')


def pc_morr_prayer_id(source,actor_id):
    """The ordinary action/slot identity, also used to bind an actual Fate spend."""
    from towr.domain.pc_prayer_action_models import pc_prayer_action_id
    return pc_prayer_action_id(source,actor_id)


def _paid_prayers(history):
    return tuple(prayer.source_request.activation for proof in history
        if (prayer:=_historical_prayer(proof)) is not None)


def _historical_prayer(proof):
    from towr.domain.pc_initial_morr_prayer_models import PcInitialMorrPrayerResult
    if type(proof) in (PcInitialMorrPrayerResult,PcMorrPrayerResult):return proof.prayer
    # Concrete effect proofs retain the generic payment. A bare generic
    # payment is deliberately not admitted as a native world-effect step.
    try:
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    except ModuleNotFoundError as error:
        if error.name!='towr.domain.pc_prayer_effect_models':raise
        return None
    if type(proof) is PcPrayerEffectProof:return proof.action.prayer
    return None


def _actual_turn_start(source,actor):
    from towr.domain.pc_turn_start_models import pc_turn_start_evidence
    turn=source.round_state.active_turn
    if turn is None or turn.actor_id!=actor:
        raise ValueError('Morr Prayer must retain its actual active owner turn')
    for proof in reversed(source.history):
        original=pc_turn_start_evidence(proof)
        if (original is not None and original.turn.actor_id==actor
                and original.state.round_number==source.round_state.round_number):
            return original
    raise ValueError('Morr Prayer needs its actual historical TurnStart, not a synthesized active turn')


@dataclass(frozen=True,slots=True)
class PcMorrPrayerRequest:
    id:str
    source:PcMeleeState
    actor_id:str
    target_id:str
    second_action:FateSecondActionSpendResult|None=field(default=None,kw_only=True)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import (
            PcMeleeState,validate_pc_melee_state_source,pc_melee_next_actor,_ready,
        )
        for value in (self.id,self.actor_id,self.target_id):_id(value)
        if type(self.source) is not PcMeleeState:
            raise TypeError('Morr Prayer retains its exact complete actual native before-frame')
        validate_pc_melee_state_source(self.source)
        _ready(self.source)
        turn=self.source.round_state.active_turn
        if turn is None:
            if pc_melee_next_actor(self.source)!=self.actor_id:
                raise ValueError('Morr Prayer cannot replace the actual next actor and side priority')
        elif turn.actor_id!=self.actor_id or any(not slot.closed for slot in turn.action_slots):
            raise ValueError('Morr Prayer requires its own turn and no unfinished reserved action')
        if self.id!=pc_morr_prayer_id(self.source,self.actor_id):
            raise ValueError('Morr Prayer changed its actual action/slot identity')
        if self.source.battlefield is None:
            raise ValueError('Morr Prayer requires its actual battlefield and physical contact')
        owner=actor_faith(self.source,self.actor_id)
        if owner is None or owner.current_consciousness is None or not owner.current_consciousness.conscious:
            raise ValueError('Morr Prayer requires actual acquired Faith and current explicit consciousness')
        injury=pc_actor_injury(self.source,self.actor_id)
        if type(injury) is ProfileInjuryState and injury.defeated:
            ledger=next((row for row in self.source.morr_protections if row.target_id==self.actor_id),None)
            from towr.domain.pc_npc_distraction_models import _confirmed_death_source
            if (ledger is not None and ledger.dead or ledger is None
                    and _confirmed_death_source(self.source.history,self.actor_id) is not None):
                raise ValueError('a confirmed dead priest cannot pay a new Prayer')
        from towr.domain.pc_miracle_life_models import returned_body_allows_actions
        if not returned_body_allows_actions(self.source,self.actor_id):
            raise ValueError('the current terminal body prohibits a voluntary Prayer')
        pc_actor_injury(self.source,self.target_id)
        from towr.domain.pc_morr_hand_models import pc_morr_hand_intent
        prepared=pc_morr_hand_intent(self.source,self.actor_id)
        if prepared is not None and prepared.target_id!=self.target_id:
            raise ValueError('Morr payment must preserve its actual prepared patient')
        if self.second_action is not None:
            if type(self.second_action) is not FateSecondActionSpendResult:
                raise TypeError('Morr second action retains its exact complete Fate spend')
            if self.actor_id not in self.source.source.pc_activation_order:
                raise ValueError('NPC Prayer cannot acquire or borrow PC Fate')
            if turn is None or len(turn.action_slots)!=1:
                raise ValueError('Fate Prayer must follow the actual first executed action')


def _values(request):
    from towr.domain.pc_prayer_action_models import PcPrayerActionRequest,_pc_prayer_values
    if type(request) is not PcMorrPrayerRequest:
        raise TypeError('native Morr Prayer requires its exact complete request')
    replace(request)
    state=request.source;actor=request.actor_id
    owner=actor_faith(state,actor)
    # Preserve the old API's real paid action preparation: this Prayer puts
    # both actual free hands on its chosen target. Generic callers must pass
    # their own canonical current snapshot rather than acquire one for free.
    contact=MorrContactSnapshot(request.id+':contact',actor,request.target_id,state.battlefield,
        pc_actor_inventory(state,actor),actor_tools(state,actor),pc_actor_usable_hands(state,actor),
        owner.current_consciousness.conscious,owner.current_consciousness.id,True,request.id,owner.observance)
    prepared=PcPrayerActionRequest(request.id,state,actor,PrayerId.STAY_MORRS_HAND,(request.target_id,),
        second_action=request.second_action,morr_contact=contact)
    return _pc_prayer_values(prepared)


@dataclass(frozen=True,slots=True)
class PcMorrPrayerResult:
    source_request:PcMorrPrayerRequest
    turn_start:CombatTurnStartResult|None
    reservation:CombatActionSlotResult
    prayer:FaithPrayerActionResult
    contact:MorrContactLedger
    actor_injury:CharacterInjuryState|ProfileInjuryState
    actor_fate:FateSessionState|None

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        actual=(self.turn_start,self.reservation,self.prayer,self.contact,self.actor_injury,self.actor_fate)
        canonical=_values(self.source_request)
        if actual!=canonical:
            raise ValueError('Morr Prayer changed its actual action, contact, hands or resource source')
        validate_pc_melee_source_types(actual,canonical)

    @property
    def id(self):return self.source_request.id


def build_pc_morr_prayer(source:PcMeleeState,actor_id:str,target_id:str,*,
        second_action:FateSecondActionSpendResult|None=None)->PcMorrPrayerRequest:
    return PcMorrPrayerRequest(pc_morr_prayer_id(source,actor_id),source,actor_id,target_id,second_action=second_action)


def execute_pc_morr_prayer(request:PcMorrPrayerRequest)->PcMorrPrayerResult:
    return PcMorrPrayerResult(request,*_values(request))
