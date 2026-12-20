"""Actual native Prayer payment and body prices, PG1.4 VII138–149.

This is shared action preparation, not a world-effect receipt or whole Faith
admission. The concrete native effect proof must retain this complete result
and execute its particular targets, Tests, consequences and duration.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_catalog import PrayerId,PrayerEffect,prayer_definition
from towr.domain.faith_morr_contact_models import MorrContactSnapshot,MorrContactLedger
from towr.domain.faith_prayer_action_models import FaithPrayerActionRequest,FaithPrayerActionResult,faith_prayer_declaration,execute_faith_prayer
from towr.domain.faith_prayer_models import PrayerInstance
from towr.domain.faith_prayer_test_models import PrayerTestRequest
from towr.domain.fate_models import FateSecondActionSpendResult,FateSessionState
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_inventory,pc_actor_character_body
from towr.domain.pc_faith_models import actor_faith
from towr.domain.pc_hand_use_models import pc_actor_usable_hands,pc_injury_after_hand_use
from towr.domain.pc_terminal_body_models import terminal_body_allows_actions
from towr.domain.pc_tool_models import actor_tools
from towr.domain.turn_models import (CombatTurnStartResult,CombatTurnStartRequest,CombatActionSlotResult,
    CombatActionSlotRequest,CombatActionKind,ActionSlotGrant)
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.domain.weapon_use_models import build_weapon_use
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def _id(value):
    if type(value) is not str or not value.strip():raise TypeError('native Prayer requires exact nonempty identifiers')


def pc_prayer_action_id(source,actor_id):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    turn=source.round_state.active_turn
    slot=1 if turn is None else len(turn.action_slots)+1
    return pc_melee_action_id(source,actor_id)+('' if slot==1 else ':action'+str(slot))+':faith-prayer'


def _validate_native_prayer_source(identifier,state,actor,second_action,*,morr=False):
    from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source,pc_melee_next_actor,_ready
    _id(identifier);_id(actor)
    if type(state) is not PcMeleeState:raise TypeError('Prayer retains its exact complete actual native before-frame')
    validate_pc_melee_state_source(state)
    _ready(state)
    turn=state.round_state.active_turn
    if turn is None:
        if pc_melee_next_actor(state)!=actor:raise ValueError('Prayer cannot replace the actual next actor and side priority')
    elif turn.actor_id!=actor or any(not slot.closed for slot in turn.action_slots):
        raise ValueError('Prayer requires its own turn and no unfinished reserved action')
    if identifier!=pc_prayer_action_id(state,actor):raise ValueError('Prayer changed its actual action/slot identity')
    if state.battlefield is None:raise ValueError('Prayer requires its actual battlefield')
    owner=actor_faith(state,actor)
    if owner is None:raise ValueError('Prayer requires actual acquired Faith, not an unproved GM entitlement')
    conscious=owner.current_consciousness
    if (morr and conscious is None) or conscious is not None and not conscious.conscious:
        raise ValueError('Morr Prayer requires actual acquired Faith and current explicit consciousness' if morr
            else 'current actual unconsciousness prohibits a voluntary Prayer')
    injury=pc_actor_injury(state,actor)
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
    if actor in pc_justice_defeated_actor_ids(state):
        raise ValueError('Sword of Justice battle defeat prohibits a voluntary Prayer')
    from towr.domain.condition_models import Condition
    if injury.conditions.has(Condition.DEFENCELESS):
        raise ValueError('Defenceless prohibits a voluntary Prayer irrespective of actual consciousness')
    if type(injury) is ProfileInjuryState and injury.defeated:
        ledger=next((row for row in state.morr_protections if row.target_id==actor),None)
        from towr.domain.pc_npc_distraction_models import _confirmed_death_source
        if (ledger is not None and ledger.dead or ledger is None
                and _confirmed_death_source(state.history,actor) is not None):
            raise ValueError('a confirmed dead priest cannot pay a new Prayer')
        from towr.domain.pc_morr_observation_models import pc_npc_knockout_source
        knockout=pc_npc_knockout_source(state.history,actor)
        if knockout is not None and (not owner.consciousness_observations
                or owner.consciousness_observations[-1].after_step_count<=knockout[0]):
            raise ValueError('an actual knocked-out priest cannot perform a voluntary Prayer')
    from towr.domain.pc_miracle_life_models import returned_body_allows_actions
    if not returned_body_allows_actions(state,actor):
        raise ValueError('the current terminal body prohibits a voluntary Prayer')
    if second_action is not None:
        if type(second_action) is not FateSecondActionSpendResult:
            raise TypeError('Prayer second action retains its exact complete Fate spend')
        if actor not in state.source.pc_activation_order:raise ValueError('NPC Prayer cannot acquire or borrow PC Fate')
        if turn is None or len(turn.action_slots)!=1:raise ValueError('Fate Prayer must follow the actual first executed action')
    return owner


@dataclass(frozen=True,slots=True)
class PcPrayerActionRequest:
    id:str
    source:PcMeleeState
    actor_id:str
    prayer_id:PrayerId
    target_ids:tuple[str,...]
    second_action:FateSecondActionSpendResult|None=field(default=None,kw_only=True)
    morr_contact:MorrContactSnapshot|None=field(default=None,kw_only=True)
    touch_hand:WeaponGrip|None=field(default=None,kw_only=True)
    ailment_ids:tuple[str,...]|None=field(default=None,kw_only=True)
    bitter_treatment_id:str|None=field(default=None,kw_only=True)

    def __post_init__(self):
        faith_prayer_declaration(self.prayer_id)
        morr=self.prayer_id is PrayerId.STAY_MORRS_HAND
        owner=_validate_native_prayer_source(self.id,self.source,self.actor_id,self.second_action,morr=morr)
        from towr.domain.pc_pit_of_despair_models import pit_allows_prayer
        if not pit_allows_prayer(self.source,self.actor_id,self.prayer_id):
            raise ValueError('burial prevents using hands for this Prayer')
        if type(self.target_ids) is not tuple or not self.target_ids:
            raise TypeError('native Prayer retains exact nonempty immutable target IDs')
        for target in self.target_ids:_id(target)
        if len(set(self.target_ids))!=len(self.target_ids):raise ValueError('native Prayer targets cannot repeat')
        from towr.domain.pc_platter_models import platter_prevents_violence
        if self.prayer_id in (PrayerId.LAST_RITES,PrayerId.DROWNED_MANS_FACE) and any(
                platter_prevents_violence(self.source,self.actor_id,target) for target in self.target_ids):
            raise ValueError('Platter of Peace prevents hostile Prayer against another diner')
        if self.prayer_id not in owner.observance.miracles.access.prayers:
            raise ValueError('the actual Faith acquisitions do not grant this Prayer')
        if morr:
            from towr.domain.pc_morr_hand_models import pc_morr_hand_intent
            prepared=pc_morr_hand_intent(self.source,self.actor_id)
            if prepared is not None and self.target_ids!=(prepared.target_id,):
                raise ValueError('Morr payment must preserve its actual prepared patient')
            if type(self.morr_contact) is not MorrContactSnapshot:
                raise TypeError('generic Morr payment requires its actual supplied physical contact source')
            contact=self.morr_contact
            if replace(contact)!=contact:raise ValueError('native Morr contact changed its canonical physical source')
            from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
            actual=(contact.actor_id,contact.target_id,contact.battlefield,contact.inventory,contact.tools,
                contact.usable_hands,contact.caster_conscious,contact.consciousness_source_id,
                contact.contact_source_id,contact.observance)
            expected=(self.actor_id,self.target_ids[0],self.source.battlefield,pc_actor_inventory(self.source,self.actor_id),
                actor_tools(self.source,self.actor_id),pc_actor_usable_hands(self.source,self.actor_id),
                owner.current_consciousness.conscious,owner.current_consciousness.id,self.id,owner.observance)
            if len(self.target_ids)!=1 or actual!=expected:raise ValueError('Morr contact must retain the actual current body, hands and consciousness')
            validate_pc_melee_source_types(actual,expected)
            pc_actor_injury(self.source,self.target_ids[0])
        elif self.morr_contact is not None:
            raise ValueError('a different Prayer cannot borrow Morr physical contact')
        if self.prayer_id is PrayerId.BITTER_CARTHASIS:
            from towr.domain.pc_hand_use_models import pc_actor_free_hands
            if type(self.touch_hand) is not WeaponGrip or self.touch_hand not in pc_actor_free_hands(self.source,self.actor_id):
                raise ValueError('Bitter Carthasis requires one actual free usable touching hand')
            from towr.domain.pc_ailment_prayer_models import validate_pc_bitter_selection,pc_bitter_treatment
            validate_pc_bitter_selection(self.source,self.actor_id,self.target_ids,self.ailment_ids)
            _id(self.bitter_treatment_id)
            pc_bitter_treatment(self.source,self.actor_id,self.target_ids[0],self.ailment_ids,self.bitter_treatment_id)
            from towr.domain.pc_bitter_hand_models import pc_bitter_hand_intent
            prepared=pc_bitter_hand_intent(self.source,self.actor_id)
            if prepared is not None and (self.target_ids!=(prepared.target_id,)
                    or self.ailment_ids!=prepared.ailment_ids or self.touch_hand is not prepared.touch_hand
                    or self.bitter_treatment_id!=prepared.treatment_id):
                raise ValueError('Bitter payment must preserve its actual prepared patient, ailments and touching hand')
        elif self.touch_hand is not None or self.ailment_ids is not None or self.bitter_treatment_id is not None:
            raise ValueError('only Bitter Carthasis uses this actual touching-hand and ailment selection source')


def _pc_prayer_values(request):
    """Shared canonical payment/clock/body price, including the existing Morr API."""
    from towr.domain.pc_melee_result_models import pc_melee_action_id,validate_pc_melee_source_types
    from towr.domain.pc_morr_prayer_models import _actual_turn_start,_paid_prayers
    if type(request) is not PcPrayerActionRequest:raise TypeError('native Prayer requires its exact complete request')
    replace(request)
    state=request.source;actor=request.actor_id
    owner=actor_faith(state,actor)
    injury=pc_actor_injury(state,actor)
    start=None
    clock=state.round_state
    if clock.active_turn is None:
        start=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,actor)+':start',clock,actor))
        clock=start.state
    original_start=start if start is not None else _actual_turn_start(state,actor)
    slot_request=CombatActionSlotRequest(request.id+':reserve',clock,actor,faith_prayer_declaration(request.prayer_id),
        ActionSlotGrant.STANDARD if request.second_action is None else ActionSlotGrant.FATE)
    actor_fate=state.participant(actor).fate if actor in state.source.pc_activation_order else None
    if request.second_action is None:
        reservation=reserve_combat_action_slot(slot_request)
    else:
        from towr.rules.fate_resolution import spend_fate_for_second_action
        actual=request.second_action
        if actual.source_request.slot_request!=slot_request or actual.previous_state!=actor_fate:
            raise ValueError('Prayer cannot rebase another slot or actor Fate source')
        validate_pc_melee_source_types(actual.source_request.slot_request,slot_request)
        validate_pc_melee_source_types(actual.previous_state,actor_fate)
        canonical=spend_fate_for_second_action(actual.source_request)
        if actual!=canonical:raise ValueError('Prayer changed the actual canonical Fate spend')
        validate_pc_melee_source_types(actual,canonical)
        reservation=actual.slot_result
        actor_fate=actual.state
    use=None
    if prayer_definition(request.prayer_id).effect_category is PrayerEffect.WEAPON_BLESSING:
        if len(request.target_ids)!=1:raise ValueError('a weapon Prayer chooses one actual physical primary item')
        use=build_weapon_use(actor,pc_actor_inventory(state,actor),request.target_ids[0],
            usable_hands=pc_actor_usable_hands(state,actor))
    activation=PrayerInstance(request.id+':instance',actor,state.source.id,request.prayer_id,request.target_ids,
        clock.round_number,original_start.request_id,source=owner.observance.miracles.access,
        activation_action_id=request.id,weapon_use=use)
    paid=execute_faith_prayer(FaithPrayerActionRequest(request.id,owner.observance,reservation.state,original_start,
        injury.conditions,reservation.slot.index,activation,_paid_prayers(state.history),morr_contact=request.morr_contact))
    hands=((WeaponGrip.LEFT,WeaponGrip.RIGHT) if request.prayer_id is PrayerId.STAY_MORRS_HAND else
        (request.touch_hand,) if request.touch_hand is not None else ())
    after_injury=pc_injury_after_hand_use(state,actor,CombatActionKind.IMPROVISE,hands)
    contact=None if request.morr_contact is None else MorrContactLedger(activation,request.morr_contact)
    return start,reservation,paid,contact,after_injury,actor_fate


@dataclass(frozen=True,slots=True)
class PcPrayerActionResult:
    source_request:PcPrayerActionRequest
    turn_start:CombatTurnStartResult|None
    reservation:CombatActionSlotResult
    prayer:FaithPrayerActionResult
    contact:MorrContactLedger|None
    actor_injury:CharacterInjuryState|ProfileInjuryState
    actor_fate:FateSessionState|None

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        actual=(self.turn_start,self.reservation,self.prayer,self.contact,self.actor_injury,self.actor_fate)
        expected=_pc_prayer_values(self.source_request)
        if actual!=expected:raise ValueError('native Prayer changed its actual payment, body price, contact or resources')
        validate_pc_melee_source_types(actual,expected)

    @property
    def id(self):return self.source_request.id


def build_pc_prayer_action(source:PcMeleeState,actor_id:str,prayer_id:PrayerId,target_ids:tuple[str,...],*,
        second_action:FateSecondActionSpendResult|None=None,morr_contact:MorrContactSnapshot|None=None,
        touch_hand:WeaponGrip|None=None,ailment_ids:tuple[str,...]|None=None,
        bitter_treatment_id:str|None=None)->PcPrayerActionRequest:
    return PcPrayerActionRequest(pc_prayer_action_id(source,actor_id),source,actor_id,prayer_id,target_ids,
        second_action=second_action,morr_contact=morr_contact,touch_hand=touch_hand,ailment_ids=ailment_ids,
        bitter_treatment_id=bitter_treatment_id)


def execute_pc_prayer_action(request:PcPrayerActionRequest)->PcPrayerActionResult:
    return PcPrayerActionResult(request,*_pc_prayer_values(request))


def pc_prayer_test_request(state:PcMeleeState,actor_id:str,test_id:str,skill,*,purpose=None,focus_actor_id=None)->PrayerTestRequest:
    """Actual PC/NPC/companion preparation; no invented stats, RNG or Casting."""
    from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
    if type(state) is not PcMeleeState:raise TypeError('native Prayer Test requires its complete actual before-frame')
    validate_pc_melee_state_source(state)
    return _pc_prayer_test_request(state,actor_id,test_id,skill,purpose=purpose,focus_actor_id=focus_actor_id)


def _pc_prayer_test_request(state,actor_id:str,test_id:str,skill,*,purpose=None,focus_actor_id=None)->PrayerTestRequest:
    """Pure preparation for the physical owner's actual post-payment/Test view."""
    from towr.domain.pc_melee_result_models import _pc_test
    from towr.domain.test_models import Skill
    from towr.domain.pc_actor_models import pc_companion
    _id(actor_id);_id(test_id)
    if type(skill) is not Skill or skill not in (Skill.WILLPOWER,Skill.ENDURANCE):
        raise ValueError('this Prayer preparation uses actual Willpower or Endurance')
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_summon(state,actor_id) is not None:
        from towr.domain.pc_summon_tactics_models import summon_test_request
        test=summon_test_request(state,actor_id,test_id,skill)
    elif pc_companion(state,actor_id) is not None:
        from towr.domain.pc_companion_effect_models import companion_test_request
        test=companion_test_request(state,actor_id,test_id,skill)
    elif skill is Skill.WILLPOWER:
        from towr.domain.pc_magic_actor_models import actor_willpower_test
        test=actor_willpower_test(state,actor_id,test_id,focus_actor_id=focus_actor_id)
    elif actor_id in state.source.pc_activation_order:
        test=_pc_test(state,actor_id,test_id,skill,weapon_use=None,focus_actor_id=focus_actor_id)
    else:
        from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_test,npc_champion_test_modifiers
        from towr.domain.pc_npc_distraction_models import pc_npc_distraction_test_modifiers
        if is_npc_champion(state,actor_id):test=npc_champion_test(state,actor_id,test_id,skill)
        else:
            from towr.domain.pc_extinguish_models import _extinguish_test
            test=_extinguish_test(state,actor_id,test_id,skill)
            body_dice,body_quality=npc_champion_test_modifiers(state,actor_id,skill)
            test=replace(test,dice_modifiers=(*test.dice_modifiers,*body_dice),
                quality_modifiers=(*test.quality_modifiers,*body_quality))
        focus=pc_npc_distraction_test_modifiers(state,actor_id,focus_actor_id)
        test=replace(test,dice_modifiers=(*test.dice_modifiers,
            *(modifier for modifier in focus if modifier not in test.dice_modifiers)))
    from towr.domain.pc_oath_models import filter_honour_test
    if purpose is not None:
        from towr.domain.faith_favour_models import FaithFavourTestPurpose,faith_favour_test
        if type(purpose) is not FaithFavourTestPurpose:raise TypeError('Prayer Favour Test requires its actual explicit purpose')
        owner=actor_faith(state,actor_id)
        if owner is not None:
            test=faith_favour_test(owner.observance.effective_favour_source,test,purpose,pc_actor_injury(state,actor_id).conditions)
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    from towr.domain.pc_gauntlet_models import gauntlet_interference_test
    test=gauntlet_interference_test(state,actor_id,() if focus_actor_id is None else (focus_actor_id,),test)
    return PrayerTestRequest(actor_id,skill,prepare_luckstone_test(state,actor_id,filter_honour_test(test)))
