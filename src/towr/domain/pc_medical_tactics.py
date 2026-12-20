"""Finite medical alternatives from actual patients, never hypothetical HP."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState,WoundEffectDuration,WoundConditionEffect,HealingRequirement,injury_is_defeated
from towr.domain.pc_medical_models import medical_facts,medical_hand_use,available_medical_kit,_patient
from towr.domain.talent_catalog import TalentId


class MedicalActionKind(str,Enum):
    TREATMENT='treatment'
    SURGERY='surgery'


@dataclass(frozen=True, slots=True)
class PcSurgeryAttempt:
    practitioner_id: str
    patient_id: str
    wound_sequence: int
    round_number: int
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.practitioner_id, self.patient_id, self.gm_confirmation_id)):
            raise TypeError('surgery attempt requires actual actors and GM confirmation')
        if any(type(value) is not int or value < 1 for value in (self.wound_sequence, self.round_number)):
            raise ValueError('surgery attempt requires a positive round and Wound sequence')


def validate_surgery_attempts(rows):
    if type(rows) is not tuple or any(type(row) is not PcSurgeryAttempt for row in rows):
        raise TypeError('surgery attempts require immutable typed GM announcements')
    for row in rows:
        replace(row)
    if len({(row.practitioner_id, row.round_number) for row in rows}) != len(rows):
        raise ValueError('surgery allows one announced attempt per practitioner in a round')


def validate_surgery_actors(rows, ids, player_ids, max_rounds, risk):
    if rows and risk is None:
        raise ValueError('surgery attempts require an explicit GM risk policy')
    for row in rows:
        if row.round_number > max_rounds or row.practitioner_id not in ids or row.patient_id not in ids:
            raise ValueError('surgery requires actual source actors and round')
        if (row.practitioner_id in player_ids) != (row.patient_id in player_ids):
            raise ValueError('surgery requires a patient on the same side')


def announced_surgery_choice(state, actor):
    scene = state.source.battlefield
    if scene is None or not scene.surgery_attempts:
        return None
    row = next((row for row in scene.surgery_attempts if row.practitioner_id == actor
        and row.round_number == state.round_state.round_number), None)
    if row is None:
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids
    if row.patient_id not in pc_active_actor_ids(state):
        return None
    return next((choice for choice in medical_actions(state, actor) if choice.kind is MedicalActionKind.SURGERY
        and choice.target_id == row.patient_id and choice.wound_sequence == row.wound_sequence), None)


@dataclass(frozen=True,slots=True)
class MedicalActionChoice:
    kind:MedicalActionKind
    target_id:str
    wound_sequence:int
    required_hands:int
    requires_preparation:bool
    utility:int
    kit_id:str|None=None
    pickup_tool:bool=False

    def __post_init__(self):
        if type(self.kind) is not MedicalActionKind or type(self.target_id) is not str or not self.target_id.strip():
            raise TypeError('medical choice requires its actual kind and patient')
        if type(self.wound_sequence) is not int or self.wound_sequence<1:
            raise TypeError('medical choice requires an actual positive Wound sequence')
        if type(self.required_hands) is not int or self.required_hands!=(2 if self.kind is MedicalActionKind.SURGERY else 1):
            raise ValueError('medical hand requirement differs from its action')
        if type(self.requires_preparation) is not bool or type(self.utility) is not int or self.utility<0:
            raise TypeError('medical choice preserves its actual preparation and finite utility')
        if self.kit_id is not None and (type(self.kit_id) is not str or not self.kit_id.strip()):
            raise TypeError('medical kit selection requires its actual physical identifier')
        if type(self.pickup_tool) is not bool or self.pickup_tool and self.kit_id is None:
            raise ValueError('medical pickup must name its one actual dropped kit')


@dataclass(frozen=True,slots=True)
class PcMedicalIntentProof:
    actor_id:str
    action_id:str
    choice:MedicalActionChoice

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.actor_id,self.action_id)):
            raise TypeError('medical intent requires its actual actor and action identifiers')
        if type(self.choice) is not MedicalActionChoice:
            raise TypeError('medical intent retains the exact selected action/patient/Wound')


def committed_medical_intent(state,actor=None):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_medical_models import PcMedicalTreatmentProof,PcMedicalSurgeryProof
    from towr.domain.pc_medical_equipment_models import PcMedicalToolRecoverProof
    turn=state.round_state.active_turn
    if turn is None or actor is not None and actor!=turn.actor_id:return None
    actor=turn.actor_id;action=pc_melee_action_id(state,actor)
    for proof in reversed(state.history):
        if type(proof) is PcMedicalTreatmentProof and proof.request.actor_id==actor:return None
        if type(proof) is PcMedicalSurgeryProof and proof.request.surgeon_id==actor:return None
        if type(proof) is PcMedicalToolRecoverProof and proof.result.source_request.actor_id==actor:return None
        if type(proof) is PcMedicalIntentProof and proof.actor_id==actor and proof.action_id==action:return proof
    return None


def medical_actions(state,actor):
    """Enumerate attainable medical work before equipment preparation.

    Surgery is a genuine alternative but has zero immediate combat utility:
    completing it does not heal a Wound before postoperative recovery.
    """
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_heavy_wound_models import usable_hands
    from towr.domain.pc_medical_models import medical_effective_body,medical_surgery_progress
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    channel = active_bilocation_channel(state)
    self_only = channel is not None and channel.focus.turn_actor_id == actor
    facts=medical_facts(state,actor)
    if facts is None:return ()
    if not facts.anatomy_lore and facts.makeshift_modifier is None:return ()
    own=pc_actor_injury(state,actor)
    if injury_is_defeated(own) or any(own.conditions.has(condition) for condition in
            (Condition.DEFENCELESS,Condition.BROKEN)):return ()
    body=medical_effective_body(state,actor)
    usable=usable_hands(body) if type(own) is CharacterInjuryState else (1,2)
    kit=available_medical_kit(state,actor)
    pickup=False
    if kit is None and not self_only:
        from towr.domain.pc_tool_models import actor_tools,actor_tool_zone
        from towr.domain.tool_inventory_models import ToolKind
        kit=next((item for item in actor_tools(state,actor).items
            if item.kind is ToolKind.PHYSICKERS_KIT and item.location is WeaponItemLocation.DROPPED
                and item.dropped_zone_id==actor_tool_zone(state,actor)),None)
        pickup=kit is not None
    if not usable or facts.makeshift_modifier is None and (kit is None or not facts.anatomy_lore):return ()
    has_talent=actor_has_talent(state,actor,TalentId.COMBAT_SURGEON)
    surgery_available = (not self_only and has_talent and kit is not None and not pickup and len(usable)>=2
        and facts.surgery_supplies and state.source.surgery_risk is not None)
    if surgery_available:
        trapped = {binding.weapon_id for binding in state.briarroot_bindings if binding.attacker_id == actor}
        surgery_available = not any(item.id in trapped and item.location is WeaponItemLocation.HELD
            for item in body.weapon_inventory.items)
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    targets=(*state.source.pc_activation_order,*pc_npc_actor_ids(state),
        *(row.snapshot.state.actor_id for row in state.companions))
    if self_only:
        targets=(actor,)
    choices=[]
    for target in targets:
        injury=pc_actor_injury(state,target)
        if type(injury) is not CharacterInjuryState or injury.dead:continue
        for wound in injury.wounds:
            try:_patient(state,actor,target,wound.sequence)
            except ValueError:continue
            effects=tuple(e for e in injury.active_wound_effects if e.wound_sequence==wound.sequence)
            if not wound.treated and facts.treatment_supplies:
                removable=tuple(e for e in effects if e.duration is WoundEffectDuration.UNTIL_TREATED)
                suppressed=tuple(e for e in effects if e.duration is WoundEffectDuration.UNTIL_HEALED) if has_talent else ()
                critical=any(type(e) is WoundConditionEffect and e.condition is Condition.CRITICALLY_INJURED for e in removable)
                utility=(100 if critical else 0)+20*len(removable)+10*len(suppressed)
                if utility or self_only:
                    choices.append(MedicalActionChoice(MedicalActionKind.TREATMENT,target,wound.sequence,1,
                        pickup or medical_hand_use(state,actor) is None,utility,
                        None if kit is None else kit.id,pickup))
            from towr.rules.wound_table import lookup_wound
            if (wound.treated and surgery_available and wound.entry_id in facts.recovery_supports
                    and lookup_wound(wound.table_total).healing is HealingRequirement.SURGERY_AND_RECOVERY):
                progress=medical_surgery_progress(state,actor,target,wound.sequence,injury)
                if progress is None or not progress.exacting.completed:
                    choices.append(MedicalActionChoice(MedicalActionKind.SURGERY,target,wound.sequence,2,
                        medical_hand_use(state,actor,surgery=True) is None,0,kit.id))
    return tuple(choices)


def choose_medical_action(state,actor):
    """Use finite action advice; a Wound alone does not force treatment."""
    from towr.domain.pc_medical_advice import choose_compared_medical_action
    advice=choose_compared_medical_action(state,actor)
    return None if advice is None else advice.choice


def current_medical_choice(state):
    if getattr(state,'medical_advice_disabled',False):return None
    turn=state.round_state.active_turn
    if turn is None:return None
    intent=committed_medical_intent(state,turn.actor_id)
    if intent is not None:return intent.choice
    if turn.action_slots:return None
    actor=turn.actor_id
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if active_bilocation_channel(state) is not None:
        return max(medical_actions(state,actor),key=lambda choice:choice.utility,default=None)
    surgery = announced_surgery_choice(state, actor)
    if surgery is not None:
        return surgery
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_models import PcMeleePolicy
        if state.source.participant(actor).policy is not PcMeleePolicy.AUTOMATIC_COMBAT:return None
    else:
        from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
        if actor not in pc_npc_actor_ids(state):return None
    return choose_medical_action(state,actor)


def expected_medical_intent(state):
    turn=state.round_state.active_turn
    if (turn is None or turn.action_slots or state.pending or state.pending_wound is not None
            or state.magic_pending is not None or committed_medical_intent(state) is not None):return None
    choice=current_medical_choice(state)
    if choice is None:return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return PcMedicalIntentProof(turn.actor_id,pc_melee_action_id(state,turn.actor_id),choice)
