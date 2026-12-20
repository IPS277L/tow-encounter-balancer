"""Choose legal generated equipment for declared physical spell targets."""
from towr.domain.armour_models import BodyArmour, HelmetKind, MUNDANE_BODY_ARMOUR, ShieldKind
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.pc_initial_spell_models import matches_initial_spell_item
from towr.domain.pc_rust_models import RustObjectKind
from towr.domain.weapon_catalog import WeaponKind, weapon_printed_damage
from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation


def generated_weapon_source_ids(count, tools, *, reserved_ids=()) -> tuple[str, ...]:
    occupied = {tool.id for tool in tools} | set(reserved_ids)
    ids = []
    number = 1
    while len(ids) < count:
        identifier = f'item:{number}'
        if identifier not in occupied:
            ids.append(identifier)
        number += 1
    return tuple(ids)


def _carrier_choices(slots, requirements):
    """Narrow actual slots to witness every unnamed equipment requirement."""
    if not requirements:
        return (slots,)
    kinds, *remaining = requirements
    choices = []
    for index, allowed in enumerate(slots):
        compatible = tuple(kind for kind in allowed if kind in kinds)
        if compatible:
            choices.extend(_carrier_choices((*slots[:index], compatible, *slots[index+1:]), remaining))
    return tuple(dict.fromkeys(choices))


def initial_spell_equipment_choices(space, tools, requirements, *, required_rust_armour=frozenset(), reserved_ids=()):
    """Find compatible slot restrictions for the actual available equipment."""
    pool = tuple(WeaponKind(kind.value) for kind in space.weapon)
    named = {}
    for source, kinds in requirements:
        if source is not None:
            named[source] = named.get(source, frozenset(pool)) & kinds
    unnamed = tuple(dict.fromkeys(kinds for source, kinds in requirements if source is None))
    if () not in space.abilities:
        unnamed = (*unnamed, frozenset(kind for kind in pool
            if weapon_printed_damage(kind, strength=1) is not None))
    right_occupied = any(tool.initial_location is WeaponItemLocation.HELD
        and tool.initial_grip in (WeaponGrip.RIGHT, WeaponGrip.BOTH) for tool in tools)
    choices = []
    for count in space.weapon_count:
        ids = generated_weapon_source_ids(count, tools, reserved_ids=reserved_ids)
        if not named.keys() <= set(ids):
            continue
        slots = tuple(tuple(kind for kind in pool if kind in named.get(identifier, pool)) for identifier in ids)
        if any(not slot for slot in slots):
            continue
        for reserved in _carrier_choices(slots, unnamed):
            for body in space._body_choices():
                for layer in space._secondary_choices(body):
                    if (RustObjectKind.BODY_ARMOUR in required_rust_armour
                            and not MUNDANE_BODY_ARMOUR.intersection((body, layer))):
                        continue
                    chivalric = BodyArmour.AGILULF in (body, layer)
                    for shield in space.shield:
                        if (shield is not None and right_occupied or RustObjectKind.SHIELD in required_rust_armour
                                and shield is not ShieldKind.SHIELD):
                            continue
                        if count:
                            primary = tuple(kind for kind in reserved[0]
                                if space._initial_grips(GeneratedWeapon(kind.value), shield, chivalric=chivalric))
                            if not primary:
                                continue
                            legal = (primary, *reserved[1:])
                        else:
                            legal = ()
                        choices.append((ids, legal, body, layer, shield))
    return tuple(choices)


def select_initial_spell_equipment(space, rng, tools, requirements, *, required_rust_armour=frozenset(), reserved_ids=()):
    """Reserve named units, ammunition carriers and actual mundane armour pieces."""
    choices = initial_spell_equipment_choices(space, tools, requirements, required_rust_armour=required_rust_armour,reserved_ids=reserved_ids)
    if not choices:
        raise ValueError('initial item spell needs a compatible permitted weapon loadout or armour combination for its generated recipient')
    ids, legal, body, layer, shield = rng.choice(choices)
    weapons = tuple(GeneratedWeapon(rng.choice(slot).value) for slot in legal)
    grip = (rng.choice(space._initial_grips(weapons[0], shield, chivalric=BodyArmour.AGILULF in (body, layer)))
        if weapons else None)
    return ids, weapons, grip, body, layer, shield


def generated_npc_matches_spell_items(npc, requirements, *, required_rust_armour=frozenset()):
    available_armour = set()
    if MUNDANE_BODY_ARMOUR.intersection(npc.armour.body):
        available_armour.add(RustObjectKind.BODY_ARMOUR)
    if npc.armour.helmet is HelmetKind.HELMET:
        available_armour.add(RustObjectKind.HELMET)
    if npc.armour.shield is ShieldKind.SHIELD:
        available_armour.add(RustObjectKind.SHIELD)
    if npc.armour.barding and npc.mount is not None:
        available_armour.add(RustObjectKind.BARDING)
    return (required_rust_armour <= available_armour
        and all(matches_initial_spell_item(npc.weapons, requirement) for requirement in requirements))
