"""One actual free touching hand for Bitter Carthasis, accepted C44C.

Conflicting weapons/tools are genuinely carried; a released Shield has its
ordinary ground marker. Retrieving it remains a separate standard Recover.
No action, item charge or injured-hand price is silently reset.
"""
from __future__ import annotations
from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_test_models import _same
from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof,_hands
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def pc_bitter_hand_intent(state,actor):
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id!=actor or turn.action_slots:return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    action=pc_melee_action_id(state,actor)
    return next((row for row in reversed(state.history) if type(row) is PcBitterHandPreparationProof
        and row.actor_id==actor and row.equipment.action_id==action
        and row.equipment.round_state.round_number==state.round_state.round_number),None)


def _equipment(state,actor,target,selected_ids,hand,treatment_id):
    from towr.domain.pc_melee_result_models import _ready
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    from towr.domain.pc_actor_models import pc_actor_inventory
    from towr.domain.pc_tool_models import actor_tools
    from towr.domain.pc_prayer_action_models import _validate_native_prayer_source,pc_prayer_action_id
    from towr.domain.pc_ailment_prayer_models import validate_pc_bitter_selection,pc_bitter_treatment
    _ready(state)
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id!=actor or turn.action_slots:
        raise ValueError('Bitter hand preparation belongs to its actual unreserved own turn')
    faith=_validate_native_prayer_source(pc_prayer_action_id(state,actor),state,actor,None)
    if faith is None or PrayerId.BITTER_CARTHASIS not in faith.observance.miracles.access.prayers:
        raise ValueError('Bitter hand preparation needs its actually acquired Prayer')
    validate_pc_bitter_selection(state,actor,(target,),selected_ids)
    pc_bitter_treatment(state,actor,target,selected_ids,treatment_id)
    if type(hand) is not WeaponGrip or hand not in pc_actor_usable_hands(state,actor):
        raise ValueError('Bitter hand preparation requires one actual usable touching hand')
    weapons=pc_actor_inventory(state,actor);tools=actor_tools(state,actor)
    if weapons is None:raise ValueError('Bitter hand preparation needs its complete actual physical inventory')
    trapped={binding.weapon_id for binding in state.briarroot_bindings if binding.attacker_id==actor}
    if any(item.id in trapped and item.location is WeaponItemLocation.HELD and hand in _hands(item.grip)
            for item in weapons.items):
        raise ValueError('Bitter hand preparation cannot freely move a Briarroot-entangled weapon')
    prepared=replace(weapons,items=tuple(replace(item,location=WeaponItemLocation.CARRIED,grip=None)
        if item.location is WeaponItemLocation.HELD and hand in _hands(item.grip) else item for item in weapons.items),
        shield_hand=None if weapons.shield_hand is hand else weapons.shield_hand)
    prepared_tools=replace(tools,items=tuple(replace(item,location=WeaponItemLocation.CARRIED,grip=None)
        if item.location is WeaponItemLocation.HELD and hand in item.occupied_hands else item for item in tools.items))
    if prepared==weapons and prepared_tools==tools:return None
    from towr.domain.pc_medical_equipment_models import build_hand_equipment_proof
    return build_hand_equipment_proof(state,actor,None,prepared,prepared_tools)


@dataclass(frozen=True,slots=True)
class PcBitterHandPreparationProof:
    source:PcMeleeState
    actor_id:str
    target_id:str
    ailment_ids:tuple[str,...]
    touch_hand:WeaponGrip
    treatment_id:str
    equipment:PcMusicianEquipmentProof

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:raise TypeError('Bitter preparation retains its complete actual preceding frame')
        expected=_equipment(self.source,self.actor_id,self.target_id,self.ailment_ids,self.touch_hand,self.treatment_id)
        if expected is None or type(self.equipment) is not PcMusicianEquipmentProof or not _same(self.equipment,expected):
            raise ValueError('Bitter preparation changed its actual physical inventory, hands or body price')

    @property
    def id(self):return self.equipment.action_id+':bitter-hand-preparation'
    @property
    def used_hands(self):
        from towr.domain.pc_musician_equipment_models import _touched
        return tuple(sorted(_touched(self.equipment.previous_tools,self.equipment.tools,
            self.equipment.previous_weapons,self.equipment.weapons),key=lambda hand:hand.value))


def prepare_pc_bitter_hands(state,actor,target,selected_ids,hand,*,treatment_id=None)->PcBitterHandPreparationProof|None:
    if treatment_id is None:
        context=state.source.battlefield.faith_context
        choices=tuple(row for row in context.ailment_treatments if row.actor_id==actor and row.target_id==target
            and set(selected_ids)<=set(row.available_ailment_ids))
        if len(choices)!=1:raise ValueError('Bitter preparation needs one actual selected treatment context')
        treatment_id=choices[0].id
    equipment=_equipment(state,actor,target,selected_ids,hand,treatment_id)
    return None if equipment is None else PcBitterHandPreparationProof(state,actor,target,selected_ids,hand,treatment_id,equipment)


def validate_pc_bitter_hands(before,proof):
    if type(proof) is not PcBitterHandPreparationProof or not _same(proof.source,before) or not _same(proof,replace(proof)):
        raise ValueError('Bitter hand preparation replaced its actual preceding physical source')


def apply_pc_bitter_hands(before,proof,updates):
    validate_pc_bitter_hands(before,proof)
    from towr.domain.pc_medical_equipment_models import _equipment_updates
    from towr.domain.pc_morr_body_models import morr_character_body
    from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.injury_models import CharacterInjuryState
    updates.update(_equipment_updates(before,proof.equipment))
    bank=list(updates.get('morr_protections',before.morr_protections))
    for index,ledger in enumerate(bank):
        if ledger.target_id!=proof.actor_id or type(ledger.state) is not CharacterInjuryState:continue
        receipt=MorrBodyUse(proof.id+':body-use',proof.actor_id,ledger.state,MorrBodyUseKind.EQUIPMENT,
            proof.used_hands,morr_character_body(before,proof.actor_id).body_facts)
        ledger=append_morr_mortality(ledger,receipt)
        actual=proof.equipment.state
        injury=actual.injury if proof.actor_id in before.source.pc_activation_order else actual.state.injury
        if not _same(ledger.state,injury):raise ValueError('Bitter equipment price differs from the actual protected body')
        bank[index]=ledger
    updates['morr_protections']=tuple(bank)
