"""Declared Improvised Spells on the shared Casting clock, PG VIII161."""
from dataclasses import dataclass, field
from enum import Enum

from towr.domain.condition_models import Condition
from towr.domain.magic_models import FormalSpellDefinition, SpellDuration, SpellRange, SpellTargetKind
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.resolution_models import HazardExposureRequest
from towr.domain.test_models import Skill

PETTY_SPELL_RULE_ID = 'RULE-SPELL-001:petty'


class ImprovisedTier(str, Enum):
    PETTY = 'petty'
    CARDINAL = 'cardinal'
    ADVANCED = 'advanced'
    MASTER = 'master'


class ImprovisedArea(str, Enum):
    CLOSE_TO_TARGET = 'close_to_target'
    ZONE = 'zone'


@dataclass(frozen=True, slots=True)
class ImprovisedTierRules:
    wizard_level: int
    casting_value: int
    single_damage: int
    area_damage: int | None = None
    area: ImprovisedArea | None = None


_TIER_RULES = {
    ImprovisedTier.PETTY: ImprovisedTierRules(1, 2, 4),
    ImprovisedTier.CARDINAL: ImprovisedTierRules(2, 4, 5, 3, ImprovisedArea.CLOSE_TO_TARGET),
    ImprovisedTier.ADVANCED: ImprovisedTierRules(3, 8, 6, 4, ImprovisedArea.ZONE),
    ImprovisedTier.MASTER: ImprovisedTierRules(4, 12, 8, 6, ImprovisedArea.ZONE),
}


class PettyEffect(str, Enum):
    DAMAGE = 'damage'
    STAGGER = 'stagger'
    CONDITION = 'condition'
    HAZARD = 'hazard'
    NARRATIVE = 'narrative'


class PettyHazardTrigger(str, Enum):
    APPEARANCE = 'appearance'
    ENTRY = 'entry'
    TURN_END = 'turn_end'


class PettyAreaTargets(str, Enum):
    ALL = 'all'
    ENEMIES = 'enemies'
    ALLIES = 'allies'


@dataclass(frozen=True, slots=True)
class ImprovisedCondition:
    condition: Condition
    serious: bool = False

    def __post_init__(self):
        if type(self.condition) is not Condition:
            raise TypeError('an improvised Condition must use its actual type')
        if type(self.serious) is not bool:
            raise TypeError('an improvised Condition requires a minor or serious classification')

    @property
    def casting_value(self):
        return 2 if self.serious else 1


@dataclass(frozen=True, slots=True)
class PettyHazard:
    avoidance_skill: Skill
    rating: int
    inflicts_wound: bool
    failure_conditions: tuple[Condition, ...] = ()
    triggers: tuple[PettyHazardTrigger, ...] = ()
    profile_defeat_disposition: NpcDefeatDisposition | None = None

    def __post_init__(self):
        if type(self.avoidance_skill) is not Skill or self.avoidance_skill not in (Skill.ATHLETICS, Skill.ENDURANCE):
            raise ValueError('magical Hazard currently supports Athletics or Endurance avoidance')
        if type(self.failure_conditions) is not tuple:
            raise TypeError('magical Hazard requires immutable failure Conditions')
        if (type(self.triggers) is not tuple or any(type(trigger) is not PettyHazardTrigger for trigger in self.triggers)
                or len(set(self.triggers)) != len(self.triggers)):
            raise ValueError('magical Hazard requires distinct typed exposure triggers')
        if self.profile_defeat_disposition is not None and (
                type(self.profile_defeat_disposition) is not NpcDefeatDisposition
                or self.profile_defeat_disposition not in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT)):
            raise TypeError('magical Hazard defeat requires a confirmed fatal or nonfatal GM outcome')
        if self.triggers and (self.inflicts_wound or Condition.STAGGERED in self.failure_conditions):
            if self.profile_defeat_disposition is None:
                raise ValueError('a lasting injurious Hazard requires its explicit profile defeat outcome')
        self.exposure('petty:admission')

    def exposure(self, identifier, rule_id=PETTY_SPELL_RULE_ID):
        return HazardExposureRequest(identifier, identifier + ':avoidance', self.rating,
            self.avoidance_skill, rule_id, self.inflicts_wound, self.failure_conditions)


@dataclass(frozen=True, slots=True)
class PettyDuration:
    additional_cv: int
    caster_turns: int | None = None
    accessible_actor_ids: tuple[str, ...] = ()

    def __post_init__(self):
        if type(self.additional_cv) is not int or self.additional_cv < 0:
            raise ValueError('spell duration requires a GM-approved nonnegative CV increase')
        if self.caster_turns is not None and (type(self.caster_turns) is not int or self.caster_turns < 1):
            raise ValueError('spell duration requires a positive number of future caster turns or Battle')
        if (type(self.accessible_actor_ids) is not tuple
                or any(type(actor) is not str or not actor.strip() for actor in self.accessible_actor_ids)
                or len(set(self.accessible_actor_ids)) != len(self.accessible_actor_ids)):
            raise ValueError('spell dispelling access requires distinct actual actors')

    @property
    def spell_duration(self):
        return SpellDuration.BATTLE if self.caster_turns is None else SpellDuration.OTHER


@dataclass(frozen=True, slots=True)
class PcImprovisedSpell:
    id: str
    actor_id: str
    gm_confirmation_id: str
    lore_id: str
    target_id: str
    effect: PettyEffect
    description: str
    range: SpellRange
    extraordinary: bool = False
    arcane_paraphernalia: bool = False
    condition: Condition | None = None
    serious_condition: bool = False
    extra_zones: tuple[int, ...] = ()
    hazard: PettyHazard | None = None
    duration: PettyDuration | None = None
    area_targets: PettyAreaTargets | None = None
    profile_defeat_disposition: NpcDefeatDisposition | None = None
    fire: bool = False
    tier: ImprovisedTier = field(default=ImprovisedTier.PETTY, kw_only=True)
    area: ImprovisedArea | None = field(default=None, kw_only=True)
    master_base_cv: int | None = field(default=None, kw_only=True)
    additional_conditions: tuple[ImprovisedCondition, ...] = field(default=(), kw_only=True)
    extra_wound_die: bool = field(default=False, kw_only=True)
    additional_wounds: int = field(default=0, kw_only=True)

    def __post_init__(self):
        from towr.domain.pc_magic_source_models import MAGIC_LORE_IDS
        if any(type(value) is not str or not value.strip() for value in
                (self.id, self.actor_id, self.gm_confirmation_id, self.target_id, self.description)):
            raise ValueError('an Improvised Spell requires its exact GM-approved effect, caster and subject')
        if type(self.lore_id) is not str or self.lore_id not in MAGIC_LORE_IDS:
            raise ValueError('an Improvised Spell requires its actual supported Magic Lore')
        if type(self.effect) is not PettyEffect or any(type(value) is not bool for value in (
                self.extraordinary, self.arcane_paraphernalia, self.serious_condition, self.fire,
                self.extra_wound_die)):
            raise TypeError('an Improvised Spell requires its typed effect and difficulty facts')
        if type(self.tier) is not ImprovisedTier:
            raise TypeError('an Improvised Spell requires its actual tier')
        if self.area is not None and (type(self.area) is not ImprovisedArea or self.area is not self.rules.area):
            raise ValueError('the selected area must match the Improvised Spell tier')
        if self.master_base_cv is not None and (self.tier is not ImprovisedTier.MASTER
                or type(self.master_base_cv) is not int or self.master_base_cv < self.rules.casting_value):
            raise ValueError('only Master may have a GM-declared base CV of 12 or more')
        if self.fire and self.effect is not PettyEffect.DAMAGE:
            raise ValueError('spell fire classification requires direct numeric Damage')
        if type(self.range) is not SpellRange or self.range not in (
                SpellRange.CLOSE, SpellRange.SHORT, SpellRange.MEDIUM, SpellRange.LONG):
            raise ValueError('an Improvised Spell requires its actual bounded Range')
        if self.range is SpellRange.SHORT and self.effect is not PettyEffect.NARRATIVE:
            raise ValueError('a harmful Improvised Spell uses Close, Medium or Long Range')
        if self.effect is PettyEffect.CONDITION:
            if type(self.condition) is not Condition or self.condition is Condition.STAGGERED:
                raise ValueError('an improvised Condition requires its actual Condition and dedicated Stagger path')
        elif self.condition is not None or self.serious_condition:
            raise ValueError('only a condition effect can declare Condition difficulty')
        if type(self.additional_conditions) is not tuple or any(
                type(item) is not ImprovisedCondition for item in self.additional_conditions):
            raise TypeError('additional Conditions require typed effects')
        conditions = tuple(item.condition for item in self.conditions)
        if (len(set(conditions)) != len(conditions)
                or self.additional_conditions and (self.effect not in (PettyEffect.CONDITION, PettyEffect.DAMAGE)
                    or self.tier is ImprovisedTier.PETTY)
                or self.tier is ImprovisedTier.CARDINAL and len(conditions) > 1):
            raise ValueError('the Improvised Spell tier must allow each distinct Condition')
        if type(self.additional_wounds) is not int or self.additional_wounds < 0:
            raise ValueError('additional Wounds must be a nonnegative integer')
        if (self.extra_wound_die or self.additional_wounds) and (
                self.effect is not PettyEffect.DAMAGE or conditions
                or self.extra_wound_die and self.tier is not ImprovisedTier.ADVANCED
                or self.additional_wounds and self.tier is not ImprovisedTier.MASTER):
            raise ValueError('additional Wound effects require the appropriate tier and a Damage spell')
        if self.effect is PettyEffect.HAZARD:
            if type(self.hazard) is not PettyHazard:
                raise ValueError('a Hazard spell requires its exact GM-approved exposure')
        elif self.hazard is not None:
            raise ValueError('only a Hazard spell can define its exposure')
        if (type(self.extra_zones) is not tuple or any(type(zone) is not int for zone in self.extra_zones)
                or len(set(self.extra_zones)) != len(self.extra_zones)):
            raise ValueError('spell area requires distinct actual additional Zones')
        if self.duration is not None:
            if type(self.duration) is not PettyDuration or not (
                    conditions or self.effect in (PettyEffect.HAZARD, PettyEffect.NARRATIVE)):
                raise ValueError('extended duration requires a Hazard, persistent Condition or narrative effect')
            if Condition.STAGGERED in conditions:
                raise ValueError('Stagger resolves immediately through the ordinary impact rules')
        if self.hazard is not None and bool(self.hazard.triggers) != (self.duration is not None):
            raise ValueError('a lasting magical Hazard requires its explicit triggers')
        if self.area is ImprovisedArea.CLOSE_TO_TARGET and self.standing_hazard:
            raise ValueError('a lasting Hazard requires a fixed Zone area')
        if self.area_targets is not None and (type(self.area_targets) is not PettyAreaTargets
                or not self.area_effect or self.effect is PettyEffect.NARRATIVE):
            raise ValueError('spell area targets require a harmful area spell and an exact selection')
        direct_area_harm = self.area_effect and (
            self.effect in (PettyEffect.DAMAGE, PettyEffect.STAGGER) or Condition.STAGGERED in conditions)
        if direct_area_harm and self.profile_defeat_disposition not in (
                NpcDefeatDisposition.KILLED, NpcDefeatDisposition.KNOCKED_OUT):
            raise ValueError('direct spell area harm requires a GM-approved profile defeat outcome')
        if self.profile_defeat_disposition is not None and (not direct_area_harm
                or type(self.profile_defeat_disposition) is not NpcDefeatDisposition):
            raise TypeError('spell area harm requires its exact typed profile defeat outcome')
        if (self.area_effect and self.hazard is not None and self.hazard.profile_defeat_disposition is None
                and (self.hazard.inflicts_wound or Condition.STAGGERED in self.hazard.failure_conditions)):
            raise ValueError('spell area Hazard harm requires a GM-approved profile defeat outcome')

    @property
    def rules(self):
        return _TIER_RULES[self.tier]

    @property
    def conditions(self):
        primary = () if self.condition is None else (ImprovisedCondition(self.condition, self.serious_condition),)
        return (*primary, *self.additional_conditions)

    @property
    def damage_base(self):
        return self.rules.area_damage if self.area is not None else self.rules.single_damage

    @property
    def casting_definition(self):
        cv = (self.master_base_cv or self.rules.casting_value) + {
            SpellRange.MEDIUM: 1, SpellRange.LONG: 2}.get(self.range, 0)
        if self.effect is PettyEffect.STAGGER:
            cv += 1
        cv += sum(effect.casting_value for effect in self.conditions)
        if self.effect is PettyEffect.HAZARD:
            cv += 2
        cv += 3 * len(self.extra_zones)
        if self.duration is not None:
            cv += self.duration.additional_cv
        if self.extraordinary:
            cv *= 2
        return FormalSpellDefinition('RULE-SPELL-001:' + self.tier.value + ':' + self.id, self.lore_id, cv,
            SpellTargetKind.ZONE if self.area_effect else SpellTargetKind.CREATURE,
            self.range, SpellDuration.INSTANT if self.duration is None else self.duration.spell_duration)

    @property
    def area_effect(self):
        return self.area is not None or bool(self.extra_zones) or self.standing_hazard

    @property
    def standing_hazard(self):
        return self.hazard is not None and bool(self.hazard.triggers)

    def affects_side(self, caster_side, target_side):
        match self.area_targets:
            case PettyAreaTargets.ENEMIES:
                return caster_side is not target_side
            case PettyAreaTargets.ALLIES:
                return caster_side is target_side
            case _:
                return True


def petty_spell_area(state, spell):
    """Resolve the target's actual Zone and the declared connected extension."""
    battlefield = state.battlefield
    spatial = battlefield.spatial
    zone_id = spatial.placement_for(spell.target_id).zone_id
    extension = tuple(f'{state.source.facts.zone_id}:zone:{zone}' for zone in spell.extra_zones)
    if zone_id in extension:
        return ()
    area = [zone_id]
    for zone in extension:
        if not any(zone in spatial.graph.adjacent_zone_ids(prior) for prior in area):
            return ()
        area.append(zone)
    return tuple(area)


def petty_area_occupants(state, spell, zones):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_side
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_bilocation_combat import bilocation_body_owners, physical_spell_targets
    from towr.domain.pc_trained_pet_models import physical_area_targets,area_target_zone,area_target_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    caster_side = pc_actor_side(state, spell.actor_id)
    positions = {row.entity_id: row.zone_id for row in state.battlefield.spatial.placements}
    actors = pc_active_actor_ids(state)
    if spell.effect in (PettyEffect.DAMAGE, PettyEffect.STAGGER, PettyEffect.HAZARD, PettyEffect.CONDITION):
        owners = bilocation_body_owners(state)
        actors = physical_area_targets(state,actors,origin=spell.actor_id)
    else:
        owners = {}
    if spell.area is ImprovisedArea.CLOSE_TO_TARGET:
        actors = tuple(actor for actor in actors if area_target_zone(state,actor) in zones[1:]
            or area_target_range(state,spell.target_id,actor) is RangedWeaponRange.CLOSE)
    else:
        actors = tuple(actor for actor in actors if area_target_zone(state,actor) in zones)
    return tuple(actor for actor in actors
        if spell.affects_side(caster_side, pc_actor_side(state, owners.get(actor,actor))))


def actor_improvised_spells(state, actor):
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.touched_by_winds_models import touched_magic_lore
    battlefield = state.source.battlefield
    if battlefield is None or not battlefield.improvised_spells:
        return ()
    lore = touched_magic_lore(actor_acquired_talents(state, actor))
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard = actor_wizard(state, actor)
    from towr.domain.npc_spellcasting_models import NpcSpellcastingProfile
    if type(wizard) is NpcSpellcastingProfile:
        return ()  # GM printed access is exactly its own memorised spells.
    learned_lores = () if wizard is None else wizard.lores
    equipped = wizard is not None and wizard.arcane_paraphernalia
    return tuple(row for row in battlefield.improvised_spells if row.actor_id == actor
        and (row.tier is ImprovisedTier.PETTY and row.lore_id == lore
            or wizard is not None and wizard.wizard_level >= row.rules.wizard_level and row.lore_id in learned_lores)
        and (row.arcane_paraphernalia or equipped))


def casting_spells(state, actor, *, preparable=False):
    from towr.domain.pc_grimoire_models import grimoire_available_spells
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard = actor_wizard(state, actor)
    formal = grimoire_available_spells(state, actor, preparable=preparable) if (
        wizard is not None and wizard.arcane_paraphernalia) else ()
    from towr.domain.pc_magic_source_models import PcSpellId,NPC_ONLY_SPELLS
    from towr.domain.npc_spellcasting_models import executable_npc_spells
    formal=tuple(spell for spell in formal if spell not in NPC_ONLY_SPELLS or spell in executable_npc_spells())
    if PcSpellId.BILOCATION in formal:
        from towr.domain.pc_bilocation_combat import bilocation_available
        if not bilocation_available(state, actor):
            formal = tuple(spell for spell in formal if spell is not PcSpellId.BILOCATION)
    return (*formal, *actor_improvised_spells(state, actor))


def selected_petty_lore(state, actor):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
    from towr.domain.pc_magic_actor_models import actor_magic_hand, actor_magic_state, actor_wizard
    from towr.domain.pc_magic_models import spell_choice
    from towr.domain.condition_models import Condition
    spells = actor_improvised_spells(state,actor)
    if not spells or actor_wizard(state,actor) is not None or actor_magic_hand(state,actor) is None:
        return None
    if actor_bound_to_chivalric_combat(state,actor) or any(pc_actor_injury(state,actor).conditions.has(condition)
            for condition in (Condition.BROKEN, Condition.DEFENCELESS)):
        return None
    lore = actor_magic_state(state,actor).casting_lore_id or spells[0].lore_id
    return lore if any(spell_choice(state,actor,1,lore_id=lore,only_spell=spell)[0] is not None
        for spell in spells) else None
