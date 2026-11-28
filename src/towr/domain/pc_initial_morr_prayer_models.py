"""Source-bound first Prayer kernel, PG1.4 VII138/145, accepted C36–C38.

This bounded component witnesses TurnStart, reservation and a paid Prayer from
the exact zero-action native view. It does not start the whole scenario, choose
tactics, grant Fate or admit unfinished Faith to the public combat runner.
The closed native Faith journal can retain this result and explicit GM/contact
observations. Later physical combat and full Faith admission remain separate.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import TYPE_CHECKING

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_morr_contact_models import MorrContactSnapshot,MorrContactLedger
from towr.domain.faith_morr_death_models import MorrMortalityLedger
from towr.domain.faith_prayer_models import PrayerInstance
from towr.domain.faith_prayer_action_models import (
    FaithPrayerActionRequest,FaithPrayerActionResult,faith_prayer_declaration,execute_faith_prayer,
)
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_inventory
from towr.domain.pc_faith_models import actor_faith
from towr.domain.pc_hand_use_models import pc_actor_usable_hands,pc_injury_after_hand_use
from towr.domain.pc_tool_models import actor_tools
from towr.domain.turn_models import (
    CombatTurnStartResult,CombatTurnStartRequest,CombatActionSlotResult,CombatActionSlotRequest,
    CombatActionKind,ActionSlotGrant,
)
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True,slots=True)
class PcInitialMorrPrayerRequest:
    id:str
    source:PcMeleeState
    actor_id:str
    target_id:str

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import (
            PcMeleeState,prepare_pc_melee_state,pc_melee_next_actor,pc_melee_action_id,validate_pc_melee_source_types,
        )
        for value in (self.id,self.actor_id,self.target_id):
            if type(value) is not str or not value.strip():
                raise TypeError('initial native Prayer requires exact nonempty source identifiers')
        if type(self.source) is not PcMeleeState:
            raise TypeError('initial Prayer requires its complete native prepared source')
        initial=prepare_pc_melee_state(self.source.source)
        if self.source!=initial:
            raise ValueError('initial Prayer requires the exact zero-action source view, not a rebased battle')
        validate_pc_melee_source_types(self.source,initial)
        if pc_melee_next_actor(self.source)!=self.actor_id:
            raise ValueError('initial Prayer must preserve the actual next actor and side priority')
        if self.id!=pc_melee_action_id(self.source,self.actor_id)+':faith-prayer':
            raise ValueError('initial Prayer must retain its actual native action identity')
        owner=actor_faith(self.source,self.actor_id)
        if owner is None:raise ValueError('a GM fact cannot replace an actual acquired Faith owner')
        if self.source.battlefield is None:
            raise ValueError('Morr contact requires the actual battlefield, not a legacy Close assertion')
        if owner.initial_consciousness is None:
            raise ValueError('Morr Prayer requires its explicit current GM consciousness fact')
        pc_actor_injury(self.source,self.target_id)


def _values(request):
    from dataclasses import replace
    if type(request) is not PcInitialMorrPrayerRequest:
        raise TypeError('initial native Prayer requires its exact complete request')
    replace(request)
    state=request.source;actor=request.actor_id;target=request.target_id
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    action_id=pc_melee_action_id(state,actor)
    owner=actor_faith(state,actor);observance=owner.observance
    start=start_combat_turn(CombatTurnStartRequest(action_id+':start',state.round_state,actor))
    slot=reserve_combat_action_slot(CombatActionSlotRequest(action_id+':reserve',start.state,actor,
        faith_prayer_declaration(PrayerId.STAY_MORRS_HAND),ActionSlotGrant.STANDARD))
    # The paid Prayer itself places the free hands on the chosen target. This
    # is its prepared action source, not an assertion of earlier free contact.
    contact=MorrContactSnapshot(request.id+':contact',actor,target,state.battlefield,
        pc_actor_inventory(state,actor),actor_tools(state,actor),pc_actor_usable_hands(state,actor),
        owner.initial_consciousness.conscious,owner.initial_consciousness.id,True,request.id,observance)
    activation=PrayerInstance(request.id+':instance',actor,state.source.id,PrayerId.STAY_MORRS_HAND,
        (target,),state.round_state.round_number,start.request_id,source=observance.miracles.access,
        activation_action_id=request.id)
    paid=execute_faith_prayer(FaithPrayerActionRequest(request.id,observance,slot.state,start,
        pc_actor_injury(state,actor).conditions,slot.slot.index,activation,(),morr_contact=contact))
    injury=pc_injury_after_hand_use(state,actor,CombatActionKind.IMPROVISE,(WeaponGrip.LEFT,WeaponGrip.RIGHT))
    context=state.source.battlefield.faith_context
    terminal=() if context is None else tuple(fact for fact in context.terminal_wounds if fact.target_id==target)
    protection=MorrMortalityLedger(target,state.source.id,pc_actor_injury(state,target),paid,
        MorrContactLedger(activation,contact),terminal_wound_facts=terminal)
    return start,slot,paid,injury,protection


@dataclass(frozen=True,slots=True)
class PcInitialMorrPrayerResult:
    source_request:PcInitialMorrPrayerRequest
    turn_start:CombatTurnStartResult
    reservation:CombatActionSlotResult
    prayer:FaithPrayerActionResult
    actor_injury:CharacterInjuryState|ProfileInjuryState
    protection:MorrMortalityLedger

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        actual=(self.turn_start,self.reservation,self.prayer,self.actor_injury,self.protection)
        expected=_values(self.source_request)
        if actual!=expected:
            raise ValueError('initial native Prayer changed its real source, action, hands, GM facts or protection')
        validate_pc_melee_source_types(actual,expected)


def execute_initial_pc_morr_prayer(request:PcInitialMorrPrayerRequest)->PcInitialMorrPrayerResult:
    return PcInitialMorrPrayerResult(request,*_values(request))


def build_initial_pc_morr_prayer(source:PcMeleeState,actor_id:str,target_id:str)->PcInitialMorrPrayerRequest:
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return PcInitialMorrPrayerRequest(pc_melee_action_id(source,actor_id)+':faith-prayer',source,actor_id,target_id)
