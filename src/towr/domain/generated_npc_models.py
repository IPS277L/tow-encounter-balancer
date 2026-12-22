"""Composable authored NPCs; derived values use PG93,97 and ordinary Tests.

This is an explicit supported component set, not a rule language. Drained is
an authored encounter permission, not an automatically acquired book talent.
"""
from dataclasses import dataclass, field, fields, is_dataclass, replace
from towr.domain.talisman_models import TalismanSource, validate_talisman
from towr.domain.potion_models import ConsumableItem
from towr.domain.enchanted_item_models import EnchantedItems, validate_enchanted_items
from towr.domain.pc_magic_source_models import PcWizardProfile
from towr.domain.medical_preparation_models import MedicalPreparationFacts
from towr.domain.oath_context_models import OathBattleContext, validate_oath_context
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.hatred_models import GroupMembership, validate_group_memberships
from towr.domain.scrutiny_models import ScrutinySource
from towr.domain.perception_models import PerceptionSource
from towr.domain.golden_voice_models import GoldenVoiceSource
from towr.domain.familiar_battle_source_models import FamiliarBattleSource
from enum import Enum

from towr.domain.attack_models import ConditionImpactSpec, ConditionOnHitSpec, DamageProfile, HazardImpactSpec, ResilienceProfile
from towr.domain.armour_models import (
    ArmourLoadout, BodyArmour, body_resilience_bonus, helmet_resilience_bonus,
    armour_is_worn, active_agilulf, armour_burden_sources,
    protects_against_mundane_armour_effects,
)
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.npc_roster_models import NpcDefinition, NpcParticipantSnapshot, NpcParticipantState, NpcProtectionProfile
from towr.domain.pc_mount_models import (
    CombatMount, RiderKind, mount_source_resilience_bonus, validate_mount_rider,
)
from towr.domain.ranged_weapon_profiles import (
    RangedWeaponHands, RangedWeaponRange, RangedWeaponId, ranged_weapon_combat_profile,
)
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.monstrosity_models import MonstrositySource, MONSTROSITY_ATTACK_RULE_ID, BRUTE_NATURAL_ATTACK_RULE_ID
from towr.domain.npc_natural_combat_models import NpcNaturalCombatSource,NATURAL_ATTACK_RULE_ID
from towr.domain.brute_wound_models import BruteWoundSource
from towr.domain.npc_support_models import NpcSupportSource
from towr.domain.swarm_models import SwarmSource,initial_profile_swarm_state
from towr.domain.test_models import InlineProfile, Skill, TestProfile
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import (
    AcquiredTalent, TalentAcquisition, TalentAcquisitionPhase, TalentFunding,
    TalentOwnerFacts, validate_acquired_talents,
)
from towr.domain.turn_models import CombatSide
from towr.domain.tool_inventory_models import ToolItemSource, initial_tool_inventory, validate_tool_equipment_hands
from towr.domain.weapon_catalog import WeaponGroup, WeaponKind, weapon_profile, weapon_printed_damage
from towr.domain.weapon_capability_models import weapon_ranged_requirements
from towr.domain.weapon_inventory_models import (
    WeaponGrip, WeaponItemLocation, WeaponItemSource, WeaponInventoryState,
    initial_weapon_inventory, weapon_unit_id,
)


class GeneratedWeapon(str, Enum):
    UNARMED = 'unarmed'
    KNUCKLEDUSTERS = 'knuckledusters'
    CAVALRY_SPEAR = 'cavalry_spear'
    LANCE = 'lance'
    STAFF = 'staff'
    DAGGER = 'dagger'
    FOOT_SPEAR = 'foot_spear'
    POLEARM = 'polearm'
    AXE = 'axe'
    SWORD = 'sword'
    WARHAMMER = 'warhammer'
    MORNING_STAR = 'morning_star'
    PICKAXE = 'pickaxe'
    FLAIL = 'flail'
    BILLHOOK = 'billhook'
    HALBERD = 'halberd'
    GLAIVE = 'glaive'
    GREATAXE = 'greataxe'
    GREATSWORD = 'greatsword'
    GREATHAMMER = 'greathammer'
    PISTOL = 'pistol'
    REPEATER_PISTOL = 'repeater_pistol'
    REPEATER_HANDBOW = 'repeater_handbow'
    SLING = 'sling'
    SHORTBOW = 'shortbow'
    WARBOW = 'warbow'
    LONGBOW = 'longbow'
    CROSSBOW = 'crossbow'
    HANDGUN = 'handgun'
    BLUNDERBUSS = 'blunderbuss'
    HOCHLAND_LONG_RIFLE = 'hochland_long_rifle'
    HOCHLAND_SHARPSHOOTER_RIFLE = 'hochland_sharpshooter_rifle'
    REPEATER_CROSSBOW = 'repeater_crossbow'
    REPEATER_HANDGUN = 'repeater_handgun'
    WEIGHTED_NET = 'weighted_net'
    ROCK = 'rock'
    THROWING_SPEAR = 'throwing_spear'
    THROWING_AXE = 'throwing_axe'
    THROWING_KNIVES = 'throwing_knives'
    OIL_FLASK = 'oil_flask'
    BLASTING_CHARGE = 'blasting_charge'
    DRAGON_BOW = 'dragon_bow'
    DUELLIST_BLADES = 'duellist_blades'
    GROTARGGS_HAMMER = 'grotarggs_hammer'
    HEADSMANS_AXE = 'headsmans_axe'
    MORNING_STAR_OF_FRACASSE = 'morning_star_of_fracasse'
    SCARAB_KNIFE = 'scarab_knife'
    TRICKSTER_BLADE = 'trickster_blade'
    UNWAVERING_SPEAR = 'unwavering_spear'
    SWORD_OF_JUSTICE = 'sword_of_justice'
    OGRE_PISTOL = 'ogre_pistol'


GENERATED_TWO_HANDED_RANGED_WEAPONS = (
    GeneratedWeapon.SHORTBOW, GeneratedWeapon.WARBOW, GeneratedWeapon.LONGBOW,
    GeneratedWeapon.CROSSBOW, GeneratedWeapon.HANDGUN, GeneratedWeapon.BLUNDERBUSS,
    GeneratedWeapon.HOCHLAND_LONG_RIFLE, GeneratedWeapon.HOCHLAND_SHARPSHOOTER_RIFLE, GeneratedWeapon.REPEATER_CROSSBOW,
    GeneratedWeapon.REPEATER_HANDGUN, GeneratedWeapon.DRAGON_BOW,
)


GENERATED_RANGED_WEAPONS = (
    GeneratedWeapon.PISTOL, GeneratedWeapon.REPEATER_PISTOL, GeneratedWeapon.REPEATER_HANDBOW,
    GeneratedWeapon.SLING, GeneratedWeapon.OGRE_PISTOL,
    *GENERATED_TWO_HANDED_RANGED_WEAPONS,
)


GENERATED_THROWING_WEAPONS = (
    GeneratedWeapon.ROCK, GeneratedWeapon.THROWING_SPEAR, GeneratedWeapon.THROWING_AXE,
    GeneratedWeapon.WEIGHTED_NET, GeneratedWeapon.THROWING_KNIVES,
    GeneratedWeapon.OIL_FLASK, GeneratedWeapon.BLASTING_CHARGE,
)


# Stationary Python callers retain their explicitly Close-capable proposal pool.
# A battlefield-enabled request opts into the full enum, rather than silently
# proposing an unusable two-handed shot in the old stationary scene.
GENERATED_PHYSICAL_WEAPONS = tuple(weapon for weapon in GeneratedWeapon if weapon is not GeneratedWeapon.UNARMED)
GENERATED_EXPLICIT_WEAPONS = tuple(weapon for weapon in GENERATED_PHYSICAL_WEAPONS
    if weapon_profile(WeaponKind(weapon.value)).magical or weapon in (GeneratedWeapon.OGRE_PISTOL, GeneratedWeapon.HOCHLAND_SHARPSHOOTER_RIFLE))
GENERATED_ORDINARY_WEAPONS = tuple(weapon for weapon in GENERATED_PHYSICAL_WEAPONS
    if weapon not in GENERATED_EXPLICIT_WEAPONS)
GENERATED_NON_CLOSE_RANGED_WEAPONS = (*GENERATED_TWO_HANDED_RANGED_WEAPONS,GeneratedWeapon.SLING)
GENERATED_NON_CLOSE_THROWING_WEAPONS = (GeneratedWeapon.ROCK,GeneratedWeapon.THROWING_AXE,
    GeneratedWeapon.THROWING_KNIVES,GeneratedWeapon.OIL_FLASK,GeneratedWeapon.BLASTING_CHARGE)
GENERATED_CLOSE_WEAPONS = tuple(weapon for weapon in GENERATED_ORDINARY_WEAPONS
    if weapon not in (*GENERATED_NON_CLOSE_RANGED_WEAPONS,*GENERATED_NON_CLOSE_THROWING_WEAPONS))


GENERATED_VARIABLE_GRIP_WEAPONS = (
    GeneratedWeapon.FOOT_SPEAR, GeneratedWeapon.POLEARM,
)


def generated_weapon_grips(weapon: GeneratedWeapon) -> tuple[RangedWeaponHands | None, ...]:
    """Explicit alternative grips; fixed weapons have no separate grip fact."""
    if type(weapon) is not GeneratedWeapon:
        raise TypeError('generated weapon grip requires its typed identifier')
    return ((RangedWeaponHands.ONE_HANDED, RangedWeaponHands.TWO_HANDED)
        if weapon in GENERATED_VARIABLE_GRIP_WEAPONS else (None,))


def generated_weapon_allows_shield(weapon: GeneratedWeapon,
        weapon_grip: RangedWeaponHands | None = None) -> bool:
    """Equipment compatibility shared by explicit facts and proposal sampling."""
    if type(weapon) is not GeneratedWeapon:
        raise TypeError('generated weapon compatibility requires its typed identifier')
    if weapon_grip is not None and type(weapon_grip) is not RangedWeaponHands:
        raise TypeError('generated weapon grip requires exact weapon hands or None')
    if weapon_grip not in generated_weapon_grips(weapon):
        raise ValueError('variable weapons require their actual grip; fixed weapons forbid it')
    if weapon in GENERATED_VARIABLE_GRIP_WEAPONS:
        return weapon_grip is RangedWeaponHands.ONE_HANDED
    if weapon in (GeneratedWeapon.UNARMED,GeneratedWeapon.ROCK):
        return True
    # The same printed hands govern all roles. A real Reload still has to
    # free the Shield hand through its source-bound equipment owner.
    return weapon_profile(WeaponKind(weapon.value)).hands is RangedWeaponHands.ONE_HANDED


@dataclass(frozen=True, slots=True)
class GeneratedRangedFacts:
    ballistic_skill: int
    shooting: int
    ammunition_supply_confirmed: bool
    has_blackpowder_lore: bool | None
    has_blackpowder_kit: bool | None

    def __post_init__(self):
        if type(self.ballistic_skill) is not int or self.ballistic_skill < 1:
            raise ValueError('ballistic_skill must be a positive exact integer')
        if type(self.shooting) is not int or not 2 <= self.shooting <= 6:
            raise ValueError('shooting must be an exact integer in 2..6')
        if self.ammunition_supply_confirmed is not True:
            raise ValueError('generated Shooting requires confirmed ammunition supply')
        for name in ('has_blackpowder_lore', 'has_blackpowder_kit'):
            value=getattr(self,name)
            if value is not None and type(value) is not bool:
                raise TypeError(f'{name} must be an exact bool or None')


class GeneratedAbility(str, Enum):
    DRAINED_ON_HIT = 'drained_on_hit'


def generated_talent_acquisition(talent: TalentId) -> AcquiredTalent:
    """The generator declares a paid acquisition; it never invents a waiver."""
    from towr.domain.talent_catalog import talent_definition
    phase = (TalentAcquisitionPhase.CREATION if talent_definition(talent).creation_only
        else TalentAcquisitionPhase.ADVANCEMENT)
    return AcquiredTalent(talent, (TalentAcquisition(phase, TalentFunding.XP),))


def generated_talent_requirements_met(talent: TalentId, *, weapon_skill: int,
        strength: int,toughness: int | None = None,ballistic_skill: int | None = None,fellowship: int | None = None,
        agility: int | None = None,reason: int | None = None,initiative:int|None=None,
        acquired_talents:tuple[AcquiredTalent,...]=(),talent_facts:TalentOwnerFacts|None=None) -> bool:
    if type(talent) is not TalentId:
        raise TypeError('generated Talent requires its typed supported identifier')
    try:
        if type(acquired_talents) is not tuple:
            raise TypeError('generated prerequisite acquisitions require their exact source tuple')
        facts=TalentOwnerFacts() if talent_facts is None else replace(talent_facts)
        if type(facts) is not TalentOwnerFacts:
            raise TypeError('generated requirements need their actual initial Talent facts')
        updates={name:value for name,value in (
            ('weapon_skill',weapon_skill),('strength',strength),('toughness',toughness),('ballistic_skill',ballistic_skill),
            ('fellowship',fellowship),('agility',agility),('reason',reason),('initiative',initiative)) if value is not None}
        if any(getattr(facts,name) is not None and getattr(facts,name)!=value
                for name,value in updates.items()):
            raise ValueError('generated prerequisites contradict their actual numeric source')
        validate_acquired_talents((*acquired_talents,generated_talent_acquisition(talent)),
            replace(facts,**updates))
    except (TypeError,ValueError):
        return False
    return True


@dataclass(frozen=True, slots=True)
class GeneratedNpc:
    weapon_skill: int
    strength: int
    toughness: int
    agility: int
    melee: int
    athletics: int
    weapons: tuple[WeaponItemSource, ...]
    armour: ArmourLoadout
    abilities: tuple[GeneratedAbility, ...] = ()
    defence: int = field(kw_only=True)
    talents: tuple[AcquiredTalent, ...] = field(default=(),kw_only=True)
    talent_facts: TalentOwnerFacts | None = field(default=None,kw_only=True)
    ranged: GeneratedRangedFacts | None = field(default=None,kw_only=True)
    initiative: int | None = field(default=None,kw_only=True)
    awareness: int | None = field(default=None,kw_only=True)
    reason: int | None = field(default=None,kw_only=True)
    recall: int | None = field(default=None,kw_only=True)
    willpower: int | None = field(default=None,kw_only=True)
    wizard: PcWizardProfile | None = field(default=None,kw_only=True)
    dexterity: int | None = field(default=None,kw_only=True)
    injury_policy: TargetInjuryPolicy = field(default=TargetInjuryPolicy.MINION,kw_only=True)
    wound_limit: int | None = field(default=None,kw_only=True)
    monstrosity: MonstrositySource | None = field(default=None,kw_only=True)
    brute_wounds: BruteWoundSource | None = field(default=None,kw_only=True)
    natural_combat: NpcNaturalCombatSource | None = field(default=None,kw_only=True)
    support: NpcSupportSource | None = field(default=None, kw_only=True)
    swarm: SwarmSource | None = field(default=None,kw_only=True)
    mount: CombatMount | None = field(default=None,kw_only=True)
    rider_kind: RiderKind | None = field(default=None,kw_only=True)
    agilulf_code_confirmed: bool | None = field(default=None,kw_only=True)
    throwing: int | None = field(default=None,kw_only=True)
    brawn: int | None = field(default=None,kw_only=True)
    endurance: int | None = field(default=None,kw_only=True)
    ballistic_skill: int | None = field(default=None,kw_only=True)
    fellowship: int | None = field(default=None,kw_only=True)
    leadership: int | None = field(default=None,kw_only=True)
    charm: int | None = field(default=None,kw_only=True)
    stealth: int | None = field(default=None,kw_only=True)
    tools: tuple[ToolItemSource, ...] = field(default=(),kw_only=True)
    oath_context: OathBattleContext | None = field(default=None,kw_only=True)
    faith: FaithBattleSource | None = field(default=None,kw_only=True)
    familiar: FamiliarBattleSource | None = field(default=None,kw_only=True)
    voice: GoldenVoiceSource | None = field(default=None,kw_only=True)
    groups: tuple[GroupMembership,...] = field(default=(),kw_only=True)
    scrutiny: ScrutinySource | None = field(default=None,kw_only=True)
    perception: PerceptionSource | None = field(default=None,kw_only=True)
    medical: MedicalPreparationFacts | None = field(default=None,kw_only=True)
    talisman: TalismanSource | None = field(default=None, kw_only=True)
    enchanted_items: EnchantedItems = field(default_factory=EnchantedItems,kw_only=True)
    consumables: tuple[ConsumableItem,...] = field(default=(),kw_only=True)

    @property
    def characteristic_maxima(self):
        """Printed Origin ceilings; this never increases the current ratings."""
        from towr.domain.talent_actor_models import generated_talent_owner_facts
        from towr.domain.talent_vow_models import characteristic_maxima
        return characteristic_maxima(generated_talent_owner_facts(self).origin,self.talents)

    def __post_init__(self):
        validate_talisman(self.talisman)
        validate_enchanted_items(self.enchanted_items)
        from towr.domain.enchanted_item_models import validate_silver_horn_owner
        validate_silver_horn_owner(self.enchanted_items,self.talent_facts,self.fellowship,self.leadership)
        validate_group_memberships(self.groups)
        if self.stealth is not None:self.stealth_profile
        if self.charm is not None:self.charm_profile
        if self.wizard is not None:
            if type(self.wizard) is not PcWizardProfile:
                raise TypeError('NPC Wizard requires its complete typed source')
            replace(self.wizard)
            self.willpower_profile
        tools = initial_tool_inventory('generated:source-validation', self.tools)
        if self.medical is not None:
            if type(self.medical) is not MedicalPreparationFacts:
                raise TypeError('generated medical preparation requires its exact actual source')
            replace(self.medical)
            if self.medical.treatment_supplies and not self.medical.anatomy_lore:
                self.recall_profile
            if self.medical.surgery_supplies or self.medical.recovery_supports:
                self.dexterity_profile
        if type(self.injury_policy) is not TargetInjuryPolicy:
            raise TypeError('generated injury policy requires its exact typed role')
        if self.injury_policy not in (TargetInjuryPolicy.MINION,TargetInjuryPolicy.BRUTE,
                TargetInjuryPolicy.CHAMPION,TargetInjuryPolicy.MONSTROSITY):
            raise ValueError('unsupported generated injury role')
        if self.injury_policy in (TargetInjuryPolicy.BRUTE,TargetInjuryPolicy.MONSTROSITY):
            if type(self.wound_limit) is not int or self.wound_limit < 2:
                raise ValueError('generated profile requires an explicit wound limit of at least two')
        elif self.wound_limit is not None:
            raise ValueError('generated profile wound limit is only supplied for a Brute or Monstrosity')
        if self.injury_policy is TargetInjuryPolicy.MONSTROSITY:
            if type(self.monstrosity) is not MonstrositySource:
                raise ValueError('generated Monstrosity requires its explicit reaction and size')
            self.monstrosity.__post_init__()
            self.monstrosity.validate_wound_limit(self.wound_limit)
            if self.mount is not None:
                raise ValueError('generated Monstrosity requires its implemented unmounted reaction')
            if self.enchanted_items.flying_carpet:
                raise ValueError('mounted Monstrosity is awaiting native execution')
        elif self.monstrosity is not None:
            raise ValueError('only a Monstrosity may supply a Monstrosity source')
        if self.swarm is not None:
            if (type(self.swarm) is not SwarmSource or self.injury_policy is not TargetInjuryPolicy.MINION
                    or self.mount is not None or self.wizard is not None or self.faith is not None or self.familiar is not None
                    or self.enchanted_items.flying_carpet):
                raise ValueError('Swarm needs its actual unmounted Minion source')
            replace(self.swarm)
            if self.swarm.protection_threshold is not None:
                raise ValueError('generated Swarm Athletics uses its actual Skill; printed Protection override requires a full creature')
        if self.support is not None:
            if type(self.support) is not NpcSupportSource:
                raise TypeError('NPC support requires its exact source')
            replace(self.support)
            from towr.domain.pc_my_will_be_done_models import validate_my_will_source
            validate_my_will_source(self.support,self.injury_policy,rider_kind=self.rider_kind)
            from towr.domain.pc_nehekharan_models import validate_nehekharan_source
            validate_nehekharan_source(self.support,self.injury_policy,rider_kind=self.rider_kind)
            from towr.domain.npc_spellcasting_models import validate_npc_spellcasting_source
            validate_npc_spellcasting_source(self.support,self.injury_policy,wizard=self.wizard,
                reason=self.reason,willpower=self.willpower,full=True,monstrosity=self.monstrosity,tools=self.tools)
            if self.support.dirty_coward and self.injury_policy is not TargetInjuryPolicy.MINION:
                raise ValueError('Dirty Coward requires actual Goblin Minion')
            if self.support.look_out_sir and getattr(self.talent_facts,'status',None) is None:
                raise ValueError('Look Out Sir requires actual Status')
            from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
            if self.support.spellcasting is NpcSpellcastingKind.VAMPIRE and self.brawn is None:
                raise ValueError('Vampire fangs require actual Brawn')
            if self.support.charging_bull and self.brawn is None:
                raise ValueError('Charging Bull requires actual Brawn')
            if self.support.skulking_menace or self.support.now_you_see_me or self.support.thieving_blighter:
                self.stealth_profile
            if self.support.thieving_blighter:self.dexterity_profile
            if self.support.beacon_of_righteous_virtue:
                self.willpower_profile
            if (self.support.cooler_heads or self.support.brayhorn) and (self.fellowship is None or self.leadership is None):
                raise ValueError('Cooler Heads requires actual Leadership')
        if self.brute_wounds is not None:
            if self.injury_policy is not TargetInjuryPolicy.BRUTE or type(self.brute_wounds) is not BruteWoundSource:
                raise ValueError('only a Brute may supply a Brute wound source')
            replace(self.brute_wounds)
            self.brute_wounds.validate_wound_limit(self.wound_limit)
        if self.natural_combat is not None:
            if (type(self.natural_combat) is not NpcNaturalCombatSource or self.swarm is not None
                    or self.monstrosity is not None or self.mount is not None or self.enchanted_items.flying_carpet):
                raise ValueError('natural combat requires its own compatible unmounted creature source')
            replace(self.natural_combat)
            self.natural_combat.validate_wound_limit(self.wound_limit)
            if not self.natural_combat.usable_hands and (self.weapons or self.tools or self.armour.shield is not None):
                raise ValueError('handless creature cannot possess physical weapon, tool or Shield sources')
            if self.brute_wounds is not None and (self.brute_wounds.speed is not None and self.brute_wounds.speed is not self.natural_combat.speed
                    or set(row.id for row in self.brute_wounds.natural_attacks)&set(row.id for row in self.natural_combat.attacks)):
                raise ValueError('natural combat and Brute sources disagree on speed or attack identity')
            ws,melee,_ = _generated_combat_ratings(self)
            for attack in self.natural_combat.attacks:
                attack.profile(strength=self.strength,weapon_skill=ws,melee=melee,brawn=self.brawn,source_rule_id=NATURAL_ATTACK_RULE_ID)
        if self.injury_policy is TargetInjuryPolicy.CHAMPION and self.endurance is None:
            raise ValueError('generated Champion requires its actual Endurance skill')
        if self.initiative is not None and (type(self.initiative) is not int or self.initiative < 1):
            raise ValueError('Initiative must be a positive exact integer or None')
        if self.reason is not None and (type(self.reason) is not int or self.reason < 1):
            raise ValueError('Reason must be a positive exact integer or None')
        if self.awareness is not None:
            if type(self.awareness) is not int or not 2 <= self.awareness <= 6:
                raise ValueError('Awareness must be an exact Skill rating in 2..6 or None')
            self.awareness_profile
        if self.willpower is not None:
            self.willpower_profile
        if self.recall is not None:
            self.recall_profile
        if self.dexterity is not None:
            self.dexterity_profile
        for name in ('weapon_skill', 'strength', 'toughness', 'agility'):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f'{name} must be a positive integer')
        for name in ('melee', 'defence', 'athletics'):
            value = getattr(self, name)
            if type(value) is not int or not 2 <= value <= 6:
                raise ValueError(f'{name} must be an integer in 2..6')
        for name in ('throwing','brawn','endurance','leadership'):
            value = getattr(self,name)
            if value is not None and (type(value) is not int or not 2 <= value <= 6):
                raise ValueError(f'{name} must be an exact Skill rating in 2..6 or None')
        if self.fellowship is not None and (type(self.fellowship) is not int or self.fellowship < 1):
            raise ValueError('Fellowship must be an exact positive integer or None')
        if self.leadership is not None:
            self.leadership_profile
        if (type(self.weapons) is not tuple
                or any(type(item) is not WeaponItemSource for item in self.weapons)):
            raise TypeError('generated equipment needs its complete ordered physical sources')
        for item in self.weapons:
            replace(item)
            if item.kind.value not in GeneratedWeapon._value2member_map_:
                raise ValueError('generated weapon item has no implemented encounter owner')
        if any(item.kind is WeaponKind.HOCHLAND_SHARPSHOOTER_RIFLE for item in self.weapons):
            if self.support is None or not (self.support.rapid_reload and self.support.snipers_nest):
                raise ValueError('Sharpshooter rifle requires its Rapid Reload and Snipers Nest source')
        if len({item.id for item in self.weapons}) != len(self.weapons):
            raise ValueError('generated initial weapon item IDs must be unique')
        from towr.domain.enchanted_item_models import validate_consumable_sources
        validate_consumable_sources(self.consumables, (item.id for item in (*self.weapons,*self.tools)))
        if {item.id for item in self.tools} & {item.id for item in self.weapons}:
            raise ValueError('generated tools and weapons require distinct source item IDs')
        if (not (self.natural_combat is not None and not self.natural_combat.usable_hands) and not any(item.initial_location is WeaponItemLocation.HELD for item in self.weapons)
                or any(item.kind in (WeaponKind.KNUCKLEDUSTERS,WeaponKind.GROTARGGS_HAMMER)
                    for item in self.weapons)) and self.brawn is None:
            raise ValueError('Unarmed and Knuckledusters require an explicit Brawn Skill')
        if self.monstrosity is not None or self.brute_wounds is not None:
            ws,melee,_ = _generated_combat_ratings(self)
            for attack in (self.monstrosity or self.brute_wounds).natural_attacks:
                attack.profile(strength=self.strength,weapon_skill=ws,melee=melee,brawn=self.brawn)
        has_throwing = any(weapon_profile(item.kind).group is WeaponGroup.THROWING for item in self.weapons)
        if has_throwing != (self.throwing is not None):
            raise ValueError('Throwing belongs to the complete inventory containing actual Throwing items')
        if self.ballistic_skill is not None and (type(self.ballistic_skill) is not int or self.ballistic_skill < 1):
            raise ValueError('Throwing Ballistic Skill must be an exact positive integer or None')
        if not has_throwing and self.ballistic_skill is not None and not any(item.characteristic == 'ballistic_skill' for item in self.consumables):
            raise ValueError('a separate Throwing Ballistic Skill requires an actual Throwing inventory item')
        if type(self.armour) is not ArmourLoadout:
            raise TypeError('equipment requires its full typed ArmourLoadout')
        replace(self.armour)
        from towr.domain.enchanted_item_models import validate_enchanted_equipment
        validate_enchanted_equipment(self.enchanted_items,self.weapons,mount=self.mount,barding=self.armour.barding)
        if self.armour.barding and self.mount is None:
            raise ValueError('Barding requires its actual compatible mount')
        if BodyArmour.AGILULF in self.armour.body:
            if self.agilulf_code_confirmed is not True:
                raise ValueError('Agilulf requires an explicit confirmed chivalric scene')
            if self.weapon in (*GENERATED_RANGED_WEAPONS,*GENERATED_THROWING_WEAPONS):
                raise ValueError('Agilulf prohibits an initial Shooting/Throwing Attack')
        elif self.agilulf_code_confirmed is not None:
            raise ValueError('chivalric confirmation belongs to actually worn Agilulf')
        validate_mount_rider(self.mount,self.rider_kind)
        from towr.domain.pc_mount_models import validate_monster_rider_source
        from towr.domain.talent_actor_models import generated_talent_owner_facts
        validate_monster_rider_source(self,generated_talent_owner_facts(self).origin)
        requirements = weapon_ranged_requirements(tuple(item.kind for item in self.weapons))
        if requirements is None:
            if self.ranged is not None:
                raise ValueError('Shooting preparation requires an actual Shooting item')
        else:
            if type(self.ranged) is not GeneratedRangedFacts:
                raise TypeError('Shooting inventory requires its complete typed actor facts')
            replace(self.ranged)
            for name in ('has_blackpowder_lore','has_blackpowder_kit'):
                if getattr(self.ranged,name) is not (True if requirements.firearm else None):
                    raise ValueError('Blackpowder facts must match the whole firearm inventory')
            if requirements.exacting:
                if self.initiative is None or self.dexterity is None:
                    raise ValueError('Exacting inventory requires actual Initiative and Dexterity')
            if (any(GeneratedWeapon(item.kind.value) in GENERATED_TWO_HANDED_RANGED_WEAPONS
                    for item in self.weapons) and self.awareness is None):
                raise ValueError('two-handed generated Shooting requires actual Awareness for Aim')
        if has_throwing:
            if self.ranged is None and self.ballistic_skill is None:
                raise ValueError('Throwing inventory requires its actual Ballistic Skill')
            if (self.ranged is not None and self.ballistic_skill is not None
                    and self.ballistic_skill != self.ranged.ballistic_skill):
                raise ValueError('Shooting and Throwing share the same Ballistic Skill')
        for item in self.consumables:
            name = item.characteristic
            if name is None:
                continue
            actual = self.ranged.ballistic_skill if name == 'ballistic_skill' and self.ranged else getattr(self,name)
            if actual is None:
                raise ValueError('Enhancement Potion requires its actual authored Characteristic')
        validate_tool_equipment_hands(tools,
            _initial_generated_inventory(self,'generated:source-validation'))
        if (type(self.abilities) is not tuple or len(set(self.abilities)) != len(self.abilities)
                or any(type(a) is not GeneratedAbility for a in self.abilities)):
            raise TypeError('abilities must be unique supported typed components')
        if self.abilities and all(weapon_printed_damage(item.kind,strength=self.strength) is None
                for item in self.weapons):
            raise ValueError('on-hit abilities require an actual numeric-Damage weapon source')
        from towr.domain.talent_actor_models import validate_generated_talent_source
        validate_generated_talent_source(self)
        from towr.domain.talent_catalog import TalentId
        if (self.medical is not None and self.medical.treatment_supplies
                and any(t.id is TalentId.COMBAT_SURGEON for t in self.talents)):
            self.recall_profile
        validate_oath_context(self.talents, self.oath_context)

    @property
    def awareness_profile(self) -> TestProfile:
        if self.initiative is None or self.awareness is None:
            raise ValueError('Aim requires actual Initiative and Awareness')
        return TestProfile(self.initiative, self.awareness)

    @property
    def willpower_profile(self) -> TestProfile:
        if self.reason is None or self.willpower is None:
            raise ValueError('Willpower requires actual Reason and Willpower')
        return TestProfile(self.reason,self.willpower)

    @property
    def recall_profile(self) -> TestProfile:
        if self.reason is None or self.recall is None:
            raise ValueError('Recall requires actual Reason and Recall')
        if type(self.recall) is not int or not 2 <= self.recall <= 6:
            raise ValueError('Recall must be an exact Skill rating in 2..6')
        return TestProfile(self.reason,self.recall)

    @property
    def dexterity_profile(self) -> TestProfile:
        if self.initiative is None or self.dexterity is None:
            raise ValueError('Dexterity requires actual Initiative and Dexterity')
        if type(self.dexterity) is not int or not 2 <= self.dexterity <= 6:
            raise ValueError('Dexterity must be an exact Skill rating in 2..6')
        return TestProfile(self.initiative,self.dexterity)

    @property
    def endurance_profile(self) -> TestProfile:
        if self.endurance is None:
            raise ValueError('Endurance requires its actual generated Skill')
        return TestProfile(self.toughness,self.endurance)

    @property
    def stealth_profile(self) -> TestProfile:
        if self.stealth is None:raise ValueError('Stealth requires its actual Skill rating')
        return TestProfile(self.agility,self.stealth)

    @property
    def charm_profile(self) -> TestProfile:
        fellowship=self.fellowship if self.fellowship is not None else (None if self.talent_facts is None else self.talent_facts.fellowship)
        if fellowship is None or self.charm is None:
            raise ValueError("Charm requires actual Fellowship and Charm")
        return TestProfile(fellowship,self.charm)

    @property
    def leadership_profile(self) -> TestProfile:
        if self.fellowship is None or self.leadership is None:
            raise ValueError('Leadership requires explicit Fellowship and Leadership ratings')
        if type(self.leadership) is not int or not 2 <= self.leadership <= 6:
            raise ValueError('Leadership must be an exact Skill rating in 2..6')
        return TestProfile(self.fellowship, self.leadership)

    def participant(self, actor_id: str, *, side: CombatSide = CombatSide.OPPOSITION) -> NpcParticipantSnapshot:
        """Build fresh state; identity never selects a mechanic."""
        if type(side) is not CombatSide:
            raise TypeError('generated NPC side requires its exact CombatSide')
        from towr.domain.generated_familiar_models import bound_generated_familiar
        bound=bound_generated_familiar(self,actor_id)
        if bound is not self:return bound.participant(actor_id,side=side)
        definition_id = 'generated:' + actor_id
        resilience, attacks, protection = generated_npc_profiles(self)
        champion = self.injury_policy is TargetInjuryPolicy.CHAMPION
        limit = generated_wound_limit(self)
        definition = NpcDefinition(definition_id,
            'authored:generated-'+self.injury_policy.value,self.injury_policy,
            limit, resilience, attacks, protection, generated_components=self,
            talents=self.talents, talent_facts=self.talent_facts,groups=self.groups,scrutiny=self.scrutiny,perception=self.perception,
            monstrosity=self.monstrosity,brute_wounds=self.brute_wounds,support=self.support,swarm=self.swarm,natural_combat=self.natural_combat)
        from towr.domain.talent_vow_models import actor_condition_immunities
        conditions=ConditionState(immunities=actor_condition_immunities(self.talents,definition))
        if armour_burden_sources(self.armour,self.strength):
            conditions=conditions.with_condition(Condition.BURDENED)
        armed = any(item.initial_location is WeaponItemLocation.HELD for item in self.weapons)
        injury = CharacterInjuryState(conditions=conditions) if champion else ProfileInjuryState(0,limit,conditions)
        if self.swarm is not None:injury=initial_profile_swarm_state(actor_id,self.swarm)
        state = NpcParticipantState(actor_id, definition_id, side,
            injury, tuple(attack.id for attack in attacks if armed or attack.hands is None), resilience, armed, self.shield,
            tool_inventory=initial_tool_inventory(actor_id,self.tools))
        return NpcParticipantSnapshot(definition, state)

    @property
    def weapon(self) -> GeneratedWeapon:
        """The initially selected item kind; runtime use belongs to the inventory."""
        primary = next((item for item in self.weapons
            if item.initial_location is WeaponItemLocation.HELD),None)
        return GeneratedWeapon.UNARMED if primary is None else GeneratedWeapon(primary.kind.value)

    @property
    def weapon_grip(self) -> RangedWeaponHands | None:
        """Initial printed grip view, never a mutable combat selection."""
        primary = next((item for item in self.weapons
            if item.initial_location is WeaponItemLocation.HELD),None)
        if primary is None or not weapon_profile(primary.kind).variable_grip:
            return None
        return (RangedWeaponHands.TWO_HANDED if primary.initial_grip is WeaponGrip.BOTH
            else RangedWeaponHands.ONE_HANDED)

    @property
    def shield(self) -> bool:
        """Held Shield presence is derived from its complete source item."""
        return self.armour.shield is not None


def generated_npc_combat_ratings(npc: GeneratedNpc) -> tuple[int,int,int]:
    """Current WS/Melee/Defence benefits without rewriting their source facts."""
    if type(npc) is not GeneratedNpc:
        raise TypeError('generated ratings require the complete typed facts')
    replace(npc)
    return _generated_combat_ratings(npc)


def _generated_combat_ratings(npc):
    """Numeric derivation after this factory has admitted the complete source."""
    return ((5,5,5) if active_agilulf(npc.armour)
        else (npc.weapon_skill,npc.melee,npc.defence))


def _initial_generated_inventory(npc: GeneratedNpc, actor_id: str) -> WeaponInventoryState:
    primary = next((item for item in npc.weapons
        if item.initial_location is WeaponItemLocation.HELD),None)
    occupied = set()
    for item in npc.weapons:
        if item.initial_location is WeaponItemLocation.HELD:
            occupied.update((WeaponGrip.LEFT,WeaponGrip.RIGHT) if item.initial_grip is WeaponGrip.BOTH
                else (item.initial_grip,))
    for item in npc.tools:
        if item.initial_location is WeaponItemLocation.HELD:
            occupied.update((WeaponGrip.LEFT,WeaponGrip.RIGHT) if item.initial_grip is WeaponGrip.BOTH
                else (item.initial_grip,))
    shield_hand = None
    if npc.shield:
        shield_hand = next((hand for hand in (WeaponGrip.RIGHT,WeaponGrip.LEFT)
            if hand not in occupied),None)
        if shield_hand is None:
            raise ValueError('a held Shield requires its own free physical hand')
    return initial_weapon_inventory(actor_id,npc.weapons,
        active_item_id=None if primary is None else weapon_unit_id(actor_id,primary.id,0),shield_hand=shield_hand)


def generated_initial_weapon_inventory(npc: GeneratedNpc, actor_id: str) -> WeaponInventoryState:
    """Expand complete physical sources once, with a source-derived Shield hand."""
    if type(npc) is not GeneratedNpc:
        raise TypeError('generated inventory requires its complete exact source')
    replace(npc)
    return _initial_generated_inventory(npc,actor_id)


def _generated_item_grips(item: WeaponItemSource) -> tuple[WeaponGrip,...]:
    profile = weapon_profile(item.kind)
    if profile.variable_grip:
        return (WeaponGrip.LEFT,WeaponGrip.RIGHT,WeaponGrip.BOTH)
    return ((WeaponGrip.BOTH,) if profile.hands is RangedWeaponHands.TWO_HANDED
        else (WeaponGrip.LEFT,WeaponGrip.RIGHT))


def generated_weapon_attack_id(item_id: str, grip: WeaponGrip) -> str:
    """Injective source identity; equal kinds remain distinct physical choices."""
    if type(item_id) is not str or not item_id.strip():
        raise TypeError('generated Attack requires its exact source item ID')
    if type(grip) is not WeaponGrip:
        raise TypeError('generated Attack requires its exact physical grip')
    return 'generated-weapon:'+str(len(item_id))+':'+item_id+':'+grip.value


def _generated_weapon_attack(npc: GeneratedNpc, item: WeaponItemSource,
        grip: WeaponGrip) -> NpcAttackProfile:
    identifier = generated_weapon_attack_id(item.id,grip)
    if grip not in _generated_item_grips(item):
        raise ValueError('generated Attack grip differs from its physical item')
    if item.kind is WeaponKind.WEIGHTED_NET:
        from towr.domain.pc_weighted_net_models import weighted_net_profile
        ballistic_skill = npc.ballistic_skill if npc.ballistic_skill is not None else npc.ranged.ballistic_skill
        return replace(weighted_net_profile(ballistic_skill,npc.throwing,npc.strength),id=identifier)
    secondary = tuple(ConditionOnHitSpec(Condition.DRAINED,'authored:drained-on-hit')
        for ability in npc.abilities if ability is GeneratedAbility.DRAINED_ON_HIT)
    if weapon_profile(item.kind).group is WeaponGroup.THROWING:
        from towr.domain.weapon_range_models import weapon_optimum_range
        from towr.domain.weapon_impact_preparation import (
            ROCK_IMPACT_RULE_ID,OIL_IMPACT_RULE_ID,BLAST_IMPACT_RULE_ID,
        )
        ballistic_skill = npc.ballistic_skill if npc.ballistic_skill is not None else npc.ranged.ballistic_skill
        minimum,maximum = weapon_optimum_range(item.kind,strength=npc.strength)
        condition = ({WeaponKind.ROCK:ConditionImpactSpec(Condition.STAGGERED,ROCK_IMPACT_RULE_ID),
            WeaponKind.OIL_FLASK:ConditionImpactSpec(Condition.ABLAZE,OIL_IMPACT_RULE_ID)}).get(item.kind)
        hazard = HazardImpactSpec(3,Skill.ENDURANCE,BLAST_IMPACT_RULE_ID) if item.kind is WeaponKind.BLASTING_CHARGE else None
        printed = weapon_printed_damage(item.kind,strength=npc.strength)
        return NpcAttackProfile(identifier,'RULE-EQUIPMENT-005:'+item.kind.value,Skill.THROWING,
            InlineProfile(ballistic_skill,npc.throwing),None if printed is None else DamageProfile(printed),
            minimum,maximum,RangedWeaponHands.ONE_HANDED,
            secondary_effects=secondary if printed is not None else (),
            condition_impact=condition,hazard_impact=hazard)
    if GeneratedWeapon(item.kind.value) in GENERATED_RANGED_WEAPONS:
        weapon = ranged_weapon_combat_profile(RangedWeaponId(item.kind.value))
        damage = weapon_printed_damage(item.kind,strength=npc.strength)
        assert damage is not None
        rule=('RULE-MAGIC-ITEM-003:' if item.kind is WeaponKind.DRAGON_BOW else 'RULE-EQUIPMENT-004:')+item.kind.value
        return NpcAttackProfile(identifier,rule,Skill.SHOOTING,
            InlineProfile(npc.ranged.ballistic_skill,npc.ranged.shooting),DamageProfile(damage),
            weapon.optimum_range_min,weapon.optimum_range_max,weapon.hands,
            ignores_armour=weapon.ignores_armour,secondary_effects=secondary)
    profile = weapon_profile(item.kind)
    hands = RangedWeaponHands.TWO_HANDED if grip is WeaponGrip.BOTH else RangedWeaponHands.ONE_HANDED
    damage = weapon_printed_damage(item.kind,strength=npc.strength,
        two_handed=hands is RangedWeaponHands.TWO_HANDED)
    assert damage is not None and profile.maximum_range is not None
    weapon_skill,melee,_ = _generated_combat_ratings(npc)
    skill = profile.skill
    test = InlineProfile(npc.strength,npc.brawn) if skill is Skill.BRAWN else InlineProfile(weapon_skill,melee)
    rule=('RULE-MAGIC-ITEM-003:' if profile.magical else 'RULE-EQUIPMENT-003:')+item.kind.value
    return NpcAttackProfile(identifier,rule,skill,
        test,DamageProfile(damage),RangedWeaponRange.CLOSE,
        profile.maximum_range,hands,secondary_effects=secondary)


def generated_unarmed_attack_profile(npc: GeneratedNpc) -> NpcAttackProfile:
    """A known Brawn capability, without inventing a physical weapon unit."""
    if type(npc) is not GeneratedNpc:
        raise TypeError('Unarmed Attack requires its complete typed generated source')
    replace(npc)
    return _generated_unarmed_profile(npc)


def _generated_unarmed_profile(npc):
    if npc.brawn is None:
        raise ValueError('Unarmed Attack requires explicit Brawn')
    from towr.domain.weapon_impact_preparation import UNARMED_IMPACT_RULE_ID
    return NpcAttackProfile('generated:unarmed',UNARMED_IMPACT_RULE_ID,Skill.BRAWN,
        InlineProfile(npc.strength,npc.brawn),None,RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,None,
        condition_impact=ConditionImpactSpec(Condition.STAGGERED,UNARMED_IMPACT_RULE_ID))


def generated_weapon_attack_profile(npc: GeneratedNpc, item_id: str,
        grip: WeaponGrip) -> NpcAttackProfile:
    """Rederive one exact source-item/grip profile, not permission to use it.

    Runtime owners pass the actual unit's source_item_id and prove that unit's
    current location, grip, readiness and selected action separately.
    """
    if type(npc) is not GeneratedNpc:
        raise TypeError('generated Attack requires the complete typed facts')
    replace(npc)
    generated_weapon_attack_id(item_id,grip)
    item = next((item for item in npc.weapons if item.id == item_id),None)
    if item is None:
        raise ValueError('generated Attack source item does not belong to this definition')
    return _generated_weapon_attack(npc,item,grip)


def generated_npc_profiles(npc: GeneratedNpc) -> tuple[
        ResilienceProfile,tuple[NpcAttackProfile,...],tuple[NpcProtectionProfile,...]]:
    """Derive every physical item/grip choice without choosing a runtime use."""
    if type(npc) is not GeneratedNpc:
        raise TypeError('generated components require the complete typed facts')
    replace(npc)
    bonus = (body_resilience_bonus(npc.armour)+helmet_resilience_bonus(npc.armour)
        +int(npc.shield)+mount_source_resilience_bonus(npc.mount)+int(npc.armour.barding))
    stone_bonus = int(npc.brute_wounds is not None and npc.brute_wounds.stone_troll)
    natural_bonus=0 if npc.natural_combat is None else npc.natural_combat.natural_armour
    resilience = ResilienceProfile(npc.toughness,bonus+stone_bonus+natural_bonus,
        armoured=True if armour_is_worn(npc.armour) and bonus == 0 else None,
        mundane_armour_ward=protects_against_mundane_armour_effects(npc.armour))
    weapon_skill,_,defence = _generated_combat_ratings(npc)
    attacks = tuple(_generated_weapon_attack(npc,item,grip)
        for item in npc.weapons for grip in _generated_item_grips(item))
    if npc.brawn is not None and (npc.natural_combat is None or npc.natural_combat.usable_hands):
        attacks += (_generated_unarmed_profile(npc),)
    if npc.monstrosity is not None or npc.brute_wounds is not None:
        _,melee,_ = _generated_combat_ratings(npc)
        rule_id = MONSTROSITY_ATTACK_RULE_ID if npc.monstrosity is not None else BRUTE_NATURAL_ATTACK_RULE_ID
        attacks += tuple(attack.profile(strength=npc.strength,weapon_skill=weapon_skill,melee=melee,brawn=npc.brawn,
            source_rule_id=rule_id) for attack in (npc.monstrosity or npc.brute_wounds).natural_attacks)
    if npc.natural_combat is not None:
        _,melee,_ = _generated_combat_ratings(npc)
        attacks += tuple(attack.profile(strength=npc.strength,weapon_skill=weapon_skill,melee=melee,brawn=npc.brawn,
            source_rule_id=NATURAL_ATTACK_RULE_ID) for attack in npc.natural_combat.attacks)
    if npc.monstrosity is not None and npc.monstrosity.giant_attacks:
        from towr.domain.giant_models import giant_table_profiles
        attacks += giant_table_profiles()
    from towr.domain.pc_vampire_models import vampire_source,vampire_fangs_profile
    if vampire_source(npc.support):
        attacks += (vampire_fangs_profile(npc.strength,npc.brawn),)
    protection = (
        NpcProtectionProfile('RULE-COMBAT-006:generated-defence',Skill.DEFENCE,
            InlineProfile(weapon_skill,defence)),
        NpcProtectionProfile('RULE-COMBAT-006:generated-athletics',Skill.ATHLETICS,
            InlineProfile(npc.agility,npc.athletics)))
    if npc.natural_combat is not None and not npc.natural_combat.usable_hands:
        protection=tuple(row for row in protection if row.skill is Skill.ATHLETICS)
    elif npc.endurance is not None:
        protection += (NpcProtectionProfile('RULE-COMBAT-006:generated-endurance',Skill.ENDURANCE,
            InlineProfile(npc.toughness,npc.endurance)),)
    if npc.support is not None and npc.support.now_you_see_me:
        from towr.domain.protection_models import NOW_YOU_SEE_ME_RULE_ID
        protection += (NpcProtectionProfile(NOW_YOU_SEE_ME_RULE_ID,Skill.STEALTH,InlineProfile(npc.agility,npc.stealth)),)
    return resilience,attacks,protection


def generated_wound_limit(npc: GeneratedNpc) -> int | None:
    if npc.injury_policy is TargetInjuryPolicy.CHAMPION:
        return None
    return 1 if npc.injury_policy is TargetInjuryPolicy.MINION else npc.wound_limit


def validate_generated_definition(definition: NpcDefinition) -> None:
    """A label alone cannot grant components; rederive every numeric/profile fact."""
    npc = definition.generated_components
    if npc is None:
        if definition.source_rule_id in ('authored:generated-minion','authored:generated-brute','authored:generated-champion','authored:generated-monstrosity'):
            raise ValueError('generated NPC source must retain its complete components')
        return
    resilience,attacks,protection = generated_npc_profiles(npc)
    limit = generated_wound_limit(npc)
    if (definition.source_rule_id != 'authored:generated-'+npc.injury_policy.value
            or definition.injury_policy is not npc.injury_policy
            or type(definition.wound_limit) is not type(limit) or definition.wound_limit != limit
            or definition.resilience != resilience or definition.attacks != attacks
            or definition.protection != protection
            or type(definition.talents) is not tuple or definition.talents != npc.talents
            or type(definition.talent_facts) is not type(npc.talent_facts)
            or definition.talent_facts != npc.talent_facts
            or definition.groups != npc.groups or definition.scrutiny != npc.scrutiny
            or definition.perception != npc.perception or definition.monstrosity != npc.monstrosity
            or definition.brute_wounds != npc.brute_wounds or definition.support != npc.support or definition.swarm != npc.swarm or definition.natural_combat != npc.natural_combat):
        raise ValueError('NPC combat source differs from its complete generated components')
    # Runtime queries select these stored profiles. Equality alone admits
    # bool/int and str/Enum substitutions in nested impacts and effects.
    _generated_profile_types(definition.attacks, attacks)
    _generated_profile_types(definition.protection, protection)
    _generated_profile_types(definition.brute_wounds, npc.brute_wounds)
    _generated_profile_types(definition.support, npc.support)
    _generated_profile_types(definition.swarm,npc.swarm)
    _generated_profile_types(definition.natural_combat,npc.natural_combat)


def _generated_profile_types(actual, expected):
    if type(actual) is not type(expected):
        raise TypeError('generated profile changed a canonical nested value type')
    if is_dataclass(expected):
        for item in fields(expected):
            _generated_profile_types(getattr(actual, item.name), getattr(expected, item.name))
    elif type(expected) is tuple:
        for left, right in zip(actual, expected):
            _generated_profile_types(left, right)
