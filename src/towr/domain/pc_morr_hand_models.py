"""Real equipment preparation for the two-handed contact of Stay Morr's Hand.

Weapons and tools are stowed; releasing a Shield uses its existing physical
ground owner. The preparation commits a patient, never grants a Prayer/action.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_test_models import _same
from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def pc_morr_hand_intent(state, actor):
    turn = state.round_state.active_turn
    if turn is None or turn.actor_id != actor or turn.action_slots:
        return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    action = pc_melee_action_id(state, actor)
    return next((row for row in reversed(state.history)
        if type(row) is PcMorrHandPreparationProof and row.actor_id == actor
        and row.equipment.action_id == action
        and row.equipment.round_state.round_number == state.round_state.round_number), None)


def _equipment(state, actor, target):
    from towr.domain.pc_actor_models import pc_actor_inventory, pc_actor_injury
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    from towr.domain.pc_tool_models import actor_tools
    from towr.domain.pc_prayer_action_models import _validate_native_prayer_source, pc_prayer_action_id
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    turn = state.round_state.active_turn
    if turn is None or turn.actor_id != actor or turn.action_slots:
        raise ValueError('Morr hand preparation requires its actual unreserved own turn')
    owner = _validate_native_prayer_source(pc_prayer_action_id(state, actor), state, actor, None, morr=True)
    if PrayerId.STAY_MORRS_HAND not in owner.observance.miracles.access.prayers:
        raise ValueError('Morr hand preparation requires the actual acquired Prayer')
    pc_actor_injury(state, target)
    if battlefield_range(state.battlefield, actor, target) is not RangedWeaponRange.CLOSE:
        raise ValueError('Morr hand preparation retains an actual patient in Close')
    if set(pc_actor_usable_hands(state, actor)) != {WeaponGrip.LEFT, WeaponGrip.RIGHT}:
        raise ValueError('Morr contact requires both actual usable hands')
    weapons = pc_actor_inventory(state, actor)
    tools = actor_tools(state, actor)
    if weapons is None:
        raise ValueError('Morr hand preparation requires a complete actual equipment bank')
    trapped = {row.weapon_id for row in state.briarroot_bindings if row.attacker_id == actor}
    if any(item.id in trapped and item.location is WeaponItemLocation.HELD for item in weapons.items):
        raise ValueError('Morr preparation cannot stow an actually entangled weapon')
    prepared = replace(weapons, shield_hand=None, items=tuple(
        replace(item, location=WeaponItemLocation.CARRIED, grip=None)
        if item.location is WeaponItemLocation.HELD else item for item in weapons.items))
    prepared_tools = replace(tools, items=tuple(
        replace(item, location=WeaponItemLocation.CARRIED, grip=None)
        if item.location is WeaponItemLocation.HELD else item for item in tools.items))
    if prepared == weapons and prepared_tools == tools:
        return None
    from towr.domain.pc_medical_equipment_models import build_hand_equipment_proof
    return build_hand_equipment_proof(state, actor, None, prepared, prepared_tools)


@dataclass(frozen=True, slots=True)
class PcMorrHandPreparationProof:
    source: PcMeleeState
    actor_id: str
    target_id: str
    equipment: PcMusicianEquipmentProof

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState:
            raise TypeError('Morr preparation retains its exact complete native before-frame')
        expected = _equipment(self.source, self.actor_id, self.target_id)
        if expected is None or type(self.equipment) is not PcMusicianEquipmentProof or not _same(self.equipment, expected):
            raise ValueError('Morr preparation changed its actual equipment or body price')

    @property
    def id(self):
        return self.equipment.action_id + ':morr-hand-preparation'

    @property
    def used_hands(self):
        from towr.domain.pc_musician_equipment_models import _touched
        return tuple(sorted(_touched(self.equipment.previous_tools, self.equipment.tools,
            self.equipment.previous_weapons, self.equipment.weapons), key=lambda hand: hand.value))


def prepare_pc_morr_hands(state, actor, target):
    equipment = _equipment(state, actor, target)
    return None if equipment is None else PcMorrHandPreparationProof(state, actor, target, equipment)


def apply_pc_morr_hands(before, proof, updates):
    if (type(proof) is not PcMorrHandPreparationProof or not _same(proof.source, before)
            or not _same(proof, replace(proof))):
        raise ValueError('Morr preparation lost its actual preceding body/equipment source')
    from towr.domain.pc_medical_equipment_models import _equipment_updates
    from towr.domain.pc_morr_body_models import morr_character_body
    from towr.domain.faith_morr_body_use_models import MorrBodyUse, MorrBodyUseKind
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.injury_models import CharacterInjuryState
    updates.update(_equipment_updates(before, proof.equipment))
    bank = list(updates.get('morr_protections', before.morr_protections))
    for index, ledger in enumerate(bank):
        if ledger.target_id != proof.actor_id or type(ledger.state) is not CharacterInjuryState:
            continue
        ledger = append_morr_mortality(ledger, MorrBodyUse(proof.id + ':body-use', proof.actor_id,
            ledger.state, MorrBodyUseKind.EQUIPMENT, proof.used_hands,
            morr_character_body(before, proof.actor_id).body_facts))
        actual = proof.equipment.state
        injury = actual.injury if proof.actor_id in before.source.pc_activation_order else actual.state.injury
        if not _same(ledger.state, injury):
            raise ValueError('Morr preparation price differs from the actual protected body')
        bank[index] = ledger
    updates['morr_protections'] = tuple(bank)
