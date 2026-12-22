"""NPC Resilience rebuilt from immutable equipment and actual mount/Shield facts."""
from dataclasses import replace

from towr.domain.armour_models import armour_is_worn, body_resilience_bonus, helmet_resilience_bonus
from towr.domain.attack_models import ResilienceProfile
from towr.domain.npc_roster_models import NpcDefinition
from towr.domain.pc_mount_models import PcMountedState, mount_source_resilience_bonus


def npc_equipment_resilience(definition, actor_id, *, shield_held, mount_source,creature_source=None,
        armour=None,rusted_body=False,rusted_shield=False,rusted_barding=False):
    """Pure physical base, before any encounter-owned Talent reduction."""
    if type(definition) is not NpcDefinition:
        raise TypeError('NPC equipment Resilience requires its exact complete definition')
    replace(definition)
    if type(definition.resilience) is not ResilienceProfile:
        raise TypeError('NPC equipment requires its exact original ResilienceProfile')
    replace(definition.resilience)
    if type(actor_id) is not str or not actor_id.strip() or type(shield_held) is not bool:
        raise TypeError('NPC equipment Resilience needs an exact actor and held Shield fact')
    components = definition.generated_components
    if creature_source is not None:
        from towr.domain.faith_creature_source_models import FullCreatureSource
        from towr.domain.faith_prayer_test_models import _same
        if (type(creature_source) is not FullCreatureSource or not _same(creature_source,replace(creature_source))
                or not _same(creature_source.definition,definition) or components is not None):
            raise ValueError('NPC equipment requires its actual complete authored creature source')
        if mount_source is not None:raise ValueError('a complete natural creature cannot invent a rider mount')
        if shield_held and creature_source.armour.shield is None:
            raise ValueError('NPC cannot invent a source-less held Shield')
        bonus=definition.resilience.bonus-int(creature_source.shield_hand is not None)+int(shield_held)
        return ResilienceProfile(definition.resilience.toughness,bonus,
            armoured=(True if armour_is_worn(creature_source.armour) else definition.resilience.armoured)
                if bonus==0 else None,non_armour_bonus=definition.resilience.non_armour_bonus,
                mundane_armour_ward=definition.resilience.mundane_armour_ward)
    if components is None:
        if mount_source is not None:
            raise ValueError('numeric NPC definitions cannot invent a mount component')
        return definition.resilience
    if shield_held and components.armour.shield is None:
        raise ValueError('NPC cannot acquire a source-less held Shield')
    mounted = False
    if components.mount is None:
        if mount_source is not None:
            raise ValueError('NPC mount witness requires its actual source component')
    else:
        if type(mount_source) is not PcMountedState:
            raise TypeError('mounted NPC source must retain its exact actual mount witness')
        replace(mount_source)
        if mount_source.actor_id != actor_id or mount_source.mount is not components.mount:
            raise ValueError('NPC mount witness differs from the actor or source component')
        mounted = mount_source.mounted
    armour = components.armour if armour is None else armour
    from towr.domain.armour_models import MUNDANE_BODY_ARMOUR
    bonus = (body_resilience_bonus(armour) + helmet_resilience_bonus(armour)
        - int(rusted_body and armour.benefit in MUNDANE_BODY_ARMOUR) + int(shield_held and not rusted_shield)
        + (mount_source_resilience_bonus(components.mount) + int(armour.barding and not rusted_barding) if mounted else 0))
    stone_bonus = int(components.brute_wounds is not None and components.brute_wounds.stone_troll)
    natural=getattr(components,'natural_combat',None)
    natural_bonus=0 if natural is None else natural.natural_armour
    return ResilienceProfile(components.toughness, bonus+stone_bonus+natural_bonus,
        armoured=True if (armour_is_worn(armour) or shield_held) and bonus == 0 else None,
        mundane_armour_ward=definition.resilience.mundane_armour_ward)


def npc_mount_resilience_source(state, actor_id, *, mounted=None):
    from towr.domain.pc_npc_source_registry import pc_npc_current_source
    initial=pc_npc_current_source(state,actor_id)
    if mounted is not None and type(mounted) is not bool:
        raise TypeError('mount override must retain an exact mounted boolean')
    definition = initial.definition
    components = definition.generated_components
    source_mount = None if components is None else components.mount
    if type(state.mounts) is not tuple or any(type(value) is not PcMountedState for value in state.mounts):
        raise TypeError('NPC equipment queries require the exact actual mount bank')
    if len({value.actor_id for value in state.mounts}) != len(state.mounts):
        raise ValueError('actual mount bank cannot duplicate an actor')
    for value in state.mounts:
        replace(value)
    actual = next((value for value in state.mounts if value.actor_id == actor_id), None)
    from towr.domain.pc_mount_models import CarpetMount
    if actual is not None and actual.mount is CarpetMount.FLYING_CARPET:
        # The enchantment has a physical riding relation, but contributes no armour.
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        source=pc_npc_creature_source(state,actor_id)
        if not source.enchanted_items.flying_carpet or source_mount is not None:
            raise ValueError('Flying Carpet requires its actual distinct enchanted source')
        return None
    from towr.domain.pc_spectral_steed_models import spectral_rider
    if spectral_rider(state,actor_id) is not None:
        return None
    if source_mount is None:
        if actual is not None or mounted is not None:
            raise ValueError('NPC without a mount component cannot invent mounted state')
        return None
    if type(actual) is not PcMountedState or actual.mount is not source_mount:
        raise ValueError('NPC actual mount differs from its complete initial source')
    return actual if mounted is None else replace(actual, mounted=mounted)


def _npc_base_equipment_resilience(state, actor_id, *, shield_held=None, mounted=None):
    if shield_held is not None and type(shield_held) is not bool:
        raise TypeError('Shield override must retain an exact held boolean')
    from towr.domain.pc_actor_models import pc_companion
    from towr.domain.pc_summon_registry_models import pc_summon
    summon=pc_summon(state,actor_id)
    if summon is not None:
        if shield_held is not None or mounted is not None:
            raise ValueError('a summoned natural creature has no equipment or mount override')
        return summon.source.definition.resilience
    from towr.domain.pc_npc_source_registry import pc_npc_current_source,pc_npc_actor_ids
    if (actor_id not in pc_npc_actor_ids(state)
            and pc_companion(state,actor_id) is not None):
        if shield_held is not None or mounted is not None:
            raise ValueError('a mount body cannot acquire its rider\'s Shield or mounted override')
        from towr.domain.pc_companion_effect_models import companion_profile
        from towr.domain.pc_rust_models import armour_rust_damage, RustObjectKind, RustDamage
        profile = companion_profile(state,actor_id)
        base = profile.definition.resilience
        if profile.barding and armour_rust_damage(state,pc_companion(state,actor_id).rider_id,
                RustObjectKind.BARDING) is RustDamage.RUSTED:
            return replace(base,bonus=base.bonus-1)
        return base
    mount = npc_mount_resilience_source(state, actor_id, mounted=mounted)
    initial = pc_npc_current_source(state,actor_id)
    enemy = state.enemy(actor_id)
    if initial.state.actor_id != actor_id or enemy.state.actor_id != actor_id:
        raise ValueError('NPC equipment queries cannot alias another actual actor')
    if enemy.definition != initial.definition:
        raise ValueError('NPC equipment cannot replace its immutable initial definition')
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.faith_creature_source_models import FullCreatureSource
    source=pc_npc_creature_source(state,actor_id)
    complete=source if type(source) is FullCreatureSource else None
    if initial.definition.generated_components is None and complete is None and shield_held is not None:
        raise ValueError('numeric NPC definitions cannot invent a physical Shield transition')
    from towr.domain.pc_npc_weapon_inventory import npc_has_working_shield
    from towr.domain.pc_rust_models import npc_rust_armour_witness
    base = npc_equipment_resilience(initial.definition, actor_id,
        shield_held=npc_has_working_shield(state,actor_id) if shield_held is None else shield_held,
        mount_source=mount,creature_source=complete,**npc_rust_armour_witness(state,actor_id,initial.definition))
    from towr.domain.pc_npc_potion_models import npc_potion_bonus
    bonus = npc_potion_bonus(state, actor_id, 'toughness')
    if bonus:
        base = replace(base,toughness=base.toughness+bonus)
    from towr.domain.pc_mount_models import pc_is_mounted
    from towr.domain.pc_spectral_steed_models import spectral_rider
    if spectral_rider(state,actor_id) is not None and (pc_is_mounted(state,actor_id) if mounted is None else mounted):
        return replace(base,bonus=base.bonus+1,armoured=True)
    return base


def npc_base_equipment_resilience(state, actor_id, *, shield_held=None, mounted=None):
    base=_npc_base_equipment_resilience(state,actor_id,shield_held=shield_held,mounted=mounted)
    from towr.domain.pc_greenskin_magic_models import morks_curse_armour_resilience
    return morks_curse_armour_resilience(state,actor_id,base)


def npc_current_resilience(state, actor_id, *, shield_held=None, mounted=None):
    from towr.domain.pc_ongoing_spell_models import ongoing_armour_resilience
    from towr.domain.pc_armour_bane_models import armour_bane_resilience
    physical=npc_base_equipment_resilience(state,actor_id,shield_held=shield_held,mounted=mounted)
    from towr.domain.pc_prayer_effect_models import pc_prayer_resilience
    from towr.domain.pc_familiar_resilience_models import pc_familiar_resilience
    return armour_bane_resilience(state,actor_id,pc_prayer_resilience(state,actor_id,
        ongoing_armour_resilience(state,actor_id,pc_familiar_resilience(state,actor_id,physical))))
