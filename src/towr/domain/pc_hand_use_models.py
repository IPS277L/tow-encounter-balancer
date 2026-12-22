"""Actual anatomy, occupied hands and injury prices for native combat actors.

These queries do not prepare equipment, consume an action or infer awareness.
Held items may be used with their actual hands; a free-hand query never exempts
a medical kit or any other held tool.
"""
from dataclasses import replace

from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_inventory
from towr.domain.pc_heavy_wound_models import (
    usable_hands,critical_for_action,critical_for_hand,merge_effective_critical_consequences,
)
from towr.domain.pc_medical_models import medical_effective_body
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_tool_models import actor_tools
from towr.domain.tool_inventory_models import validate_tool_equipment_hands
from towr.domain.turn_models import CombatActionKind
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation


def pc_actor_usable_hands(state,actor)->tuple[WeaponGrip,...]:
    """Read actual PC/Champion anatomy, including current medical suppression."""
    declared=None
    if actor not in state.source.pc_activation_order:
        from towr.domain.pc_npc_source_registry import pc_npc_actor_ids,pc_npc_creature_source
        from towr.domain.faith_creature_source_models import FullCreatureSource
        if actor in pc_npc_actor_ids(state):
            source=pc_npc_creature_source(state,actor)
            if type(source) is FullCreatureSource:declared=source.usable_hands
            else:
                natural=getattr(source,'natural_combat',None)
                if natural is not None and not natural.usable_hands:declared=()
    injury=pc_actor_injury(state,actor)
    if type(injury) is CharacterInjuryState:
        hands=tuple(WeaponGrip(side.value) for side in usable_hands(medical_effective_body(state,actor)))
    else:
        from towr.domain.pc_miracle_life_models import returned_profile_function
        function=returned_profile_function(state,actor)
        hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT) if function is None else function.usable_hands
    return hands if declared is None else tuple(hand for hand in hands if hand in declared)


def pc_actor_free_hands(state,actor)->tuple[WeaponGrip,...]:
    """Exclude every physically held weapon, shield and tool from usable hands."""
    hands=pc_actor_usable_hands(state,actor)
    inventory=pc_actor_inventory(state,actor)
    tools=actor_tools(state,actor)
    if inventory is None:
        # A legacy profile without a weapon bank still retains its real tools.
        occupied=set(tools.occupied_hands)
    else:
        validate_tool_equipment_hands(tools,inventory)
        occupied=set(tools.occupied_hands)
        if inventory.shield_hand is not None:occupied.add(inventory.shield_hand)
        for item in inventory.items:
            if item.location is WeaponItemLocation.HELD:
                occupied.update((WeaponGrip.LEFT,WeaponGrip.RIGHT) if item.grip is WeaponGrip.BOTH else (item.grip,))
    return tuple(hand for hand in hands if hand not in occupied)


def pc_injury_after_hand_use(state,actor,action:CombatActionKind|None,
        hands:tuple[WeaponGrip,...]):
    """Return raw health plus actual Critical prices, preserving suppressed effects.

    None denotes the existing incidental-action semantics. This helper does
    not assert that hands are free: using a held item is real hand use too.
    """
    if action is not None and type(action) is not CombatActionKind:
        raise TypeError('native hand use requires an actual CombatActionKind or incidental None')
    if type(hands) is not tuple or any(type(hand) is not WeaponGrip for hand in hands):
        raise TypeError('native hand use requires an exact immutable tuple of WeaponGrip hands')
    if WeaponGrip.BOTH in hands or len(set(hands))!=len(hands):
        raise ValueError('native hand use requires distinct individual Left/Right hands')
    raw=pc_actor_injury(state,actor)
    usable=pc_actor_usable_hands(state,actor)
    if any(hand not in usable for hand in hands):
        raise ValueError('native hand use requires actually usable hands')
    if type(raw) is not CharacterInjuryState:return raw
    body=medical_effective_body(state,actor)
    after=critical_for_action(body,action)
    for hand in hands:
        after=critical_for_hand(replace(body,injury=after),PcWeaponHand(hand.value))
    return merge_effective_critical_consequences(raw,after)
