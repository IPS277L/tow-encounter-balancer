"""Body-specific geometry and Casting with one shared Miscast Pool (PG1.4 VIII168)."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.condition_models import ConditionState
from towr.domain.bilocation_impact_models import BILOCATION_RULE_ID
from towr.domain.faith_undead_prayer_models import PortalSide
from towr.domain.magic_models import (
    FormalSpellDefinition, IdentifiedSpellTarget, SpellCastRequest, SpellDuration,
    SpellEffectApplicationRequest, SpellRange, SpellTargetKind, SpellTargetPreflightRequest,
    WizardMagicState,
)
from towr.domain.spatial_models import SpatialEntityPlacement, ZoneGraph

if TYPE_CHECKING:
    from towr.domain.pc_battlefield_models import PcBattlefieldState


BILOCATION_DEFINITION = FormalSpellDefinition(
    BILOCATION_RULE_ID, 'illusion', 5,
    SpellTargetKind.SELF, SpellRange.CLOSE, SpellDuration.BATTLE,
)


class BilocationBody(str, Enum):
    FIRST = 'first'
    SECOND = 'second'

    @property
    def other(self) -> BilocationBody:
        return BilocationBody.SECOND if self is BilocationBody.FIRST else BilocationBody.FIRST


class InitialSpellBody(str, Enum):
    FIRST = 'first'
    SECOND = 'second'
    BOTH = 'both'


@dataclass(frozen=True, slots=True)
class PcInitialSpellBody:
    actor_id: str
    body: InitialSpellBody

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip() or type(self.body) is not InitialSpellBody:
            raise TypeError('initial spell body requires an actual recipient and typed body')


@dataclass(frozen=True, slots=True)
class PcBilocationTurn:
    round_number: int
    physical_body: BilocationBody

    def __post_init__(self) -> None:
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Bilocation requires an actual positive round')
        if type(self.physical_body) is not BilocationBody:
            raise TypeError('Bilocation requires an exact body for physical interaction')


@dataclass(frozen=True, slots=True)
class PcBilocationPortalSide:
    boundary_id: str
    side: PortalSide

    def __post_init__(self) -> None:
        if type(self.boundary_id) is not str or not self.boundary_id.strip() or type(self.side) is not PortalSide:
            raise TypeError('Bilocation Portal side requires its actual boundary and physical side')


@dataclass(frozen=True, slots=True)
class PcBilocation:
    caster_id: str
    second_zone_id: str
    gm_confirmation_id: str
    turns: tuple[PcBilocationTurn, ...]
    second_portal_sides: tuple[PcBilocationPortalSide, ...] = ()

    def __post_init__(self) -> None:
        if any(type(value) is not str or not value.strip()
                for value in (self.caster_id, self.second_zone_id, self.gm_confirmation_id)):
            raise ValueError('Bilocation requires the actual caster, Zone and GM declaration')
        if type(self.turns) is not tuple or any(type(turn) is not PcBilocationTurn for turn in self.turns):
            raise TypeError('Bilocation requires an immutable schedule of declared bodies')
        for turn in self.turns:
            replace(turn)
        rounds = tuple(turn.round_number for turn in self.turns)
        if rounds != tuple(sorted(set(rounds))):
            raise ValueError('Bilocation requires at most one declared body per round, in order')
        if type(self.second_portal_sides) is not tuple or any(
                type(side) is not PcBilocationPortalSide for side in self.second_portal_sides):
            raise TypeError('Bilocation Portal sides require immutable typed facts')
        for side in self.second_portal_sides:
            replace(side)
        if len({side.boundary_id for side in self.second_portal_sides}) != len(self.second_portal_sides):
            raise ValueError('Bilocation declares at most one appearance side for a boundary')

    def physical_body_for(self, round_number: int) -> BilocationBody | None:
        if type(round_number) is not int or round_number < 1:
            raise ValueError('Bilocation requires an actual positive round')
        return next((turn.physical_body for turn in self.turns if turn.round_number == round_number), None)

    def second_placement(self, graph: ZoneGraph, first: SpatialEntityPlacement, second_id: str) -> SpatialEntityPlacement:
        """Check the GM-declared emergence point at the moment of casting."""
        if type(first) is not SpatialEntityPlacement or first.entity_id != self.caster_id:
            raise ValueError('Bilocation needs the actual caster placement')
        if type(graph) is not ZoneGraph or not graph.contains(first.zone_id):
            raise ValueError('Bilocation needs the actual battlefield')
        zone = self.second_zone_id
        if (not graph.contains(zone)
                or (zone != first.zone_id and not graph.are_adjacent(first.zone_id, zone))):
            raise ValueError('Bilocation appearance must be within declared Close reach')
        if type(second_id) is not str or not second_id.strip() or second_id == self.caster_id:
            raise ValueError('Bilocation requires a distinct second body ID')
        return SpatialEntityPlacement(second_id, first.side_id, zone)


def bilocation_declaration(scene, actor):
    return None if scene is None else next((row for row in scene.bilocations if row.caster_id == actor), None)


def validate_initial_body(scenario, actor, body):
    """Check bound effects, allowing the temporary unbound seed-building source."""
    from towr.domain.pc_magic_source_models import PcSpellId
    active = any(row.spell_id is PcSpellId.BILOCATION and row.instance.caster_id == actor
        and row.instance.execution.follow_ups for row in scenario.ongoing_spells)
    if active and body is None:
        raise ValueError('initial effect on a bilocated caster requires a physical body source')
    if body is not None and (bilocation_declaration(scenario.battlefield,actor) is None
            or scenario.ongoing_spells and not active):
        raise ValueError('initial physical body source requires active Bilocation')


def validate_initial_body_sources(scene, active_casters):
    """At the public/admission boundary all initial spells must be bound."""
    if scene is None:
        return
    for fact in (*scene.initial_pit_burials,*scene.initial_burning_actors,*scene.initial_ageing):
        if (fact.actor_id in active_casters) != (fact.body is not None):
            raise ValueError('initial effect requires its actual physical body source')


def validate_bound_initial_bodies(scenario):
    from towr.domain.pc_magic_source_models import PcSpellId
    active = {row.instance.caster_id
        for row in scenario.ongoing_spells if row.spell_id is PcSpellId.BILOCATION
        and row.instance.execution.follow_ups}
    validate_initial_body_sources(scenario.battlefield,active)
    from towr.domain.pc_apparition_models import validate_apparition_body_sources
    validate_apparition_body_sources(scenario.battlefield,{row.instance.caster_id
        for row in scenario.ongoing_spells if row.spell_id is PcSpellId.MORRS_APPARITION},active)
    from towr.domain.pc_social_illusion_models import validate_social_illusion_body_sources
    validate_social_illusion_body_sources(scenario.battlefield,
        {(row.spell_id,row.instance.caster_id) for row in scenario.ongoing_spells},active)


def validate_bilocation_scene(scene, arena_id, actor_ids, max_rounds):
    if scene is None or not scene.bilocations:
        return
    from towr.domain.pc_battlefield_models import _INITIAL_ZONE_OFFSETS

    offset = _INITIAL_ZONE_OFFSETS[scene.initial_range]
    zone_ids = {f'{arena_id}:zone:{index}' for index in range(-3, offset + 4)}
    if scene.airspace is not None:
        zone_ids.update(f'{arena_id}:air:{index}' for index in range(-3, offset + 4))
    portal_scene = None if scene.faith_context is None else scene.faith_context.portal_scene
    boundaries = {offer.shape.boundary_id for offer in portal_scene.boundaries} if portal_scene is not None else set()
    for row in scene.bilocations:
        if row.caster_id not in actor_ids or row.second_zone_id not in zone_ids:
            raise ValueError('Bilocation requires an actual caster and a Zone from this encounter')
        if tuple(turn.round_number for turn in row.turns) != tuple(range(1, max_rounds + 1)):
            raise ValueError('Bilocation needs an explicit physical body for every possible combat round')
        if any(side.boundary_id not in boundaries for side in row.second_portal_sides):
            raise ValueError('Bilocation Portal side requires an actual scene boundary')


@dataclass(frozen=True, slots=True)
class PcBilocationCasting:
    """Keep the per-body progress apart from the wizard's shared dice.

    Existing Casting and Miscast rules receive a WizardMagicState view for
    the acting body. Committing their result updates that body's progress
    and the shared dice, leaving the other body's progress intact.
    """

    miscast_dice: int
    first: WizardMagicState = field(default_factory=WizardMagicState)
    second: WizardMagicState = field(default_factory=WizardMagicState)

    def __post_init__(self) -> None:
        WizardMagicState(miscast_dice=self.miscast_dice)
        for progress in (self.first, self.second):
            if type(progress) is not WizardMagicState:
                raise TypeError('Bilocation requires exact Casting progress for each body')
            replace(progress)
            if progress.miscast_dice:
                raise ValueError('Bilocation stores Miscast dice once, on the wizard')

    @classmethod
    def start(cls, wizard: WizardMagicState) -> PcBilocationCasting:
        if type(wizard) is not WizardMagicState:
            raise TypeError('Bilocation requires the actual wizard magic state')
        replace(wizard)
        return cls(wizard.miscast_dice, first=replace(wizard, miscast_dice=0))

    def for_body(self, body: BilocationBody) -> WizardMagicState:
        if type(body) is not BilocationBody:
            raise TypeError('Casting needs the exact Bilocation body')
        progress = self.first if body is BilocationBody.FIRST else self.second
        return replace(progress, miscast_dice=self.miscast_dice)

    def with_body_result(self, body: BilocationBody, magic: WizardMagicState) -> PcBilocationCasting:
        if type(body) is not BilocationBody or type(magic) is not WizardMagicState:
            raise TypeError('Casting result requires its exact Bilocation body and magic state')
        progress = replace(magic, miscast_dice=0)
        return replace(self, miscast_dice=magic.miscast_dice, **{body.value: progress})

    def surviving_magic(self, revealed: BilocationBody) -> WizardMagicState:
        if type(revealed) is not BilocationBody:
            raise TypeError('Bilocation reveal needs the exact affected body')
        return self.for_body(revealed.other)


@dataclass(frozen=True, slots=True)
class PcBilocationBodyState:
    placement: SpatialEntityPlacement
    conditions: ConditionState

    def __post_init__(self) -> None:
        if type(self.placement) is not SpatialEntityPlacement or type(self.conditions) is not ConditionState:
            raise TypeError('Bilocation needs the actual body position and Conditions')
        replace(self.placement)
        replace(self.conditions)


@dataclass(frozen=True, slots=True)
class PcBilocationSurvivor:
    body: PcBilocationBodyState
    magic: WizardMagicState

    def __post_init__(self) -> None:
        if type(self.body) is not PcBilocationBodyState or type(self.magic) is not WizardMagicState:
            raise TypeError('Bilocation survivor needs its actual body and Casting state')
        replace(self.body)
        replace(self.magic)


@dataclass(frozen=True, slots=True)
class PcBilocationBodies:
    source: PcBilocation
    effect: SpellEffectApplicationRequest
    first: PcBilocationBodyState
    second: PcBilocationBodyState
    casting: PcBilocationCasting

    def __post_init__(self) -> None:
        if (type(self.source) is not PcBilocation or type(self.effect) is not SpellEffectApplicationRequest
                or type(self.first) is not PcBilocationBodyState
                or type(self.second) is not PcBilocationBodyState or type(self.casting) is not PcBilocationCasting):
            raise TypeError('Bilocation needs an exact declaration, spell effect, two bodies and their Casting')
        for row in (self.source, self.effect, self.first, self.second, self.casting):
            replace(row)
        caster = self.source.caster_id
        if (self.effect.spell_rule_id != BILOCATION_DEFINITION.rule_id
                or self.effect.lore_id != BILOCATION_DEFINITION.lore_id
                or self.effect.caster_id != caster or self.effect.target_id != caster):
            raise ValueError('Bilocation bodies require the actual self-targeted Bilocation effect')
        first, second = self.first.placement, self.second.placement
        if first.entity_id != caster or second.entity_id == first.entity_id:
            raise ValueError('Bilocation must keep the actual caster and distinct body IDs')
        if first.side_id != second.side_id:
            raise ValueError('both Bilocation bodies must retain the actual caster side')

    def survive(self, revealed: BilocationBody) -> PcBilocationSurvivor:
        magic = self.casting.surviving_magic(revealed)
        body = self.second if revealed is BilocationBody.FIRST else self.first
        placement = replace(body.placement, entity_id=self.source.caster_id)
        return PcBilocationSurvivor(replace(body, placement=placement), magic)

    def reveal(
        self, field: PcBattlefieldState, struck_id: str,
    ) -> tuple[PcBattlefieldState, PcBilocationSurvivor]:
        """Resolve a committed Wound or death against the exact affected body."""
        first = self.first.placement
        second = self.second.placement
        if (field.spatial.placement_for(first.entity_id) != first
                or field.spatial.placement_for(second.entity_id) != second):
            raise ValueError('Bilocation reveal needs the actual positions of both bodies')
        if struck_id not in (first.entity_id, second.entity_id):
            raise ValueError('Bilocation reveal must name one of its bodies')
        revealed = BilocationBody.FIRST if struck_id == first.entity_id else BilocationBody.SECOND
        return retain_bilocation_placement(field, first.entity_id, second.entity_id, revealed), self.survive(revealed)


def place_bilocation_body(
    field: PcBattlefieldState, source: PcBilocation, second_id: str,
) -> PcBattlefieldState:
    """Keep initial Close reach without borrowing the caster's other links."""
    from towr.domain.pc_battlefield_models import PcBattlefieldState

    if type(field) is not PcBattlefieldState or type(source) is not PcBilocation:
        raise TypeError('Bilocation requires the actual battlefield and declared source')
    replace(source)
    first = field.spatial.placement_for(source.caster_id)
    second = source.second_placement(field.spatial.graph, first, second_id)
    spatial = replace(field.spatial, placements=(*field.spatial.placements, second))
    return replace(field, spatial=spatial, close_pairs=(*field.close_pairs, (first.entity_id, second.entity_id)))


def start_bilocation(
    field: PcBattlefieldState,
    source: PcBilocation,
    cast: SpellCastRequest,
    conditions: ConditionState,
    magic: WizardMagicState,
) -> tuple[PcBattlefieldState, PcBilocationBodies] | None:
    """Project the bodies from an actual released spell and the caster's state."""
    from towr.rules.spell_cast_execution import resolve_spell_cast_targets
    from towr.rules.spell_target_preflight import resolve_spell_target_preflight

    if type(source) is not PcBilocation or type(cast) is not SpellCastRequest:
        raise TypeError('Bilocation requires the declared source and its released spell')
    if cast.caster_id != source.caster_id:
        raise ValueError('Bilocation requires its actual caster')
    replace(cast)
    caster = source.caster_id
    preflight = resolve_spell_target_preflight(SpellTargetPreflightRequest(
        f'{cast.resolution_id}:preflight', cast, BILOCATION_DEFINITION, caster,
        SpellTargetKind.SELF, True, (IdentifiedSpellTarget(caster),),
    ))
    targets = resolve_spell_cast_targets(preflight.execution_request)
    if not targets.follow_ups:
        return None
    effect, = targets.follow_ups
    return apply_bilocation_effect(field, source, effect, conditions, magic)


def apply_bilocation_effect(
    field: PcBattlefieldState,
    source: PcBilocation,
    effect: SpellEffectApplicationRequest,
    conditions: ConditionState,
    magic: WizardMagicState,
) -> tuple[PcBattlefieldState, PcBilocationBodies]:
    caster = source.caster_id
    second_id = f'{effect.source_cast_id}:bilocation-body'
    after = place_bilocation_body(field, source, second_id)
    first = PcBilocationBodyState(after.spatial.placement_for(caster), conditions)
    second = PcBilocationBodyState(after.spatial.placement_for(second_id), conditions)
    return after, PcBilocationBodies(source, effect, first, second, PcBilocationCasting.start(magic))


def retain_bilocation_placement(
    field: PcBattlefieldState, caster_id: str, second_id: str, revealed: BilocationBody,
) -> PcBattlefieldState:
    """Drop the revealed body and keep the survivor's position and spatial usage."""
    from towr.domain.pc_battlefield_models import PcBattlefieldState

    if type(field) is not PcBattlefieldState or type(revealed) is not BilocationBody:
        raise TypeError('Bilocation reveal requires the actual battlefield and affected body')
    first = field.spatial.placement_for(caster_id)
    second = field.spatial.placement_for(second_id)
    if first.entity_id == second.entity_id or first.side_id != second.side_id:
        raise ValueError('Bilocation reveal requires distinct bodies of one caster side')
    lost = caster_id if revealed is BilocationBody.FIRST else second_id
    survivor = second_id if revealed is BilocationBody.FIRST else caster_id

    def keep_id(actor_id: str) -> str:
        return caster_id if actor_id == survivor else actor_id

    spatial = field.spatial
    placements = tuple(replace(row, entity_id=keep_id(row.entity_id))
        if row.entity_id == survivor else row for row in spatial.placements if row.entity_id != lost)
    spatial = replace(spatial, placements=placements,
        gave_ground_entity_ids=tuple(keep_id(actor) for actor in spatial.gave_ground_entity_ids if actor != lost),
        free_move_used_entity_ids=tuple(keep_id(actor) for actor in spatial.free_move_used_entity_ids if actor != lost),
        difficult_terrain_tested_entity_ids=tuple(keep_id(actor)
            for actor in spatial.difficult_terrain_tested_entity_ids if actor != lost),
    )
    close_pairs = tuple((keep_id(a), keep_id(b)) for a, b in field.close_pairs if lost not in (a, b))
    return replace(field, spatial=spatial, close_pairs=close_pairs,
        dry_water_positions=tuple((keep_id(actor),zone) for actor,zone in field.dry_water_positions if actor!=lost))
