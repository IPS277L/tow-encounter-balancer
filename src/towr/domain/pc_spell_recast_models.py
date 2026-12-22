"""Spell Recast uses actual releases from this battle (PG1.4 VIII159)."""
from dataclasses import dataclass, field, replace
from enum import Enum

from towr.domain.magic_models import SpellCastExecutionResult, SpellTargetKind
from towr.domain.pc_bilocation_models import BilocationBody, bilocation_declaration
from towr.domain.miscast_effect_models import MiscastRecentSpellOption, MiscastSpellRecastRequest, MiscastSpellRecastResult
from towr.domain.ongoing_spell_lifetime_models import MiscastSpellLifetimeSource, OngoingSpellLifetimeOrigin
from towr.domain.pc_improvised_spell_models import PcImprovisedSpell
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition


@dataclass(frozen=True, slots=True)
class PcRecastRecipientBody:
    actor_id: str
    body: BilocationBody

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip() or type(self.body) is not BilocationBody:
            raise TypeError('Spell Recast recipient requires an actual actor and physical body')


@dataclass(frozen=True, slots=True)
class PcMiscastRecastTarget:
    caster_id: str
    spell: str
    gm_confirmation_id: str
    target_ids: tuple[str, ...] = ()
    zones: tuple[int, ...] = ()
    round_number: int | None = None
    recipient_bodies: tuple[PcRecastRecipientBody, ...] = field(default=(), kw_only=True)

    def __post_init__(self):
        if any(type(value) is not str or not value.strip()
                for value in (self.caster_id, self.spell, self.gm_confirmation_id)):
            raise ValueError('Spell Recast requires an identified caster, spell and GM confirmation')
        if (type(self.target_ids) is not tuple
                or any(type(value) is not str or not value.strip() for value in self.target_ids)
                or len(set(self.target_ids)) != len(self.target_ids)):
            raise ValueError('Spell Recast requires distinct confirmed target IDs')
        if (type(self.zones) is not tuple or any(type(zone) is not int for zone in self.zones)
                or len(self.zones) > 1):
            raise ValueError('Spell Recast at Potency 1 can select only one ground Zone')
        if not self.target_ids and not self.zones:
            raise ValueError('Spell Recast requires an actual target or Zone')
        if self.round_number is not None and (type(self.round_number) is not int or self.round_number < 1):
            raise ValueError('Spell Recast round must be positive')
        if type(self.recipient_bodies) is not tuple or any(type(row) is not PcRecastRecipientBody
                for row in self.recipient_bodies):
            raise TypeError('Spell Recast requires immutable physical recipient declarations')
        for row in self.recipient_bodies:
            replace(row)
        actors = tuple(row.actor_id for row in self.recipient_bodies)
        if len(set(actors)) != len(actors) or not set(actors) <= set(self.target_ids):
            raise ValueError('Spell Recast body must identify one of the distinct named targets')


def _named_creature_targets(spell, definition):
    return (type(spell) is PcImprovisedSpell or definition.target_kind in (SpellTargetKind.CREATURE, SpellTargetKind.SELF)
        or spell in (PcSpellId.OAKEN_SHIELD, PcSpellId.FLEETFOOT, PcSpellId.RALLY, PcSpellId.FIRE_BREATH,
            PcSpellId.SPONTANEOUS_COMBUSTION))


def validate_spell_recast_scene(spec, last_zone):
    rows = spec.miscast_recast_targets
    if type(rows) is not tuple or any(type(row) is not PcMiscastRecastTarget for row in rows):
        raise TypeError('Spell Recast requires immutable GM declarations')
    spells = {spell.value for spell in PcSpellId}
    improvised = {(row.actor_id, row.id) for row in spec.improvised_spells}
    seen = set()
    for row in rows:
        replace(row)
        key = (row.caster_id, row.spell, row.round_number)
        if key in seen:
            raise ValueError('Spell Recast requires one declaration per caster, spell and round')
        if row.spell not in spells and (row.caster_id, row.spell) not in improvised:
            raise ValueError('Spell Recast requires a known spell or the caster’s declared improvised spell')
        if row.recipient_bodies:
            spell = (PcSpellId(row.spell) if row.spell in spells else next(spell for spell in spec.improvised_spells
                if (spell.actor_id,spell.id) == (row.caster_id,row.spell)))
            if not _named_creature_targets(spell,pc_spell_definition(spell)) or any(
                    bilocation_declaration(spec,body.actor_id) is None for body in row.recipient_bodies):
                raise ValueError('Spell Recast body requires a named possible Bilocation recipient')
        if any(zone < -3 or zone > last_zone for zone in row.zones):
            raise ValueError('Spell Recast requires an actual ground Zone')
        seen.add(key)


def validate_spell_recast_rounds(scene, max_rounds):
    if scene is not None and any(row.round_number is not None and row.round_number > max_rounds
            for row in scene.miscast_recast_targets):
        raise ValueError('Spell Recast declarations must refer to a round in this battle')


@dataclass(frozen=True, slots=True)
class PcRecastSpellRelease:
    source: MiscastSpellLifetimeSource
    spell_id: PcSpellId | PcImprovisedSpell
    targets: SpellCastExecutionResult
    ongoing_origin: OngoingSpellLifetimeOrigin | None = None
    wind_zones: tuple[str, ...] = ()

    def __post_init__(self):
        if type(self.source) is not MiscastSpellLifetimeSource or type(self.spell_id) not in (
                PcSpellId, PcImprovisedSpell) or type(self.targets) is not SpellCastExecutionResult:
            raise TypeError('a repeat release requires the actual application, spell and target result')
        application = self.source.application
        if (self.targets.source_cast_id, self.targets.caster_id, self.targets.spell_rule_id) != (
                application.resolution_id, application.caster_id, application.spell_rule_id):
            raise ValueError('repeat target result lost its actual application')
        if self.ongoing_origin is not None and (self.ongoing_origin.casting_action != self.source
                or self.ongoing_origin.instance.execution != self.targets):
            raise ValueError('repeat lifetime changed its actual spell release')

    @property
    def actor_id(self):
        return self.source.application.caster_id

    @property
    def source_id(self):
        return self.source.application.resolution_id


class RecastFailure(str, Enum):
    NO_RELEASES = 'no_releases'
    NO_DECLARATION = 'no_declaration'
    TARGET_UNAVAILABLE = 'target_unavailable'


@dataclass(frozen=True, slots=True)
class PcSpellRecast:
    selection: MiscastSpellRecastResult | None
    declaration: PcMiscastRecastTarget | None = None
    release: PcRecastSpellRelease | None = None
    failure: RecastFailure | None = None

    def __post_init__(self):
        if self.selection is None:
            if self.declaration is not None or self.release is not None or self.failure is not RecastFailure.NO_RELEASES:
                raise ValueError('empty repeat history has no selection, declaration or release')
        elif self.declaration is None:
            if self.release is not None or self.failure is not RecastFailure.NO_DECLARATION:
                raise ValueError('a repeat without a GM declaration cannot release')
        elif self.release is None:
            if self.failure is not RecastFailure.TARGET_UNAVAILABLE:
                raise ValueError('a declined repeat must record its unavailable target')
        elif self.failure is not None or self.release.source.application != self.selection.recast_request:
            raise ValueError('a successful repeat must keep the actual selected source')


def _target_declaration(state, actor, spell):
    scene = state.source.battlefield
    if scene is None:
        return None
    identifier = spell.id if type(spell) is PcImprovisedSpell else spell.value
    current = state.round_state.round_number
    matches = tuple(row for row in scene.miscast_recast_targets
        if row.caster_id == actor and row.spell == identifier and row.round_number in (None, current))
    return max(matches, key=lambda row: row.round_number is not None, default=None)


def _declared_spell_plan(state, declaration, spell, definition):
    from towr.domain.pc_bilocation_combat import declared_bilocation_placement
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_magic_models import SpellChoice, spell_plan

    from towr.domain.pc_magic_source_models import ENVIRONMENT_SPELLS

    named_targets = declaration.target_ids
    targets = named_targets
    if _named_creature_targets(spell,definition):
        bodies = {row.actor_id:row.body for row in declaration.recipient_bodies}
        physical = []
        for target in targets:
            if target == declaration.caster_id and target not in bodies and (
                    definition.target_kind is SpellTargetKind.SELF or spell is PcSpellId.OAKEN_SHIELD):
                physical.append(target)
                continue
            placement = declared_bilocation_placement(state,target,bodies.get(target))
            if placement is None:
                return SpellChoice()
            physical.append(placement)
        targets = tuple(physical)
    zones = tuple(ground_zone_id(state, zone) for zone in declaration.zones)
    zone_spells = (PcSpellId.PLAGUE_OF_RUST, PcSpellId.PIT_OF_DESPAIR, PcSpellId.THE_DWELLERS_BELOW,
        PcSpellId.WIND_BLAST, PcSpellId.SUMMON_EARTH_SPIRIT, PcSpellId.SHIMMERING_BEAST,PcSpellId.SHIMMERING_TWIN,
        PcSpellId.NPC_THE_DWELLERS_BELOW,PcSpellId.DJAFS_INCANTATION_OF_CURSED_BLADES,PcSpellId.GAZE_OF_GORK,PcSpellId.MANTLE_OF_GHOROK,PcSpellId.VILETIDE,PcSpellId.FOETID_WHIRLPOOL,
        PcSpellId.CURSE_OF_COWARDLY_FLIGHT, *ENVIRONMENT_SPELLS)
    if spell in zone_spells:
        if not zones or (bool(targets) != (spell is PcSpellId.PLAGUE_OF_RUST)):
            return SpellChoice()
    elif zones or not targets:
        return SpellChoice()
    if type(spell) is PcImprovisedSpell:
        if len(targets) != 1:
            return SpellChoice()
        spell = replace(spell, target_id=targets[0])
    elif spell is PcSpellId.FIREBALL and len(targets) != 1:
        return SpellChoice()
    elif spell in (PcSpellId.FRIENDLY_FACE,PcSpellId.GLAMOUR):
        from towr.domain.pc_social_illusion_models import social_illusion_declaration, social_illusion_target_placement
        fact = social_illusion_declaration(state.source.battlefield,spell,declaration.caster_id)
        if fact is None or named_targets != (fact.target_id,):
            return SpellChoice()
        placement = social_illusion_target_placement(state,spell,declaration.caster_id)
        if targets != (placement,):
            return SpellChoice()
        targets = (placement,)
    elif spell is PcSpellId.MORRS_APPARITION:
        from towr.domain.pc_apparition_models import apparition_target_placement
        if state.source.battlefield is None:
            return SpellChoice()
        fact = next((row for row in state.source.battlefield.apparitions if row.caster_id == declaration.caster_id),None)
        if fact is None or named_targets != (fact.target_id,):
            return SpellChoice()
        placement = apparition_target_placement(state,declaration.caster_id)
        if targets != (placement,):
            return SpellChoice()
        targets = (placement,)
    priority = zones if spell in (PcSpellId.SUMMON_EARTH_SPIRIT,PcSpellId.SHIMMERING_BEAST,PcSpellId.SHIMMERING_TWIN,
        PcSpellId.NPC_THE_DWELLERS_BELOW,PcSpellId.GAZE_OF_GORK,PcSpellId.MANTLE_OF_GHOROK,PcSpellId.VILETIDE,PcSpellId.FOETID_WHIRLPOOL,*ENVIRONMENT_SPELLS) else targets
    choice = spell_plan(state, declaration.caster_id, 1, only_spell=spell,
        lore_id=definition.lore_id, target_priority=priority, wind_zones=zones,
        zone_id=zones[0] if zones else None, recast=True)
    if choice.spell is None or any(target not in choice.targets for target in targets):
        return SpellChoice()
    return choice


def build_spell_recast(state, task, rng):
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_bilocation_combat import bilocation_body_view
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_magic_models import PcMiscastRollProof, resolve_native_spell_release, spell_release_lifetime
    from towr.domain.pc_spatial_illusion_models import spatial_illusion_definition
    from towr.rules.miscast_effect_resolution import resolve_spell_recast

    roll = state.magic_pending.miscast_roll
    # Freeze the candidate window at this roll for both Bilocation bodies.
    history = state.history
    cutoff = next(index for index in range(len(history) - 1, -1, -1)
        if type(history[index]) is PcMiscastRollProof and history[index].result.request_id == roll.request_id)
    candidates = tuple(cast for cast in completed_casting_proofs(state.history[:cutoff])
        if cast.actor_id == task.target_id and cast.targets is not None)
    if not candidates:
        return PcSpellRecast(None, failure=RecastFailure.NO_RELEASES)
    options = tuple(MiscastRecentSpellOption(row.source_id, row.targets.spell_rule_id) for row in candidates)
    selection = resolve_spell_recast(MiscastSpellRecastRequest(task.id,
        replace(roll.effect_request, target_id=task.target_id), roll.state, options), rng)
    spell = candidates[selection.selected_index].spell_id
    declaration = _target_declaration(state, task.target_id, spell)
    if declaration is None:
        return PcSpellRecast(selection, failure=RecastFailure.NO_DECLARATION)
    if task.target_id not in pc_active_actor_ids(state):
        return PcSpellRecast(selection, declaration, failure=RecastFailure.TARGET_UNAVAILABLE)
    view = state if task.bilocation_target is None else bilocation_body_view(state, task.bilocation_target)
    definition = spatial_illusion_definition(view, task.target_id, spell)
    choice = _declared_spell_plan(view, declaration, spell, definition)
    if choice.spell is None:
        return PcSpellRecast(selection, declaration, failure=RecastFailure.TARGET_UNAVAILABLE)
    application = MiscastSpellLifetimeSource(selection.recast_request, state.round_state)
    source = application.spell_source(definition)
    preflight, targets = resolve_native_spell_release(view, source.resolution_id, source, definition, choice)
    ongoing = spell_release_lifetime(state, choice.spell, preflight, targets, application, state.round_state)
    return PcSpellRecast(selection, declaration,
        PcRecastSpellRelease(application, choice.spell, targets, ongoing, choice.wind_zones))


def project_spell_recast(state, proof):
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_magic_models import spell_release_tasks
    from towr.domain.pc_smash_models import smash_holder_test
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_ongoing_spell_models import refresh_ongoing_npc_resilience

    pending = state.magic_pending
    release = proof.result.release
    tail = pending.tasks[1:]
    if release is None:
        return {'magic_pending': replace(pending, tasks=tail)}
    tasks = spell_release_tasks(release, state)
    if release.spell_id is PcSpellId.SMASH:
        tasks = tuple(replace(task, kind=PcMagicTaskKind.RECAST_SMASH_RESISTANCE)
            if smash_holder_test(state, task.target_id, task.id) is not None else task for task in tasks)
    updates = {'magic_pending': replace(pending, tasks=(*tasks, *tail), active_release_id=release.source_id)}
    if release.spell_id is PcSpellId.OAKEN_SHIELD:
        updates.update(refresh_ongoing_npc_resilience(MorrPhysicalView(state, updates), (*state.history, proof)))
    return updates
