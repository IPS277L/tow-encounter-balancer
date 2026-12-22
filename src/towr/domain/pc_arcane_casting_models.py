"""Actual held Arcane Items and finite Casting consumptions (GM1.1 VI87–88)."""
from dataclasses import replace

from towr.domain.magic_models import WYRDSTONE_RULE_ID
from towr.domain.test_models import SuccessModifier
from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation


def actor_arcane_items(state, actor):
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard = actor_wizard(state, actor)
    return None if wizard is None else wizard.arcane_items


def staff_of_power_bonus(state, actor):
    from towr.domain.pc_magic_actor_models import actor_wizard_level
    if not actor_wizard_level(state,actor):
        return 0
    from towr.domain.pc_actor_models import pc_actor_inventory
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    inventory = pc_actor_inventory(state, actor)
    if inventory is None:return 0
    usable = pc_actor_usable_hands(state, actor)
    return int(any(is_staff_of_power(state,unit)
        and unit.location is WeaponItemLocation.HELD
        and (all(hand in usable for hand in (WeaponGrip.LEFT, WeaponGrip.RIGHT))
             if unit.grip is WeaponGrip.BOTH else unit.grip in usable)
        for unit in inventory.items))


def is_staff_of_power(state, unit):
    from towr.domain.pc_magic_actor_models import source_actor_wizard
    if unit.initial_actor_id in (*state.source.pc_activation_order,*state.source.npc_activation_order):
        wizard=source_actor_wizard(state.source,unit.initial_actor_id)
        items=None if wizard is None else wizard.arcane_items
    else:
        items=actor_arcane_items(state,unit.initial_actor_id)
    return items is not None and items.staff_of_power == unit.source_item_id


def wyrdstone_exposures(state, actor):
    from towr.domain.pc_countercasting_models import PcCastingTestProof
    from towr.domain.pc_magic_models import PcCastingProof
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.corruption_models import ChaosExposure, ChaosExposureDegree
    exposures = {}
    for entry in state.history:
        proof = pc_melee_proof_event(entry)
        if type(proof) in (PcCastingTestProof, PcCastingProof) and proof.actor_id == actor:
            casting = proof.execution.casting
            if casting.wyrdstone_successes:
                identifier = casting.test.trace.request_id
                exposures[identifier] = ChaosExposure(identifier + ':wyrdstone', ChaosExposureDegree.PROFANE)
    return tuple(exposures.values())


def apply_wyrdstone(state, actor, test):
    items = actor_arcane_items(state, actor)
    if items is None or not items.wyrdstone or test.automatic_failure_rule_id is not None:
        return test
    declaration = next((row for row in items.wyrdstone if row.test_id == test.id), None)
    if declaration is None or any(row.id == test.id + ':wyrdstone' for row in wyrdstone_exposures(state, actor)):
        return test
    return replace(test, success_modifiers=(*test.success_modifiers,
        SuccessModifier(WYRDSTONE_RULE_ID, declaration.successes)))
