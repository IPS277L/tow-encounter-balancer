"""Confirmed remains shared by combat necromancy and Last Rites."""
from dataclasses import dataclass, replace

from towr.domain.faith_undead_prayer_models import FaithCorpseFact
from towr.domain.pc_raise_dead_models import RaiseDeadBody


@dataclass(frozen=True, slots=True)
class PcNecromancyCorpse:
    corpse_id: str
    zone: int
    gm_confirmation_id: str
    death_confirmation_id: str
    ritual_access_actor_ids: tuple[str, ...]
    dying_actions: tuple[str, ...] = ()
    raising: RaiseDeadBody | None = None

    def __post_init__(self):
        if type(self.zone) is not int:
            raise TypeError('confirmed remains require an exact ground Zone offset')
        self.fact(f'zone:{self.zone}')
        if (type(self.dying_actions) is not tuple
                or any(type(action) is not str or not action.strip() for action in self.dying_actions)):
            raise ValueError('dying actions require an immutable ordered account of observable actions')
        if self.raising is not None:
            if type(self.raising) is not RaiseDeadBody:
                raise TypeError('raising requires exact equipment and order facts')
            replace(self.raising)

    def fact(self, zone_id):
        return FaithCorpseFact(self.corpse_id, zone_id, self.gm_confirmation_id,
            self.death_confirmation_id, self.ritual_access_actor_ids)


def validate_necromancy_corpses(scene, maximum_zone):
    rows = scene.necromancy_corpses
    if type(rows) is not tuple or any(type(row) is not PcNecromancyCorpse for row in rows):
        raise TypeError('necromancy requires immutable confirmed remains')
    for row in rows:
        replace(row)
        if not -3 <= row.zone <= maximum_zone:
            raise ValueError('confirmed remains require an existing ground Zone')
    for attribute in ('corpse_id', 'death_confirmation_id'):
        if len({getattr(row, attribute) for row in rows}) != len(rows):
            raise ValueError('one confirmed corpse per body and death')


def validate_necromancy_corpse_actors(scene, actor_ids):
    if scene is None or not scene.necromancy_corpses:
        return
    actors = set(actor_ids)
    if any(not set(row.ritual_access_actor_ids) <= actors for row in scene.necromancy_corpses):
        raise ValueError('corpse access requires actual declared actors')
    if any(row.raising is not None and (row.raising.order.target_id not in actors | {None}
            or not set(row.raising.close_actor_ids) <= actors)
            for row in scene.necromancy_corpses):
        raise ValueError('the initial Kill and Close declarations require guaranteed participants')
    corpses = {row.corpse_id for row in scene.necromancy_corpses if row.raising is not None}
    for row in scene.raise_dead_orders:
        if row.caster_id not in actors or row.corpse_id not in corpses or row.order.target_id not in actors | {None}:
            raise ValueError('a later order requires a declared skeleton, caster and actual target')
    if any(row.caster_id not in actors for row in scene.raise_dead_corruption):
        raise ValueError('Corruption requires an actual caster')


def declared_corpse_facts(state):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_last_rites_models import _known_actor
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    scene = state.source.battlefield
    if scene is None or not scene.necromancy_corpses:
        return ()
    spatial = state.battlefield.spatial
    placements = {row.entity_id: row.zone_id for row in spatial.placements}
    facts = []
    world = None if scene.faith_context is None else scene.faith_context.world
    census = None if world is None else world.living_census
    if census is not None:
        from towr.domain.pc_prayer_world_models import PcWorldObservationProof
        from towr.domain.faith_world_models import LivingCensus
        census = next((proof.event for proof in reversed(state.history)
            if type(proof) is PcWorldObservationProof and type(proof.event) is LivingCensus), census)
    living = frozenset() if census is None else frozenset(row.id for row in census.individuals)
    for row in scene.necromancy_corpses:
        zone = ground_zone_id(state, row.zone)
        if row.corpse_id in living or _known_actor(state, row.corpse_id) and (placements.get(row.corpse_id) != zone
                or not _confirmed_dead(state, row.corpse_id, pc_actor_injury(state, row.corpse_id))):
            continue
        facts.append(row.fact(zone))
    return tuple(facts)


def available_necromancy_corpses(state, caster):
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_last_rites_models import _known_actor, pc_last_rites_corpse_facts, pc_last_rites_necromancy_permitted
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    if state.battlefield is None:
        return ()
    spatial = state.battlefield.spatial
    placements = {row.entity_id: row.zone_id for row in spatial.placements}
    zone = placements.get(caster)
    return tuple(corpse for corpse in pc_last_rites_corpse_facts(state)
        if caster in corpse.ritual_access_actor_ids and zone is not None
        and (not _known_actor(state, corpse.corpse_id)
            or _confirmed_dead(state, corpse.corpse_id, pc_actor_injury(state, corpse.corpse_id)))
        and (battlefield_range(state.battlefield, caster, corpse.corpse_id) is RangedWeaponRange.CLOSE
            if corpse.corpse_id in placements else zone == corpse.zone_id)
        and pc_last_rites_necromancy_permitted(state, corpse))


def final_act_plan(state, caster, potency, priority, maximum_targets, *, recast=False):
    from towr.domain.pc_magic_models import PcMagicEffectProof, SpellChoice
    from towr.domain.pc_magic_source_models import PcSpellId
    if state.source.battlefield is None:
        return SpellChoice()
    accounts = {row.corpse_id for row in state.source.battlefield.necromancy_corpses if row.dying_actions}
    acted = {proof.result.corpse.corpse_id for proof in state.history
        if type(proof) is PcMagicEffectProof and type(proof.result) is PcFinalActReenactment}
    eligible = tuple(row.corpse_id for row in available_necromancy_corpses(state, caster)
        if row.corpse_id in accounts and (recast or row.corpse_id not in acted))
    if priority is not None:
        eligible = tuple(actor for actor in priority if actor in eligible)
    limit = potency if maximum_targets is None else min(potency, maximum_targets)
    targets = eligible[:limit]
    return SpellChoice(PcSpellId.THE_FINAL_ACT, targets, .5 + .25 * len(targets)) if targets else SpellChoice()


@dataclass(frozen=True, slots=True)
class PcFinalActReenactment:
    caster_id: str
    corpse: FaithCorpseFact
    dying_actions: tuple[str, ...]


def final_act_reenactment(state, task):
    caster = state.magic_pending.caster_id
    corpse = next((row for row in available_necromancy_corpses(state, caster)
        if row.corpse_id == task.target_id), None)
    account = next((row for row in state.source.battlefield.necromancy_corpses
        if row.corpse_id == task.target_id and row.dying_actions), None)
    if corpse is None or account is None:
        raise ValueError('The Final Act requires the actual accessible corpse and its confirmed dying actions')
    return PcFinalActReenactment(caster, corpse, account.dying_actions)
