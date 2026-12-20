"""Budgeted adaptive generation of new NPC configurations, then Monte Carlo.

The simulator is injected. Neither NPC identity nor a supplied enemy reserve
defines the search space. Existing JSON families are unchanged.
"""
from dataclasses import dataclass, field, fields, replace
from enum import Enum
from hashlib import sha256
from math import exp, isfinite, log, sqrt
from random import Random

from towr.application.generated_component_compatibility import (
    compatible_preparation_sources as _compatible_preparation_sources,
    ranged_rating_names, common_rating_names, ordinary_component_names, secondary_armour_choices, body_armour_choices, rider_choices, component_values, weapon_grip_choices, initial_weapon_grips, has_throwing_weapons, initial_inventory_pose, contains_generated_components,
)
from towr.application.generated_magic_sources import GeneratedMagicSource, matches_magic_source
from towr.application.generated_initial_spell_equipment import (
    generated_npc_matches_spell_items, generated_weapon_source_ids, select_initial_spell_equipment,
    initial_spell_equipment_choices,
)
from towr.domain.hatred_models import GroupMembership,validate_group_memberships,hatred_group_id
from towr.application.generated_scrutiny_sources import GeneratedScrutinySource,matches_scrutiny_source
from towr.application.generated_perception_sources import GeneratedPerceptionSource, matches_perception_source
from towr.application.generated_component_compatibility import origin_sources_compatible
from towr.application.generated_voice_sources import GeneratedVoiceSource,matches_voice_source
from towr.application.generated_familiar_sources import GeneratedFamiliarSource,matches_familiar_source,familiar_rider_choices
from towr.application.generated_oath_sources import GeneratedOathSource, OATH_TALENT_IDS, merge_oath_facts, matches_oath_source
from towr.application.generated_medical_sources import GeneratedMedicalSource, matches_medical_source
from towr.application.generated_faith_sources import GeneratedFaithSource, faith_rider_choices
from towr.application.ranged_simulation_models import SimulationExecutionMode,SimulationExecutionOptions
from towr.domain.generated_npc_models import (GeneratedNpc,GeneratedWeapon,GeneratedAbility,
    TalentId,generated_talent_acquisition,generated_talent_requirements_met,GeneratedRangedFacts,GENERATED_RANGED_WEAPONS,
    generated_weapon_allows_shield,generated_weapon_grips,GENERATED_VARIABLE_GRIP_WEAPONS,
    GENERATED_TWO_HANDED_RANGED_WEAPONS,GENERATED_CLOSE_WEAPONS,GENERATED_PHYSICAL_WEAPONS,GENERATED_ORDINARY_WEAPONS,
    GENERATED_NON_CLOSE_RANGED_WEAPONS)
from towr.domain.armour_models import ArmourLoadout,BodyArmour,HelmetKind,ShieldKind
from towr.domain.talisman_models import TalismanKind, TalismanSource
from towr.domain.enchanted_item_models import EnchantedItems, validate_enchanted_items, validate_consumable_sources, validate_enchanted_scene_owner
from towr.domain.potion_models import ConsumableItem
from towr.domain.test_models import Skill
from towr.domain.talent_models import AcquiredTalent,TalentOwnerFacts, TalentLoreFact
from towr.domain.talent_catalog import TalentEquipmentRequirement,TalentOrigin,TalentStatusTier
from towr.domain.tool_inventory_models import ToolItemSource, ToolKind
from towr.domain.weapon_catalog import WeaponKind,WeaponGroup,weapon_profile,weapon_printed_damage
from towr.domain.weapon_inventory_models import WeaponItemSource,WeaponItemLocation,WeaponGrip,weapon_reload_target
from towr.domain.weapon_capability_models import weapon_ranged_requirements
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.surgery_failure_resolution_models import SurgeryRiskPolicy
from towr.domain.ranged_weapon_profiles import RangedWeaponHands,RangedWeaponId,ranged_weapon_combat_profile
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.battlefield_music_models import BattlefieldMusicAcoustics
from towr.domain.pc_single_combat_models import PcSingleCombatPair
from towr.domain.talent_actor_models import GENERATED_TALENT_POOL
from towr.domain.pc_mount_models import CombatMount,RiderKind
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.pc_melee_models import PcMeleeFacts, PcMeleeParticipant, PcMeleeScenario, PC_RANGED_WEAPONS
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed, initial_spell_item_requirements
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_rust_models import RustObjectKind
from towr.domain.pc_ongoing_spell_models import validate_initial_spell_recipients, validate_initial_social_illusion
from towr.domain.npc_roster_models import NpcParticipantSnapshot
from towr.domain.turn_models import CombatSide
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
from towr.simulation.pc_melee_summary_models import PcMeleeSimulationSummary


@dataclass(frozen=True, slots=True)
class NumericCompositionSample:
    """Generated numeric sources and their actual freedom/change counts."""
    composition: tuple[GeneratedNpc, ...]
    bias: float
    variable_fields: int
    changed_members: int


def _sample_numeric_value(values: tuple[int, ...], rng: Random, bias: float) -> int:
    if len(values) == 1:
        return values[0]
    ordered = sorted(values)
    if bias == 0:
        return rng.choice(ordered)
    weights = tuple(exp(log(9)*bias*i/(len(ordered)-1)) for i in range(len(ordered)))
    ticket = rng.random()*sum(weights)
    for value, weight in zip(ordered, weights):
        if ticket < weight:
            return value
        ticket -= weight
    return ordered[-1]




def _arcane_staff_requirements(magic):
    staff = None if magic is None else magic.wizard.arcane_items.staff_of_power
    return () if staff is None else ((staff, frozenset((WeaponKind.STAFF,))),)


def _hail_bow_requirements(source):
    from towr.domain.pc_hail_arrow_models import STURDY_BOW_KINDS
    return tuple((arrow.weapon_source_id,STURDY_BOW_KINDS|({WeaponKind.SHORTBOW}
        if arrow.sturdy_bow_confirmation_id is not None else set())) for arrow in source.hail_arrows)


def _arcane_body_compatible(wizard, allowed):
    return allowed or wizard is None or all(row.body is None for row in wizard.arcane_items.crystal_ball_studies)


@dataclass(frozen=True, slots=True)
class NpcSearchSpace:
    """Finite allowed values; no Cartesian grid is materialized."""
    weapon_skill: tuple[int, ...] = (2, 3, 4)
    strength: tuple[int, ...] = (2, 3, 4)
    toughness: tuple[int, ...] = (2, 3, 4)
    agility: tuple[int, ...] = (2, 3, 4)
    melee: tuple[int, ...] = (3, 4, 5)
    athletics: tuple[int, ...] = (3, 4, 5)
    defence: tuple[int, ...] = (3, 4, 5)
    weapon: tuple[GeneratedWeapon, ...] = GENERATED_CLOSE_WEAPONS
    weapon_count: tuple[int, ...] = (1,2,3)
    initial_loaded: tuple[bool, ...] = (True,)
    scarab_initial_charges: tuple[int, ...] = (0,)
    ogre_fit_confirmed: bool | None = None
    armour: tuple[BodyArmour | None, ...] = (None,BodyArmour.LIGHT,BodyArmour.HEAVY,BodyArmour.FULL_PLATE)
    secondary_armour: tuple[BodyArmour | None, ...] = (None,)
    helmet: tuple[HelmetKind | None, ...] = (None,)
    shield: tuple[ShieldKind | None, ...] = (None,ShieldKind.SHIELD)
    barding: tuple[bool, ...] = (False,)
    talisman: tuple[TalismanSource | None, ...] = (None,)
    enchanted_items: tuple[EnchantedItems,...] = (EnchantedItems(),)
    consumables: tuple[tuple[ConsumableItem,...],...] = ((),)
    abilities: tuple[tuple[GeneratedAbility, ...], ...] = ((),)
    allowed_talents: tuple[TalentId,...] = GENERATED_TALENT_POOL
    allowed_oath_sources: tuple[GeneratedOathSource,...] = ()
    allowed_medical_sources: tuple[GeneratedMedicalSource,...] = ()
    allowed_magic_sources: tuple[GeneratedMagicSource,...] = ()
    allowed_faith_sources: tuple[GeneratedFaithSource,...] = ()
    allowed_familiar_sources: tuple[GeneratedFamiliarSource,...] = ()
    allowed_voice_sources: tuple[GeneratedVoiceSource,...] = ()
    allowed_scrutiny_sources: tuple[GeneratedScrutinySource,...] = ()
    allowed_perception_sources: tuple[GeneratedPerceptionSource,...] = ()
    allowed_origins: tuple[TalentOrigin|None,...] = (None,)
    allowed_statuses: tuple[TalentStatusTier|None,...] = (None,)
    allowed_bloodlines: tuple[str,...] = ()
    allowed_grooming_kits: tuple[ToolItemSource,...] = ()
    allowed_lore_sets: tuple[tuple[TalentLoreFact,...],...] = ()
    allowed_touched_lore_ids: tuple[str, ...] = ()
    allowed_hatred_sources: tuple[AcquiredTalent,...] = ()
    allowed_group_sources: tuple[tuple[GroupMembership,...],...] = ()
    willpower: tuple[int, ...] = (3, 4, 5)
    ballistic_skill: tuple[int, ...] = (2, 3, 4)
    shooting: tuple[int, ...] = (3, 4, 5)
    initiative: tuple[int, ...] = (2, 3, 4)
    reason: tuple[int, ...] = (3, 4, 5)
    recall: tuple[int, ...] = (3, 4, 5)
    injury_policy: tuple[TargetInjuryPolicy, ...] = (TargetInjuryPolicy.MINION,)
    fellowship: tuple[int, ...] = (2, 3, 4)
    leadership: tuple[int, ...] = (3, 4, 5)
    charm: tuple[int,...] = (3,4,5)
    stealth: tuple[int,...] = (3,4,5)
    musician_instrument_hands: tuple[int, ...] = (1, 2)
    dexterity: tuple[int, ...] = (3, 4, 5)
    awareness: tuple[int, ...] = (3, 4, 5)
    weapon_grip: tuple[RangedWeaponHands, ...] = (
        RangedWeaponHands.ONE_HANDED, RangedWeaponHands.TWO_HANDED)
    mount: tuple[CombatMount | None, ...] = (None,)
    throwing: tuple[int, ...] = (3,4,5)
    brawn: tuple[int, ...] = (3,4,5)
    endurance: tuple[int, ...] = (3,4,5)
    rider_kind: tuple[RiderKind, ...] = tuple(RiderKind)
    agilulf_code_confirmed: bool | None = None

    def __post_init__(self):
        from towr.domain.pc_magic_source_models import MAGIC_LORE_IDS
        if (type(self.allowed_touched_lore_ids) is not tuple
                or any(type(lore) is not str or lore not in MAGIC_LORE_IDS for lore in self.allowed_touched_lore_ids)
                or len(set(self.allowed_touched_lore_ids)) != len(self.allowed_touched_lore_ids)):
            raise ValueError('allowed_touched_lore_ids requires unique canonical Magic Lores')
        for name in ('allowed_hatred_sources','allowed_group_sources','allowed_scrutiny_sources','allowed_perception_sources','allowed_origins','allowed_statuses','allowed_bloodlines','allowed_grooming_kits','allowed_lore_sets'):
            values=getattr(self,name)
            if type(values) is not tuple or len(set(values))!=len(values):
                raise TypeError(name+' requires distinct immutable complete sources')
        if any(value is not None and type(value) is not TalentOrigin for value in self.allowed_origins) or not self.allowed_origins:
            raise TypeError('allowed Origins require explicit typed alternatives or None')
        if not self.allowed_statuses or any(value is not None and type(value) is not TalentStatusTier
                for value in self.allowed_statuses):
            raise TypeError('allowed Status tiers require explicit typed alternatives or None')
        if any(type(value) is not str or not value.strip() for value in self.allowed_bloodlines):
            raise TypeError('allowed bloodlines require actual GM identities')
        if any(type(item) is not ToolItemSource or item.kind is not ToolKind.GROOMING_KIT
                or item.initial_location is not WeaponItemLocation.CARRIED for item in self.allowed_grooming_kits):
            raise ValueError('allowed Grooming Kits require actual carried tools')
        if len({item.id for item in self.allowed_grooming_kits})!=len(self.allowed_grooming_kits):
            raise ValueError('allowed Grooming Kits require unique source IDs')
        for lores in self.allowed_lore_sets:
            if not lores:
                raise ValueError('an allowed Lore set must name actual Lores')
            TalentOwnerFacts(lores=lores)
        for source in self.allowed_perception_sources:
            if type(source) is not GeneratedPerceptionSource:raise TypeError('perception needs its complete allowed source')
            replace(source)
            if any(row.funding.value!='free' for talent in source.talents for row in talent.acquisitions) and not any(value>=4 for value in self.initiative):
                raise ValueError('paid perception Talents require an allowed Initiative of at least four')
            if not any(self._voice_rider_choices(source,self._rider_choices(mount)) for mount in self.mount):
                raise ValueError('perception Origin has no compatible actual mount/rider choice')
        for source in self.allowed_hatred_sources:hatred_group_id(source)
        from towr.domain.hatred_models import validate_group_catalog
        validate_group_catalog(self.allowed_group_sources)
        for source in self.allowed_group_sources:validate_group_memberships(source)
        for source in self.allowed_scrutiny_sources:
            if type(source) is not GeneratedScrutinySource:
                raise TypeError('Scrutinise requires its actual complete acquisition/GM source')
            replace(source)
            if (any(row.funding.value!='free' for talent in source.talents for row in talent.acquisitions)
                    and not any(value>=4 for value in self.initiative)):
                raise ValueError('paid Intense Scrutiny requires an admitted Initiative of at least four')
            if not any(self._voice_rider_choices(source,self._rider_choices(mount)) for mount in self.mount):
                raise ValueError('Scrutinise Origin has no compatible actual mount/rider choice')
        if (type(self.allowed_voice_sources) is not tuple
                or any(type(source) is not GeneratedVoiceSource for source in self.allowed_voice_sources)
                or len(set(self.allowed_voice_sources)) != len(self.allowed_voice_sources)):
            raise TypeError('allowed voice requires distinct complete acquisition/heard-sound sources')
        for source in self.allowed_voice_sources:
            replace(source)
            if (any(row.funding.value != 'free' for row in source.talents[0].acquisitions)
                    and not any(value>=4 for value in self.fellowship)):
                raise ValueError('paid Golden Voice has no eligible Fellowship in the search space')
            if not any(self._voice_rider_choices(source,self._rider_choices(mount)) for mount in self.mount):
                raise ValueError('allowed voice Origin has no compatible actual mount/rider choice')
        if (type(self.allowed_familiar_sources) is not tuple
                or any(type(source) is not GeneratedFamiliarSource for source in self.allowed_familiar_sources)
                or len(set(self.allowed_familiar_sources))!=len(self.allowed_familiar_sources)):
            raise TypeError('allowed Familiar requires distinct complete acquisition/physical sources')
        for source in self.allowed_familiar_sources:
            replace(source)
            if not any(familiar_rider_choices(source,self._rider_choices(mount)) for mount in self.mount):
                raise ValueError('allowed Familiar Origin has no compatible declared mount/rider choice')
        if (type(self.allowed_faith_sources) is not tuple
                or any(type(source) is not GeneratedFaithSource for source in self.allowed_faith_sources)
                or len(set(self.allowed_faith_sources)) != len(self.allowed_faith_sources)):
            raise TypeError('allowed Faith requires distinct complete acquisition/current GM sources')
        for source in self.allowed_faith_sources:
            if replace(source)!=source:
                raise ValueError('allowed Faith source differs from its canonical acquisitions and facts')
            for name in ('weapon_skill','strength','toughness','agility','ballistic_skill','initiative','reason','fellowship'):
                declared=getattr(source.talent_facts,name)
                if declared is not None and declared not in getattr(self,name):
                    raise ValueError('allowed Faith source characteristic is outside the numeric search space: '+name)
            if not any(faith_rider_choices(source,self._rider_choices(mount)) for mount in self.mount):
                raise ValueError('allowed Faith Origin has no compatible declared mount/rider choice')
        if (type(self.allowed_magic_sources) is not tuple
                or any(type(source) is not GeneratedMagicSource for source in self.allowed_magic_sources)
                or len(set(self.allowed_magic_sources)) != len(self.allowed_magic_sources)):
            raise TypeError('allowed Magic requires distinct complete knowledge/acquisition sources')
        for source in self.allowed_magic_sources:
            replace(source)
        if (type(self.allowed_medical_sources) is not tuple
                or any(type(source) is not GeneratedMedicalSource for source in self.allowed_medical_sources)):
            raise TypeError('allowed medical sources require explicit preparation and physical tools')
        for source in self.allowed_medical_sources:
            replace(source)
        if (type(self.injury_policy) is not tuple or not self.injury_policy
                or len(set(self.injury_policy)) != len(self.injury_policy)
                or any(type(value) is not TargetInjuryPolicy or value not in
                    (TargetInjuryPolicy.MINION,TargetInjuryPolicy.CHAMPION) for value in self.injury_policy)):
            raise ValueError('injury_policy requires distinct admitted Minion/Champion choices')
        if (type(self.allowed_oath_sources) is not tuple
                or any(type(source) is not GeneratedOathSource for source in self.allowed_oath_sources)
                or len(set(self.allowed_oath_sources)) != len(self.allowed_oath_sources)):
            raise ValueError('allowed_oath_sources requires distinct exact declared acquisition/GM bundles')
        for source in self.allowed_oath_sources:
            replace(source)
            for name in ('weapon_skill','strength','toughness','agility','ballistic_skill','initiative','reason','fellowship'):
                declared=getattr(source.talent_facts,name)
                if declared is not None and declared not in getattr(self,name):
                    raise ValueError('allowed Oath source characteristic is outside the numeric search space: '+name)
        if (type(self.musician_instrument_hands) is not tuple or not self.musician_instrument_hands
                or any(type(value) is not int or value not in (1,2) for value in self.musician_instrument_hands)
                or len(set(self.musician_instrument_hands)) != len(self.musician_instrument_hands)):
            raise ValueError('musician_instrument_hands requires distinct exact one/two-hand GM choices')
        for name in ('weapon','weapon_count','initial_loaded','scarab_initial_charges'):
            choices=getattr(self,name)
            if type(choices) is not tuple or not choices or len(set(choices)) != len(choices):
                raise ValueError(name+' requires nonempty distinct tuple choices')
        if any(type(value) is not GeneratedWeapon or value is GeneratedWeapon.UNARMED for value in self.weapon):
            raise ValueError('weapon choices must be supported typed weapons')
        if any(type(value) is not int or value < 0 for value in self.weapon_count):
            raise ValueError('weapon_count choices must be exact nonnegative integers')
        if any(type(value) is not int or value < 0 for value in self.scarab_initial_charges):
            raise ValueError('Scarab charges must be exact nonnegative integers')
        if self.ogre_fit_confirmed is not None and type(self.ogre_fit_confirmed) is not bool:
            raise TypeError('Ogre Pistol fit confirmation must be an exact bool or None')
        if GeneratedWeapon.OGRE_PISTOL in self.weapon:
            if self.ogre_fit_confirmed is not True:
                raise ValueError('Ogre Pistol pool requires explicit GM confirmation of fit')
        elif self.ogre_fit_confirmed is not None:
            raise ValueError('Ogre fit confirmation requires an actual Ogre Pistol pool')
        magic_bundles = tuple((source,source.tools) for source in self.allowed_magic_sources)
        magic_bundles += tuple((source.wizard,tuple(dict.fromkeys((*source.wizard.tools,*source.tools))))
            for source in self.allowed_familiar_sources if source.wizard is not None)
        for magic, tools in magic_bundles:
            _validate_dynamic_arcane(magic.wizard)
            requirements = _arcane_staff_requirements(magic)
            if requirements and not initial_spell_equipment_choices(self,tools,requirements,reserved_ids=self.consumable_ids):
                raise ValueError('allowed Staff of Power needs a compatible named Staff slot')
        if any(type(value) is not bool for value in self.initial_loaded):
            raise ValueError('initial_loaded choices must be exact booleans')
        if (type(self.rider_kind) is not tuple or not self.rider_kind
                or any(type(kind) is not RiderKind for kind in self.rider_kind)
                or len(set(self.rider_kind)) != len(self.rider_kind)):
            raise ValueError('rider_kind requires nonempty distinct typed ancestry choices')
        if self.agilulf_code_confirmed is not None and type(self.agilulf_code_confirmed) is not bool:
            raise TypeError('Agilulf scene confirmation must be an exact bool or None')
        if (type(self.weapon_grip) is not tuple or not self.weapon_grip
                or any(type(grip) is not RangedWeaponHands for grip in self.weapon_grip)
                or len(set(self.weapon_grip)) != len(self.weapon_grip)):
            raise ValueError('weapon_grip requires nonempty distinct typed hand choices')
        if (type(self.allowed_talents) is not tuple
                or any(type(t) is not TalentId for t in self.allowed_talents)
                or len(set(self.allowed_talents)) != len(self.allowed_talents)):
            raise ValueError('allowed_talents requires unique supported Talents; empty disables generation')
        if set(self.allowed_talents) & OATH_TALENT_IDS:
            raise ValueError('Honour Bound/Lady require allowed_oath_sources, not a bare allowed_talents identity')
        if set(self.allowed_talents)&{TalentId.HATRED,TalentId.INTENSE_SCRUTINY,TalentId.SECRET_BLOODLINE,TalentId.QUICK_CHANGE}:
            raise ValueError('contextual talents require complete allowed acquisition sources')
        if TalentId.GOLDEN_VOICE in self.allowed_talents:
            raise ValueError('Golden Voice requires allowed_voice_sources, not a bare Talent identity')
        if TalentId.WIZARD in self.allowed_talents:
            raise ValueError('Wizard requires allowed_magic_sources, not a bare allowed_talents identity')
        if TalentId.TOUCHED_BY_THE_WINDS in self.allowed_talents:
            raise ValueError('Touched by the Winds requires allowed_touched_lore_ids')
        if TalentId.FAITH in self.allowed_talents:
            raise ValueError('Faith requires allowed_faith_sources, not a bare allowed_talents identity')
        if TalentId.FAMILIAR in self.allowed_talents:
            raise ValueError('Familiar requires allowed_familiar_sources, not a bare allowed_talents identity')
        from towr.domain.talent_actor_models import NPC_EXECUTABLE_TALENTS
        if not set(self.allowed_talents) <= NPC_EXECUTABLE_TALENTS:
            raise ValueError('allowed_talents includes a Talent without its connected NPC execution owner')
        if any(not {talent.id for talent in source.talents} <= NPC_EXECUTABLE_TALENTS
                for source in self.allowed_oath_sources):
            raise ValueError('allowed Oath source includes a Talent without its connected NPC execution owner')
        for name in (*self._ordinary_names(), *self._ranged_names(), 'initiative','awareness','throwing','reason','recall','fellowship','leadership','charm','stealth','willpower'):
            choices = getattr(self,name)
            if type(choices) is not tuple or not choices or len(set(choices)) != len(choices):
                raise ValueError(f'{name} requires nonempty distinct tuple choices')
            for value in choices:
                if name == 'willpower':
                    if type(value) is not int or not 1 <= value <= 10:
                        raise ValueError('Willpower choices must be exact ratings in 1..10')
                elif name in ('weapon_skill','strength','toughness','agility','ballistic_skill','initiative','reason','fellowship'):
                    if type(value) is not int or value < 1:
                        raise ValueError(f'{name} choices must be positive integers')
                elif name in ('melee','athletics','defence','shooting','dexterity','awareness','throwing','brawn','endurance','leadership','charm','stealth','recall'):
                    if type(value) is not int or not 2 <= value <= 6:
                        raise ValueError(f'{name} choices must be integers in 2..6')
                elif name == 'weapon' and type(value) is not GeneratedWeapon:
                    raise ValueError('weapon choices must be supported typed weapons')
                elif name in ('armour','secondary_armour') and value is not None and type(value) is not BodyArmour:
                    raise ValueError('body armour choices require typed items or None')
                elif name == 'helmet' and value is not None and type(value) is not HelmetKind:
                    raise ValueError('helmet choices require typed items or None')
                elif name == 'shield' and value is not None and type(value) is not ShieldKind:
                    raise ValueError('shield choices require typed items or None')
                elif name == 'barding' and type(value) is not bool:
                    raise ValueError('Barding choices must be exact booleans')
                elif name == 'talisman' and value is not None:
                    if type(value) is not TalismanSource:
                        raise ValueError('Talisman choices require typed complete sources or None')
                    replace(value)
                elif name == 'enchanted_items':
                    validate_enchanted_items(value)
                elif name == 'consumables':
                    validate_consumable_sources(value)
                elif name == 'mount' and value is not None and type(value) is not CombatMount:
                    raise ValueError('mount choices require supported typed components or None')
                elif name == 'abilities':
                    if (type(value) is not tuple or any(type(a) is not GeneratedAbility for a in value)
                            or len(set(value)) != len(value)):
                        raise ValueError('ability groups must be unique supported typed tuples')
        allowed_tools = {tool.id for source in (*self.allowed_medical_sources,*self.allowed_magic_sources,
            *self.allowed_familiar_sources) for tool in source.tools}
        allowed_tools.update(tool.id for tool in self.allowed_grooming_kits)
        allowed_tools.update(tool.id for source in self.allowed_familiar_sources
            if source.wizard is not None for tool in source.wizard.tools)
        for source in self.enchanted_items:
            if source.silver_horn and not (TalentId.BATTLEFIELD_MUSICIAN in self.allowed_talents or any(
                    TalentLoreFact('music',False) in lores for lores in self.allowed_lore_sets)):
                raise ValueError('Silver Horn requires a permitted Music Lore source')
            if source.flying_carpet and (None not in self.mount or False not in self.barding):
                raise ValueError('Flying Carpet needs a legal no-animal-mount, no-Barding choice')
            if source.hail_arrows:
                if not initial_spell_equipment_choices(self,(),_hail_bow_requirements(source),reserved_ids=self.consumable_ids):
                    raise ValueError('Hail of Doom Arrow needs a permitted compatible bow source')
        if self.consumable_ids & allowed_tools:
            raise ValueError('allowed consumable IDs cannot collide with allowed physical tools')
        from towr.application.generated_faith_sources import origin_rider_choices
        if not any(origin_rider_choices(origin,self._rider_choices(mount))
                for origin in self.allowed_origins for mount in self.mount):
            raise ValueError('allowed Origins have no admissible physical mount/rider branch')
        equipment_branches = tuple((weapon,grip) for weapon in self.weapon
            for grip in self._weapon_grips(weapon))
        if None not in self.shield and any(tool.initial_location is WeaponItemLocation.HELD
                and tool.initial_grip in (WeaponGrip.RIGHT,WeaponGrip.BOTH)
                for source in self.allowed_medical_sources for tool in source.tools):
            raise ValueError('held medical tools require a compatible no-Shield generation branch')
        if (any(not generated_weapon_allows_shield(weapon,grip) for weapon,grip in equipment_branches)
                and None not in self.shield and max(self.weapon_count) == 1):
            raise ValueError('two-handed pool items need a no-Shield or carried-item branch')
        if any(shield is not None for shield in self.shield) and not any(generated_weapon_allows_shield(weapon,grip)
                for weapon,grip in equipment_branches) and max(self.weapon_count)>0:
            raise ValueError('Shield choice has no admissible one-handed weapon')
        if all(weapon_printed_damage(WeaponKind(weapon.value),strength=1) is None for weapon in self.weapon) and () not in self.abilities:
            raise ValueError('non-Damage proposals need an admitted empty Damage-secondary group')
        if 0 in self.weapon_count and () not in self.abilities:
            raise ValueError('Unarmed proposal needs an admitted empty Damage-secondary group')
        if all(weapon_printed_damage(WeaponKind(weapon.value),strength=1) is None for weapon in self.weapon) and any(self.abilities):
            raise ValueError('Damage-secondary choices have no admissible numeric weapon')
        if any(not self._body_choices(weapon) for weapon in self.weapon):
            raise ValueError('each weapon choice requires an admissible body-armour combination')
        if any(not any(self._secondary_choices(body,weapon) for weapon in self.weapon)
                for body in self.armour):
            raise ValueError('each body armour choice requires an admissible secondary layer')
        if any(not any(layer in self._secondary_choices(body,weapon)
                    for body in self.armour for weapon in self.weapon)
                for layer in self.secondary_armour):
            raise ValueError('secondary armour choice has no admissible body armour')
        if (BodyArmour.AGILULF in (*self.armour,*self.secondary_armour)
                ) != (self.agilulf_code_confirmed is True):
            raise ValueError('worn Agilulf choice requires its explicit confirmed chivalric scene')
        if self.agilulf_code_confirmed is False:
            raise ValueError('an unconfirmed chivalric scene cannot enable an Agilulf proposal')
        if None in self.mount and False not in self.barding:
            raise ValueError('unmounted choices require an admissible no-Barding loadout')
        if True in self.barding and not any(mount is not None for mount in self.mount):
            raise ValueError('Barding choice has no admissible mounted participant')
        if any(not self._rider_choices(mount) for mount in self.mount):
            raise ValueError('mount choice has no admissible explicit rider ancestry')

    @staticmethod
    def _ranged_names(weapons=None):
        return ranged_rating_names(weapons)

    @staticmethod
    def _common_test_names(weapons, talents=()):
        return common_rating_names(weapons,talents)

    @staticmethod
    def _ordinary_names():
        return ordinary_component_names()

    def _secondary_choices(self, body, weapon=None):
        return secondary_armour_choices(self,body,weapon)

    def _body_choices(self, weapon=None):
        return body_armour_choices(self,weapon)

    def _rider_choices(self, mount):
        return rider_choices(self,mount)

    @staticmethod
    def _source_facts(npc):
        return component_values(npc)

    def _weapon_grips(self, weapon):
        return weapon_grip_choices(self,weapon)

    def _initial_grips(self, kind, shield, *, chivalric=False):
        return initial_weapon_grips(self,kind,shield,chivalric=chivalric)

    @staticmethod
    def _has_throwing(weapons):
        return has_throwing_weapons(weapons)

    def _pose(self, items, shield, *, chivalric=False, tools=()):
        return initial_inventory_pose(self,items,shield,chivalric=chivalric,tools=tools)

    @staticmethod
    def _voice_rider_choices(source, choices):
        from towr.application.generated_faith_sources import origin_rider_choices
        return choices if source.talent_facts is None else origin_rider_choices(source.talent_facts.origin,choices)

    @property
    def consumable_ids(self):
        return frozenset(item.id for supply in self.consumables for item in supply)

    def _build(self,facts,weapons,talents=(),ranged_values=None,*,throwing=None,ballistic_skill=None,rider_kind=None,
               talent_facts=None,tools=(),fellowship=None,leadership=None,oath_context=None,initiative=None,awareness=None,
               reason=None,recall=None,dexterity=None,willpower=None,wizard=None,injury_policy=TargetInjuryPolicy.MINION,medical=None,faith=None,familiar=None,voice=None,groups=(),scrutiny=None,charm=None,perception=None,stealth=None):
        requirements=weapon_ranged_requirements(tuple(item.kind for item in weapons))
        names=self._ranged_names(weapons)
        values={name:(ranged_values[name] if ranged_values is not None and name in ranged_values
                and ranged_values[name] is not None else getattr(self,name)[0]) for name in names}
        if ballistic_skill is not None and 'ballistic_skill' in values:
            values['ballistic_skill']=ballistic_skill
        ranged=(None if requirements is None else GeneratedRangedFacts(
            values['ballistic_skill'],values['shooting'],
            True,True if requirements.firearm else None,True if requirements.firearm else None))
        dexterity=values.get('dexterity') if dexterity is None else dexterity
        common=self._common_test_names(weapons,talents)
        initiative=((talent_facts.initiative if talent_facts is not None and talent_facts.initiative is not None
            else self.initiative[0]) if initiative is None and 'initiative' in common else initiative)
        awareness=(self.awareness[0] if awareness is None and 'awareness' in common else awareness)
        has_throwing=self._has_throwing(weapons)
        throwing=(self.throwing[0] if throwing is None else throwing) if has_throwing else None
        ballistic_skill=((ranged.ballistic_skill if ranged is not None else
            self.ballistic_skill[0] if ballistic_skill is None else ballistic_skill) if has_throwing else None)
        enhancements={item.characteristic for item in facts.get('consumables',())}
        if 'ballistic_skill' in enhancements and ranged is None and ballistic_skill is None:
            ballistic_skill=(talent_facts.ballistic_skill if talent_facts and talent_facts.ballistic_skill is not None
                else self.ballistic_skill[0])
        if 'initiative' in enhancements and initiative is None:
            initiative=(talent_facts.initiative if talent_facts and talent_facts.initiative is not None
                else self.initiative[0])
        if 'reason' in enhancements and reason is None:
            reason=(talent_facts.reason if talent_facts and talent_facts.reason is not None else self.reason[0])
        if 'fellowship' in enhancements and fellowship is None:
            fellowship=(talent_facts.fellowship if talent_facts and talent_facts.fellowship is not None else self.fellowship[0])
        if facts['enchanted_items'].silver_horn:
            if TalentLoreFact('music',False) not in getattr(talent_facts,'lores',()):
                raise ValueError('Silver Horn requires actual Music Lore')
            fellowship=(getattr(talent_facts,'fellowship',None) or self.fellowship[0]) if fellowship is None else fellowship
            leadership=self.leadership[0] if leadership is None else leadership
        main,secondary=facts['armour'],facts['secondary_armour']
        armour=ArmourLoadout(tuple(body for body in (main,secondary) if body is not None),main,
            facts['helmet'],facts['shield'],facts['barding'])
        ordinary={name:value for name,value in facts.items()
            if name not in ('armour','secondary_armour','helmet','shield','barding')}
        rider_choices=self._rider_choices(facts['mount'])
        if familiar is not None:
            from towr.application.generated_faith_sources import origin_rider_choices
            from towr.domain.talent_actor_models import wizard_talent_facts
            rider_choices=origin_rider_choices(wizard_talent_facts(talent_facts,wizard).origin,rider_choices)
            if not rider_choices:raise ValueError('Familiar Origin has no compatible actual mount/rider choice')
        rider_kind=rider_kind if rider_kind in rider_choices else rider_choices[0]
        return GeneratedNpc(**ordinary,weapons=weapons,armour=armour,talents=talents,ranged=ranged,
            throwing=throwing,ballistic_skill=ballistic_skill,rider_kind=rider_kind,
            initiative=initiative,awareness=awareness,
            reason=reason,recall=recall,dexterity=dexterity,willpower=willpower,wizard=wizard,injury_policy=injury_policy,
            medical=medical,faith=faith,familiar=familiar,voice=voice,groups=groups,scrutiny=scrutiny,charm=charm,perception=perception,stealth=stealth,
            talent_facts=talent_facts,tools=tools,fellowship=fellowship,leadership=leadership,oath_context=oath_context,
            agilulf_code_confirmed=self.agilulf_code_confirmed if BodyArmour.AGILULF in armour.body else None)

    def _musician_bundle(self,weapons,*,tools=(),talent_facts=None,fellowship=None,leadership=None,rng=None):
        """Propose explicit independent sources for a new paid music purchase.

        This is generation, not recovery of missing runtime gear from a flag.
        Existing instruments/Lore/actual ratings are retained unchanged.
        """
        choose=lambda values: values[0] if rng is None else rng.choice(values)
        if not any(tool.kind is ToolKind.MUSICIANS_GEAR for tool in tools):
            occupied={item.id for item in weapons}
            occupied.update(item.id for item in tools)
            occupied.update(self.consumable_ids)
            identifier='musicians-gear'
            index=1
            while identifier in occupied:
                identifier='musicians-gear:'+str(index)
                index+=1
            tools=(*tools,ToolItemSource(identifier,ToolKind.MUSICIANS_GEAR,
                choose(self.musician_instrument_hands),WeaponItemLocation.CARRIED,None))
        facts=talent_facts or TalentOwnerFacts()
        music=next((lore for lore in facts.lores if lore.id=='music'),None)
        if music is not None and music.magic:
            raise ValueError('Music instrument use requires ordinary Music Lore, not a magic Lore alias')
        fellowship=(facts.fellowship if facts.fellowship is not None else choose(self.fellowship)
            ) if fellowship is None else fellowship
        leadership=choose(self.leadership) if leadership is None else leadership
        facts=replace(facts,fellowship=fellowship,
            lores=facts.lores if music is not None else (*facts.lores,TalentLoreFact('music',False)),
            equipment=facts.equipment if TalentEquipmentRequirement.MUSICIANS_GEAR in facts.equipment
                else (*facts.equipment,TalentEquipmentRequirement.MUSICIANS_GEAR))
        return dict(tools=tools,talent_facts=facts,fellowship=fellowship,leadership=leadership)

    @staticmethod
    def _spectral_origin_compatible(steed, origin, *sources):
        from towr.domain.pc_spectral_steed_models import spectral_rider_origin_matches
        from towr.domain.talent_actor_models import wizard_talent_facts
        if steed is None:
            return True
        if not spectral_rider_origin_matches(steed.rider_kind,origin):
            return False
        for source in sources:
            if source is None:
                continue
            wizard = getattr(source,'wizard',None)
            if type(wizard) is GeneratedMagicSource:
                wizard = wizard.wizard
            facts = wizard_talent_facts(getattr(source,'talent_facts',None),wizard)
            if facts is not None and not spectral_rider_origin_matches(steed.rider_kind,facts.origin):
                return False
        return True

    def sample(self,rng:Random,*,required_magic:GeneratedMagicSource|None=None,required_faith:GeneratedFaithSource|None=None,
            required_familiar:GeneratedFamiliarSource|None=None,required_voice:GeneratedVoiceSource|None=None,required_scrutiny:GeneratedScrutinySource|None=None,required_perception:GeneratedPerceptionSource|None=None,
            required_spell_items=(),required_spectral_steed=None,required_rust_armour=frozenset(),
            required_touched_lore=None,forbidden_arcane_staff_ids=frozenset(),allow_arcane_body_choices=True,required_ring=False)->GeneratedNpc:
        from towr.application.generated_faith_sources import origin_rider_choices
        from towr.domain.talent_actor_models import wizard_talent_facts
        from towr.domain.pc_taal_ring_models import ring_faith_compatible
        if required_ring and not ring_faith_compatible(required_faith):
            raise ValueError('initial Ring of Taal needs an observed Faith source')
        if required_touched_lore is not None and (required_touched_lore not in self.allowed_touched_lore_ids
                or required_faith is not None):
            raise ValueError('required Touched by the Winds sample needs an allowed Lore without Faith')
        if required_magic is not None and (type(required_magic) is not GeneratedMagicSource
                or required_magic not in self.allowed_magic_sources and (
                    type(required_familiar) is not GeneratedFamiliarSource or required_familiar.wizard != required_magic)):
            raise ValueError('required Magic sample needs a permitted Wizard source')
        magic_origin = (None if required_magic is None else
            wizard_talent_facts(required_magic.talent_facts, required_magic.wizard).origin)
        mount_choices = tuple(mount for mount in self.mount
            if (required_spectral_steed is None or mount is None)
            and (RustObjectKind.BARDING not in required_rust_armour or mount is not None))
        origins=tuple(origin for origin in self.allowed_origins if self._spectral_origin_compatible(required_spectral_steed,origin,
            required_magic,required_faith,required_familiar,required_voice,required_scrutiny,required_perception)
            and origin_sources_compatible(origin,
            required_magic,required_faith,required_familiar,required_voice,required_scrutiny,required_perception)
            and any(origin_rider_choices(magic_origin, origin_rider_choices(origin,self._rider_choices(mount)))
                for mount in mount_choices))
        if required_touched_lore is not None:
            from towr.domain.touched_by_winds_models import generated_touched_talent
            from towr.domain.talent_models import validate_acquired_talents
            touched = generated_touched_talent(required_touched_lore)
            def admits_touched(origin):
                try:
                    validate_acquired_talents((touched,), TalentOwnerFacts(origin=origin))
                    return True
                except ValueError:
                    return False
            origins = tuple(origin for origin in origins if admits_touched(origin))
        if not origins:
            raise ValueError('required acquisition sources have no permitted compatible Origin')
        selected_origin=origins[0] if len(origins)==1 else rng.choice(origins)
        def enchanted_choices(tools, requirements):
            return tuple(source for source in self.enchanted_items
                if (not required_ring or source.ring_of_taal is not None and source.ring_of_taal.strictures_observed)
                and (not source.flying_carpet or None in mount_choices and required_spectral_steed is None)
                and (not (combined:=(*requirements,*_hail_bow_requirements(source))) and not required_rust_armour
                    or initial_spell_equipment_choices(self,tools,combined,
                        required_rust_armour=required_rust_armour,reserved_ids=self.consumable_ids)))

        def compatible(*sources):
            magic = sources[0] or (None if sources[4] is None else sources[4].wizard)
            tools = tuple(dict.fromkeys(tool for source in (magic,sources[1],sources[4])
                if source is not None for tool in source.tools))
            requirements = (*required_spell_items,*_arcane_staff_requirements(magic))
            return ((not required_ring or ring_faith_compatible(sources[3]))
                and (magic is None or magic.wizard.arcane_items.staff_of_power not in forbidden_arcane_staff_ids)
                and _arcane_body_compatible(None if magic is None else magic.wizard,allow_arcane_body_choices)
                and _compatible_preparation_sources(*sources) and origin_sources_compatible(selected_origin,*sources)
                and self._spectral_origin_compatible(required_spectral_steed,selected_origin,*sources)
                and bool(enchanted_choices(tools,requirements))
                and (self.allowed_statuses == (None,) or all(
                    (status := getattr(getattr(source,'talent_facts',None),'status',None)) is None
                    or status in self.allowed_statuses for source in sources)))
        if required_perception is not None and (type(required_perception) is not GeneratedPerceptionSource
                or required_perception not in self.allowed_perception_sources):
            raise ValueError('required perception must retain its admitted complete source')
        perceptions=tuple(source for source in self.allowed_perception_sources
            if compatible(required_magic,None,None,required_faith,required_familiar,required_voice,required_scrutiny,source))
        if required_perception is not None and required_perception not in perceptions:
            raise ValueError('required perception conflicts with another required source')
        perception_source=required_perception if required_perception is not None else rng.choice((None,*perceptions)) if perceptions else None
        if required_faith is not None and (type(required_faith) is not GeneratedFaithSource
                or required_faith not in self.allowed_faith_sources):
            raise ValueError('required Faith sample must retain an actual allowed acquisition source')
        if required_familiar is not None and (type(required_familiar) is not GeneratedFamiliarSource
                or required_familiar not in self.allowed_familiar_sources):
            raise ValueError('required Familiar sample must retain an actual allowed acquisition source')
        if required_voice is not None and (type(required_voice) is not GeneratedVoiceSource
                or required_voice not in self.allowed_voice_sources):
            raise ValueError('required voice sample must retain its actual allowed acquisition source')
        if required_scrutiny is not None and (type(required_scrutiny) is not GeneratedScrutinySource
                or required_scrutiny not in self.allowed_scrutiny_sources):
            raise ValueError('required Scrutinise must retain its admitted actual complete source')
        scrutiny_choices=tuple(source for source in self.allowed_scrutiny_sources
            if compatible(required_magic,None,None,required_faith,required_familiar,required_voice,source,perception_source))
        if required_scrutiny is not None and required_scrutiny not in scrutiny_choices:
            raise ValueError('required Scrutinise conflicts with another required source')
        scrutiny_source=(required_scrutiny if required_scrutiny is not None else
            rng.choice((None,*scrutiny_choices)) if scrutiny_choices else None)
        permitted_familiars=tuple(source for source in self.allowed_familiar_sources
            if compatible(required_magic,None,None,required_faith,source,required_voice,scrutiny_source,perception_source))
        if required_familiar is not None and required_familiar not in permitted_familiars:
            raise ValueError('required Familiar and Faith sources are incompatible')
        familiar_source=(required_familiar if required_familiar is not None else
            rng.choice((None,*permitted_familiars)) if self.allowed_familiar_sources else None)
        magic_sources=tuple(source for source in self.allowed_magic_sources
            if compatible(source,None,None,required_faith,None,required_voice,scrutiny_source,perception_source))
        if familiar_source is not None:
            magic_sources=tuple(source for source in magic_sources
                if compatible(source,None,None,required_faith,familiar_source,required_voice,scrutiny_source,perception_source))
        if required_magic is not None and not compatible(required_magic,None,None,required_faith,familiar_source,
                required_voice,scrutiny_source,perception_source):
            raise ValueError('required Wizard conflicts with another required source')
        magic_source=(required_magic if required_magic is not None else
            familiar_source.wizard if familiar_source is not None and familiar_source.wizard is not None
            else rng.choice((None,*magic_sources)) if self.allowed_magic_sources else None)
        faith_source=(None if required_touched_lore is not None else required_faith if required_faith is not None else
            (rng.choice((None,*tuple(source for source in self.allowed_faith_sources
                if compatible(magic_source,None,None,source,familiar_source,required_voice,scrutiny_source,perception_source)))) if self.allowed_faith_sources else None))
        medical_source=(rng.choice((None,*tuple(source for source in self.allowed_medical_sources
            if compatible(magic_source,source,None,faith_source,familiar_source,required_voice,scrutiny_source,perception_source)))) if self.allowed_medical_sources else None)
        medical=None if medical_source is None else medical_source.medical
        medical_tools=() if medical_source is None else medical_source.tools
        if familiar_source is not None:
            medical_tools=tuple(dict.fromkeys((*medical_tools,*familiar_source.tools)))
        if magic_source is not None:
            medical_tools=tuple(dict.fromkeys((*medical_tools,*magic_source.tools)))
        oath=(rng.choice((None,*tuple(source for source in self.allowed_oath_sources
            if compatible(magic_source,medical_source,source,faith_source,familiar_source,required_voice,scrutiny_source,perception_source)))) if self.allowed_oath_sources else None)
        voices=tuple(source for source in self.allowed_voice_sources if compatible(
            magic_source,medical_source,oath,faith_source,familiar_source,source,scrutiny_source,perception_source))
        if required_voice is not None and required_voice not in voices:
            raise ValueError('required voice conflicts with the actual selected source bundle')
        voice_source=(required_voice if required_voice is not None else rng.choice((None,*voices)) if voices else None)
        facts={name:rng.choice(getattr(self,name)) for name in self._ordinary_names()
            if name not in ('shield','mount','abilities','armour','secondary_armour','barding','talisman','enchanted_items','consumables')}
        for name in ('talisman','enchanted_items','consumables'):
            choices=(enchanted_choices(medical_tools,(*required_spell_items,*_arcane_staff_requirements(magic_source)))
                if name=='enchanted_items' else getattr(self,name))
            if not choices:
                raise ValueError('the selected source bundle has no compatible Enchanted Items equipment')
            facts[name]=choices[0] if len(choices)==1 else rng.choice(choices)
        for source in (oath,faith_source):
            if source is None:
                continue
            for name in ('weapon_skill','strength','toughness','agility'):
                declared=getattr(source.talent_facts,name)
                if declared is not None:
                    facts[name]=declared
        mounts=(mount_choices if faith_source is None else tuple(mount for mount in mount_choices
            if faith_rider_choices(faith_source,self._rider_choices(mount))))
        rider_facts=None
        if familiar_source is not None:
            rider_facts=familiar_source.talent_facts
            for source in (magic_source,faith_source,oath):
                if source is not None:rider_facts=merge_oath_facts(rider_facts,source.talent_facts)
            mounts=tuple(mount for mount in mounts if familiar_rider_choices(familiar_source,
                self._rider_choices(mount),facts=rider_facts,
                wizard=None if magic_source is None else magic_source.wizard))
            if not mounts:raise ValueError('selected Familiar sources have no compatible actual mount/rider choice')
        if voice_source is not None:
            mounts=tuple(mount for mount in mounts if self._voice_rider_choices(voice_source,self._rider_choices(mount)))
            if not mounts:raise ValueError('selected voice has no compatible actual mount/rider choice')
        if scrutiny_source is not None:
            mounts=tuple(mount for mount in mounts if self._voice_rider_choices(scrutiny_source,self._rider_choices(mount)))
            if not mounts:raise ValueError('Scrutinise has no compatible actual mount/rider choice')
        from towr.application.generated_faith_sources import origin_rider_choices
        if perception_source is not None:
            mounts=tuple(mount for mount in mounts if self._voice_rider_choices(perception_source,self._rider_choices(mount)))
        if required_magic is not None:
            mounts=tuple(mount for mount in mounts if origin_rider_choices(magic_origin,self._rider_choices(mount)))
        mounts=tuple(mount for mount in mounts if origin_rider_choices(selected_origin,self._rider_choices(mount)))
        if not mounts:raise ValueError('the actual Origin and source bundle has no allowed mount')
        if facts['enchanted_items'].flying_carpet:
            mounts=tuple(mount for mount in mounts if mount is None)
            if not mounts:raise ValueError('Flying Carpet requires an unmounted compatible rider source')
        facts['mount']=mounts[0] if len(mounts)==1 else rng.choice(mounts)
        if RustObjectKind.HELMET in required_rust_armour:
            if HelmetKind.HELMET not in self.helmet:
                raise ValueError('rust target requires a permitted mundane Helmet')
            facts['helmet'] = HelmetKind.HELMET
        equipment_requirements = (*required_spell_items,*_arcane_staff_requirements(magic_source),
            *_hail_bow_requirements(facts['enchanted_items']))
        if equipment_requirements or required_rust_armour:
            item_ids, kinds, grip, body, layer, shield = select_initial_spell_equipment(
                self,rng,medical_tools,equipment_requirements,required_rust_armour=required_rust_armour,reserved_ids=self.consumable_ids)
            facts.update(armour=body, secondary_armour=layer, shield=shield)
            chivalric = BodyArmour.AGILULF in (body,layer)
        else:
            bodies=self._body_choices()
            facts['armour']=rng.choice(bodies)
            facts['secondary_armour']=rng.choice(self._secondary_choices(facts['armour']))
            chivalric=BodyArmour.AGILULF in (facts['armour'],facts['secondary_armour'])
            count=rng.choice(self.weapon_count)
            tool_right=any(tool.initial_location is WeaponItemLocation.HELD
                and tool.initial_grip in (WeaponGrip.RIGHT,WeaponGrip.BOTH) for tool in medical_tools)
            shields=tuple(shield for shield in self.shield if (shield is None or not tool_right)
                and (not count or any(self._initial_grips(kind,shield,chivalric=chivalric) for kind in self.weapon)))
            if not shields:
                raise ValueError('permitted held medical tools have no compatible Shield choice')
            facts['shield']=rng.choice(shields)
            if count:
                primary=rng.choice(tuple(kind for kind in self.weapon
                    if self._initial_grips(kind,facts['shield'],chivalric=chivalric)))
                grip=rng.choice(self._initial_grips(primary,facts['shield'],chivalric=chivalric))
                kinds=(primary,)+tuple(rng.choice(self.weapon) for _ in range(count-1))
            else:
                grip=None
                kinds=()
            if () not in self.abilities and all(
                    weapon_printed_damage(WeaponKind(kind.value),strength=1) is None for kind in kinds):
                # Every chosen ability group needs a genuine numeric implement.
                numeric=tuple(kind for kind in self.weapon
                    if weapon_printed_damage(WeaponKind(kind.value),strength=1) is not None
                    and (count>1 or self._initial_grips(kind,facts['shield'],chivalric=chivalric)))
                if not numeric:
                    raise ValueError('Damage-secondary proposal has no compatible numeric implement')
                selected=rng.choice(numeric)
                if count==1:
                    kinds=(selected,)
                    grip=rng.choice(self._initial_grips(selected,facts['shield'],chivalric=chivalric))
                else:
                    kinds=(*kinds[:-1],selected)
            item_ids = generated_weapon_source_ids(len(kinds),medical_tools,reserved_ids=self.consumable_ids)
        items=tuple(WeaponItemSource(item_ids[index],WeaponKind(kind.value),
            WeaponItemLocation.HELD if index==0 else WeaponItemLocation.CARRIED,grip if index==0 else None,
            initially_loaded=rng.choice(self.initial_loaded) if weapon_reload_target(WeaponKind(kind.value)) is not None else None,
            initial_charges=rng.choice(self.scarab_initial_charges) if kind is GeneratedWeapon.SCARAB_KNIFE else 0,
            gm_fit_confirmed=self.ogre_fit_confirmed if kind is GeneratedWeapon.OGRE_PISTOL else None)
            for index,kind in enumerate(kinds))
        weapons=self._pose(items,facts['shield'],chivalric=chivalric,tools=medical_tools)
        facts['abilities']=rng.choice(((),) if all(weapon_printed_damage(WeaponKind(kind.value),strength=1) is None for kind in kinds) else self.abilities)
        barding_choices=tuple(value for value in self.barding if (not value or facts['mount'] is not None)
            and (RustObjectKind.BARDING not in required_rust_armour or value))
        if not barding_choices:
            raise ValueError('rust target requires permitted Barding on an actual mount')
        facts['barding']=rng.choice(barding_choices)
        riders=faith_rider_choices(faith_source,self._rider_choices(facts['mount']))
        for source in (voice_source,scrutiny_source,perception_source):
            if source is not None:riders=self._voice_rider_choices(source,riders)
        if familiar_source is not None:
            riders=familiar_rider_choices(familiar_source,riders,facts=rider_facts,
                wizard=None if magic_source is None else magic_source.wizard)
        riders=origin_rider_choices(selected_origin,riders)
        if required_magic is not None:
            riders=origin_rider_choices(magic_origin,riders)
        ranged_values={name:rng.choice(getattr(self,name)) for name in self._ranged_names(weapons)}
        for source in (oath,faith_source):
            if source is None:
                continue
            for name in ('ballistic_skill','initiative'):
                declared=getattr(source.talent_facts,name)
                if declared is not None and name in ranged_values:
                    ranged_values[name]=declared
        declared_fellowship=next((source.talent_facts.fellowship for source in (oath,faith_source)
            if source is not None and source.talent_facts.fellowship is not None),None)
        voice_paid=(voice_source is not None and any(
            row.funding.value != 'free' for row in voice_source.talents[0].acquisitions))
        fellowship_choices=tuple(value for value in self.fellowship if not voice_paid or value>=4)
        talent_facts=(TalentOwnerFacts(fellowship=(declared_fellowship
                if declared_fellowship is not None else rng.choice(fellowship_choices)))
            if set(self.allowed_talents)&{TalentId.ALLIES_IN_ARMS,TalentId.HOLD_THE_LINE} else None)
        if voice_source is not None:
            talent_facts=merge_oath_facts(talent_facts,voice_source.talent_facts or TalentOwnerFacts())
            if talent_facts.fellowship is None:
                paid=any(row.funding.value != 'free' for row in voice_source.talents[0].acquisitions)
                choices=tuple(value for value in self.fellowship if not paid or value>=4)
                if not choices:raise ValueError('paid Golden Voice requires an allowed Fellowship of at least four')
                talent_facts=replace(talent_facts,fellowship=rng.choice(choices))
        if scrutiny_source is not None:
            talent_facts=merge_oath_facts(talent_facts,scrutiny_source.talent_facts or TalentOwnerFacts())
        if perception_source is not None:
            talent_facts=merge_oath_facts(talent_facts,perception_source.talent_facts or TalentOwnerFacts())
        if selected_origin is not None:
            talent_facts=merge_oath_facts(talent_facts,TalentOwnerFacts(origin=selected_origin))
        for source in (oath, familiar_source, magic_source, faith_source):
            if source is not None:
                talent_facts=merge_oath_facts(talent_facts,source.talent_facts)
        if self.allowed_statuses != (None,):
            actual=talent_facts or TalentOwnerFacts()
            alternatives=self.allowed_statuses
            if actual.status is None:
                status=alternatives[0] if len(alternatives)==1 else rng.choice(alternatives)
                actual=replace(actual,status=status)
            elif actual.status not in alternatives:
                raise ValueError('the selected NPC source has a Status outside the allowed tiers')
            talent_facts=actual
        if (TalentId.VOUCH_FOR_THEM in self.allowed_talents and talent_facts is not None
                and talent_facts.fellowship is None
                and talent_facts.status in (TalentStatusTier.SILVER,TalentStatusTier.GOLD)):
            talent_facts=replace(talent_facts,fellowship=rng.choice(self.fellowship))
        initial_reason=None if talent_facts is None else talent_facts.reason
        if self.allowed_lore_sets:
            actual=talent_facts or TalentOwnerFacts()
            compatible_lores=tuple(lores for lores in self.allowed_lore_sets
                if all(lore in actual.lores or all(old.id!=lore.id for old in actual.lores) for lore in lores))
            if facts['enchanted_items'].silver_horn and TalentLoreFact('music',False) not in actual.lores:
                musical=tuple(lores for lores in compatible_lores if TalentLoreFact('music',False) in lores)
                lores=rng.choice(musical) if musical else ()
            else:
                lores=rng.choice(((),*compatible_lores))
            talent_facts=merge_oath_facts(actual,TalentOwnerFacts(lores=lores))
        if set(self.allowed_talents) & {TalentId.CAREFUL_AIM,TalentId.RESOLUTE,TalentId.VALOUR_OF_AGES,
                TalentId.LONGBEARD,TalentId.POLYMATH,TalentId.THIRST_FOR_KNOWLEDGE}:
            if initial_reason is None:
                initial_reason=rng.choice(self.reason)
            talent_facts=replace(talent_facts or TalentOwnerFacts(),reason=initial_reason)
        elif initial_reason is None and (magic_source is not None or faith_source is not None):
            initial_reason=rng.choice(self.reason)
            talent_facts=replace(talent_facts,reason=initial_reason)
        if medical is not None and medical.anatomy_lore:
            actual=talent_facts or TalentOwnerFacts()
            anatomy=TalentLoreFact('anatomy',False)
            talent_facts=replace(actual,lores=tuple(dict.fromkeys((*actual.lores,anatomy))))
        initial_initiative=None
        if set(self.allowed_talents)&{TalentId.EXCEPTIONAL_HEARING,TalentId.KEEN_EYED,
                TalentId.STAND_AND_SHOOT,TalentId.LIGHTNING_REFLEXES}:
            initial_initiative=(talent_facts.initiative
                if talent_facts is not None and talent_facts.initiative is not None else
                ranged_values['initiative'] if 'initiative' in ranged_values else rng.choice(self.initiative))
        sensory_sources=tuple(source for source in (scrutiny_source,perception_source) if source is not None)
        if sensory_sources:
            paid=any(row.funding.value!='free' for source in sensory_sources for talent in source.talents
                for row in talent.acquisitions)
            declared=None if talent_facts is None else talent_facts.initiative
            choices=tuple(value for value in self.initiative if not paid or value>=4)
            initial_initiative=declared if declared is not None else rng.choice(choices)
        horn_needs_music=(facts['enchanted_items'].silver_horn
            and TalentLoreFact('music',False) not in getattr(talent_facts,'lores',()))
        selected_music=TalentId.BATTLEFIELD_MUSICIAN in self.allowed_talents and (horn_needs_music or bool(rng.randrange(2)))
        prerequisite_facts=wizard_talent_facts(talent_facts,None if magic_source is None else magic_source.wizard)
        acquired_prerequisites=() if magic_source is None else (magic_source.talent,)
        throwing_ballistic = ranged_values.get('ballistic_skill')
        if (throwing_ballistic is None and self._has_throwing(weapons)
                and TalentId.QUICK_THROW in self.allowed_talents):
            throwing_ballistic = next((source.talent_facts.ballistic_skill
                for source in (oath, faith_source)
                if source is not None and source.talent_facts.ballistic_skill is not None), None)
            if throwing_ballistic is None:
                throwing_ballistic = rng.choice(self.ballistic_skill)
        def requirements_met(talent):
            if talent is TalentId.COMBAT_SURGEON:
                return medical is not None and medical.anatomy_lore
            return generated_talent_requirements_met(talent,
                weapon_skill=facts['weapon_skill'],strength=facts['strength'],toughness=facts['toughness'],agility=facts['agility'],
                ballistic_skill=throwing_ballistic,
                fellowship=None if talent_facts is None else talent_facts.fellowship,
                reason=None if talent_facts is None else talent_facts.reason,
                initiative=initial_initiative,
                acquired_talents=acquired_prerequisites,talent_facts=prerequisite_facts)
        perception_talents = () if perception_source is None else perception_source.talents
        perception_ids = {row.id for row in perception_talents}
        talents=tuple(generated_talent_acquisition(t) for t in self.allowed_talents if t is not TalentId.UNBREAKABLE
            if (t is TalentId.BATTLEFIELD_MUSICIAN and selected_music)
            or (t is not TalentId.BATTLEFIELD_MUSICIAN and t not in perception_ids
                and requirements_met(t) and rng.randrange(2)))
        if (TalentId.UNBREAKABLE in self.allowed_talents and any(t.id is TalentId.RESOLUTE for t in talents)
                and rng.randrange(2)):
            talents=(*talents,generated_talent_acquisition(TalentId.UNBREAKABLE))
        music=(self._musician_bundle(weapons,tools=medical_tools,talent_facts=talent_facts,rng=rng)
            if selected_music else dict(talent_facts=talent_facts,tools=medical_tools))
        talents=(*talents,*(oath.talents if oath is not None else ()),
            *((magic_source.talent,) if magic_source is not None else ()),
            *((familiar_source.talent,) if familiar_source is not None else ()),
            *(faith_source.talents if faith_source is not None else ()),
            *(voice_source.talents if voice_source is not None else ()),
            *(scrutiny_source.talents if scrutiny_source is not None else ()),
            *perception_talents)
        if self.allowed_bloodlines:
            from towr.domain.pc_social_identity_models import generated_bloodline
            bloodline=rng.choice((None,*self.allowed_bloodlines))
            if bloodline is not None:
                talents=(*talents,generated_bloodline(bloodline))
        if self.allowed_grooming_kits:
            used_ids={tool.id for tool in music['tools']} | {item.id for item in weapons}
            kit=rng.choice((None,*(tool for tool in self.allowed_grooming_kits if tool.id not in used_ids)))
            if kit is not None:
                music['tools']=(*music['tools'],kit)
                talents=(*talents,generated_talent_acquisition(TalentId.QUICK_CHANGE))
        if (self.allowed_touched_lore_ids and not any(t.id is TalentId.FAITH for t in talents)
                and music['talent_facts'] is not None):
            from towr.domain.touched_by_winds_models import generated_touched_talent
            from towr.domain.talent_models import validate_acquired_talents
            lore = required_touched_lore if required_touched_lore is not None else rng.choice((None, *self.allowed_touched_lore_ids))
            if lore is not None:
                touched = generated_touched_talent(lore)
                try:
                    validate_acquired_talents((touched,), music['talent_facts'])
                except ValueError:
                    pass
                else:
                    talents = (*talents, touched)
        if any(t.id is TalentId.HOLD_THE_LINE for t in talents):
            if music.get('fellowship') is None:music['fellowship']=talent_facts.fellowship
            if music.get('leadership') is None:music['leadership']=rng.choice(self.leadership)
        scrutiny_skills=(() if scrutiny_source is None else tuple(row.skill for row in scrutiny_source.scrutiny.opportunities))
        if Skill.CHARM in scrutiny_skills and music.get('fellowship') is None:
            music['fellowship']=(music['talent_facts'].fellowship if music.get('talent_facts') is not None
                and music['talent_facts'].fellowship is not None else rng.choice(self.fellowship))
        hatred=(rng.choice((None,*self.allowed_hatred_sources)) if self.allowed_hatred_sources else None)
        if hatred is not None:talents=(*talents,hatred)
        groups=(rng.choice(((),*self.allowed_group_sources)) if self.allowed_group_sources else ())
        common_names=tuple(dict.fromkeys((*self._common_test_names(weapons,talents),
            *(('initiative','reason','recall','dexterity') if medical is not None else ()),
            *(('initiative','dexterity') if any(t.id is TalentId.QUICK_CHANGE for t in talents) else ()),
            *(('initiative',) if scrutiny_source is not None else ()),
            *(('awareness',) if Skill.AWARENESS in scrutiny_skills or perception_source is not None
                or any(t.id is TalentId.KEEN_EYED for t in talents) else ()))))
        if magic_source is not None and magic_source.wizard.arcane_items.crystal_ball:
            common_names=tuple(dict.fromkeys((*common_names,'initiative','awareness')))
        common={name:(initial_initiative if name=='initiative' and initial_initiative is not None else
            oath.talent_facts.initiative if name=='initiative' and oath is not None
            and oath.talent_facts.initiative is not None else initial_reason if name=='reason' and initial_reason is not None
            else ranged_values['dexterity'] if name=='dexterity' and 'dexterity' in ranged_values
            else rng.choice(getattr(self,name)))
            for name in common_names}
        if initial_reason is not None:
            common.setdefault('reason',initial_reason)
        touched = any(t.id is TalentId.TOUCHED_BY_THE_WINDS for t in talents)
        if touched and 'reason' not in common:
            common['reason'] = rng.choice(self.reason)
        role=self.injury_policy[0] if len(self.injury_policy)==1 else rng.choice(self.injury_policy)
        return self._build(facts,weapons,talents,ranged_values,
            **common,
            injury_policy=role,groups=groups,
            scrutiny=None if scrutiny_source is None else scrutiny_source.scrutiny,
            charm=rng.choice(self.charm) if Skill.CHARM in scrutiny_skills else None,
            perception=None if perception_source is None else perception_source.perception,
            medical=medical,faith=None if faith_source is None else faith_source.faith,
            familiar=None if familiar_source is None else familiar_source.familiar,
            voice=None if voice_source is None else voice_source.voice,
            wizard=None if magic_source is None else magic_source.wizard,
            willpower=(rng.choice(self.willpower) if touched or magic_source is not None or faith_source is not None
                or any(t.id in (TalentId.VALOUR_OF_AGES,TalentId.LONGBEARD) for t in talents) else None),
            oath_context=None if oath is None else oath.context,
            throwing=rng.choice(self.throwing) if self._has_throwing(weapons) else None,
            ballistic_skill=((throwing_ballistic or next((source.talent_facts.ballistic_skill
                for source in (oath,faith_source) if source is not None and source.talent_facts.ballistic_skill is not None),
                None) or rng.choice(self.ballistic_skill))
                if self._has_throwing(weapons) else None),rider_kind=rng.choice(riders),**music)

    def mutate(self,npc:GeneratedNpc,rng:Random,*,required_lores:frozenset[str]=frozenset(),required_spell_items=(),minimum_wizard_level=0,required_spectral_steed=None,required_rust_armour=frozenset(),forbidden_talents=frozenset(),required_casting_choice=False,human_wizard_required=False,abandonment_touched_lores=frozenset(),required_scroll_actor=None,required_scroll_rounds=(),forbidden_arcane_staff_ids=frozenset(),allow_arcane_body_choices=True,required_ring=False)->GeneratedNpc:
        if type(npc) is not GeneratedNpc or not self.contains(npc):
            raise ValueError('mutation requires an admitted member of this component space')
        facts=self._source_facts(npc)
        ranged_values=None if npc.ranged is None else {
            name:getattr(npc,name) if name=='dexterity' else getattr(npc.ranged,name)
            for name in self._ranged_names(npc.weapons)}
        variable=[]
        def admit(label,newfacts=facts,items=None,**kwargs):
            try:
                weapons=npc.weapons if items is None else items
                if label in ('weapon','grip','add','remove','shield','armour','secondary_armour'):
                    weapons=self._pose(weapons,newfacts['shield'],chivalric=BodyArmour.AGILULF in (
                        newfacts['armour'],newfacts['secondary_armour']),tools=npc.tools)
                candidate=self._build(newfacts,weapons,npc.talents,ranged_values,
                    throwing=npc.throwing,ballistic_skill=npc.ballistic_skill,rider_kind=npc.rider_kind,
                    initiative=npc.initiative,awareness=npc.awareness,
                    reason=npc.reason,recall=npc.recall,dexterity=npc.dexterity,injury_policy=npc.injury_policy,
                    medical=npc.medical,willpower=npc.willpower,wizard=npc.wizard,faith=npc.faith,familiar=npc.familiar,voice=npc.voice,
                    groups=npc.groups,scrutiny=npc.scrutiny,charm=npc.charm,perception=npc.perception,stealth=npc.stealth,
                    talent_facts=npc.talent_facts,tools=npc.tools,fellowship=npc.fellowship,
                    leadership=npc.leadership,oath_context=npc.oath_context,**kwargs)
                if candidate!=npc and self.contains(candidate):
                    variable.append(candidate)
            except (ValueError,TypeError):
                pass
        for name in self._ordinary_names():
            if name in ('brawn','endurance') and getattr(npc,name) is None:
                continue
            for value in getattr(self,name):
                if value!=facts[name]:
                    admit(name,facts|{name:value})
        for index,item in enumerate(npc.weapons):
            for kind in self.weapon:
                if kind.value!=item.kind.value:
                    loaded=(item.initially_loaded if item.initially_loaded in self.initial_loaded else self.initial_loaded[0]
                        ) if weapon_reload_target(WeaponKind(kind.value)) is not None else None
                    new=WeaponItemSource(item.id,WeaponKind(kind.value),WeaponItemLocation.CARRIED,None,initially_loaded=loaded,
                        initial_charges=self.scarab_initial_charges[0] if kind is GeneratedWeapon.SCARAB_KNIFE else 0,
                        gm_fit_confirmed=self.ogre_fit_confirmed if kind is GeneratedWeapon.OGRE_PISTOL else None)
                    admit('weapon',items=npc.weapons[:index]+(new,)+npc.weapons[index+1:])
            if item.kind is WeaponKind.SCARAB_KNIFE:
                for charges in self.scarab_initial_charges:
                    if charges != item.initial_charges:
                        admit('scarab',items=npc.weapons[:index]+(replace(item,initial_charges=charges),)+npc.weapons[index+1:])
            if item.initially_loaded is not None:
                for loaded in self.initial_loaded:
                    if loaded is not item.initially_loaded:
                        admit('charge',items=npc.weapons[:index]+(replace(item,initially_loaded=loaded),)+npc.weapons[index+1:])
            if item.initial_location is WeaponItemLocation.HELD and weapon_profile(item.kind).variable_grip:
                for grip in self._initial_grips(GeneratedWeapon(item.kind.value),facts['shield']):
                    if grip is not item.initial_grip:
                        admit('grip',items=npc.weapons[:index]+(replace(item,initial_grip=grip),)+npc.weapons[index+1:])
        size=len(npc.weapons)
        for count in self.weapon_count:
            if count>size:
                # One finite add proposal per pool kind, without a Cartesian loadout grid.
                occupied = self.consumable_ids | {item.id for item in (*npc.weapons,*npc.tools)}
                next_id=max((int(identifier[5:]) for identifier in occupied
                    if identifier.startswith('item:') and identifier[5:].isdigit()),default=0)+1
                for kind in self.weapon:
                    added=tuple(WeaponItemSource('item:'+str(next_id+i),WeaponKind(kind.value),WeaponItemLocation.CARRIED,None,
                        initially_loaded=self.initial_loaded[0] if weapon_reload_target(WeaponKind(kind.value)) is not None else None,
                        initial_charges=self.scarab_initial_charges[0] if kind is GeneratedWeapon.SCARAB_KNIFE else 0,
                        gm_fit_confirmed=self.ogre_fit_confirmed if kind is GeneratedWeapon.OGRE_PISTOL else None)
                        for i in range(count-size))
                    admit('add',items=npc.weapons+added)
            elif count<size:
                for start in range(size-count+1):
                    admit('remove',items=npc.weapons[:start]+npc.weapons[start+size-count:])
        for kind in self._rider_choices(npc.mount):
            if kind is not npc.rider_kind:
                variable.append(replace(npc,rider_kind=kind))
        if npc.ranged is not None:
            for name in self._ranged_names(npc.weapons):
                for value in getattr(self,name):
                    if value!=(npc.dexterity if name=='dexterity' else getattr(npc.ranged,name)):
                        changes=({'dexterity':value} if name=='dexterity' else {'ranged':replace(npc.ranged,**{name:value})})
                        if name=='ballistic_skill' and npc.ballistic_skill is not None:
                            changes['ballistic_skill']=value
                        # The current source was admitted above. A proposed
                        # lower BS may invalidate an owned Talent; omit that
                        # neighbour without repairing the submitted source.
                        try:
                            variable.append(replace(npc,**changes))
                        except (ValueError,TypeError):
                            pass
        for name in ('initiative','awareness','recall','willpower'):
            if getattr(npc,name) is not None:
                for value in getattr(self,name):
                    if value!=getattr(npc,name):
                        try:
                            changes={name:value}
                            if name=='initiative' and npc.talent_facts is not None and npc.talent_facts.initiative is not None:
                                changes['talent_facts']=replace(npc.talent_facts,initiative=value)
                            variable.append(replace(npc,**changes))
                        except (ValueError,TypeError):
                            pass
        if self._has_throwing(npc.weapons):
            for value in self.throwing:
                if value!=npc.throwing:
                    variable.append(replace(npc,throwing=value))
            if npc.ranged is None:
                for value in self.ballistic_skill:
                    if value!=npc.ballistic_skill:
                        try:
                            variable.append(replace(npc,ballistic_skill=value))
                        except (ValueError,TypeError):
                            pass
        reason=npc.reason if npc.reason is not None else None if npc.talent_facts is None else npc.talent_facts.reason
        if TalentId.CAREFUL_AIM in self.allowed_talents or reason is not None:
            for value in self.reason:
                if value != reason:
                    try:
                        candidate=replace(npc,reason=value,talent_facts=replace(npc.talent_facts or TalentOwnerFacts(),reason=value))
                        if self.contains(candidate):
                            variable.append(candidate)
                    except (ValueError,TypeError):
                        pass
        fellowship=None if npc.talent_facts is None else npc.talent_facts.fellowship
        if TalentId.ALLIES_IN_ARMS in self.allowed_talents or fellowship is not None or npc.fellowship is not None:
            for value in self.fellowship:
                if value != fellowship:
                    try:
                        changes=dict(talent_facts=replace(npc.talent_facts or TalentOwnerFacts(),fellowship=value))
                        if npc.fellowship is not None:
                            changes['fellowship']=value
                        variable.append(replace(npc,**changes))
                    except (ValueError,TypeError):
                        pass
        for name in ('leadership','charm','stealth'):
            if getattr(npc,name) is not None:
                for value in getattr(self,name):
                    if value!=getattr(npc,name):
                        variable.append(replace(npc,**{name:value}))
        for index,item in enumerate(npc.tools):
            if (item.kind is not ToolKind.MUSICIANS_GEAR
                    or any(item in source.tools for source in (*self.allowed_medical_sources,*self.allowed_familiar_sources))):
                continue
            for hands in self.musician_instrument_hands:
                if hands!=item.hands_required:
                    try:
                        grip=(None if item.initial_location is WeaponItemLocation.CARRIED else
                            WeaponGrip.BOTH if hands==2 else WeaponGrip.LEFT)
                        tool=replace(item,hands_required=hands,initial_grip=grip)
                        variable.append(replace(npc,tools=npc.tools[:index]+(tool,)+npc.tools[index+1:]))
                    except (ValueError,TypeError):
                        pass
        for role in self.injury_policy:
            if role is not npc.injury_policy:
                variable.append(replace(npc,injury_policy=role,
                    endurance=self.endurance[0] if role is TargetInjuryPolicy.CHAMPION and npc.endurance is None else npc.endurance))
        if self.allowed_medical_sources or npc.medical is not None:
            previous=next((source for source in self.allowed_medical_sources
                if matches_medical_source(npc,source)),None)
            owned=() if previous is None else previous.tools
            retained=tuple(item for item in npc.tools if item not in owned)
            for source in (None,*self.allowed_medical_sources):
                medical=None if source is None else source.medical
                if medical==npc.medical and (source is None or source==previous):
                    continue
                try:
                    tools=(*retained,*(() if source is None else source.tools))
                    medical_facts=npc.talent_facts or TalentOwnerFacts()
                    lores=tuple(lore for lore in medical_facts.lores if lore.id!='anatomy')
                    if medical is not None and medical.anatomy_lore:
                        lores=(*lores,TalentLoreFact('anatomy',False))
                    medical_facts=replace(medical_facts,lores=lores)
                    changes=dict(medical=medical,tools=tools,talent_facts=medical_facts)
                    if medical is not None:
                        for name in ('initiative','reason','recall','dexterity'):
                            changes[name]=getattr(npc,name) if getattr(npc,name) is not None else (
                                medical_facts.reason if name=='reason' and medical_facts.reason is not None else getattr(self,name)[0])
                    changes['weapons']=self._pose(npc.weapons,npc.shield,chivalric=BodyArmour.AGILULF in npc.armour.body,tools=tools)
                    candidate=replace(npc,**changes)
                    if self.contains(candidate):variable.append(candidate)
                except (TypeError,ValueError):
                    pass
        perception_ids = {entry.id for source in self.allowed_perception_sources
            if npc.perception is not None and matches_perception_source(npc,source) for entry in source.talents}
        for talent in self.allowed_talents:
            if talent in perception_ids:continue
            owned={entry.id:entry for entry in npc.talents}
            selected=(*tuple(owned.get(t) or generated_talent_acquisition(t)
                for t in self.allowed_talents if (t in owned)!=(t is talent)),
                *(entry for entry in npc.talents if entry.id in OATH_TALENT_IDS
                    or entry.id in (TalentId.WIZARD,TalentId.FAITH,TalentId.FAMILIAR,TalentId.GOLDEN_VOICE,TalentId.HATRED,TalentId.INTENSE_SCRUTINY,TalentId.TOUCHED_BY_THE_WINDS)
                    or entry.id in perception_ids and entry.id not in self.allowed_talents))
            # Readmit the full acquisitions, including explicit creation-free
            # waivers, rather than reinterpreting an existing source as paid.
            try:
                music=(self._musician_bundle(npc.weapons,tools=npc.tools,talent_facts=npc.talent_facts,
                    fellowship=npc.fellowship,leadership=npc.leadership)
                    if talent is TalentId.BATTLEFIELD_MUSICIAN and talent not in owned else {})
                if talent is TalentId.HOLD_THE_LINE and talent not in owned:
                    actual=npc.fellowship if npc.fellowship is not None else (
                        None if npc.talent_facts is None else npc.talent_facts.fellowship)
                    if actual is None:
                        actual=next((value for value in self.fellowship if value>=4),None)
                    if actual is None:continue
                    music.update(fellowship=actual,leadership=npc.leadership if npc.leadership is not None else self.leadership[0])
                common={name:(getattr(npc,name) if getattr(npc,name) is not None else
                    npc.talent_facts.initiative if name=='initiative' and npc.talent_facts is not None
                    and npc.talent_facts.initiative is not None else getattr(self,name)[0])
                    for name in self._common_test_names(npc.weapons,selected)}
                if talent in (TalentId.RESOLUTE,TalentId.VALOUR_OF_AGES,TalentId.LONGBEARD,
                        TalentId.POLYMATH,TalentId.THIRST_FOR_KNOWLEDGE) and talent not in owned:
                    reason = npc.reason if npc.reason is not None else getattr(npc.talent_facts,'reason',None)
                    reasons = self.reason if reason is None else (reason,)
                    for rating in reasons:
                        changes = common | {'reason': rating}
                        if talent in (TalentId.VALOUR_OF_AGES,TalentId.LONGBEARD) and npc.willpower is None:
                            changes['willpower'] = self.willpower[0]
                        try:
                            variable.append(replace(npc,talents=selected,**music,**changes))
                        except (ValueError,TypeError):
                            pass
                elif (talent in (TalentId.EXCEPTIONAL_HEARING,TalentId.KEEN_EYED,TalentId.STAND_AND_SHOOT,
                        TalentId.LIGHTNING_REFLEXES) and talent not in owned and npc.initiative is None
                        and (npc.talent_facts is None or npc.talent_facts.initiative is None)):
                    for value in self.initiative:
                        try:
                            variable.append(replace(npc,talents=selected,**music,**(common|{'initiative':value})))
                        except (ValueError,TypeError):
                            pass
                else:
                    variable.append(replace(npc,talents=selected,**music,**common))
            except (ValueError,TypeError):
                pass
        if self.allowed_oath_sources or npc.oath_context is not None:
            ordinary=tuple(entry for entry in npc.talents if entry.id not in OATH_TALENT_IDS)
            for oath in (None,*self.allowed_oath_sources):
                try:
                    candidate=replace(npc,talents=(*ordinary,*(oath.talents if oath is not None else ())),
                        oath_context=None if oath is None else oath.context,
                        talent_facts=npc.talent_facts if oath is None else merge_oath_facts(npc.talent_facts,oath.talent_facts))
                    if candidate!=npc and self.contains(candidate):
                        variable.append(candidate)
                except (ValueError,TypeError):
                    pass
            variable=[candidate for candidate in variable if self.contains(candidate)]
        if self.allowed_medical_sources or npc.medical is not None:
            variable=[candidate for candidate in variable if self.contains(candidate)]
        if self.allowed_magic_sources or npc.wizard is not None:
            ordinary=tuple(entry for entry in npc.talents if entry.id is not TalentId.WIZARD)
            for source in (None,*self.allowed_magic_sources):
                try:
                    tools=tuple(dict.fromkeys((*tuple(tool for tool in npc.tools if not any(
                        tool in old.tools and matches_magic_source(npc,old) for old in self.allowed_magic_sources)
                        or any(tool in familiar.tools and matches_familiar_source(npc,familiar)
                            for familiar in self.allowed_familiar_sources)),*(() if source is None else source.tools))))
                    weapons = npc.weapons if tools == npc.tools else self._pose(npc.weapons,npc.shield,
                        chivalric=BodyArmour.AGILULF in npc.armour.body,tools=tools)
                    candidate=replace(npc,
                        wizard=None if source is None else source.wizard,
                        tools=tools,weapons=weapons,
                        initiative=npc.initiative if npc.initiative is not None or source is None or not source.wizard.arcane_items.crystal_ball else self.initiative[0],
                        awareness=npc.awareness if npc.awareness is not None or source is None or not source.wizard.arcane_items.crystal_ball else self.awareness[0],
                        talents=(*ordinary,*(() if source is None else (source.talent,))),
                        reason=npc.reason if npc.reason is not None or source is None else self.reason[0],
                        willpower=npc.willpower if npc.willpower is not None or source is None else self.willpower[0],
                        talent_facts=npc.talent_facts if source is None else merge_oath_facts(npc.talent_facts,source.talent_facts))
                    if candidate!=npc and self.contains(candidate):
                        variable.append(candidate)
                except (ValueError,TypeError):
                    pass
            variable=[candidate for candidate in variable if self.contains(candidate)]
        if self.allowed_faith_sources or npc.faith is not None:
            ordinary=tuple(entry for entry in npc.talents if entry.id is not TalentId.FAITH)
            for source in (None,*self.allowed_faith_sources):
                if source is not None and npc.wizard is not None:
                    continue
                try:
                    current_facts=npc.talent_facts if source is None else merge_oath_facts(npc.talent_facts,source.talent_facts)
                    candidate=replace(npc,faith=None if source is None else source.faith,
                        talents=(*ordinary,*(() if source is None else source.talents)),
                        reason=npc.reason if npc.reason is not None or source is None else (
                            current_facts.reason if current_facts.reason is not None else self.reason[0]),
                        willpower=npc.willpower if npc.willpower is not None or source is None else self.willpower[0],
                        endurance=npc.endurance if npc.endurance is not None or source is None else self.endurance[0],
                        talent_facts=current_facts)
                    if candidate!=npc and self.contains(candidate):
                        variable.append(candidate)
                except (ValueError,TypeError):
                    pass
            variable=[candidate for candidate in variable if self.contains(candidate)]
        if self.allowed_familiar_sources or npc.familiar is not None:
            previous=next((source for source in self.allowed_familiar_sources if matches_familiar_source(npc,source)),None)
            owned=() if previous is None else (*previous.tools,*(() if previous.wizard is None else previous.wizard.tools))
            retained=tuple(item for item in npc.tools if item not in owned or any(
                item in medical.tools and matches_medical_source(npc,medical) for medical in self.allowed_medical_sources))
            ordinary=tuple(entry for entry in npc.talents if entry.id is not TalentId.FAMILIAR)
            for source in (None,*self.allowed_familiar_sources):
                if source==previous:continue
                try:
                    wizard=npc.wizard
                    selected=ordinary
                    bundled=None if source is None else source.wizard
                    if bundled is not None:
                        wizard=bundled.wizard
                        selected=tuple(entry for entry in selected if entry.id is not TalentId.WIZARD)+(bundled.talent,)
                    elif previous is not None and previous.wizard is not None and not any(
                            matches_magic_source(npc,magic) for magic in self.allowed_magic_sources):
                        wizard=None
                        selected=tuple(entry for entry in selected if entry.id is not TalentId.WIZARD)
                    facts=npc.talent_facts
                    if source is not None:facts=merge_oath_facts(facts,source.talent_facts)
                    if bundled is not None:facts=merge_oath_facts(facts,bundled.talent_facts)
                    tools=tuple(dict.fromkeys((*retained,*(() if source is None else source.tools),
                        *(() if bundled is None else bundled.tools))))
                    if wizard is not None and bundled is None:
                        tools=tuple(dict.fromkeys((*tools,*(tool for magic in self.allowed_magic_sources
                            if magic.wizard==wizard for tool in magic.tools))))
                    riders=familiar_rider_choices(source,self._rider_choices(npc.mount),facts=facts,wizard=wizard)
                    if not riders:continue
                    candidate=replace(npc,talents=(*selected,*(() if source is None else (source.talent,))),
                        familiar=None if source is None else source.familiar,wizard=wizard,tools=tools,talent_facts=facts,
                        initiative=npc.initiative if npc.initiative is not None or wizard is None or not wizard.arcane_items.crystal_ball else self.initiative[0],
                        awareness=npc.awareness if npc.awareness is not None or wizard is None or not wizard.arcane_items.crystal_ball else self.awareness[0],
                        rider_kind=npc.rider_kind if npc.rider_kind in riders else riders[0],
                        reason=npc.reason if npc.reason is not None or wizard is None else self.reason[0],
                        willpower=npc.willpower if npc.willpower is not None or wizard is None else self.willpower[0],
                        weapons=self._pose(npc.weapons,npc.shield,
                            chivalric=BodyArmour.AGILULF in npc.armour.body,tools=tools))
                    if candidate!=npc and self.contains(candidate):variable.append(candidate)
                except (TypeError,ValueError):pass
            variable=[candidate for candidate in variable if self.contains(candidate)]
        for origin in self.allowed_origins:
            if origin is None:continue
            try:
                candidate=replace(npc,talent_facts=replace(npc.talent_facts or TalentOwnerFacts(),origin=origin))
                if candidate!=npc and self.contains(candidate):variable.append(candidate)
            except (TypeError,ValueError):pass
        if self.allowed_statuses != (None,):
            for status in self.allowed_statuses:
                try:
                    facts=replace(npc.talent_facts or TalentOwnerFacts(),status=status)
                    candidate=replace(npc,talent_facts=facts)
                    if candidate!=npc and self.contains(candidate):variable.append(candidate)
                except (TypeError,ValueError):pass
        if self.allowed_perception_sources or npc.perception is not None:
            ordinary=tuple(t for t in npc.talents if t.id not in perception_ids)
            for source in (None,*self.allowed_perception_sources):
                try:
                    facts=npc.talent_facts if source is None else merge_oath_facts(
                        npc.talent_facts,source.talent_facts or TalentOwnerFacts())
                    supplied=() if source is None else source.talents
                    supplied_ids={row.id for row in supplied}
                    changes=dict(talents=(*(row for row in ordinary if row.id not in supplied_ids),*supplied),
                        perception=None if source is None else source.perception,talent_facts=facts)
                    if source is not None:
                        paid=any(row.funding.value!='free' for talent in source.talents for row in talent.acquisitions)
                        if npc.initiative is None or paid and npc.initiative < 4:
                            declared = getattr(facts,'initiative',None)
                            if declared is not None and paid and declared < 4:
                                continue
                            changes['initiative']=(declared if declared is not None else
                                next(value for value in self.initiative if not paid or value>=4))
                        if npc.awareness is None:changes['awareness']=self.awareness[0]
                    candidate=replace(npc,**changes)
                    if candidate!=npc and self.contains(candidate):variable.append(candidate)
                except (TypeError,ValueError):pass
            variable=[candidate for candidate in variable if self.contains(candidate)]
        if self.allowed_group_sources or npc.groups:
            for groups in ((),*self.allowed_group_sources):
                candidate=replace(npc,groups=groups)
                if candidate!=npc and self.contains(candidate):variable.append(candidate)
        if self.allowed_hatred_sources or any(t.id is TalentId.HATRED for t in npc.talents):
            ordinary=tuple(t for t in npc.talents if t.id is not TalentId.HATRED)
            for source in (None,*self.allowed_hatred_sources):
                candidate=replace(npc,talents=(*ordinary,*(() if source is None else (source,))))
                if candidate!=npc and self.contains(candidate):variable.append(candidate)
        if self.allowed_bloodlines:
            from towr.domain.pc_social_identity_models import generated_bloodline
            ordinary=tuple(t for t in npc.talents if t.id is not TalentId.SECRET_BLOODLINE)
            for talent in ((),*((generated_bloodline(value),) for value in self.allowed_bloodlines)):
                candidate=replace(npc,talents=(*ordinary,*talent))
                if candidate!=npc and self.contains(candidate):variable.append(candidate)
        if self.allowed_grooming_kits:
            ordinary=tuple(t for t in npc.talents if t.id is not TalentId.QUICK_CHANGE)
            tools=tuple(item for item in npc.tools if item not in self.allowed_grooming_kits)
            used={item.id for item in (*tools,*npc.weapons)}
            for kit in (None,*(item for item in self.allowed_grooming_kits if item.id not in used)):
                if kit is None:
                    candidate=replace(npc,talents=ordinary,tools=tools)
                else:
                    candidate=replace(npc,talents=(*ordinary,generated_talent_acquisition(TalentId.QUICK_CHANGE)),
                        tools=(*tools,kit),initiative=npc.initiative or self.initiative[0],
                        dexterity=npc.dexterity or self.dexterity[0])
                if candidate!=npc and self.contains(candidate):variable.append(candidate)
        if self.allowed_scrutiny_sources or npc.scrutiny is not None:
            ordinary=tuple(t for t in npc.talents if t.id is not TalentId.INTENSE_SCRUTINY)
            for source in (None,*self.allowed_scrutiny_sources):
                try:
                    facts=npc.talent_facts if source is None else merge_oath_facts(
                        npc.talent_facts,source.talent_facts or TalentOwnerFacts())
                    changes=dict(talents=(*ordinary,*(() if source is None else source.talents)),
                        scrutiny=None if source is None else source.scrutiny,talent_facts=facts)
                    if source is not None:
                        if npc.initiative is None:
                            paid=any(row.funding.value!='free' for talent in source.talents for row in talent.acquisitions)
                            changes['initiative']=(getattr(facts,'initiative',None) or
                                next(value for value in self.initiative if not paid or value>=4))
                        skills={row.skill for row in source.scrutiny.opportunities}
                        if Skill.AWARENESS in skills and npc.awareness is None:changes['awareness']=self.awareness[0]
                        if Skill.CHARM in skills:
                            if npc.charm is None:changes['charm']=self.charm[0]
                            if npc.fellowship is None:changes['fellowship']=(getattr(facts,'fellowship',None) or self.fellowship[0])
                    candidate=replace(npc,**changes)
                    if candidate!=npc and self.contains(candidate):variable.append(candidate)
                except (TypeError,ValueError):pass
            variable=[candidate for candidate in variable if self.contains(candidate)]
        if self.allowed_voice_sources or npc.voice is not None:
            ordinary=tuple(entry for entry in npc.talents if entry.id is not TalentId.GOLDEN_VOICE)
            for source in (None,*self.allowed_voice_sources):
                try:
                    candidate=replace(npc,talents=(*ordinary,*(() if source is None else source.talents)),
                        voice=None if source is None else source.voice,
                        talent_facts=npc.talent_facts if source is None else merge_oath_facts(
                            npc.talent_facts,source.talent_facts or TalentOwnerFacts()))
                    if candidate!=npc and self.contains(candidate):variable.append(candidate)
                except (TypeError,ValueError):pass
            variable=[candidate for candidate in variable if self.contains(candidate)]
        if self.allowed_touched_lore_ids:
            from towr.domain.touched_by_winds_models import generated_touched_talent
            ordinary = tuple(entry for entry in npc.talents if entry.id is not TalentId.TOUCHED_BY_THE_WINDS)
            for lore in (None, *self.allowed_touched_lore_ids):
                try:
                    talents = ordinary if lore is None else (*ordinary, generated_touched_talent(lore))
                    candidate = replace(npc, talents=talents,
                        reason=self.reason[0] if lore is not None and npc.reason is None else npc.reason,
                        willpower=self.willpower[0] if lore is not None and npc.willpower is None else npc.willpower)
                except (TypeError, ValueError):
                    continue
                if candidate != npc and self.contains(candidate):
                    variable.append(candidate)
        if required_lores:
            if npc.wizard is None or not required_lores.issubset(npc.wizard.lores) or npc.wizard.wizard_level < minimum_wizard_level:
                raise ValueError('mutation source lacks a required Magic Lore')
            variable=[member for member in variable if member.wizard is not None and required_lores.issubset(member.wizard.lores)
                and member.wizard.wizard_level >= minimum_wizard_level]
        if required_casting_choice:
            from towr.domain.pc_casting_choice_models import casting_choice_compatible
            if not casting_choice_compatible(npc.wizard,npc.talents,human_required=human_wizard_required,
                    touched_lores=abandonment_touched_lores):
                raise ValueError('mutation source lacks its required Casting choice source')
            variable = [candidate for candidate in variable if casting_choice_compatible(candidate.wizard,
                candidate.talents, human_required=human_wizard_required,touched_lores=abandonment_touched_lores)]
        if required_spell_items or required_rust_armour:
            if not generated_npc_matches_spell_items(npc,required_spell_items,required_rust_armour=required_rust_armour):
                raise ValueError('mutation source lacks required spell equipment')
            variable = [candidate for candidate in variable if generated_npc_matches_spell_items(candidate,
                required_spell_items,required_rust_armour=required_rust_armour)]
        if required_spectral_steed is not None:
            from towr.domain.pc_spectral_steed_models import validate_initial_spectral_rider
            validate_initial_spectral_rider(required_spectral_steed,npc)
            variable = [candidate for candidate in variable if candidate.mount is None
                and self._spectral_origin_compatible(required_spectral_steed,None,candidate)]
        if forbidden_talents:
            if any(row.id in forbidden_talents for row in npc.talents):
                raise ValueError('mutation source has a Talent incompatible with its initial spell')
            variable = [candidate for candidate in variable
                if not any(row.id in forbidden_talents for row in candidate.talents)]
        if not allow_arcane_body_choices:
            variable = [candidate for candidate in variable if _arcane_body_compatible(candidate.wizard,False)]
        if forbidden_arcane_staff_ids:
            variable = [candidate for candidate in variable if candidate.wizard is None
                or candidate.wizard.arcane_items.staff_of_power not in forbidden_arcane_staff_ids]
        if required_scroll_rounds:
            from towr.domain.pc_dispel_scroll_models import declared_ongoing_scrolls
            variable = [candidate for candidate in variable if all(declared_ongoing_scrolls(
                candidate.wizard,required_scroll_actor,number) for number in required_scroll_rounds)]
        if required_ring:
            from towr.domain.pc_taal_ring_models import initial_ring_available
            if not initial_ring_available(npc):
                raise ValueError('mutation source lacks its confirmed initial Ring of Taal')
            variable = [candidate for candidate in variable if initial_ring_available(candidate)]
        return rng.choice(variable) if variable else npc

    def contains(self, npc: GeneratedNpc):
        return contains_generated_components(self,npc)

    def resample_numeric(self,composition:tuple[GeneratedNpc,...],rng:Random,*,bias:float=0.)->NumericCompositionSample:
        """Resample ratings only; preserve every physical source and its readiness."""
        if type(bias) not in (int,float) or not -1<=bias<=1 or not isfinite(bias):
            raise ValueError('numeric sampling bias must be finite in -1..1, excluding bool')
        if type(composition) is not tuple or not composition or any(not self.contains(member) for member in composition):
            raise ValueError('numeric sampling requires a nonempty admitted composition tuple')
        members=[]
        variable_fields=0
        for member in composition:
            current=member
            ranged_names=self._ranged_names(member.weapons)
            names=('weapon_skill','strength','toughness','agility','melee','athletics','defence')
            names+=(('brawn',) if member.brawn is not None else ())
            names+=(('endurance',) if member.endurance is not None else ())
            names+=(('throwing',) if self._has_throwing(member.weapons) else ())
            names+=(('ballistic_skill',) if member.ballistic_skill is not None and not ranged_names else ())
            names+=ranged_names
            names+=tuple(name for name in ('initiative','awareness','recall','willpower','charm','stealth') if getattr(member,name) is not None)
            if member.dexterity is not None and 'dexterity' not in names:
                names+=('dexterity',)
            if member.leadership is not None:
                names+=('leadership',)
            if (TalentId.CAREFUL_AIM in self.allowed_talents
                    or member.talent_facts is not None and member.talent_facts.reason is not None or member.reason is not None):
                names+=('reason',)
            if (TalentId.ALLIES_IN_ARMS in self.allowed_talents
                    or member.talent_facts is not None and member.talent_facts.fellowship is not None
                    or member.fellowship is not None):
                names+=('fellowship',)
            for name in names:
                candidates={}
                for value in getattr(self,name):
                    try:
                        if name in ('reason','fellowship'):
                            changes=dict(talent_facts=replace(current.talent_facts or TalentOwnerFacts(),**{name:value}))
                            if name=='fellowship' and current.fellowship is not None:
                                changes['fellowship']=value
                            if name=='reason' and current.reason is not None:
                                changes['reason']=value
                            candidate=replace(current,**changes)
                        elif name=='initiative' and current.talent_facts is not None and current.talent_facts.initiative is not None:
                            candidate=replace(current,initiative=value,
                                talent_facts=replace(current.talent_facts,initiative=value))
                        elif name in ranged_names and name!='dexterity':
                            changes={'ranged':replace(current.ranged,**{name:value})}
                            if name=='ballistic_skill' and current.ballistic_skill is not None:
                                changes['ballistic_skill']=value
                            candidate=replace(current,**changes)
                        else:
                            candidate=replace(current,**{name:value})
                    except ValueError:
                        continue
                    if self.contains(candidate):
                        candidates[value]=candidate
                if len(candidates)>1:
                    variable_fields+=1
                current=candidates[_sample_numeric_value(tuple(candidates),rng,float(bias))]
            members.append(current)
        result=tuple(members)
        return NumericCompositionSample(result,float(bias),variable_fields,sum(a!=b for a,b in zip(composition,result)))


def automatic_npc_search_space(party: tuple[PcMeleeParticipant, ...], *,
        npc_allies: tuple[NpcParticipantSnapshot,...] = (), battlefield: PcBattlefieldSpec | None = None) -> NpcSearchSpace:
    """A bounded search envelope around the party, not a book NPC stat limit.

    The battle targets rank sampled compositions; they do not prescribe a
    monotonic stat multiplier. No authored abilities are granted implicitly.
    """
    if not party:
        raise ValueError('automatic NPC space needs a party')
    if battlefield is not None:
        if type(battlefield) is not PcBattlefieldSpec:
            raise TypeError('automatic NPC space requires an exact battlefield spec or None')
        replace(battlefield)
    profiles=(*(p.pc for p in party),*(ally.definition.generated_components for ally in npc_allies))
    choices = {}
    for name in ('weapon_skill', 'strength', 'toughness', 'agility', 'melee', 'defence', 'athletics','endurance'):
        values = [getattr(profile,name) for profile in profiles if getattr(profile,name) is not None]
        floor, ceiling = (2, 6) if name in ('melee', 'defence', 'athletics','endurance') else (1, 10)
        low = max(floor, min(ceiling, min(values) - 1))
        high = max(low, min(ceiling, max(values) + 1))
        choices[name] = tuple(range(low, high + 1))
    # Include useful resistance near a mage's ordinary Lightning potency;
    # the physical-only envelope otherwise misses these candidate profiles.
    from towr.domain.pc_magic_source_models import PcSpellId
    toughness = set(choices['toughness'])
    for member in party:
        if member.wizard is not None and PcSpellId.LIGHTNING_BLAST in member.wizard.memorised_spells:
            pivot = min(10,4+(member.pc.reason*member.pc.willpower+9)//10)
            toughness.update((max(1,pivot-1),pivot))
    choices['toughness'] = tuple(sorted(toughness))
    for name in ('throwing','brawn'):
        values = [getattr(profile,name) for profile in profiles if getattr(profile,name) is not None]
        if values:
            low,high = max(2,min(6,min(values)-1)),max(2,min(6,max(values)+1))
            choices[name] = tuple(range(low,high+1))
    reason=[profile.reason for profile in profiles if profile.reason is not None]
    if reason:
        low=max(1,min(10,min(reason)-1))
        high=max(low,min(10,max(reason)+1))
        choices['reason']=tuple(range(low,high+1))
    fellowship=[member.pc.fellowship if member.pc.fellowship is not None else member.talent_facts.fellowship
        for member in party if member.pc.fellowship is not None
            or member.talent_facts is not None and member.talent_facts.fellowship is not None]
    if fellowship:
        low=max(1,min(10,min(fellowship)-1))
        high=max(low,min(10,max(fellowship)+1))
        choices['fellowship']=tuple(range(low,high+1))
    leadership=[profile.leadership for profile in profiles if profile.leadership is not None]
    if leadership:
        low,high=max(2,min(6,min(leadership)-1)),max(2,min(6,max(leadership)+1))
        choices['leadership']=tuple(range(low,high+1))
    # Melee-only parties have no BS/I/Shooting/Dexterity facts. Use the
    # explicit starting envelope rather than pretending their WS/Ag are those
    # characteristics. Where an admitted PC source supplies ranged facts,
    # centre each corresponding range around those actual values.
    for name in ('ballistic_skill','shooting','initiative','dexterity','awareness','recall','willpower','charm'):
        values=([getattr(profile,name) for profile in profiles if getattr(profile,name) is not None]
            if name in ('initiative','awareness','dexterity','recall','willpower','charm') else [getattr(profile.ranged,name) for profile in profiles
                if profile.ranged is not None and getattr(profile.ranged,name) is not None])
        if name == 'ballistic_skill':
            values.extend(profile.ballistic_skill for profile in profiles
                if profile.ballistic_skill is not None)
        if values:
            floor,ceiling=(2,6) if name in ('shooting','dexterity','awareness','recall','charm') else (1,10)
            low=max(floor,min(ceiling,min(values)-1))
            high=max(low,min(ceiling,max(values)+1))
            choices[name]=tuple(range(low,high+1))
    choices['weapon'] = GENERATED_ORDINARY_WEAPONS if battlefield is not None else GENERATED_CLOSE_WEAPONS
    choices['mount'] = ((None,CombatMount.HORSE,CombatMount.BRETONNIAN_WARHORSE,CombatMount.ELVEN_STEED)
        if battlefield is not None else (None,))
    choices['helmet'] = (None,HelmetKind.HELMET)
    choices['barding'] = (False,True) if battlefield is not None else (False,)
    return NpcSearchSpace(**choices)


def _validate_dynamic_talisman(source):
    if source is None:
        return
    for row in source.uses:
        if (row.test_id != row.test_id.strip()
                or row.test_id.startswith(('dynamic:explore:', 'dynamic:validate:', 'preflight:'))):
            raise ValueError('dynamic Luckstone requires the relative Test ID, without the encounter prefix')


def _bind_dynamic_talisman(owner, candidate_id):
    source = owner.talisman
    _validate_dynamic_talisman(source)
    if source is None or not source.uses:
        return owner
    if any(row.test_id.startswith(candidate_id + ':') for row in source.uses):
        raise ValueError('dynamic Luckstone cannot name a full candidate Test ID')
    return replace(owner, talisman=replace(source, uses=tuple(
        replace(row, test_id=candidate_id + ':' + row.test_id) for row in source.uses)))


def _validate_dynamic_arcane(wizard):
    if wizard is None:
        return
    if any(identifier.startswith(('dynamic:explore:', 'dynamic:validate:', 'preflight:'))
            for identifier in wizard.arcane_items.test_ids):
        raise ValueError('dynamic Arcane Items require relative Test IDs without the encounter prefix')


def _bind_dynamic_items(owner, candidate_id):
    owner = _bind_dynamic_talisman(owner,candidate_id)
    wizard = getattr(owner,'wizard',None)
    _validate_dynamic_arcane(wizard)
    if wizard is None or not wizard.arcane_items.test_ids:
        return owner
    source = wizard.arcane_items
    if any(identifier.startswith(candidate_id + ':') for identifier in source.test_ids):
        raise ValueError('dynamic Arcane Item cannot name a full candidate Test ID')
    items = replace(source,
        dispel_scrolls=tuple(candidate_id+':'+identifier for identifier in source.dispel_scrolls),
        wyrdstone=tuple(replace(row,test_id=candidate_id+':'+row.test_id) for row in source.wyrdstone),
        crystal_ball_studies=tuple(replace(row,attack_id=candidate_id+':'+row.attack_id) for row in source.crystal_ball_studies))
    return replace(owner,wizard=replace(wizard,arcane_items=items))


def _dynamic_items_need_binding(owner):
    return bool(owner.talisman is not None and owner.talisman.uses
        or getattr(owner,'wizard',None) is not None and owner.wizard.arcane_items.test_ids)


def _potential_talismans(request):
    sources = (*request.space.talisman, *(owner.talisman for owner in request.party),
        *(ally.definition.generated_components.talisman for ally in request.npc_allies))
    if request.battlefield is not None:
        sources += tuple(row.npc.talisman for row in request.battlefield.daemon_rifts)
        if request.battlefield.faith_context is not None:
            sources += tuple(spec.npc.talisman
                for offer in request.battlefield.faith_context.miracle_offers for spec in offer.reinforcements)
    return sources


@dataclass(frozen=True, slots=True)
class DynamicEncounterRequest:
    party: tuple[PcMeleeParticipant, ...]
    facts: PcMeleeFacts
    day_id: str
    space: NpcSearchSpace
    minimum_npcs: int
    maximum_npcs: int
    target_win_rate: float
    target_rounds: float
    master_seed: int
    max_candidates: int
    exploration_trials: int
    finalist_trials: int
    top_k: int
    max_total_trials: int
    max_rounds: int
    defeat_disposition: NpcDefeatDisposition
    battlefield: PcBattlefieldSpec | None = field(default=None,kw_only=True)
    music_acoustics: BattlefieldMusicAcoustics | None = field(default=None,kw_only=True)
    single_combat_pairs: tuple[PcSingleCombatPair,...] = field(default=(),kw_only=True)
    surgery_risk: SurgeryRiskPolicy | None = field(default=None,kw_only=True)
    npc_allies: tuple[NpcParticipantSnapshot,...] = field(default=(),kw_only=True)
    player_side_activation_order: tuple[str,...] | None = field(default=None,kw_only=True)
    ongoing_spells: tuple[PcInitialSpellSeed,...] = field(default=(),kw_only=True)

    def __post_init__(self):
        if type(self.party) is not tuple or not self.party or any(type(p) is not PcMeleeParticipant for p in self.party):
            raise TypeError('party must be a nonempty tuple of typed PC participants')
        if len({p.actor_id for p in self.party}) != len(self.party):
            raise ValueError('party actor IDs must be unique')
        if type(self.npc_allies) is not tuple or any(type(ally) is not NpcParticipantSnapshot for ally in self.npc_allies):
            raise TypeError('NPC allies require an exact ordered tuple of complete NPC snapshots')
        ally_ids=tuple(ally.state.actor_id for ally in self.npc_allies)
        for ally in self.npc_allies:
            if ally.definition.generated_components is None or ally.state.side is not CombatSide.PLAYERS_AND_ALLIES:
                raise ValueError('NPC allies require actual generated components and the player side')
            replace(ally)
        player_ids=(*tuple(p.actor_id for p in self.party),*ally_ids)
        if len(set(player_ids))!=len(player_ids):
            raise ValueError('PC and fixed NPC ally actor IDs must be distinct')
        if self.player_side_activation_order is not None and (
                type(self.player_side_activation_order) is not tuple
                or len(set(self.player_side_activation_order))!=len(self.player_side_activation_order)
                or set(self.player_side_activation_order)!=set(player_ids)):
            raise ValueError('player side activation order must contain all PCs and fixed NPC allies exactly once')
        if type(self.facts) is not PcMeleeFacts or type(self.space) is not NpcSearchSpace:
            raise TypeError('generation requires typed facts and search space')
        replace(self.facts)
        replace(self.space)
        if self.surgery_risk is not None:
            if type(self.surgery_risk) is not SurgeryRiskPolicy:
                raise TypeError('dynamic surgery risk requires an explicit typed GM policy')
            replace(self.surgery_risk)
        if self.music_acoustics is not None:
            if type(self.music_acoustics) is not BattlefieldMusicAcoustics:
                raise TypeError('dynamic music acoustics require exact GM facts or None')
            replace(self.music_acoustics)
        if self.battlefield is None:
            if any(mount is not None for mount in self.space.mount) or any(
                    (member.mount is not None or member.enchanted_items.flying_carpet) for member in self.party) or any(
                    (ally.definition.generated_components.mount is not None or ally.definition.generated_components.enchanted_items.flying_carpet) for ally in self.npc_allies) or any(source.flying_carpet for source in self.space.enchanted_items):
                raise ValueError('mounted dynamic encounters require an explicit battlefield')
            if not self.facts.all_opponents_close or self.facts.can_leave_zone:
                raise ValueError('stationary dynamic request requires the all-Close arena')
            if any(weapon in GENERATED_NON_CLOSE_RANGED_WEAPONS for weapon in self.space.weapon):
                raise ValueError('non-Close generated Shooting requires an explicit battlefield')
            if any(p.pc.weapon in PC_RANGED_WEAPONS and p.pc.weapon.value not in
                    ('pistol','repeater_pistol','repeater_handbow') for p in self.party):
                raise ValueError('stationary dynamic request requires supported Close ranged PCs')
        else:
            if type(self.battlefield) is not PcBattlefieldSpec:
                raise TypeError('dynamic battlefield must be an exact PcBattlefieldSpec or None')
            replace(self.battlefield)
        from towr.domain.pc_luckstone_models import validate_luckstone_dawns
        for owner in (*self.party,*(row.definition.generated_components for row in self.npc_allies)):
            _validate_dynamic_arcane(getattr(owner,'wizard',None))
        if self.battlefield is not None:
            for row in self.battlefield.daemon_rifts:
                _validate_dynamic_arcane(getattr(row.npc,'wizard',None))
            if self.battlefield.faith_context is not None:
                for offer in self.battlefield.faith_context.miracle_offers:
                    for row in offer.reinforcements:
                        _validate_dynamic_arcane(getattr(row.npc,'wizard',None))
        magic_bundles=(*self.space.allowed_magic_sources,*(source.wizard for source in self.space.allowed_familiar_sources
            if source.wizard is not None))
        for source in magic_bundles:
            if any(row.round_number>self.max_rounds for row in source.wizard.arcane_items.crystal_ball_studies):
                raise ValueError('allowed Crystal Ball study requires a round in this encounter')
            if not _arcane_body_compatible(source.wizard,any(self._allow_arcane_body_choices(index)
                    for index in range(self.maximum_npcs))):
                raise ValueError('allowed Crystal Ball body requires a generated Bilocation declaration')
        potential_talismans = _potential_talismans(self)
        for source in potential_talismans:
            _validate_dynamic_talisman(source)
        validate_luckstone_dawns(potential_talismans,self.battlefield)
        if type(self.day_id) is not str or not self.day_id.strip():
            raise ValueError('day ID is required')
        if type(self.defeat_disposition) is not NpcDefeatDisposition:
            raise TypeError('an explicit GM defeat disposition is required')
        if (self.defeat_disposition is NpcDefeatDisposition.DISARMED_AND_SURRENDERED
                and BodyArmour.AGILULF in (*self.space.armour,*self.space.secondary_armour)):
            raise ValueError('Agilulf cannot be generated with a surrendered/captive defeat disposition')
        for name in ('minimum_npcs', 'maximum_npcs', 'max_candidates', 'exploration_trials',
                'finalist_trials', 'top_k', 'max_total_trials', 'max_rounds'):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise ValueError(f'{name} must be a positive integer')
        if self.minimum_npcs > self.maximum_npcs or self.top_k > self.max_candidates:
            raise ValueError('count bounds/top_k are inconsistent')
        if type(self.ongoing_spells) is not tuple:
            raise TypeError('dynamic initial spells require an ordered tuple of semantic GM facts')
        generated_ids=tuple(f'generated-npc:{index+1}' for index in range(self.minimum_npcs))
        guaranteed_ids=(*player_ids,*generated_ids)
        if self.battlefield is not None and self.battlefield.platter_of_peace is not None:
            from towr.domain.pc_platter_models import validate_platter_scene
            validate_platter_scene(self.battlefield.platter_of_peace,guaranteed_ids,self.max_rounds,
                bilocated_ids=tuple(row.caster_id for row in self.battlefield.bilocations),scene=self.battlefield)
        for owner in self.party:
            validate_enchanted_scene_owner(owner.enchanted_items,owner.actor_id,self.battlefield,self.max_rounds,arena_id=self.facts.zone_id)
        for ally in self.npc_allies:
            validate_enchanted_scene_owner(ally.definition.generated_components.enchanted_items,
                ally.state.actor_id,self.battlefield,self.max_rounds,arena_id=self.facts.zone_id)
        fixed_enchanted=tuple(owner.enchanted_items for owner in self.party)+tuple(
            ally.definition.generated_components.enchanted_items for ally in self.npc_allies)
        if any(source.silver_horn_uses for source in (*fixed_enchanted,*self.space.enchanted_items)) and self.music_acoustics is None:
            raise ValueError('Silver Horn requires declared battlefield hearing facts')
        for source in fixed_enchanted:
            if any(recipient.actor_id not in player_ids or recipient.enemy_id is not None and recipient.enemy_id not in generated_ids
                    for use in source.silver_horn_uses for recipient in use.recipients):
                raise ValueError('fixed allied Silver Horn requires guaranteed actual allies and opponents')
            if any(row.target_id not in generated_ids for row in (*source.gauntlet_challenges,*source.hail_arrows)):
                raise ValueError('fixed allied enchanted attack or duel requires a guaranteed generated opponent')
            if source.gauntlet_challenges and TargetInjuryPolicy.CHAMPION not in self.space.injury_policy:
                raise ValueError('declared Gauntlet target requires an allowed Champion role')
        if any(row.owner_id.startswith('generated-npc:') and row.owner_id not in generated_ids
                for source in fixed_enchanted for row in source.gauntlet_pickups):
            raise ValueError('declared Gauntlet pickup requires a guaranteed original item source')
        for source in self.space.enchanted_items:
            if not any(source in self._enchanted_choices(index) for index in range(self.maximum_npcs)):
                raise ValueError('allowed Enchanted Items have no compatible generated actor or scene')
        if any(not self._enchanted_choices(index) for index in range(self.maximum_npcs)):
            raise ValueError('each generated actor needs compatible Enchanted Item choices')

        if self.battlefield is not None and self.battlefield.arcane_spills:
            from towr.domain.pc_arcane_spill_models import studied_magic_lores, validate_arcane_spill_casters
            validate_arcane_spill_casters(self.battlefield,guaranteed_ids,
                {**{row.actor_id: studied_magic_lores(row.wizard,row.talent_facts) for row in self.party},
                    **{row.state.actor_id: studied_magic_lores(row.definition.generated_components.wizard,
                        row.definition.talent_facts) for row in self.npc_allies}},
                generated_ids=generated_ids)
        spell_ids=set()
        social_illusions=set()
        necromantic_items=set()
        raised_corpses=set()
        spectral_riders=set()
        spectral_casters=set()
        apparition_targets=set()
        from towr.domain.pc_apparition_models import validate_initial_apparition
        from towr.domain.pc_magic_models import talent_spell_potency_modifiers
        from towr.domain.talisman_models import talisman_potency_modifiers
        fixed_talismans = {**{member.actor_id:member.talisman for member in self.party},
            **{ally.state.actor_id:getattr(ally.definition.generated_components,'talisman',None) for ally in self.npc_allies}}
        fixed_talents = {**{member.actor_id:member.talents for member in self.party},
            **{ally.state.actor_id:ally.definition.talents for ally in self.npc_allies}}
        initial_bilocators = {seed.caster_id for seed in self.ongoing_spells
            if type(seed) is PcInitialSpellSeed and seed.spell == PcSpellId.BILOCATION.value and seed.potency + sum(
                modifier.amount for modifier in talent_spell_potency_modifiers(
                    fixed_talents.get(seed.caster_id,()))) + sum(modifier.amount for modifier in
                        talisman_potency_modifiers(fixed_talismans.get(seed.caster_id))) > 0}
        from towr.domain.pc_spectral_steed_models import validate_initial_spectral_targets
        from towr.domain.pc_raise_dead_models import validate_initial_raise_dead
        from towr.domain.pc_necromancy_item_models import validate_initial_necromancy_items
        for seed in self.ongoing_spells:
            if type(seed) is not PcInitialSpellSeed:
                raise TypeError('dynamic initial spells require typed semantic GM facts, not a foreign battle instance')
            replace(seed)
            if seed.instance_id in spell_ids:
                raise ValueError('dynamic initial spell instance IDs must be distinct')
            spell_ids.add(seed.instance_id)
            if seed.caster_id not in guaranteed_ids:
                raise ValueError('dynamic initial spell needs a caster present in every candidate')
            caster_side = generated_ids if seed.caster_id in generated_ids else player_ids
            validate_initial_spell_recipients(seed.definition,self.battlefield,
                seed.recipient_ids,caster_side,guaranteed_ids)
            validate_initial_social_illusion(PcSpellId(seed.spell),self.battlefield,
                seed.caster_id,seed.recipient_ids,social_illusions)
            validate_initial_necromancy_items(self.battlefield,PcSpellId(seed.spell),
                seed.caster_id,seed.target_item_ids,guaranteed_ids,necromantic_items)
            if seed.spell == PcSpellId.RAISE_THE_DEAD.value:
                validate_initial_raise_dead(self.battlefield,self.facts.zone_id,seed.caster_id,seed.target_item_ids,
                    guaranteed_ids,caster_side,raised_corpses)
            if seed.spell == PcSpellId.MORRS_APPARITION.value:
                validate_initial_apparition(self.battlefield,seed.caster_id,seed.recipient_ids,
                    tuple(member.actor_id for member in self.party),apparition_targets,active_bilocators=initial_bilocators)
            if seed.spell == PcSpellId.SPECTRAL_STEED.value:
                validate_initial_spectral_targets(self.battlefield,seed.caster_id,seed.target_item_ids,
                    spectral_riders,spectral_casters)
            if seed.bound_object is not None and seed.bound_object.owner_actor_id not in player_ids:
                raise ValueError('dynamic initial bound weapon owner must belong to the fixed player-side roster')
            if not set(seed.accessible_actor_ids)<=set(guaranteed_ids):
                raise ValueError('dynamic initial spell access must name actors present in every candidate')
        from towr.domain.pc_melee_models import validate_pc_single_combat_pairs
        validate_pc_single_combat_pairs(self.single_combat_pairs,
            player_ids,tuple(f'generated-npc:{index+1}' for index in range(self.minimum_npcs)))
        from towr.domain.pc_scene_feature_models import validate_scene_visibility_actors
        validate_scene_visibility_actors(self.battlefield,guaranteed_ids)
        from towr.domain.pc_daemon_rift_models import validate_daemon_rift_actors
        validate_daemon_rift_actors(self.battlefield, guaranteed_ids)
        from towr.domain.pc_fascinating_rift_models import validate_fascinating_rift_actors
        validate_fascinating_rift_actors(self.battlefield, guaranteed_ids, self.max_rounds)
        if self.battlefield is not None and self.battlefield.fascinating_rifts:
            from towr.domain.pc_fascinating_rift_models import validate_fascinating_rift_profiles
            validate_fascinating_rift_profiles(self.battlefield, self.party, self.npc_allies)
        from towr.domain.pc_spell_recast_models import validate_spell_recast_rounds
        validate_spell_recast_rounds(self.battlefield, self.max_rounds)
        from towr.domain.pc_formal_spell_scene_models import validate_formal_spell_actors
        validate_formal_spell_actors(self.battlefield,guaranteed_ids)
        if self.battlefield is not None and any(row.owner_id is not None and row.owner_id not in guaranteed_ids
                for row in self.battlefield.rust_objects):
            raise ValueError('rust equipment requires its owner in every generated candidate')
        from towr.domain.pc_pit_of_despair_models import validate_initial_pit_actors
        validate_initial_pit_actors(self.battlefield, guaranteed_ids)
        from towr.domain.pc_earth_spirit_models import validate_earth_spirit_actors
        validate_earth_spirit_actors(self.battlefield,guaranteed_ids,self.max_rounds)
        from towr.domain.pc_spatial_illusion_models import validate_beast_observers,validate_spatial_illusion_actors
        validate_spatial_illusion_actors(self.battlefield,guaranteed_ids,self.max_rounds)
        profiles = {**{row.actor_id:row.pc for row in self.party},
            **{row.state.actor_id:row.definition.generated_components for row in self.npc_allies}}
        validate_beast_observers(self.battlefield,profiles)
        from towr.domain.pc_social_illusion_models import validate_social_illusion_actors
        validate_social_illusion_actors(self.battlefield,guaranteed_ids,self.max_rounds,profiles)
        from towr.domain.pc_apparition_models import validate_apparition_actors
        from towr.domain.pc_throw_voice_models import validate_throw_voice_actors
        validate_apparition_actors(self.battlefield,
            {actor:actor in player_ids for actor in guaranteed_ids},self.max_rounds,profiles)
        validate_throw_voice_actors(self.battlefield,guaranteed_ids)
        from towr.domain.pc_feared_foe_models import validate_feared_foe_actors
        validate_feared_foe_actors(self.battlefield,guaranteed_ids)
        from towr.domain.pc_miscast_environment_models import validate_miscast_environment_actors
        validate_miscast_environment_actors(self.battlefield,guaranteed_ids)
        from towr.domain.pc_necromancy_corpse_models import validate_necromancy_corpse_actors
        validate_necromancy_corpse_actors(self.battlefield,guaranteed_ids)
        from towr.domain.pc_necromancy_item_models import validate_necromancy_item_actors
        validate_necromancy_item_actors(self.battlefield,guaranteed_ids,self.max_rounds)
        from towr.domain.pc_seance_models import validate_late_necromancy_actors
        validate_late_necromancy_actors(self.battlefield, guaranteed_ids)
        from towr.domain.pc_bilocation_models import validate_bilocation_scene
        validate_bilocation_scene(self.battlefield,self.facts.zone_id,guaranteed_ids,self.max_rounds)
        from towr.domain.pc_bilocation_models import validate_initial_body_sources
        from towr.domain.pc_initial_spell_models import validate_initial_spell_body_sources
        validate_initial_body_sources(self.battlefield,initial_bilocators)
        validate_initial_spell_body_sources(self.ongoing_spells,initial_bilocators)
        from towr.domain.pc_apparition_models import validate_apparition_body_sources
        validate_apparition_body_sources(self.battlefield,{seed.caster_id for seed in self.ongoing_spells
            if seed.spell_id is PcSpellId.MORRS_APPARITION},initial_bilocators)
        from towr.domain.pc_social_illusion_models import validate_social_illusion_body_sources
        validate_social_illusion_body_sources(self.battlefield,social_illusions,initial_bilocators)
        from towr.domain.pc_necromancy_models import validate_undead_creatures
        validate_undead_creatures(self.battlefield, guaranteed_ids,
            ((row.state.actor_id, row.definition.generated_components) for row in self.npc_allies))
        from towr.domain.pc_cowardly_flight_models import validate_formal_willpower_profiles
        validate_formal_willpower_profiles(self.party, self.npc_allies, (),
            opposing_wizards=tuple(row.wizard for row in self.space.allowed_magic_sources))
        if self.battlefield is not None and (self.battlefield.arcane_observations or self.battlefield.improvised_spells):
            from towr.domain.pc_arcane_observation_models import validate_arcane_actors
            validate_arcane_actors(self.battlefield, guaranteed_ids, self.max_rounds,
                {**{row.actor_id: row.pc for row in self.party}, **{row.state.actor_id: row.definition.generated_components
                    for row in self.npc_allies}}, {row.state.actor_id: row.definition for row in self.npc_allies},player_ids)
        if self.battlefield is not None and self.battlefield.casting_help:
            from towr.domain.pc_casting_help_models import validate_casting_help_actors
            validate_casting_help_actors(self.battlefield, guaranteed_ids, player_ids,
                {**{row.actor_id: row.pc for row in self.party}, **{row.state.actor_id: row.definition.generated_components
                    for row in self.npc_allies}}, self.max_rounds)
        if self.battlefield is not None and (self.battlefield.mixing_winds or self.battlefield.casting_abandonments):
            from towr.domain.pc_casting_choice_models import validate_casting_choice_actors
            validate_casting_choice_actors(self.battlefield, guaranteed_ids, self.max_rounds,
                {**{row.actor_id: row for row in self.party}, **{row.state.actor_id: row.definition.generated_components
                    for row in self.npc_allies}},
                {row.state.actor_id: row.definition for row in self.npc_allies})
        if self.battlefield is not None and self.battlefield.surgery_attempts:
            from towr.domain.pc_medical_tactics import validate_surgery_actors
            validate_surgery_actors(self.battlefield.surgery_attempts, guaranteed_ids, player_ids,
                self.max_rounds, self.surgery_risk)
        if self.battlefield is not None and self.battlefield.reload_help:
            from towr.domain.pc_reload_help_models import validate_reload_help_actors
            validate_reload_help_actors(self.battlefield.reload_help, guaranteed_ids, player_ids,
                {**{row.actor_id: row.pc for row in self.party}, **{row.state.actor_id: row.definition.generated_components
                    for row in self.npc_allies}}, self.max_rounds)
        if self.battlefield is not None and self.battlefield.aim_help:
            from towr.domain.pc_aim_help_models import validate_aim_help_actors
            validate_aim_help_actors(self.battlefield.aim_help, guaranteed_ids, player_ids,
                {**{row.actor_id: row.pc for row in self.party}, **{row.state.actor_id: row.definition.generated_components
                    for row in self.npc_allies}}, self.max_rounds)
        if self.battlefield is not None and self.battlefield.distract_help:
            from towr.domain.pc_distract_help_models import validate_distract_help_actors
            validate_distract_help_actors(self.battlefield,guaranteed_ids,player_ids,
                {**{row.actor_id: row.pc for row in self.party}, **{row.state.actor_id: row.definition.generated_components
                    for row in self.npc_allies}})
        if self.battlefield is not None and self.battlefield.scrutiny_help:
            from towr.domain.pc_scrutiny_help_models import validate_scrutiny_help_actors
            validate_scrutiny_help_actors(self.battlefield.scrutiny_help,guaranteed_ids,player_ids,
                {**{row.actor_id: row.pc for row in self.party}, **{row.state.actor_id: row.definition.generated_components
                    for row in self.npc_allies}},self.max_rounds)
            scrutiny_by_actor = {row.actor_id: (row.scrutiny,) for row in self.party}
            scrutiny_by_actor.update((row.state.actor_id, (row.definition.scrutiny,)) for row in self.npc_allies)
            generated_scrutiny = tuple(row.scrutiny for row in self.space.allowed_scrutiny_sources)
            for row in self.battlefield.scrutiny_help:
                sources = scrutiny_by_actor.get(row.scrutiniser_id, generated_scrutiny)
                if not any(offer.id == row.opportunity_id and offer.round_number == row.round_number
                        for source in sources if source is not None for offer in source.opportunities):
                    raise ValueError('Scrutinise Help requires an admissible opportunity for that actor and round')
        if self.battlefield is not None and self.battlefield.perception_help:
            from towr.domain.pc_perception_help_models import (
                validate_perception_help_actors, validate_perception_help_opportunity,
            )
            validate_perception_help_actors(self.battlefield.perception_help,guaranteed_ids,player_ids,
                {**{row.actor_id: row.pc for row in self.party}, **{row.state.actor_id: row.definition.generated_components
                    for row in self.npc_allies}},self.max_rounds)
            fixed = {row.actor_id: (row.perception,) for row in self.party}
            fixed.update((row.state.actor_id,(row.definition.perception,)) for row in self.npc_allies)
            generated = tuple(row.perception for row in self.space.allowed_perception_sources)
            for row in self.battlefield.perception_help:
                validate_perception_help_opportunity(row,fixed.get(row.observer_id,generated))
        if self.battlefield is not None and self.battlefield.medical_help:
            from towr.domain.pc_medical_help_models import validate_medical_help_actors
            validate_medical_help_actors(self.battlefield, guaranteed_ids, player_ids,
                {**{row.actor_id: row.pc for row in self.party}, **{row.state.actor_id: row.definition.generated_components
                    for row in self.npc_allies}}, self.max_rounds)
        if self.battlefield is not None and self.battlefield.hold_line_help:
            from towr.domain.pc_hold_line_help_models import validate_hold_line_help_actors
            validate_hold_line_help_actors(self.battlefield.hold_line_help,guaranteed_ids,player_ids,
                {**{row.actor_id:row.pc for row in self.party},
                    **{row.state.actor_id:row.definition.generated_components for row in self.npc_allies}},
                {**{row.actor_id:row.talents for row in self.party},
                    **{row.state.actor_id:row.definition.talents for row in self.npc_allies}},self.max_rounds)
            if (any(row.commander_id not in player_ids for row in self.battlefield.hold_line_help)
                    and TalentId.HOLD_THE_LINE not in self.space.allowed_talents):
                raise ValueError('generated Hold the Line Help needs the Talent in the permitted pool')
        if self.battlefield is not None and self.battlefield.move_quietly_help:
            from towr.domain.pc_move_quietly_help_models import (
                supported_hiding_talents, validate_move_quietly_help_actors,
            )
            validate_move_quietly_help_actors(self.battlefield,guaranteed_ids,player_ids,
                {**{row.actor_id:row.pc for row in self.party},
                    **{row.state.actor_id:row.definition.generated_components for row in self.npc_allies}},
                {**{row.actor_id:row.talents for row in self.party},
                    **{row.state.actor_id:row.definition.talents for row in self.npc_allies}},self.max_rounds)
            if (any(row.mover_id not in player_ids for row in self.battlefield.move_quietly_help)
                    and not supported_hiding_talents(self.battlefield).intersection(self.space.allowed_talents)):
                raise ValueError('generated Move Quietly Help needs an applicable Talent in the permitted pool')
        if self.battlefield is not None and self.battlefield.aftermath:
            from towr.domain.pc_aftermath_models import validate_aftermath_actors
            validate_aftermath_actors(self.battlefield, guaranteed_ids,
                {**{row.actor_id: row.pc for row in self.party}, **{row.state.actor_id: row.definition.generated_components
                    for row in self.npc_allies}}, {row.state.actor_id: row.definition for row in self.npc_allies},
                {**{row.actor_id: row.talents for row in self.party}, **{row.state.actor_id: row.definition.talents
                    for row in self.npc_allies}})
        if self.battlefield is not None and self.battlefield.investigation_opportunities:
            from towr.domain.pc_investigation_models import validate_investigation_actors
            from towr.domain.pc_insight_help_models import validate_insight_help_actors
            descriptions = {**{row.actor_id:row.pc for row in self.party},
                **{row.state.actor_id:row.definition.generated_components for row in self.npc_allies}}
            validate_investigation_actors(self.battlefield,guaranteed_ids,self.max_rounds,descriptions)
            validate_insight_help_actors(self.battlefield,guaranteed_ids,player_ids,descriptions)
        if self.battlefield is not None and (self.battlefield.social_encounters or self.battlefield.quick_changes):
            from towr.domain.pc_social_expectation_models import validate_social_actors
            validate_social_actors(self.battlefield,tuple(row.actor_id for row in self.party),
                tuple(row.state.actor_id for row in self.npc_allies),
                tuple(f'generated-npc:{index+1}' for index in range(self.minimum_npcs)),self.max_rounds)
            from towr.domain.pc_social_identity_models import validate_identity_profiles
            validate_identity_profiles(self.battlefield,{**{row.actor_id:row for row in self.party},
                **{row.state.actor_id:row.definition.generated_components for row in self.npc_allies}})
        from towr.domain.pc_chariot_models import validate_chariot_scene
        if self.battlefield is not None and self.battlefield.control_help:
            from towr.domain.pc_control_help_models import validate_control_help_actors
            validate_control_help_actors(self.battlefield.control_help,guaranteed_ids,player_ids,
                {**{row.actor_id:row for row in self.party},
                    **{row.state.actor_id:row.definition.generated_components for row in self.npc_allies}},
                self.max_rounds,generated_mounts=self.space.mount)
        if self.battlefield is not None and self.battlefield.action_help:
            from towr.domain.pc_action_help_models import validate_action_help_actors
            validate_action_help_actors(self.battlefield.action_help,guaranteed_ids,player_ids,
                {**{row.actor_id:row.pc for row in self.party},
                    **{row.state.actor_id:row.definition.generated_components for row in self.npc_allies}},
                {**{row.actor_id:row.talents for row in self.party},
                    **{row.state.actor_id:row.definition.talents for row in self.npc_allies}},
                self.max_rounds,music_acoustics=self.music_acoustics,allowed_talents=self.space.allowed_talents,
                wizard_sources={**{row.actor_id:row.wizard for row in self.party},
                    **{row.state.actor_id:getattr(row.definition.generated_components,'wizard',None) for row in self.npc_allies}},
                allowed_wizards=tuple(source.wizard for source in self.space.allowed_magic_sources))
        validate_chariot_scene(self.battlefield,player_ids,
            tuple(f'generated-npc:{index+1}' for index in range(self.minimum_npcs)),self.max_rounds,
            descriptions={**{row.actor_id:row for row in self.party},
                **{row.state.actor_id:row.definition.generated_components for row in self.npc_allies}})
        if (self.battlefield is not None and self.battlefield.chariot_crossings
                and any(occupant.startswith('generated-npc:') for row in self.battlefield.chariot_crossings
                    for occupant in (row.driver_id,*row.passenger_ids)) and any(self.space.mount)):
            raise ValueError('chariot occupants require an unmounted generated search space')
        if self.battlefield is not None and any(spot.larger_observer_id not in guaranteed_ids
                for spot in self.battlefield.short_size_hiding):
            raise ValueError('Short Size hiding requires a larger observer present in every candidate')
        if self.battlefield is not None and self.battlefield.faith_context is not None:
            from towr.application.generated_faith_sources import validate_dynamic_faith_context
            possible_ids=(*player_ids,*(f'generated-npc:{index+1}' for index in range(self.maximum_npcs)))
            validate_dynamic_faith_context(self.battlefield.faith_context,guaranteed_ids,possible_ids)
        if self.battlefield is not None and self.battlefield.water is not None:
            self.battlefield.water.validate_world(None if self.battlefield.faith_context is None
                else self.battlefield.faith_context.world)
            self.battlefield.water.validate_actors(guaranteed_ids,offers=(
                () if self.battlefield.faith_context is None else self.battlefield.faith_context.miracle_offers))
        if type(self.master_seed) is not int or not 0 <= self.master_seed < 2**64:
            raise ValueError('master seed must fit uint64')
        for name in ('target_win_rate', 'target_rounds'):
            value = getattr(self, name)
            if type(value) not in (int, float) or not isfinite(value):
                raise ValueError('targets must be finite numbers')
        if not 0 <= self.target_win_rate <= 1 or not 1 <= self.target_rounds <= self.max_rounds:
            raise ValueError('targets are outside encounter bounds')
        if self.max_candidates*self.exploration_trials + self.top_k*self.finalist_trials > self.max_total_trials:
            raise ValueError('search and independent validation exceed the trial budget')
        # C65 opportunities are conditional GM facts, not guessed future IDs.
        possible_ids=(*player_ids,*(f'generated-npc:{index+1}' for index in range(self.maximum_npcs)))
        context=None if self.battlefield is None else self.battlefield.faith_context
        offers=() if context is None else context.miracle_offers
        fixed={member.actor_id:member.pc for member in self.party}
        fixed.update((ally.state.actor_id,ally.definition.generated_components) for ally in self.npc_allies)
        from towr.domain.pc_distraction_models import validate_distract_profiles
        validate_distract_profiles(self.battlefield,fixed,
            {row.state.actor_id:row.definition for row in self.npc_allies},self.max_rounds)
        for source in self._scrutiny_sources():
            for row in source.opportunities:
                if row.target_source is not None:
                    row.target_source.validate_actors(possible_ids)
                    row.target_source.validate_offers(offers)
                elif row.target_id not in possible_ids:
                    raise ValueError('Scrutinise target must name a possible participant or a typed arrival source')
                elif row.opposed and row.target_id in fixed:
                    fixed[row.target_id].willpower_profile
        for source in self._perception_sources():
            for row in source.opportunities:
                if row.target_source is not None:
                    row.target_source.validate_actors(possible_ids);row.target_source.validate_offers(offers)
                elif row.target_id not in possible_ids:
                    raise ValueError('perception needs a possible participant or a typed actual arrival source')
                elif row.opposed and row.target_id in fixed:fixed[row.target_id].stealth_profile
        if self.battlefield is not None:
            for fact in self.battlefield.toxin_exposures:
                if fact.anchor_actor_id not in possible_ids:raise ValueError('exposure anchor must name a possible participant')
                if fact.target_source is not None:
                    fact.target_source.validate_actors(possible_ids);fact.target_source.validate_offers(offers)
                elif fact.target_id not in possible_ids:raise ValueError('exposure target must name a possible participant')
                elif fact.target_id in fixed:
                    from towr.domain.iron_gut_models import iron_gut_prevents_illness
                    owner=next((p for p in self.party if p.actor_id==fact.target_id),None)
                    talents=owner.talents if owner is not None else next(a.definition.talents for a in self.npc_allies if a.state.actor_id==fact.target_id)
                    if iron_gut_prevents_illness(talents,fact.kind):continue
                    profile_name=fact.avoidance_skill.value+'_profile'
                    if not hasattr(fixed[fact.target_id],profile_name):raise ValueError('exposure requires its actual target resistance profile')
                    getattr(fixed[fact.target_id],profile_name)
        from towr.domain.hatred_models import validate_group_catalog
        validate_group_catalog((*(p.groups for p in self.party),
            *(a.definition.groups for a in self.npc_allies),*self.space.allowed_group_sources))
        # Validate the actual execution bridge before spending any simulation budget.
        from towr.domain.talent_actor_models import validate_generated_talent_execution
        for source in self.space.allowed_faith_sources:
            validate_generated_talent_execution(source)
        self.scenario(tuple(self.sample_npc(Random(0), index=index) for index in range(self.maximum_npcs)), 'preflight')
        # A random probe may omit an allowed deity or the Champion role.
        # Check each genuine permitted bundle/role before any trial, using
        # ordinary legal sampling and real declared numeric ranges. These
        # descriptor-only probes never create an arrival or combat frame.
        for faith in self.space.allowed_faith_sources:
            for policy in self.space.injury_policy:
                space=replace(self.space,injury_policy=(policy,))
                rng=Random(0)
                composition=self._probe_composition(space,rng,required_faith=faith)
                self.scenario(composition,'preflight:faith:'+faith.talents[0].acquisitions[0].choice.deity.value+':'+policy.value)
        for index,familiar in enumerate(self.space.allowed_familiar_sources):
            for policy in self.space.injury_policy:
                space=replace(self.space,injury_policy=(policy,))
                rng=Random(0)
                composition=self._probe_composition(space,rng,required_familiar=familiar)
                self.scenario(composition,'preflight:familiar:'+str(index)+':'+policy.value)

        for index,voice in enumerate(self.space.allowed_voice_sources):
            for policy in self.space.injury_policy:
                space=replace(self.space,injury_policy=(policy,))
                rng=Random(0)
                composition=self._probe_composition(space,rng,required_voice=voice)
                self.scenario(composition,'preflight:voice:'+str(index)+':'+policy.value)

        for index,scrutiny in enumerate(self.space.allowed_scrutiny_sources):
            for policy in self.space.injury_policy:
                space=replace(self.space,injury_policy=(policy,))
                rng=Random(0)
                composition=self._probe_composition(space,rng,required_scrutiny=scrutiny)
                self.scenario(composition,'preflight:scrutiny:'+str(index)+':'+policy.value)

        for index,perception in enumerate(self.space.allowed_perception_sources):
            for policy in self.space.injury_policy:
                space=replace(self.space,injury_policy=(policy,));rng=Random(0)
                composition=self._probe_composition(space,rng,required_perception=perception)
                self.scenario(composition,'preflight:perception:'+str(index)+':'+policy.value)

    def _required_magic_lores(self, index):
        actor = f'generated-npc:{index+1}'
        spills = () if self.battlefield is None else self.battlefield.arcane_spills
        lores = frozenset(seed.definition.lore_id for seed in self.ongoing_spells if seed.caster_id == actor and not seed.ring_cast).union(
            row.lore_id for row in spills if row.caster_id == actor)
        if self.battlefield is not None and any(row.caster_id == actor for row in self.battlefield.initial_pit_burials):
            lores = lores.union(('battle_magic',))
        if self.battlefield is not None and any(row.caster_id == actor for row in (
                *self.battlefield.initial_ageing, *self.battlefield.initial_stolen_voices)):
            lores = lores.union(('necromancy',))
        return lores

    def _required_scroll_help_rounds(self,index):
        from towr.domain.pc_action_help_models import AssistedAction
        if self.battlefield is None or TalentId.DISPELLER in self.space.allowed_talents:
            return ()
        actor = f'generated-npc:{index+1}'
        return tuple(row.round_number for row in self.battlefield.action_help
            if row.recipient_id==actor and row.action is AssistedAction.DISPEL)

    def _required_casting_choice(self, index):
        actor = f'generated-npc:{index+1}'
        scene = self.battlefield
        return scene is not None and any(row.actor_id == actor for row in (
            *scene.mixing_winds, *scene.casting_abandonments))

    def _human_wizard_required(self, index):
        scene = self.battlefield
        return scene is not None and any(row.actor_id == f'generated-npc:{index+1}' for row in scene.mixing_winds)

    def _abandonment_touched_lores(self, index):
        if not self._required_casting_choice(index) or self._human_wizard_required(index):
            return frozenset()
        from towr.domain.pc_casting_choice_models import abandonment_touched_lores
        return abandonment_touched_lores(self.battlefield, f'generated-npc:{index+1}')

    def _touched_casting_choices(self, space, index, **required):
        """A level-zero source must have known Petty trappings and a legal Origin."""
        if self._required_magic_lores(index) or self._required_wizard_level(index) or required.get('required_faith') is not None:
            return ()
        permitted = self._abandonment_touched_lores(index)
        if self._required_spectral_steed(index) is not None:
            return ()
        if not any(origin is not None and origin not in (TalentOrigin.DWARF,TalentOrigin.HALFLING)
                and origin_sources_compatible(origin,*required.values()) for origin in space.allowed_origins):
            return ()
        return tuple(lore for lore in space.allowed_touched_lore_ids if lore in permitted)

    def _forbidden_initial_spell_talents(self,index):
        actor = f'generated-npc:{index+1}'
        if any(seed.caster_id == actor and seed.spell == PcSpellId.BILOCATION.value
                and seed.potency == 1 for seed in self.ongoing_spells):
            if any(row.actor_id == actor for seed in self.ongoing_spells for row in seed.recipient_bodies):
                return frozenset((TalentId.MAGIC_RESISTANCE,))
            scene = self.battlefield
            if scene is not None and any(row.target_id == actor and row.body is not None
                    for row in (*scene.apparitions,*scene.apparition_help,*scene.friendly_faces,*scene.glamours)):
                return frozenset((TalentId.MAGIC_RESISTANCE,))
            if scene is not None and any(row.actor_id == actor and row.body is not None
                    for row in (*scene.initial_ageing,*scene.initial_burning_actors,*scene.initial_pit_burials)):
                return frozenset((TalentId.MAGIC_RESISTANCE,))
        return frozenset()

    def _required_wizard_level(self, index):
        actor = f'generated-npc:{index+1}'
        return sum(len(seed.target_item_ids) for seed in self.ongoing_spells
            if seed.caster_id == actor and seed.spell == PcSpellId.RAISE_THE_DEAD.value)

    def _required_spell_items(self, index):
        actor = f'generated-npc:{index+1}'
        requirements = tuple(initial_spell_item_requirements(PcSpellId(seed.spell), self.battlefield, actor,
            seed.weapon_source_item_id, seed.ammunition_batch_id) for seed in self.ongoing_spells
            if seed.recipient_ids == (actor,) and (seed.weapon_source_item_id is not None
                or seed.ammunition_batch_id is not None))
        if self.battlefield is None:
            return requirements
        from towr.domain.weapon_catalog import MAGIC_WEAPON_KINDS
        mundane = frozenset(kind for kind in WeaponKind if weapon_profile(kind).physical
            and kind not in MAGIC_WEAPON_KINDS)
        targets = tuple(row for row in (*self.battlefield.rust_objects, *self.battlefield.smash_objects)
            if row.owner_id == actor and row.weapon_source_id is not None)
        if any(row.unit_index != 0 for row in targets):
            raise ValueError('generated spell target must name a physical quantity-one weapon unit')
        return (*requirements, *((row.weapon_source_id, mundane) for row in targets))

    def _allow_arcane_body_choices(self,index):
        return self.battlefield is not None and any(row.caster_id==f'generated-npc:{index+1}'
            for row in self.battlefield.bilocations)

    def _forbidden_arcane_staff_ids(self,index):
        if self.battlefield is None:
            return frozenset()
        actor = f'generated-npc:{index+1}'
        return frozenset(row.weapon_source_id for row in (*self.battlefield.rust_objects,*self.battlefield.smash_objects)
            if row.owner_id==actor and row.weapon_source_id is not None)

    def _required_rust_armour(self, index):
        actor = f'generated-npc:{index+1}'
        return frozenset(row.kind for row in self.battlefield.rust_objects
            if row.owner_id == actor and row.kind is not RustObjectKind.WEAPON) if self.battlefield is not None else frozenset()

    def _required_spectral_steed(self,index):
        actor = f'generated-npc:{index+1}'
        if self.battlefield is None:
            return None
        targets = {identifier for seed in self.ongoing_spells if seed.spell == PcSpellId.SPECTRAL_STEED.value
            for identifier in seed.target_item_ids}
        return next((row for row in self.battlefield.spectral_steeds if row.id in targets and row.rider_id == actor),None)

    def _initial_spell_fixed_prefix(self):
        participants = {actor for seed in self.ongoing_spells for actor in (seed.caster_id, *seed.recipient_ids)}
        if self.battlefield is not None:
            participants.update(actor for row in self.battlefield.arcane_spills
                for actor in (row.caster_id, row.near_actor_id) if actor is not None)
            participants.update(actor for row in self.battlefield.initial_pit_burials
                for actor in (row.caster_id, row.actor_id))
            participants.update(actor for row in self.battlefield.initial_ageing
                for actor in (row.caster_id, row.actor_id))
            participants.update(row.caster_id for row in self.battlefield.initial_stolen_voices)
            participants.update(row.owner_id for row in self.battlefield.rust_objects if row.owner_id is not None)
            participants.update(actor for row in self.battlefield.smash_objects
                for actor in (row.caster_id, row.owner_id) if actor is not None)
            participants.update(row.actor_id for row in self.battlefield.initial_burning_actors)
            participants.update(row.actor_id for row in (*self.battlefield.mixing_winds,
                *self.battlefield.casting_abandonments))
        participants.update(f'generated-npc:{index+1}' for index in range(self.minimum_npcs)
            if self._required_spectral_steed(index) is not None or self._enchanted_choices(index)!=self.space.enchanted_items)
        return max((index for index in range(1,self.minimum_npcs+1)
            if f'generated-npc:{index}' in participants), default=0)

    def _initial_magic_choices(self, space, lores, *, minimum_wizard_level=0, required_spectral_steed=None, required_rust_armour=frozenset(),
            required_spell_items=(), required_casting_choice=False, human_wizard_required=False, forbidden_arcane_staff_ids=frozenset(), allow_arcane_body_choices=True, **required):
        from towr.application.generated_faith_sources import origin_rider_choices
        from towr.domain.talent_actor_models import wizard_talent_facts

        choices = []
        familiar = required.get('required_familiar')
        pairs = tuple((magic, familiar) for magic in space.allowed_magic_sources)
        if familiar is None:
            pairs += tuple((source.wizard, source) for source in space.allowed_familiar_sources
                if source.wizard is not None)
        elif familiar.wizard is not None and (familiar.wizard, familiar) not in pairs:
            pairs += ((familiar.wizard, familiar),)
        for magic, paired_familiar in pairs:
            if (not lores.issubset(magic.wizard.lores) or magic.wizard.wizard_level < minimum_wizard_level
                    or magic.wizard.arcane_items.staff_of_power in forbidden_arcane_staff_ids
                    or not _arcane_body_compatible(magic.wizard,allow_arcane_body_choices)):
                continue
            if required_casting_choice:
                from towr.domain.pc_casting_choice_models import choice_wizard_compatible
                if not choice_wizard_compatible(magic.wizard, human_required=human_wizard_required):
                    continue
            faith, voice, scrutiny, perception = (required.get(key) for key in
                ('required_faith', 'required_voice', 'required_scrutiny', 'required_perception'))
            if not _compatible_preparation_sources(magic,None,None,faith,paired_familiar,voice,scrutiny,perception):
                continue
            sources = (magic,faith,paired_familiar,voice,scrutiny,perception)
            requirements = (*required_spell_items,*_arcane_staff_requirements(magic))
            tools = tuple(dict.fromkeys((*magic.tools,*(() if paired_familiar is None else paired_familiar.tools))))
            if (requirements or required_rust_armour) and not initial_spell_equipment_choices(space,
                    tools, requirements, required_rust_armour=required_rust_armour,reserved_ids=space.consumable_ids):
                continue
            if space.allowed_statuses != (None,) and any(
                    (status := getattr(getattr(source,'talent_facts',None),'status',None)) is not None
                    and status not in space.allowed_statuses for source in sources):
                continue
            magic_origin = wizard_talent_facts(magic.talent_facts, magic.wizard).origin
            mount_choices = tuple(mount for mount in space.mount
                if (required_spectral_steed is None or mount is None)
                and (RustObjectKind.BARDING not in required_rust_armour or mount is not None))
            if any(space._spectral_origin_compatible(required_spectral_steed,origin,*sources)
                    and origin_sources_compatible(origin,*sources)
                    and any(origin_rider_choices(magic_origin, origin_rider_choices(origin,space._rider_choices(mount)))
                        for mount in mount_choices) for origin in space.allowed_origins):
                choices.append((magic, paired_familiar))
        return tuple(choices)

    def _enchanted_required_champion(self,index):
        actor=f'generated-npc:{index+1}'
        owners=(*self.party,*(row.definition.generated_components for row in self.npc_allies))
        return any(row.target_id==actor for owner in owners for row in owner.enchanted_items.gauntlet_challenges)

    def _required_ring(self,index):
        actor=f'generated-npc:{index+1}'
        return any(seed.caster_id==actor and seed.ring_cast for seed in self.ongoing_spells)

    def _enchanted_choices(self,index):
        actor=f'generated-npc:{index+1}'
        linked={event.alcohol_exposure_id for source in self.space.enchanted_items
            for event in source.tankard_events if event.alcohol_exposure_id is not None}
        required={row.id for row in self.battlefield.toxin_exposures
            if row.id in linked and row.anchor_actor_id==actor} if self.battlefield else set()
        players={member.actor_id for member in self.party}
        allies={row.state.actor_id for row in self.npc_allies}
        champions=players|{row.state.actor_id for row in self.npc_allies
            if row.definition.injury_policy is TargetInjuryPolicy.CHAMPION}
        fixed=(*self.party,*(row.definition.generated_components for row in self.npc_allies))
        fixed_holders={row.actor_id for row in self.party if row.enchanted_items.gauntlet}
        fixed_holders.update(row.state.actor_id for row in self.npc_allies
            if row.definition.generated_components.enchanted_items.gauntlet)
        guaranteed_generated={f'generated-npc:{number+1}' for number in range(self.minimum_npcs)}
        required_gauntlet=any(row.owner_id==actor for owner in fixed for row in owner.enchanted_items.gauntlet_pickups)
        required_ring=self._required_ring(index)
        required_gauntlet=required_gauntlet or actor in guaranteed_generated and any(row.owner_id==actor
            for source in self.space.enchanted_items for row in source.gauntlet_pickups)
        carpet_compatible=(self._required_spectral_steed(index) is None
            and RustObjectKind.BARDING not in self._required_rust_armour(index))
        choices=[]
        for source in self.space.enchanted_items:
            try:
                validate_enchanted_scene_owner(source,actor,self.battlefield,self.max_rounds,arena_id=self.facts.zone_id)
            except ValueError:
                continue
            if (required <= {event.alcohol_exposure_id for event in source.tankard_events}
                    and (not required_gauntlet or source.gauntlet)
                    and (not required_ring or source.ring_of_taal is not None and source.ring_of_taal.strictures_observed)
                    and (carpet_compatible or not source.flying_carpet)
                    and all(row.owner_id in fixed_holders|guaranteed_generated
                        or row.owner_id==actor and source.gauntlet for row in source.gauntlet_pickups)
                    and all(row.target_id in champions for row in source.gauntlet_challenges)
                    and all(row.target_id in players|allies for row in source.hail_arrows)
                    and all((recipient.actor_id in guaranteed_generated or recipient.actor_id==actor)
                        and (recipient.enemy_id is None or recipient.enemy_id in players|allies)
                        for use in source.silver_horn_uses for recipient in use.recipients)):
                choices.append(source)
        return tuple(choices)

    def _sample_npc_at(self, space, rng, index, **required):
        choices=self._enchanted_choices(index)
        if self._enchanted_required_champion(index):
            space=replace(space,injury_policy=(TargetInjuryPolicy.CHAMPION,))
        if choices!=space.enchanted_items:
            space=replace(space,enchanted_items=choices)
        forbidden = self._forbidden_initial_spell_talents(index)
        if forbidden.intersection(space.allowed_talents):
            space = replace(space,allowed_talents=tuple(talent for talent in space.allowed_talents if talent not in forbidden))
        required.update(required_spectral_steed=self._required_spectral_steed(index),
            required_rust_armour=self._required_rust_armour(index),required_spell_items=self._required_spell_items(index),
            forbidden_arcane_staff_ids=self._forbidden_arcane_staff_ids(index),
            allow_arcane_body_choices=self._allow_arcane_body_choices(index))
        lores = self._required_magic_lores(index)
        scroll_rounds = self._required_scroll_help_rounds(index)
        if lores or self._required_casting_choice(index) or scroll_rounds:
            sources = self._initial_magic_choices(space, lores, minimum_wizard_level=self._required_wizard_level(index),
                required_casting_choice=self._required_casting_choice(index),
                human_wizard_required=self._human_wizard_required(index), **required)
            if scroll_rounds:
                from towr.domain.pc_dispel_scroll_models import declared_ongoing_scrolls
                actor = f'generated-npc:{index+1}'
                sources = tuple(pair for pair in sources if all(declared_ongoing_scrolls(pair[0].wizard,actor,number)
                    for number in scroll_rounds))
            touched = () if scroll_rounds else self._touched_casting_choices(space,index,**required)
            choices = (*sources,*((lore,None) for lore in touched))
            if not choices:
                raise ValueError(f'generated-npc:{index+1} requires an allowed compatible Wizard with '
                    f'{", ".join(sorted(lores))} for its confirmed magic declarations')
            magic, familiar = choices[0] if len(choices) == 1 else rng.choice(choices)
            if type(magic) is str:
                required.update(required_touched_lore=magic)
            else:
                required.update(required_magic=magic, required_familiar=familiar)
        npc = space.sample(rng, required_ring=self._required_ring(index), **required)
        return self._prepare_generated_test_profiles(npc, rng, index=index)

    def _probe_composition(self, space, rng, **required):
        from towr.domain.pc_taal_ring_models import ring_faith_compatible
        composition = []
        for index in range(self.maximum_npcs):
            lores = self._required_magic_lores(index)
            steed = self._required_spectral_steed(index)
            familiar = required.get('required_familiar')
            wizard = None if familiar is None or familiar.wizard is None else familiar.wizard.wizard
            coexists = ((not self._required_ring(index) or ring_faith_compatible(required.get('required_faith')))
                and _arcane_body_compatible(wizard,self._allow_arcane_body_choices(index))
                and (wizard is None or wizard.arcane_items.staff_of_power not in self._forbidden_arcane_staff_ids(index))
                and any(space._spectral_origin_compatible(steed,origin,*required.values())
                for origin in space.allowed_origins)
                and (not (lores or self._required_casting_choice(index)) or self._initial_magic_choices(space, lores,
                    minimum_wizard_level=self._required_wizard_level(index),required_spectral_steed=steed,
                    required_casting_choice=self._required_casting_choice(index),
                    human_wizard_required=self._human_wizard_required(index),
                    required_rust_armour=self._required_rust_armour(index),
                    required_spell_items=self._required_spell_items(index),
                    forbidden_arcane_staff_ids=self._forbidden_arcane_staff_ids(index),
                    allow_arcane_body_choices=self._allow_arcane_body_choices(index),**required)
                    or self._touched_casting_choices(space,index,**required)))
            composition.append(self._sample_npc_at(space,rng,index,**(required if coexists else {})))
        return tuple(composition)

    def _perception_sources(self):
        return tuple(source for source in (*(p.perception for p in self.party),
            *(a.definition.perception for a in self.npc_allies),
            *(row.perception for row in self.space.allowed_perception_sources)) if source is not None)

    def _scrutiny_sources(self):
        return tuple(source for source in (
            *(p.scrutiny for p in self.party),
            *(a.definition.scrutiny for a in self.npc_allies),
            *(source.scrutiny for source in self.space.allowed_scrutiny_sources)) if source is not None)

    def _prayer_test_profiles_needed(self):
        """Potential real Prayer reactions need generated resistance sources."""
        from towr.domain.faith_models import faith_access
        owners=(*self.party,*self.space.allowed_faith_sources,
            *(ally.definition.generated_components for ally in self.npc_allies))
        return any(owner.faith is not None and faith_access(owner.talents,
            owner.faith.miracles_spent).prayers for owner in owners)

    def _prepare_generated_test_profiles(self,npc,rng,*,index=None):
        """Generate missing declared resistance/scene Skills before simulation."""
        needed=set()
        if npc.enchanted_items.flying_carpet:
            needed.add('endurance')
        if any(source is not None and source.kind is TalismanKind.GLAMOURWEAVE for source in _potential_talismans(self)):
            needed.update(('initiative', 'awareness'))
        from towr.domain.pc_magic_source_models import wizard_knows_spell
        wizard_sources=(*(owner.wizard for owner in self.party),
            *(owner.wizard for owner in self.space.allowed_magic_sources),
            *(owner.definition.generated_components.wizard for owner in self.npc_allies))
        fire_spells = [PcSpellId.SPONTANEOUS_COMBUSTION,PcSpellId.FLAMING_SWORD]
        if self.battlefield is not None and self.battlefield.ignite_missiles:
            fire_spells.append(PcSpellId.IGNITE_MISSILES)
        if (any(seed.spell in (PcSpellId.FLAMING_SWORD.value,PcSpellId.IGNITE_MISSILES.value) for seed in self.ongoing_spells)
                or any(wizard_knows_spell(wizard,spell) for wizard in wizard_sources for spell in fire_spells)):
            needed.add('endurance')
        if (any(seed.spell == PcSpellId.FACE_OF_DEATH.value for seed in self.ongoing_spells)
                or any(wizard_knows_spell(wizard, spell) for wizard in wizard_sources
                    for spell in (PcSpellId.RALLY, PcSpellId.CURSE_OF_COWARDLY_FLIGHT,
                        PcSpellId.MIND_RAZOR,PcSpellId.FACE_OF_DEATH))):
            needed.update(('reason','willpower'))
        if any(seed.spell == PcSpellId.RALLY.value and any(
                actor.startswith('generated-npc:') if index is None else actor == f'generated-npc:{index+1}'
                for actor in seed.recipient_ids) for seed in self.ongoing_spells):
            needed.update(('reason','willpower'))
        if self._prayer_test_profiles_needed():needed.update(('reason','willpower','endurance'))
        if any(row.opposed for source in self._scrutiny_sources() for row in source.opportunities):
            needed.update(('reason','willpower'))
        if any(row.opposed and row.target_id is not None and row.target_id.startswith('generated-npc:')
                for source in self._perception_sources() for row in source.opportunities):needed.add('stealth')
        if self.battlefield is not None:
            from towr.domain.condition_models import Condition
            from towr.domain.pc_mount_models import CombatMount
            if any(actor.startswith('generated-npc:') for row in self.battlefield.fascinating_rifts
                    for actor in row.witness_ids):
                needed.update(('reason', 'willpower'))
            fearsome_mounts = (CombatMount.DEMIGRYPH,CombatMount.GREAT_STAG,CombatMount.SKELETAL_STEED)
            if (TalentId.FRIGHTENING in self.space.allowed_talents
                    or any(row.mount in fearsome_mounts or any(talent.id is TalentId.FRIGHTENING
                        for talent in row.talents) for row in (*self.party,
                            *(ally.definition.generated_components for ally in self.npc_allies)))
                    or any(mount in fearsome_mounts for mount in self.space.mount)):
                needed.update(('reason','willpower','fellowship','leadership'))
            if self.battlefield.short_size_hiding:
                if any(spot.larger_observer_id.startswith('generated-npc:')
                        for spot in self.battlefield.short_size_hiding):
                    needed.update(('initiative', 'awareness'))
                if any(talent.id is TalentId.SHORT_SIZE for talent in npc.talents):
                    needed.add('stealth')
            if any(row.cover or row.concealment for row in self.battlefield.zone_features):
                if (TalentId.VANGUARD in self.space.allowed_talents or any(
                        talent.id is TalentId.VANGUARD for owner in self.party for talent in owner.talents)
                        or any(talent.id is TalentId.VANGUARD for ally in self.npc_allies
                            for talent in ally.definition.talents)):
                    needed.update(('initiative','awareness'))
                if any(talent.id is TalentId.VANGUARD for talent in npc.talents):
                    needed.add('stealth')
            dependencies={Skill.ENDURANCE:('endurance',),Skill.WILLPOWER:('reason','willpower'),
                Skill.RECALL:('reason','recall'),Skill.DEXTERITY:('initiative','dexterity'),
                Skill.AWARENESS:('initiative','awareness'),Skill.LEADERSHIP:('fellowship','leadership'),
                Skill.BRAWN:('brawn',),Skill.STEALTH:('stealth',),Skill.CHARM:('fellowship','charm')}
            if self.battlefield.initial_burning_actors:
                needed.add('endurance')
            if any(row.kind.requires_test and row.actor_id.startswith('generated-npc:')
                    for row in self.battlefield.earth_spirit_orders):
                needed.update(dependencies[Skill.LEADERSHIP])
            from towr.domain.pc_spatial_illusion_models import BeastSceneAction
            if any(row.kind is BeastSceneAction.INSPECT and row.actor_id.startswith('generated-npc:')
                    for row in self.battlefield.shimmering_beast_actions):
                needed.update(dependencies[Skill.AWARENESS])
            if any(row.observer_id.startswith('generated-npc:') for row in self.battlefield.social_illusion_inspections):
                needed.update(dependencies[Skill.AWARENESS])
            if any(row.target_id.startswith('generated-npc:') for row in self.battlefield.apparitions):
                needed.update(dependencies[Skill.WILLPOWER])
            if any(row.helper_id.startswith('generated-npc:') for row in self.battlefield.apparition_help):
                needed.update(dependencies[Skill.LEADERSHIP])
            for row in (*self.battlefield.combustible_objects,*self.battlefield.fire_zones,
                    *self.battlefield.weather_hazards,*self.battlefield.water_needs):
                if row.hazard is not None:
                    needed.update(dependencies.get(row.hazard.avoidance_skill,()))
                    if Condition.ABLAZE in row.hazard.failure_conditions:
                        needed.add('endurance')
            if self.battlefield.miscast_hazard is not None:
                needed.update(('endurance', 'agility', 'athletics'))
            if any(row.driver_id.startswith('generated-npc:') for row in self.battlefield.chariot_crossings):
                needed.update(dependencies[Skill.DEXTERITY])
            for opportunity in self.battlefield.distract_opportunities:
                if opportunity.actor_id.startswith('generated-npc:'):
                    needed.update(dependencies.get(opportunity.skill,()))
                from towr.domain.distraction_models import DistractOpportunity
                if (type(opportunity) is DistractOpportunity and opportunity.target_id is not None
                        and opportunity.target_id.startswith('generated-npc:')):
                    needed.update(dependencies[Skill.WILLPOWER])
            for opportunity in self.battlefield.investigation_opportunities:
                if opportunity.actor_id.startswith('generated-npc:'):
                    needed.update(dependencies.get(opportunity.skill,()))
            from towr.domain.pc_arcane_observation_models import ArcaneObservationKind
            for observation in self.battlefield.arcane_observations:
                if observation.actor_id.startswith('generated-npc:'):
                    skill = Skill.AWARENESS if observation.kind in (
                        ArcaneObservationKind.SPITE, ArcaneObservationKind.SPELL) else observation.skill
                    needed.update(dependencies.get(skill,()))
            if any(row.actor_id.startswith('generated-npc:') for row in self.battlefield.improvised_spells):
                needed.update(dependencies[Skill.WILLPOWER])
            for row in self.battlefield.casting_help:
                if row.helper_id.startswith('generated-npc:'):
                    needed.update(dependencies.get(row.skill, ()))
                if row.caster_id.startswith('generated-npc:'):
                    needed.update(dependencies[Skill.WILLPOWER])
            for row in (*self.battlefield.medical_help, *self.battlefield.reload_help,
                    *self.battlefield.aim_help, *self.battlefield.distract_help, *self.battlefield.scrutiny_help,
                    *self.battlefield.insight_help, *self.battlefield.perception_help,
                    *self.battlefield.spite_bargain_help, *self.battlefield.hold_line_help,
                    *self.battlefield.arcane_observation_help, *self.battlefield.move_quietly_help,
                    *self.battlefield.control_help, *self.battlefield.action_help):
                if row.helper_id.startswith('generated-npc:'):
                    needed.update(dependencies.get(row.skill, ()))
            if self.battlefield.action_help:
                from towr.domain.pc_action_help_models import RECOVER_HELP_SKILLS
                for row in self.battlefield.action_help:
                    if row.recipient_id.startswith('generated-npc:'):
                        needed.update(dependencies.get(RECOVER_HELP_SKILLS.get(row.action),()))
            if any(row.aimer_id.startswith('generated-npc:') for row in self.battlefield.aim_help):
                needed.update(dependencies[Skill.AWARENESS])
            if any(row.hazard is not None and row.hazard.avoidance_skill is Skill.ENDURANCE
                    and (row.target_id.startswith('generated-npc:') or row.area_effect)
                    for row in self.battlefield.improvised_spells):
                needed.add('endurance')
            if any(row.target_id is not None and row.target_id.startswith('generated-npc:')
                    and row.chaos is not None and not row.chaos.automatic_failure for row in self.battlefield.aftermath):
                needed.update(dependencies[Skill.WILLPOWER])
            from towr.domain.pc_combat_equipment_models import pc_initial_weapon_kinds
            from towr.domain.pc_melee_models import PcMeleeWeapon
            from towr.domain.weapon_catalog import WeaponKind
            if (any(PcMeleeWeapon.SCARAB_KNIFE in pc_initial_weapon_kinds(member) for member in self.party)
                    or any(item.kind is WeaponKind.SCARAB_KNIFE for ally in self.npc_allies
                        if ally.definition.generated_components is not None
                        for item in ally.definition.generated_components.weapons)):
                needed.add('endurance')
            transient_skills = {Condition.BLINDED: Skill.AWARENESS,
                Condition.DEAFENED: Skill.AWARENESS, Condition.DRAINED: Skill.ENDURANCE}
            for spell in self.battlefield.improvised_spells:
                consequences = tuple(effect.condition for effect in spell.conditions) if spell.duration is None else ()
                if spell.hazard is not None:
                    consequences += spell.hazard.failure_conditions
                if spell.area_effect or spell.target_id.startswith('generated-npc:'):
                    for condition in consequences:
                        needed.update(dependencies.get(transient_skills.get(condition),()))
            for fact in self.battlefield.toxin_exposures:
                if fact.target_id is not None and fact.target_id.startswith('generated-npc:'):
                    needed.update(dependencies.get(fact.avoidance_skill,()))
                    if Condition.BROKEN in fact.all_failure_conditions:
                        needed.update(('reason','willpower','fellowship','leadership'))
                    if any(condition in (Condition.ABLAZE,Condition.CRITICALLY_INJURED)
                            for condition in fact.all_failure_conditions):needed.add('endurance')
                    for condition in fact.failure_conditions:
                        needed.update(dependencies.get(transient_skills.get(condition),()))
        context=None if self.battlefield is None else self.battlefield.faith_context
        if context is not None:
            from towr.domain.condition_models import Condition
            possible={f'generated-npc:{index+1}' for index in range(self.maximum_npcs)}
            if any(row.actor_id in possible and row.conditions.intersection(
                    (Condition.ABLAZE,Condition.CRITICALLY_INJURED)) for row in context.ailments):
                needed.add('endurance')
        if self.battlefield is not None and self.battlefield.water is not None:
            for fact in self.battlefield.water.hazards:
                needed.update(dependencies.get(fact.avoidance_skill,()))
                if Condition.CRITICALLY_INJURED in fact.failure_conditions:needed.add('endurance')
                for condition in fact.failure_conditions:
                    needed.update(dependencies.get(transient_skills.get(condition),()))
        # A stable order is part of reproducible proposal generation. Values
        # come from the declared search ranges, never a runtime guessed default.
        updates={}
        for name in ('reason','willpower','endurance','initiative','dexterity','awareness',
                'fellowship','leadership','recall','brawn','stealth','charm'):
            if name not in needed or getattr(npc,name) is not None:continue
            declared=(getattr(npc.talent_facts,name,None) if npc.talent_facts is not None
                and name in ('reason','initiative','fellowship') else None)
            updates[name]=rng.choice(getattr(self.space,name)) if declared is None else declared
        return replace(npc,**updates) if updates else npc

    def sample_npc(self,rng,*,index=None):
        if index is None and self.space.enchanted_items==(EnchantedItems(),):
            return self._prepare_generated_test_profiles(self.space.sample(rng),rng)
        return self._sample_npc_at(self.space,rng,0 if index is None else index)

    def scenario(self, composition: tuple[GeneratedNpc, ...], candidate_id: str) -> PcMeleeScenario:
        actors = tuple(f'generated-npc:{i+1}' for i in range(len(composition)))
        if set(actors) & {*(p.actor_id for p in self.party),*(a.state.actor_id for a in self.npc_allies)}:
            raise ValueError('generated actor IDs collide with party IDs')
        for index, npc in enumerate(composition):
            if self._required_ring(index):
                from towr.domain.pc_taal_ring_models import initial_ring_available
                if not initial_ring_available(npc) or not self.space.contains(npc):
                    raise ValueError(f'{actors[index]} requires an allowed observed Ring of Taal for its initial spell')
            lores = self._required_magic_lores(index)
            if lores and (npc.wizard is None or not lores.issubset(npc.wizard.lores) or npc.wizard.wizard_level < self._required_wizard_level(index)
                    or not self.space.contains(npc)):
                raise ValueError(f'{actors[index]} requires an allowed compatible Wizard with '
                    f'{", ".join(sorted(lores))} for its confirmed magic declarations')
            if self._required_casting_choice(index):
                from towr.domain.pc_casting_choice_models import casting_choice_compatible
                if not casting_choice_compatible(npc.wizard,npc.talents,human_required=self._human_wizard_required(index),
                        touched_lores=self._abandonment_touched_lores(index)) or not self.space.contains(npc):
                    raise ValueError(f'{actors[index]} lacks its allowed source for Casting choices')
            scroll_rounds = self._required_scroll_help_rounds(index)
            if scroll_rounds:
                from towr.domain.pc_dispel_scroll_models import declared_ongoing_scrolls
                if not all(declared_ongoing_scrolls(npc.wizard,actors[index],number) for number in scroll_rounds):
                    raise ValueError(f'{actors[index]} lacks its declared scroll for paid Help')
            if npc.wizard is not None and npc.wizard.arcane_items.staff_of_power in self._forbidden_arcane_staff_ids(index):
                raise ValueError(f'{actors[index]} requires an ordinary weapon for its material spell declaration')
            requirements = self._required_spell_items(index)
            armour = self._required_rust_armour(index)
            if (requirements or armour) and (not self.space.contains(npc)
                    or not generated_npc_matches_spell_items(npc,requirements,required_rust_armour=armour)):
                raise ValueError(f'{actors[index]} lacks permitted equipment for the spell declarations')
        party = tuple(replace(_bind_dynamic_items(p,candidate_id), target_priority=actors,
            defeat_decisions=tuple(MinionDefeatDecision(p.actor_id, a, self.defeat_disposition, True) for a in actors))
            for p in self.party)
        from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
        actual_facts = replace(self.facts, unmounted=not any(
            (member.mount is not None or member.enchanted_items.flying_carpet) for member in party)
            and not any(npc.mount is not None or npc.enchanted_items.flying_carpet for npc in composition)
            and not any(ally.definition.generated_components.mount is not None or ally.definition.generated_components.enchanted_items.flying_carpet for ally in self.npc_allies))
        enemies=tuple(_bind_dynamic_items(n,candidate_id).participant(a) for n,a in zip(composition,actors))
        allies=tuple(replace(ally,definition=replace(ally.definition,generated_components=
            _bind_dynamic_items(ally.definition.generated_components,candidate_id))) for ally in self.npc_allies)
        battlefield=self.battlefield
        if battlefield is not None and any(_dynamic_items_need_binding(row.npc)
                for row in battlefield.daemon_rifts):
            battlefield=replace(battlefield,daemon_rifts=tuple(replace(row,
                npc=_bind_dynamic_items(row.npc,candidate_id)) for row in battlefield.daemon_rifts))
        if battlefield is not None and battlefield.faith_context is not None:
            from towr.application.generated_faith_sources import dynamic_faith_context_for_actors
            actual_ids=(*tuple(p.actor_id for p in party),*(a.state.actor_id for a in self.npc_allies),*actors)
            context=dynamic_faith_context_for_actors(battlefield.faith_context,actual_ids)
            if any(_dynamic_items_need_binding(spec.npc)
                    for offer in context.miracle_offers for spec in offer.reinforcements):
                context=replace(context,miracle_offers=tuple(replace(offer,reinforcements=tuple(
                    replace(spec,npc=_bind_dynamic_items(spec.npc,candidate_id)) for spec in offer.reinforcements))
                    for offer in context.miracle_offers))
            battlefield=replace(battlefield,faith_context=context)
        npc_pairs=tuple(MinionDefeatDecision(attacker.state.actor_id,target.state.actor_id,self.defeat_disposition,True)
            for attacker in (*enemies,*self.npc_allies) for target in (*enemies,*self.npc_allies)
            if attacker.state.side is not target.state.side
            and target.definition.injury_policy is not TargetInjuryPolicy.CHAMPION)
        scenario = PcMeleeScenario(candidate_id, party, self.day_id,
            enemies, actual_facts,
            tuple(p.actor_id for p in party), actors, (*tuple(p.actor_id for p in party),*(a.state.actor_id for a in self.npc_allies)), self.max_rounds,
            None, (), npc_extra_attack_actor_ids=(), npc_grudge_policies=(), npc_blood_rage_actor_ids=(),
            npc_flagellant_policies=(), npc_warped_form_policies=(),
            npc_ranged_policies=tuple(pc_npc_ranged_policy_for_generated(npc,actor)
                for npc,actor in (*tuple(zip(composition,actors)),
                    *((ally.definition.generated_components,ally.state.actor_id) for ally in self.npc_allies))
                if npc.ranged is not None),
            battlefield=battlefield,music_acoustics=self.music_acoustics,
            surgery_risk=self.surgery_risk,npc_allies=allies,npc_defeat_decisions=npc_pairs,
            player_side_activation_order=self.player_side_activation_order,
            single_combat_pairs=self.single_combat_pairs)
        bound=(replace(scenario,ongoing_spells=tuple(seed.bind(scenario) for seed in self.ongoing_spells))
            if self.ongoing_spells else scenario)
        if (any(member.familiar is not None for member in bound.party)
                or any(row.definition.generated_components is not None
                    and row.definition.generated_components.familiar is not None for row in bound.npc_sources)):
            from towr.domain.pc_familiar_models import initial_pc_familiars
            from towr.domain.pc_battlefield_models import build_pc_battlefield
            field=(None if bound.battlefield is None else build_pc_battlefield(bound.battlefield,
                bound.player_activation_order,bound.enemy_activation_order,bound.facts.zone_id))
            initial_pc_familiars(bound,field)
        from towr.domain.pc_melee_models import validate_pc_melee_scenario_admission
        validate_pc_melee_scenario_admission(bound)
        return bound


@dataclass(frozen=True, slots=True)
class GeneratedCandidate:
    composition: tuple[GeneratedNpc, ...]
    summary: PcMeleeSimulationSummary

    def __post_init__(self):
        if type(self.composition) is not tuple or not self.composition or any(type(n) is not GeneratedNpc for n in self.composition):
            raise TypeError('candidate requires a nonempty typed composition')
        if type(self.summary) is not PcMeleeSimulationSummary:
            raise TypeError('candidate requires its typed aggregate')
        replace(self.summary)
        scenario = self.summary.source_request.scenario
        enemies = scenario.enemies
        if len(enemies) != len(self.composition) or any(
                _bind_dynamic_items(npc,scenario.id).participant(enemy.state.actor_id) != enemy
                for npc, enemy in zip(self.composition, enemies)):
            raise ValueError('candidate components do not match the complete executable source')

    @property
    def win_rate(self):
        return self.summary.outcome_counts.objective_achieved / self.summary.trials

    @property
    def mean_started_rounds(self):
        return self.summary.total_started_round_count / self.summary.trials

    @property
    def win_interval_95(self):
        """Wilson interval; conditional on this fixed candidate and tactics."""
        n, p, z = self.summary.trials, self.win_rate, 1.959963984540054
        denominator = 1 + z*z/n
        center = (p + z*z/(2*n))/denominator
        half = z*sqrt(p*(1-p)/n + z*z/(4*n*n))/denominator
        return max(0., center-half), min(1., center+half)

    @property
    def rounds_interval_95(self):
        """Conservative Hoeffding bound for started rounds, including censored trials."""
        maximum = self.summary.source_request.scenario.max_rounds
        half = (maximum-1)*sqrt(log(40)/(2*self.summary.trials))
        return max(1., self.mean_started_rounds-half), min(float(maximum), self.mean_started_rounds+half)


@dataclass(frozen=True, slots=True)
class DynamicEncounterResult:
    source: DynamicEncounterRequest
    explored: tuple[GeneratedCandidate, ...]
    validations: tuple[GeneratedCandidate, ...]
    total_trials: int
    proposal_attempts: int
    proposal_limit_reached: bool

    @property
    def finalists(self):
        return tuple(c for c in self.validations if not c.summary.outcome_counts.unsupported_path)

    @property
    def target_match_found(self):
        return any(assess_dynamic_candidate(self.source,c).status is DynamicTargetStatus.WITHIN_TARGETS
            for c in self.finalists)


WIN_RATE_TOLERANCE = .1
STARTED_ROUNDS_TOLERANCE = 1.


class DynamicTargetStatus(str, Enum):
    WITHIN_TARGETS = 'within_targets'
    OUTSIDE_TARGETS = 'outside_targets'
    UNSUPPORTED = 'unsupported'


@dataclass(frozen=True, slots=True)
class DynamicTargetAssessment:
    """Point estimates under the current trial/tactics budget, not certification."""
    status: DynamicTargetStatus
    win_rate_in_range: bool
    started_rounds_in_range: bool
    win_rate_deviation: float
    started_rounds_deviation: float
    normalized_max_deviation: float
    normalized_total_deviation: float


def assess_dynamic_targets(target_win_rate, target_rounds, win_rate, mean_started_rounds,
        unsupported_path) -> DynamicTargetAssessment:
    values = (target_win_rate,target_rounds,win_rate,mean_started_rounds)
    if (any(type(v) not in (int,float) or not isfinite(v) for v in values)
            or not 0 <= target_win_rate <= 1 or not 0 <= win_rate <= 1
            or target_rounds < 1 or mean_started_rounds < 1
            or type(unsupported_path) is not int or unsupported_path < 0):
        raise ValueError('joint target assessment requires finite admitted aggregates')
    win_error = abs(win_rate-target_win_rate)
    rounds_error = abs(mean_started_rounds-target_rounds)
    # One numerical convention for both inclusion and ranking. Rounding only
    # removes floating arithmetic noise at 1e-12 of a tolerance unit.
    def normalized(error,tolerance):
        value = error/tolerance
        return 1. if abs(value-1) <= 1e-12 else round(value,12)
    win_distance = normalized(win_error,WIN_RATE_TOLERANCE)
    round_distance = normalized(rounds_error,STARTED_ROUNDS_TOLERANCE)
    win_match,round_match = win_distance <= 1,round_distance <= 1
    status = (DynamicTargetStatus.UNSUPPORTED if unsupported_path else
        DynamicTargetStatus.WITHIN_TARGETS if win_match and round_match else
        DynamicTargetStatus.OUTSIDE_TARGETS)
    return DynamicTargetAssessment(status,win_match,round_match,win_error,rounds_error,
        max(win_distance,round_distance),win_distance+round_distance)


def assess_dynamic_candidate(request, candidate) -> DynamicTargetAssessment:
    return assess_dynamic_targets(request.target_win_rate,request.target_rounds,
        candidate.win_rate,candidate.mean_started_rounds,candidate.summary.outcome_counts.unsupported_path)


def _seed(master: int, stage: str, index: int) -> int:
    return int.from_bytes(sha256(f'towr:dynamic:v1:{master}:{stage}:{index}'.encode()).digest()[:8], 'big')


def _score(request, candidate):
    assessment = assess_dynamic_candidate(request,candidate)
    return (assessment.status is DynamicTargetStatus.UNSUPPORTED,
        assessment.normalized_max_deviation,assessment.normalized_total_deviation)


def _directed_count_parent(request, explored):
    """Advance an observed win-rate plateau without pruning any count range.

    This only chooses a proposal parent. Final ranking uses the joint-target
    score; independent trials must check whether the proposed resize helped.
    """
    eligible = [c for c in explored if not c.summary.outcome_counts.unsupported_path]
    if not eligible:
        return None
    best = min(eligible, key=lambda c: _score(request, c))
    if best.win_rate == request.target_win_rate:
        return None
    plateau = [c for c in eligible if c.win_rate == best.win_rate]
    if best.win_rate > request.target_win_rate:
        parent = max(plateau, key=lambda c: len(c.composition))
        return parent if len(parent.composition) < request.maximum_npcs else None
    parent = min(plateau, key=lambda c: len(c.composition))
    return parent if len(parent.composition) > request.minimum_npcs else None


class _ProposalOperation(str, Enum):
    COUNT = 'count'
    COMPONENT = 'component'
    RESTART = 'restart'


@dataclass(frozen=True, slots=True)
class _Proposal:
    requested: _ProposalOperation
    applied: _ProposalOperation
    composition: tuple[GeneratedNpc, ...]


def _select_proposal_operation(request: DynamicEncounterRequest, explored_count: int,
        attempt_number: int, rng: Random) -> _ProposalOperation:
    if explored_count and rng.random() < .7:
        return (_ProposalOperation.COUNT
            if request.minimum_npcs != request.maximum_npcs and explored_count % 2
            else _ProposalOperation.COMPONENT)
    return _ProposalOperation.RESTART


def _propose(request: DynamicEncounterRequest, explored: list[GeneratedCandidate],
        rng: Random, operation: _ProposalOperation) -> _Proposal:
    if type(operation) is not _ProposalOperation:
        raise TypeError('proposal operation must be typed')
    if operation is _ProposalOperation.RESTART:
        composition = tuple(request.sample_npc(rng,index=index)
            for index in range(rng.randint(request.minimum_npcs, request.maximum_npcs)))
        return _Proposal(operation, operation, composition)
    if not explored:
        raise ValueError('adaptive proposal requires observations')
    elite = sorted(explored, key=lambda candidate: _score(request, candidate))[:max(1, request.top_k)]
    composition = list(rng.choice(elite).composition)
    parent = (_directed_count_parent(request, explored)
        if operation is _ProposalOperation.COUNT and request.minimum_npcs != request.maximum_npcs else None)
    if parent is not None:
        composition = list(parent.composition)
        if parent.win_rate > request.target_win_rate:
            composition.append(request.sample_npc(rng,index=len(composition)))
        else:
            if any(row.events for row in request.space.enchanted_items):
                composition.pop()
            else:
                composition.pop(rng.randrange(request._initial_spell_fixed_prefix(),len(composition)))
        applied = _ProposalOperation.COUNT
    else:
        index = rng.randrange(len(composition))
        composition[index] = request._prepare_generated_test_profiles(
            replace(request.space,enchanted_items=request._enchanted_choices(index),
                injury_policy=(TargetInjuryPolicy.CHAMPION,) if request._enchanted_required_champion(index) else request.space.injury_policy).mutate(composition[index], rng, required_lores=request._required_magic_lores(index),
                required_spell_items=request._required_spell_items(index),
                minimum_wizard_level=request._required_wizard_level(index),
                required_spectral_steed=request._required_spectral_steed(index),
                required_rust_armour=request._required_rust_armour(index),
                required_casting_choice=request._required_casting_choice(index),
                human_wizard_required=request._human_wizard_required(index),
                abandonment_touched_lores=request._abandonment_touched_lores(index),
                forbidden_talents=request._forbidden_initial_spell_talents(index),
                required_scroll_actor=f'generated-npc:{index+1}',
                required_scroll_rounds=request._required_scroll_help_rounds(index),
                forbidden_arcane_staff_ids=request._forbidden_arcane_staff_ids(index),
                allow_arcane_body_choices=request._allow_arcane_body_choices(index),
                required_ring=request._required_ring(index)),
            rng, index=index)
        applied = _ProposalOperation.COMPONENT
    return _Proposal(operation, applied, tuple(composition))


def validate_dynamic_encounter_result(result: DynamicEncounterResult) -> None:
    """Check the complete source, stage seeds, selection and accounting without trials."""
    if type(result) is not DynamicEncounterResult or type(result.source) is not DynamicEncounterRequest:
        raise TypeError('expected a typed dynamic result and source')
    request = replace(result.source)
    if type(result.explored) is not tuple or not 1 <= len(result.explored) <= request.max_candidates:
        raise ValueError('explored candidates exceed the source bounds')
    compositions = tuple(c.composition for c in result.explored)
    if len(set(compositions)) != len(compositions):
        raise ValueError('exploration contains duplicate compositions')

    def check(candidate, stage, index, trials):
        if type(candidate) is not GeneratedCandidate:
            raise TypeError('observations must be typed generated candidates')
        replace(candidate)
        if not request.minimum_npcs <= len(candidate.composition) <= request.maximum_npcs:
            raise ValueError('candidate count is outside the search space')
        for npc in candidate.composition:
            if not request.space.contains(npc):
                raise ValueError('candidate component is outside the search space')
        expected = PcMeleeSimulationRequest(request.scenario(candidate.composition, f'dynamic:{stage}:{index}'),
            _seed(request.master_seed, stage, index), trials)
        if candidate.summary.source_request != expected:
            raise ValueError('candidate source/seed/stage differs from generation source')

    for i, candidate in enumerate(result.explored):
        check(candidate, 'explore', i, request.exploration_trials)
    eligible = [c for c in sorted(result.explored, key=lambda c: _score(request, c))
        if not c.summary.outcome_counts.unsupported_path][:request.top_k]
    if type(result.validations) is not tuple or len(result.validations) != len(eligible):
        raise ValueError('validation must cover the selected exploration finalists')
    indices = {c.composition: i for i, c in enumerate(eligible)}
    if set(c.composition for c in result.validations) != set(indices):
        raise ValueError('validation compositions differ from exploration finalists')
    for candidate in result.validations:
        check(candidate, 'validate', indices[candidate.composition], request.finalist_trials)
    ranked = tuple(sorted(result.validations, key=lambda c: (_score(request, c), indices[c.composition])))
    if result.validations != ranked:
        raise ValueError('validation ranking is inconsistent')
    expected_total = len(result.explored)*request.exploration_trials + len(result.validations)*request.finalist_trials
    if type(result.total_trials) is not int or result.total_trials != expected_total or expected_total > request.max_total_trials:
        raise ValueError('trial accounting differs from executed observations/budget')
    limit = request.max_candidates*30
    if type(result.proposal_attempts) is not int or not len(result.explored) <= result.proposal_attempts <= limit:
        raise ValueError('proposal accounting is outside the budget')
    expected_limit = result.proposal_attempts == limit and len(result.explored) < request.max_candidates
    if type(result.proposal_limit_reached) is not bool or result.proposal_limit_reached != expected_limit:
        raise ValueError('proposal limit flag is inconsistent')


class DynamicEncounterCancelled(Exception):
    """Explicit interruption; no partial encounter report is returned."""


class DynamicProgressPhase(str, Enum):
    GENERATING = 'generating'
    SIMULATING = 'simulating'
    CANDIDATE_COMPLETE = 'candidate_complete'
    SELECTING = 'selecting'
    COMPLETE = 'complete'


@dataclass(frozen=True, slots=True)
class DynamicEncounterProgress:
    """Transient observations, not a partial result or a battle journal."""
    phase: DynamicProgressPhase
    stage: str | None
    candidate_number: int
    candidate_count: int
    npc_count: int
    completed_trials: int
    trial_count: int
    total_completed_trials: int
    trial_budget: int
    wins: int
    unsupported_trials: int

    def __post_init__(self):
        if type(self.phase) is not DynamicProgressPhase or self.stage not in (None, 'explore', 'validate'):
            raise ValueError('invalid progress phase/stage')
        for field in fields(self):
            if field.name in ('phase', 'stage'):
                continue
            if type(getattr(self, field.name)) is not int or getattr(self, field.name) < 0:
                raise ValueError('progress counters must be nonnegative integers')
        if (self.completed_trials > self.trial_count
                or self.wins + self.unsupported_trials > self.completed_trials
                or not self.completed_trials <= self.total_completed_trials <= self.trial_budget
                or self.candidate_number > self.candidate_count):
            raise ValueError('inconsistent progress counters')

    @property
    def win_rate(self):
        return self.wins / self.completed_trials if self.completed_trials else None


def search_dynamic_encounter(request: DynamicEncounterRequest, simulator=None, *,
        cancel_requested=None,on_progress=None,execution: SimulationExecutionOptions | None=None) -> DynamicEncounterResult:
    """Preserve ordered adaptive search while a process pool runs its trials."""
    if execution is not None:
        if not isinstance(execution,SimulationExecutionOptions):
            raise TypeError('execution requires typed simulation options')
        replace(execution)
        if simulator is not None:
            raise ValueError('custom simulator and execution options cannot be combined')
        if execution.mode is SimulationExecutionMode.PROCESS and execution.batch_size!=1:
            raise ValueError('dynamic process execution requires one-trial batches')
    if execution is not None and execution.mode is SimulationExecutionMode.PROCESS:
        from towr.simulation.pc_melee_process import PcMeleeProcessSession,PcMeleeSimulationCancelled
        try:
            with PcMeleeProcessSession(workers=execution.workers,batch_size=execution.batch_size,
                    cancel_requested=cancel_requested) as session:
                return _search_dynamic_encounter(request,cancel_requested=cancel_requested,
                    on_progress=on_progress,process_session=session)
        except PcMeleeSimulationCancelled as error:
            raise DynamicEncounterCancelled('dynamic encounter search cancelled') from error
    return _search_dynamic_encounter(request,simulator,cancel_requested=cancel_requested,
        on_progress=on_progress)


def _search_dynamic_encounter(request: DynamicEncounterRequest, simulator=None, *,
        cancel_requested=None,on_progress=None,process_session=None) -> DynamicEncounterResult:
    """Explore random restarts and local mutations, then independently validate.

    Ranking: no unsupported observations, worst normalized joint deviation,
    total normalized deviation, proposal order. Point matches are not certified.
    """
    if type(request) is not DynamicEncounterRequest:
        raise TypeError('expected a DynamicEncounterRequest')
    replace(request)
    if cancel_requested is not None and not callable(cancel_requested):
        raise TypeError('cancel_requested must be callable')
    if on_progress is not None and not callable(on_progress):
        raise TypeError('on_progress must be callable')

    def checkpoint():
        if cancel_requested is not None and cancel_requested():
            raise DynamicEncounterCancelled('dynamic encounter search cancelled')

    completed_total = 0

    def emit(phase, stage=None, number=0, count=0, npc_count=0, completed=0, trials=0, wins=0, unsupported=0):
        checkpoint()
        if on_progress is not None:
            on_progress(DynamicEncounterProgress(phase, stage, number, count, npc_count,
                completed, trials, completed_total + completed, request.max_total_trials, wins, unsupported))
        checkpoint()

    checkpoint()
    default_simulator = simulator is None
    if default_simulator:
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation
        from towr.domain.pc_melee_result_models import PcMeleeOutcome
        if process_session is None:
            class InterruptibleRandom(Random):
                def randint(self, start, end):
                    checkpoint()
                    return super().randint(start, end)

            rng_factory = Random if cancel_requested is None else InterruptibleRandom
    elif not callable(simulator):
        raise TypeError('simulator must be callable')
    rng = Random(_seed(request.master_seed, 'proposals', 0))
    explored, seen = [], set()

    def score(candidate):
        return _score(request, candidate)

    def evaluate(composition, stage, index, candidate_count):
        nonlocal completed_total
        checkpoint()
        scenario = request.scenario(composition, f'dynamic:{stage}:{index}')
        trials = request.exploration_trials if stage == 'explore' else request.finalist_trials
        source = PcMeleeSimulationRequest(scenario, _seed(request.master_seed, stage, index), trials)
        emit(DynamicProgressPhase.SIMULATING, stage, index+1, candidate_count, len(composition), trials=trials)
        completed, wins, unsupported = 0, 0, 0

        def observed(record):
            nonlocal completed, wins, unsupported
            completed += 1
            wins += int(record.outcome is PcMeleeOutcome.OBJECTIVE_ACHIEVED)
            unsupported += int(record.outcome is PcMeleeOutcome.UNSUPPORTED_PATH)
            emit(DynamicProgressPhase.SIMULATING, stage, index+1, candidate_count,
                len(composition), completed, trials, wins, unsupported)

        if default_simulator:
            if process_session is None:
                result=run_pc_melee_simulation(source,rng_factory=rng_factory,
                    on_trial_complete=observed if on_progress is not None else None)
            else:
                result=process_session.run(source,
                    on_trial_complete=observed if on_progress is not None else None)
            summary = summarize_pc_melee_simulation(result)
        else:
            summary = simulator(source)
        checkpoint()
        if type(summary) is not PcMeleeSimulationSummary:
            raise TypeError('simulator must return a typed aggregate')
        replace(summary)
        if summary.source_request != source:
            raise ValueError('simulator returned another candidate/seed/trial source')
        candidate = GeneratedCandidate(composition, summary)
        emit(DynamicProgressPhase.CANDIDATE_COMPLETE, stage, index+1, candidate_count,
            len(composition), trials, trials, summary.outcome_counts.objective_achieved,
            summary.outcome_counts.unsupported_path)
        completed_total += trials
        return candidate

    attempts, limit = 0, request.max_candidates*30
    announced_candidate = -1
    while len(explored) < request.max_candidates and attempts < limit:
        checkpoint()
        if announced_candidate != len(explored):
            announced_candidate = len(explored)
            emit(DynamicProgressPhase.GENERATING, 'explore', len(explored)+1, request.max_candidates)
        attempts += 1
        operation = _select_proposal_operation(request, len(explored), attempts, rng)
        composition = _propose(request, explored, rng, operation).composition
        if composition in seen:
            continue
        seen.add(composition)
        explored.append(evaluate(composition, 'explore', len(explored), request.max_candidates))
    emit(DynamicProgressPhase.SELECTING)
    eligible = [c for c in sorted(explored, key=score) if not c.summary.outcome_counts.unsupported_path]
    chosen = eligible[:request.top_k]
    validated = [evaluate(c.composition, 'validate', i, len(chosen)) for i, c in enumerate(chosen)]
    # Failed validation remains visible in explored/validation observations, never a selected recommendation.
    finalists = tuple(sorted(validated, key=score))
    total = len(explored)*request.exploration_trials + len(validated)*request.finalist_trials
    checkpoint()
    result = DynamicEncounterResult(request, tuple(explored), finalists, total, attempts,
        attempts == limit and len(explored) < request.max_candidates)
    emit(DynamicProgressPhase.COMPLETE)
    return result
