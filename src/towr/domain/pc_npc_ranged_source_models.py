"""Complete generated/canonical NPC ranged sources and scene confirmations."""
from dataclasses import dataclass, field, replace
from enum import Enum

from towr.domain.npc_roster_models import NpcDefinition
from towr.domain.pc_npc_catalog import validate_pc_book_npc_definition
from towr.domain.ranged_weapon_profiles import RangedWeaponId,RangedWeaponHands,ranged_weapon_combat_profile
from towr.domain.test_models import InlineProfile
from towr.domain.weapon_catalog import WeaponKind,WeaponGroup,weapon_profile
from towr.domain.weapon_inventory_models import WeaponItemSource,WeaponItemLocation,WeaponGrip,weapon_reload_target


PC_NPC_RANGED_DEFINITION_IDS = (
    'pc-book-npc:empire_official_pistol',
    'pc-book-npc:imperial_ogre_pistol',
)


class PcNpcRangedReloadHandPolicy(str, Enum):
    TWO_AVAILABLE_HANDS = 'two_available_hands'


@dataclass(frozen=True, slots=True)
class PcNpcRangedPolicy:
    actor_id: str
    has_blackpowder_lore: bool | None
    has_blackpowder_kit: bool | None
    ammunition_supply_confirmed: bool
    reload_hand_policy: PcNpcRangedReloadHandPolicy | None
    initial_weapon: WeaponItemSource | None = field(default=None,kw_only=True)

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('NPC ranged weapon actor must be an exact nonempty string')
        for name in ('ammunition_supply_confirmed',):
            value = getattr(self,name)
            if type(value) is not bool:
                raise TypeError(f'NPC ranged weapon {name} must be an exact boolean')
            if not value:
                raise ValueError(f'NPC ranged weapon requires confirmed {name}')
        for name in ('has_blackpowder_lore','has_blackpowder_kit'):
            value=getattr(self,name)
            if value is not None and value is not True:
                raise ValueError('NPC firearm permissions must be confirmed or absent for a non-firearm')
        if self.reload_hand_policy is not None and type(self.reload_hand_policy) is not PcNpcRangedReloadHandPolicy:
            raise TypeError('NPC ranged weapon Reload requires its exact hand policy enum')
        if self.initial_weapon is not None:
            if type(self.initial_weapon) is not WeaponItemSource:
                raise TypeError('canonical NPC weapon requires its complete item source')
            replace(self.initial_weapon)


@dataclass(frozen=True, slots=True)
class PcNpcRangedProfile:
    weapon_id: RangedWeaponId
    dexterity_profile: InlineProfile | None
    strength: int
    awareness_profile: InlineProfile | None = field(default=None,kw_only=True)

    def __post_init__(self):
        if type(self.weapon_id) is not RangedWeaponId or self.weapon_id not in (
                RangedWeaponId.PISTOL,RangedWeaponId.OGRE_PISTOL,
                RangedWeaponId.REPEATER_PISTOL,RangedWeaponId.REPEATER_HANDBOW,RangedWeaponId.SLING,
                RangedWeaponId.SHORTBOW,RangedWeaponId.WARBOW,RangedWeaponId.LONGBOW,
                RangedWeaponId.CROSSBOW,RangedWeaponId.HANDGUN,RangedWeaponId.BLUNDERBUSS,
                RangedWeaponId.HOCHLAND_LONG_RIFLE,RangedWeaponId.HOCHLAND_SHARPSHOOTER_RIFLE,RangedWeaponId.REPEATER_CROSSBOW,
                RangedWeaponId.REPEATER_HANDGUN,RangedWeaponId.DRAGON_BOW):
            raise TypeError('NPC ranged weapon profile requires its exact supported kind')
        if self.dexterity_profile is not None and type(self.dexterity_profile) is not InlineProfile:
            raise TypeError('NPC ranged weapon Dexterity requires an exact InlineProfile')
        if self.dexterity_profile is not None:
            replace(self.dexterity_profile)
        if weapon_reload_target(WeaponKind(self.weapon_id.value)) is not None and self.dexterity_profile is None:
            raise ValueError('an Exacting NPC weapon requires actual Dexterity')
        if self.awareness_profile is not None:
            if type(self.awareness_profile) is not InlineProfile:
                raise TypeError('NPC ranged Awareness requires an exact InlineProfile or None')
            replace(self.awareness_profile)
        if (ranged_weapon_combat_profile(self.weapon_id).hands is RangedWeaponHands.TWO_HANDED
                and self.awareness_profile is None):
            raise ValueError('two-handed NPC Shooting requires its actual Awareness for Aim')
        if type(self.strength) is not int:
            raise TypeError('NPC ranged weapon Strength must be an exact integer')
        if self.strength < 1:
            raise ValueError('NPC ranged weapon Strength must be positive')


def pc_npc_ranged_profile(definition: NpcDefinition,weapon_kind: WeaponKind | None = None,*,creature_source=None,
        transferred_item=None) -> PcNpcRangedProfile:
    """Derive Reload only from full generated facts or the complete printed loadout."""
    if type(definition) is not NpcDefinition:
        raise TypeError('NPC ranged weapon requires an exact NpcDefinition')
    if transferred_item is not None:
        from towr.domain.weapon_inventory_models import WeaponUnitState
        if type(transferred_item) is not WeaponUnitState or transferred_item.kind is not weapon_kind:
            raise ValueError('transferred Shooting requires the exact actual weapon unit')
        from towr.domain.pc_npc_weapon_inventory import _validate_transferred_weapon_capability
        actual_source=creature_source if creature_source is not None else definition.generated_components
        if actual_source is None:raise ValueError('transferred Shooting requires its complete actual holder source')
        _validate_transferred_weapon_capability(actual_source,transferred_item,transferred_item.grip)
    if creature_source is not None:
        from towr.domain.faith_creature_source_models import FullCreatureSource,validate_creature_source
        from towr.domain.faith_prayer_test_models import _same
        if type(creature_source) is not FullCreatureSource:
            raise TypeError('full ranged profile requires its actual complete creature source')
        validate_creature_source(creature_source)
        if not _same(definition,creature_source.definition):
            raise ValueError('full ranged profile changed its actual definition')
        if creature_source.ranged is None:raise ValueError('full ranged capability requires actual ammunition/trait facts')
        shooting=tuple(item.kind for item in creature_source.weapons if weapon_profile(item.kind).group is WeaponGroup.SHOOTING)
        kind=shooting[0] if weapon_kind is None and shooting else weapon_kind
        if type(kind) is not WeaponKind or (kind not in shooting and transferred_item is None):
            raise ValueError('full ranged profile requires its real source-owned Shooting item')
        stats=creature_source.characteristics;skills=creature_source.skills
        return PcNpcRangedProfile(RangedWeaponId(kind.value),InlineProfile(stats.initiative,skills.dexterity),stats.strength,
            awareness_profile=InlineProfile(stats.initiative,skills.awareness,pool_cap=2*stats.initiative))
    if definition.generated_components is not None:
        from towr.domain.generated_npc_models import validate_generated_definition
        validate_generated_definition(definition)
        npc=definition.generated_components
        if npc.ranged is None:
            raise ValueError('generated ranged capability requires its full source facts')
        facts=npc.ranged
        shooting=tuple(item.kind for item in npc.weapons if weapon_profile(item.kind).group is WeaponGroup.SHOOTING)
        kind=shooting[0] if weapon_kind is None else weapon_kind
        if type(kind) is not WeaponKind or (kind not in shooting and transferred_item is None):
            raise ValueError('NPC Shooting profile requires a real source inventory item')
        return PcNpcRangedProfile(RangedWeaponId(kind.value),
            InlineProfile(npc.initiative,npc.dexterity) if npc.dexterity is not None else None,npc.strength,
            awareness_profile=(InlineProfile(npc.initiative,npc.awareness,pool_cap=2*npc.initiative)
                if npc.awareness is not None else None))
    validate_pc_book_npc_definition(definition)
    if weapon_kind is not None and (type(weapon_kind) is not WeaponKind
            or weapon_kind.value not in ('pistol','ogre_pistol')):
        raise ValueError('canonical Shooting kind differs from its complete source')
    if definition.id == PC_NPC_RANGED_DEFINITION_IDS[0]:
        if weapon_kind not in (None,WeaponKind.PISTOL):raise ValueError('Official requires its Pistol')
        return PcNpcRangedProfile(RangedWeaponId.PISTOL,InlineProfile(3,3),3)
    if definition.id == PC_NPC_RANGED_DEFINITION_IDS[1]:
        if weapon_kind not in (None,WeaponKind.OGRE_PISTOL):raise ValueError('Ogre requires its Ogre Pistol')
        return PcNpcRangedProfile(RangedWeaponId.OGRE_PISTOL,InlineProfile(2,2),5)
    raise ValueError('NPC ranged weapon requires a canonical Official or Ogre firearm loadout')


def pc_npc_ranged_policy_for_generated(npc,actor_id: str) -> PcNpcRangedPolicy:
    from towr.domain.generated_npc_models import GeneratedNpc
    if type(npc) is not GeneratedNpc:
        raise TypeError('ranged policy requires complete generated NPC facts')
    replace(npc)
    if npc.ranged is None:
        raise ValueError('melee source cannot acquire a ranged policy')
    facts=npc.ranged
    from towr.domain.weapon_capability_models import weapon_ranged_requirements
    requirements=weapon_ranged_requirements(tuple(item.kind for item in npc.weapons))
    return PcNpcRangedPolicy(actor_id,facts.has_blackpowder_lore,
        facts.has_blackpowder_kit,facts.ammunition_supply_confirmed,
        PcNpcRangedReloadHandPolicy.TWO_AVAILABLE_HANDS if requirements.exacting else None)


def pc_npc_ranged_policy_for_creature(npc,actor_id: str) -> PcNpcRangedPolicy:
    from towr.domain.faith_creature_source_models import FullCreatureSource,validate_creature_source
    from towr.domain.weapon_capability_models import weapon_ranged_requirements
    if type(npc) is not FullCreatureSource:
        raise TypeError('full ranged policy requires its exact complete creature source')
    validate_creature_source(npc)
    requirements=weapon_ranged_requirements(tuple(item.kind for item in npc.weapons))
    if requirements is None or npc.ranged is None:
        raise ValueError('full ranged policy requires actual Shooting capability and ammunition facts')
    facts=npc.ranged
    return PcNpcRangedPolicy(actor_id,facts.has_blackpowder_lore,facts.has_blackpowder_kit,
        facts.ammunition_supply_confirmed,
        PcNpcRangedReloadHandPolicy.TWO_AVAILABLE_HANDS if requirements.exacting else None)


def pc_npc_ranged_policy(state,actor_id: str) -> PcNpcRangedPolicy|None:
    """An original policy or one derived from an actual paid arrival source."""
    from towr.domain.pc_npc_source_registry import pc_npc_source,pc_npc_creature_source
    from towr.domain.generated_npc_models import GeneratedNpc
    from towr.domain.faith_creature_source_models import FullCreatureSource
    pc_npc_source(state,actor_id)
    if actor_id in state.source.npc_activation_order:
        from towr.domain.pc_changeling_models import changeling_transformation
        if changeling_transformation(state,actor_id) is not None:return None
        return next((row for row in state.source.npc_ranged_policies if row.actor_id==actor_id),None)
    source=pc_npc_creature_source(state,actor_id)
    if type(source) is GeneratedNpc:
        return None if source.ranged is None else pc_npc_ranged_policy_for_generated(source,actor_id)
    if type(source) is FullCreatureSource:
        return None if source.ranged is None else pc_npc_ranged_policy_for_creature(source,actor_id)
    return None


def possible_transferred_weapon_kinds(scenario,actor_id):
    """Finite confirmed weapon sources this actor can acquire by theft.

    Used for aggregate statistics admission; actual shots still require
    successful custody, equip, ranged permissions and readiness.
    """
    scene=scenario.battlefield
    if scene is None:return ()
    from towr.domain.pc_thieving_blighter_models import ThievablePhysicalKind,_arrival_creature
    item_ids={attempt.item_id for attempt in (*scene.prebattle_pickpockets,*scene.thieving_blighter_attempts)
        if attempt.thief_id==actor_id}
    item_ids.update(row.item_id for row in scene.stolen_item_pickups if row.actor_id==actor_id)
    sources=tuple(item for item in scene.thievable_items if item.id in item_ids
        and item.physical is not None and item.physical.kind is ThievablePhysicalKind.WEAPON)
    if not sources:return ()
    from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
    from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
    inventories={row.actor_id:initial_pc_weapon_inventory(row) for row in scenario.party}
    inventories.update((row.state.actor_id,row.state.weapon_inventory)
        for row in initial_pc_npc_weapon_inventories(scenario))
    kinds=[]
    for row in sources:
        if row.owner_arrival_source is None:
            kind=inventories[row.owner_id].item(row.physical.unit_id).kind
        else:
            source=_arrival_creature(scene,row.owner_arrival_source)
            unit=next(item for item in source.weapons if item.id==row.physical.source_item_id)
            kind=unit.kind
        kinds.append(kind)
    return tuple(kinds)


def validate_pc_npc_ranged_policies(source) -> None:
    policies = source.npc_ranged_policies
    if type(policies) is not tuple:
        raise TypeError('NPC ranged weapon policies require an exact ordered tuple')
    for policy in policies:
        if type(policy) is not PcNpcRangedPolicy:
            raise TypeError('NPC ranged weapon policy must retain its exact type')
        replace(policy)
    expected = tuple(enemy.state.actor_id for enemy in source.npc_sources
        if enemy.definition.id in PC_NPC_RANGED_DEFINITION_IDS
        or (enemy.definition.generated_components is not None
            and enemy.definition.generated_components.ranged is not None))
    if tuple(policy.actor_id for policy in policies) != expected:
        raise ValueError('each NPC ranged weapon requires exactly one policy in source order')
    for actor_id in expected:
        definition=source.enemy(actor_id).definition
        profile=pc_npc_ranged_profile(definition)
        policy=next(item for item in policies if item.actor_id==actor_id)
        if definition.generated_components is not None:
            if policy!=pc_npc_ranged_policy_for_generated(definition.generated_components,actor_id):
                raise ValueError('NPC ranged policy differs from its complete generated source')
        elif policy.has_blackpowder_lore is not True or policy.has_blackpowder_kit is not True:
            raise ValueError('canonical firearms require confirmed Blackpowder Lore and Kit')
        else:
            item=policy.initial_weapon
            if (type(item) is not WeaponItemSource or item.id!='weapon'
                    or item.kind.value!=profile.weapon_id.value or item.quantity!=1
                    or item.initial_location is not WeaponItemLocation.HELD
                    or item.initial_grip is not WeaponGrip.LEFT
                    or policy.reload_hand_policy is not PcNpcRangedReloadHandPolicy.TWO_AVAILABLE_HANDS):
                raise ValueError('canonical firearms require their actual initial physical item')
