"""Approved Petty spells on the existing Casting clock and damage owner."""
from dataclasses import dataclass
from enum import Enum

from towr.domain.condition_models import Condition
from towr.domain.magic_models import FormalSpellDefinition, SpellDuration, SpellRange, SpellTargetKind
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.resolution_models import HazardExposureRequest
from towr.domain.test_models import Skill

PETTY_SPELL_RULE_ID = 'RULE-SPELL-001:petty'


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
class PettyHazard:
    avoidance_skill: Skill
    rating: int
    inflicts_wound: bool
    failure_conditions: tuple[Condition, ...] = ()
    triggers: tuple[PettyHazardTrigger, ...] = ()
    profile_defeat_disposition: NpcDefeatDisposition | None = None

    def __post_init__(self):
        if type(self.avoidance_skill) is not Skill or self.avoidance_skill not in (Skill.ATHLETICS, Skill.ENDURANCE):
            raise ValueError('Petty Hazard currently supports Athletics or Endurance avoidance')
        if type(self.failure_conditions) is not tuple:
            raise TypeError('Petty Hazard requires immutable failure Conditions')
        if (type(self.triggers) is not tuple or any(type(trigger) is not PettyHazardTrigger for trigger in self.triggers)
                or len(set(self.triggers)) != len(self.triggers)):
            raise ValueError('Petty Hazard requires distinct typed exposure triggers')
        if self.profile_defeat_disposition is not None and (
                type(self.profile_defeat_disposition) is not NpcDefeatDisposition
                or self.profile_defeat_disposition not in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT)):
            raise TypeError('Petty Hazard defeat requires a confirmed fatal or nonfatal GM outcome')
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
            raise ValueError('Petty duration requires a GM-approved nonnegative CV increase')
        if self.caster_turns is not None and (type(self.caster_turns) is not int or self.caster_turns < 1):
            raise ValueError('Petty duration requires a positive number of future caster turns or Battle')
        if (type(self.accessible_actor_ids) is not tuple
                or any(type(actor) is not str or not actor.strip() for actor in self.accessible_actor_ids)
                or len(set(self.accessible_actor_ids)) != len(self.accessible_actor_ids)):
            raise ValueError('Petty dispelling access requires distinct actual actors')

    @property
    def spell_duration(self):
        return SpellDuration.BATTLE if self.caster_turns is None else SpellDuration.OTHER


@dataclass(frozen=True, slots=True)
class PcPettySpell:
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

    def __post_init__(self):
        from towr.domain.pc_magic_source_models import MAGIC_LORE_IDS
        if any(type(value) is not str or not value.strip() for value in
                (self.id, self.actor_id, self.gm_confirmation_id, self.target_id, self.description)):
            raise ValueError('a Petty spell requires its exact GM-approved effect, caster and subject')
        if type(self.lore_id) is not str or self.lore_id not in MAGIC_LORE_IDS:
            raise ValueError('a Petty spell requires its actual supported Magic Lore')
        if type(self.effect) is not PettyEffect or any(type(value) is not bool for value in (
                self.extraordinary, self.arcane_paraphernalia, self.serious_condition, self.fire)):
            raise TypeError('a Petty spell requires its typed effect and difficulty facts')
        if self.fire and self.effect is not PettyEffect.DAMAGE:
            raise ValueError('Petty fire classification requires direct numeric Damage')
        if type(self.range) is not SpellRange or self.range not in (
                SpellRange.CLOSE, SpellRange.SHORT, SpellRange.MEDIUM, SpellRange.LONG):
            raise ValueError('a Petty spell requires its actual bounded Range')
        if self.range is SpellRange.SHORT and self.effect is not PettyEffect.NARRATIVE:
            raise ValueError('a harmful Petty spell uses Close, Medium or Long Range')
        if self.effect is PettyEffect.CONDITION:
            if type(self.condition) is not Condition or self.condition is Condition.STAGGERED:
                raise ValueError('a Petty condition requires its actual Condition and dedicated Stagger path')
        elif self.condition is not None or self.serious_condition:
            raise ValueError('only a condition effect can declare Condition difficulty')
        if self.effect is PettyEffect.HAZARD:
            if type(self.hazard) is not PettyHazard:
                raise ValueError('a Hazard spell requires its exact GM-approved exposure')
        elif self.hazard is not None:
            raise ValueError('only a Hazard spell can define its exposure')
        if (type(self.extra_zones) is not tuple or any(type(zone) is not int for zone in self.extra_zones)
                or len(set(self.extra_zones)) != len(self.extra_zones)):
            raise ValueError('spell area requires distinct actual additional Zones')
        if self.duration is not None:
            if type(self.duration) is not PettyDuration or self.effect not in (
                    PettyEffect.HAZARD,PettyEffect.CONDITION,PettyEffect.NARRATIVE):
                raise ValueError('extended Petty duration requires a Hazard, persistent Condition or narrative effect')
        if self.hazard is not None and bool(self.hazard.triggers) != (self.duration is not None):
            raise ValueError('a lasting Petty Hazard requires its explicit triggers')
        if self.area_targets is not None and (type(self.area_targets) is not PettyAreaTargets
                or not self.area_effect or self.effect is PettyEffect.NARRATIVE):
            raise ValueError('Petty area targets require a harmful area spell and an exact selection')
        direct_area_harm = bool(self.extra_zones) and self.effect in (PettyEffect.DAMAGE, PettyEffect.STAGGER)
        if direct_area_harm and self.profile_defeat_disposition not in (
                NpcDefeatDisposition.KILLED, NpcDefeatDisposition.KNOCKED_OUT):
            raise ValueError('direct Petty area harm requires a GM-approved profile defeat outcome')
        if self.profile_defeat_disposition is not None and (not direct_area_harm
                or type(self.profile_defeat_disposition) is not NpcDefeatDisposition):
            raise TypeError('Petty area harm requires its exact typed profile defeat outcome')
        if (self.extra_zones and self.hazard is not None and self.hazard.profile_defeat_disposition is None
                and (self.hazard.inflicts_wound or Condition.STAGGERED in self.hazard.failure_conditions)):
            raise ValueError('Petty area Hazard harm requires a GM-approved profile defeat outcome')

    @property
    def casting_definition(self):
        cv = 2 + {SpellRange.MEDIUM: 1, SpellRange.LONG: 2}.get(self.range, 0)
        if self.effect is PettyEffect.STAGGER:
            cv += 1
        if self.effect is PettyEffect.CONDITION:
            cv += 2 if self.serious_condition else 1
        if self.effect is PettyEffect.HAZARD:
            cv += 2
        cv += 3 * len(self.extra_zones)
        if self.duration is not None:
            cv += self.duration.additional_cv
        if self.extraordinary:
            cv *= 2
        return FormalSpellDefinition(PETTY_SPELL_RULE_ID + ':' + self.id, self.lore_id, cv,
            SpellTargetKind.ZONE if self.area_effect else SpellTargetKind.CREATURE,
            self.range, SpellDuration.INSTANT if self.duration is None else self.duration.spell_duration)

    @property
    def area_effect(self):
        return bool(self.extra_zones) or self.standing_hazard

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
    caster_side = pc_actor_side(state, spell.actor_id)
    positions = {row.entity_id: row.zone_id for row in state.battlefield.spatial.placements}
    return tuple(actor for actor in pc_active_actor_ids(state)
        if positions.get(actor) in zones and spell.affects_side(caster_side, pc_actor_side(state, actor)))


def actor_petty_spells(state, actor):
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.touched_by_winds_models import touched_magic_lore
    battlefield = state.source.battlefield
    if battlefield is None or not battlefield.petty_spells:
        return ()
    lore = touched_magic_lore(actor_acquired_talents(state, actor))
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard = actor_wizard(state, actor)
    learned_lores = () if wizard is None else wizard.lores
    equipped = wizard is not None and wizard.arcane_paraphernalia
    return tuple(row for row in battlefield.petty_spells if row.actor_id == actor
        and (row.lore_id == lore or row.lore_id in learned_lores) and (row.arcane_paraphernalia or equipped))


def casting_spells(state, actor, *, preparable=False):
    from towr.domain.pc_grimoire_models import grimoire_available_spells
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard = actor_wizard(state, actor)
    formal = grimoire_available_spells(state, actor, preparable=preparable) if (
        wizard is not None and wizard.arcane_paraphernalia) else ()
    return (*formal, *actor_petty_spells(state, actor))


def selected_petty_lore(state, actor):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
    from towr.domain.pc_magic_actor_models import actor_magic_hand, actor_magic_state, actor_wizard
    from towr.domain.pc_magic_models import spell_choice
    from towr.domain.condition_models import Condition
    spells = actor_petty_spells(state,actor)
    if not spells or actor_wizard(state,actor) is not None or actor_magic_hand(state,actor) is None:
        return None
    if actor_bound_to_chivalric_combat(state,actor) or any(pc_actor_injury(state,actor).conditions.has(condition)
            for condition in (Condition.BROKEN, Condition.DEFENCELESS)):
        return None
    lore = actor_magic_state(state,actor).casting_lore_id or spells[0].lore_id
    return lore if any(spell_choice(state,actor,1,lore_id=lore,only_spell=spell)[0] is not None
        for spell in spells) else None
