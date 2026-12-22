"""Semantic GM initial spell facts, independent of a particular candidate battle."""
from dataclasses import dataclass, field, replace

from towr.domain.pc_bound_object_source import PcBoundWeaponSeed
from towr.domain.pc_bilocation_models import PcInitialSpellBody

from towr.domain.pc_ongoing_spell_models import (
    INITIAL_SINGLE_ZONE_SPELLS, INITIAL_PHYSICAL_TARGET_SPELLS, PcInitialOngoingSpell, initial_shimmering_beast_definition,
    validate_initial_spell_facts, initial_spell_potency_modifiers,
    validate_initial_social_illusion,
)
from towr.domain.magic_models import SpellTargetKind
from towr.domain.pc_magic_source_models import ENVIRONMENT_SPELLS, PcSpellId, pc_spell_definition
from towr.domain.weapon_inventory_models import weapon_unit_id


BODY_SCOPED_INITIAL_SPELLS = frozenset((
    PcSpellId.OAKEN_SHIELD, PcSpellId.HAMMERHAND, PcSpellId.GLITTERING_ROBE,
    PcSpellId.FLEETFOOT, PcSpellId.RALLY, PcSpellId.FIERY_AEGIS,
    PcSpellId.FACE_OF_DEATH, PcSpellId.VANHELS_DANSE_MACABRE,
    PcSpellId.NPC_VANHELS_DANSE_MACABRE,PcSpellId.DJAFS_INCANTATION_OF_CURSED_BLADES,
))


def validate_initial_spell_bodies(spell, recipient_ids, recipient_bodies):
    """One historical recipient, with an explicit inheritance/physical body fact."""
    if type(recipient_bodies) is not tuple or any(type(row) is not PcInitialSpellBody
            for row in recipient_bodies):
        raise TypeError('initial spell body recipients require immutable typed facts')
    for row in recipient_bodies:
        replace(row)
    if recipient_bodies and spell not in BODY_SCOPED_INITIAL_SPELLS:
        raise ValueError('recipient_bodies requires a body-scoped initial spell')
    actors = tuple(row.actor_id for row in recipient_bodies)
    if len(set(actors)) != len(actors) or not set(actors) <= set(recipient_ids):
        raise ValueError('initial spell body recipients must be distinct actual recipients')


def validate_initial_spell_body_sources(rows, active_casters):
    """Each affected active bilocator needs one declaration; no foreign body facts."""
    for row in rows:
        spell = row.spell_id
        if spell not in BODY_SCOPED_INITIAL_SPELLS:
            continue
        required = set(row.recipient_ids).intersection(active_casters)
        if required != {fact.actor_id for fact in row.recipient_bodies}:
            raise ValueError('initial spell requires its actual physical body recipients')


@dataclass(frozen=True, slots=True)
class PcInitialSpellSeed:
    instance_id: str
    spell: str
    caster_id: str
    potency: int
    recipient_ids: tuple[str, ...]
    gm_confirmation_id: str
    accessible_actor_ids: tuple[str, ...]
    bound_object: PcBoundWeaponSeed | None = field(default=None,kw_only=True)
    remaining_turns: int | None = field(default=None, kw_only=True)
    remaining_days: int | None = field(default=None, kw_only=True)
    cast_zone_id: str | None = field(default=None, kw_only=True)
    weapon_source_item_id: str | None = field(default=None, kw_only=True)
    ammunition_batch_id: str | None = field(default=None, kw_only=True)
    target_zone_ids: tuple[str, ...] = field(default=(), kw_only=True)
    target_item_ids: tuple[str, ...] = field(default=(), kw_only=True)
    recipient_bodies: tuple[PcInitialSpellBody, ...] = field(default=(), kw_only=True)
    ring_cast: bool = field(default=False,kw_only=True)

    def __post_init__(self):
        for identifier in (self.instance_id, self.caster_id, self.gm_confirmation_id):
            if type(identifier) is not str or not identifier.strip():
                raise TypeError('initial spell facts require actual nonempty identifiers')
        if type(self.spell) is not str:
            raise TypeError('initial spell ID must be an exact string')
        if type(self.potency) is not int or self.potency < 1:
            raise ValueError('initial spell Potency must be a positive integer')
        for identifiers in (self.recipient_ids, self.accessible_actor_ids):
            if (type(identifiers) is not tuple
                    or any(type(value) is not str or not value.strip() for value in identifiers)
                    or len(set(identifiers)) != len(identifiers)):
                raise TypeError('initial spell actor facts require distinct ordered identifiers')
        validate_initial_spell_facts(self.definition, self.caster_id, self.recipient_ids,
            self.potency, self.remaining_turns, self.cast_zone_id,
            self.weapon_source_item_id, self.ammunition_batch_id, self.target_zone_ids,
            self.target_item_ids,self.remaining_days)
        validate_initial_spell_bodies(self.spell_id,self.recipient_ids,self.recipient_bodies)
        if type(self.ring_cast) is not bool or self.ring_cast and self.spell_id is not PcSpellId.OAKEN_SHIELD:
            raise ValueError('initial Ring of Taal source belongs to Oaken Shield')
        if self.spell == PcSpellId.FRIENDLY_FACE.value and self.accessible_actor_ids:
            raise ValueError('initial Friendly Face requires actual recognition before Dispelling')
        if self.bound_object is not None:
            if type(self.bound_object) is not PcBoundWeaponSeed:
                raise TypeError('initial bound spell requires its exact GM physical weapon seed')
            replace(self.bound_object)

    @property
    def spell_id(self):
        return PcSpellId(self.spell)

    @property
    def definition(self):
        return pc_spell_definition(self.spell_id)

    def bind(self, scenario) -> PcInitialOngoingSpell:
        """Rebuild canonical cast/preflight/effects for this actual roster and battle.

        The scenario owner authenticates knowledge, sides and the GM access list
        when admitting the resulting row. No past Casting Test is fabricated.
        """
        replace(self)
        from towr.domain.magic_models import (
            SpellCastRequest, SpellTargetPreflightRequest, IdentifiedSpellTarget,
        )
        from towr.domain.ongoing_spell_models import OngoingSpellInstance
        from towr.rules.spell_target_preflight import resolve_spell_target_preflight
        from towr.rules.spell_cast_execution import resolve_spell_cast_targets

        definition = self.definition
        spell = PcSpellId(self.spell)
        if spell is PcSpellId.SHIMMERING_BEAST:
            definition = initial_shimmering_beast_definition(
                scenario.battlefield, scenario.facts.zone_id, self.caster_id, self.cast_zone_id)
        social_fact = validate_initial_social_illusion(spell, scenario.battlefield, self.caster_id, self.recipient_ids)
        item_spell = definition.target_kind is SpellTargetKind.OBJECT and spell not in (
            PcSpellId.FOOLS_GOLD,*INITIAL_PHYSICAL_TARGET_SPELLS)
        if spell is PcSpellId.FOOLS_GOLD:
            subject = social_fact.object_id
            targets = (IdentifiedSpellTarget(subject),)
        elif item_spell:
            subject = self.ammunition_batch_id or weapon_unit_id(self.recipient_ids[0], self.weapon_source_item_id, 0)
            targets = (IdentifiedSpellTarget(subject),)
        elif spell in INITIAL_PHYSICAL_TARGET_SPELLS:
            subject = self.target_item_ids[0]
            targets = tuple(IdentifiedSpellTarget(item) for item in self.target_item_ids)
        elif spell in INITIAL_SINGLE_ZONE_SPELLS:
            subject = self.cast_zone_id
            targets = (IdentifiedSpellTarget(subject),)
        elif self.target_zone_ids:
            subject = self.target_zone_ids[0]
            targets = tuple(IdentifiedSpellTarget(zone) for zone in self.target_zone_ids)
        else:
            subject = (self.recipient_ids[0] if definition.target_kind is SpellTargetKind.CREATURE
                else self.cast_zone_id or self.caster_id)
            targets = tuple(IdentifiedSpellTarget(actor, initial_spell_potency_modifiers(scenario, actor))
                for actor in self.recipient_ids)
        source = SpellCastRequest(self.instance_id + ':cast', self.caster_id,
            definition.rule_id, definition.lore_id, definition.casting_value,
            self.potency, 'RULE-MAGIC-004:cast-or-wait')
        preflight = SpellTargetPreflightRequest(self.instance_id + ':preflight', source,
            definition, subject, definition.target_kind, True, targets)
        execution = resolve_spell_cast_targets(resolve_spell_target_preflight(preflight).execution_request)
        permission=None if self.bound_object is None else self.bound_object.bind(scenario,self.instance_id)
        return PcInitialOngoingSpell(
            OngoingSpellInstance(self.instance_id, scenario.id, preflight, execution,
                bound_object=None if permission is None else permission.object_source.reference),
            self.gm_confirmation_id, self.accessible_actor_ids,bound_object=self.bound_object,
            remaining_turns=self.remaining_turns, remaining_days=self.remaining_days,
            item_recipient_id=self.recipient_ids[0] if item_spell else None,
            weapon_source_item_id=self.weapon_source_item_id, ammunition_batch_id=self.ammunition_batch_id,
            recipient_bodies=self.recipient_bodies,ring_cast=self.ring_cast)

    @classmethod
    def from_initial(cls, row: PcInitialOngoingSpell):
        if type(row) is not PcInitialOngoingSpell:
            raise TypeError('initial spell seed requires its complete canonical source')
        replace(row)
        preflight = row.instance.preflight
        environment = row.spell_id in ENVIRONMENT_SPELLS
        return cls(row.instance.id, row.spell_id.value, row.instance.caster_id,
            preflight.source.base_potency,
            row.recipient_ids,
            row.gm_confirmation_id, row.accessible_actor_ids,bound_object=row.bound_object,
            remaining_turns=row.remaining_turns, remaining_days=row.remaining_days,
            cast_zone_id=preflight.selected_target_id if preflight.definition.target_kind is SpellTargetKind.ZONE
                and not environment else None,
            weapon_source_item_id=row.weapon_source_item_id, ammunition_batch_id=row.ammunition_batch_id,
            target_zone_ids=row.environment_zone_ids,target_item_ids=row.target_item_ids,
            recipient_bodies=row.recipient_bodies,ring_cast=row.ring_cast)


def initial_spell_item_requirements(spell, scene, recipient, weapon_source_item_id, ammunition_batch_id):
    """Resolve the announced stock and legal physical implement for an item spell."""
    from towr.domain.pc_ignite_missiles_models import ammunition_weapon_kinds
    from towr.domain.weapon_catalog import WeaponGroup, WeaponKind, weapon_profile

    if spell is PcSpellId.FLAMING_SWORD:
        return (weapon_source_item_id, frozenset(kind for kind in WeaponKind
            if weapon_profile(kind).physical and weapon_profile(kind).group is WeaponGroup.MELEE))
    if spell is PcSpellId.IGNITE_MISSILES:
        batch = next((row for row in scene.ignite_missiles
            if row.id == ammunition_batch_id and row.recipient_id == recipient),None) if scene else None
        if batch is None:
            raise ValueError('initial Ignite Missiles needs the declared ammunition batch for its recipient')
        return (None, ammunition_weapon_kinds(batch.ammunition))
    return None


def matches_initial_spell_item(items, requirement):
    source_id, kinds = requirement
    return any(item.kind in kinds and (source_id is None or item.id == source_id) for item in items)
