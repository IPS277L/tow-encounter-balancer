"""Explicit permitted Faith acquisitions and current GM facts, PG75/138–149.

This is an entitlement bundle, not a preset NPC or a combat policy. Sampling
retains the real Origin, acquisition phase/funding, deity and devotional trial
facts; it never manufactures a Human Origin or grants NPC Fate.
"""
from dataclasses import dataclass, fields, replace

from towr.domain.faith_battle_source_models import FaithBattleSource, validate_faith_battle_source
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import AcquiredTalent, TalentOwnerFacts
from towr.domain.pc_mount_models import RiderKind


@dataclass(frozen=True, slots=True)
class GeneratedFaithSource:
    talents: tuple[AcquiredTalent, ...]
    talent_facts: TalentOwnerFacts
    faith: FaithBattleSource

    def __post_init__(self):
        if (type(self.talents) is not tuple or len(self.talents) != 1
                or type(self.talents[0]) is not AcquiredTalent or self.talents[0].id is not TalentId.FAITH):
            raise TypeError('allowed Faith requires exactly its complete actual Faith acquisition bundle')
        if type(self.talent_facts) is not TalentOwnerFacts or type(self.faith) is not FaithBattleSource:
            raise TypeError('allowed Faith retains exact acquisition facts and current GM Faith source')
        replace(self.talents[0])
        replace(self.talent_facts)
        replace(self.faith)
        validate_faith_battle_source(self.talents, self.faith, owner_facts=self.talent_facts)


def matches_faith_source(npc, source: GeneratedFaithSource) -> bool:
    if type(source) is not GeneratedFaithSource or replace(source) != source:
        raise TypeError('Faith membership requires its canonical complete allowed source')
    if npc.faith != source.faith:
        return False
    if tuple(talent for talent in npc.talents if talent.id is TalentId.FAITH) != source.talents:
        return False
    if npc.rider_kind not in faith_rider_choices(source, (npc.rider_kind,)):
        return False
    actual = npc.talent_facts or TalentOwnerFacts()
    for row in fields(TalentOwnerFacts):
        wanted, got = getattr(source.talent_facts, row.name), getattr(actual, row.name)
        if row.name in ('lores', 'equipment'):
            if any(value not in got for value in wanted):
                return False
        elif type(wanted) is bool:
            if wanted and not got:
                return False
        elif wanted is not None and wanted != got:
            return False
    return True


def faith_rider_choices(source: GeneratedFaithSource | None, choices):
    """A known Realm/Origin cannot silently become another rider ancestry."""
    return origin_rider_choices(None if source is None else source.talent_facts.origin,choices)


def origin_rider_choices(origin,choices):
    """Apply an already established Origin to a physical mount's rider set."""
    from towr.domain.pc_mount_models import rider_origin_matches
    return tuple(choice for choice in choices if rider_origin_matches(choice,origin))


def validate_dynamic_faith_context(context, guaranteed_ids, possible_ids, *, portal_traction_ids=()):
    """C58: only four initial fact banks may name optional composition slots."""
    from towr.domain.faith_scene_models import FaithSceneContext
    if type(context) is not FaithSceneContext or replace(context)!=context:
        raise TypeError('dynamic Faith retains its complete initial GM context')
    known=set(possible_ids)
    merciful=context.shallya_merciful_actor_ids
    if merciful is not None and not set(merciful)<=known:
        raise ValueError('conditional Shallya preference names an actor outside the possible composition')
    for collection,attribute in (('consciousness','actor_id'),('creatures','actor_id'),
            ('terminal_wounds','target_id'),('terminal_restorations','target_id')):
        if any(getattr(row,attribute) not in known for row in getattr(context,collection)):
            raise ValueError('conditional Faith fact names an actor outside the possible composition: '+collection)
    # Treatments, diseases and particular Miracle patients still require
    # guaranteed bodies; C58 does not widen these independent permissions.
    fixed=replace(context,consciousness=(),creatures=(),terminal_wounds=(),terminal_restorations=(),
        shallya_merciful_actor_ids=None if merciful is None else ())
    fixed.validate_actors(guaranteed_ids)
    if context.world is not None:
        guaranteed=set(guaranteed_ids)
        optional=known-guaranteed
        world=context.world
        physical=(*world.actor_ids,*(row.ship_id for row in world.ships),
            *(row.id for row in world.fasteners),*(row.shelter_id for row in world.shelter_offers),
            *(row.batch_id for row in world.harvest_offers),
            *(food.id for row in world.harvest_offers for food in row.food),
            *(row.eagle_id for row in world.eagle_views),
            *(row.corpse_id for row in world.corpses),
            *(row.corpse.corpse_id for row in world.morr_corpse_ages),
            *((row.id for row in world.living_census.individuals) if world.living_census is not None else ()))
        if optional.intersection(physical):
            raise ValueError('world actors and objects cannot alias optional generated bodies; C58 only conditions its initial fact banks')
        for offer in context.world.beast_orders:
            if offer.combat_goal is None:continue
            goal_rows=(offer.combat_goal,offer.misunderstood_goal)
            references=tuple(row for row in (getattr(offer,'beast_arrival_source',None),
                *(getattr(goal,'target_arrival_source',None) for goal in goal_rows if goal is not None)) if row is not None)
            if (offer.beast_id is not None and offer.beast_id not in guaranteed
                    or any(row.owner_id not in guaranteed for row in references)
                    or any(goal is not None and goal.target_id is not None and goal.target_id not in guaranteed for goal in goal_rows)):
                raise ValueError('a concrete combat beast order still requires actors present in every candidate')
    if context.portal_scene is not None:
        portal=context.portal_scene
        guaranteed=set(guaranteed_ids)
        if (any(row.actor_id not in guaranteed.union(portal_traction_ids) for row in (*portal.initial_sides,*portal.undead_minds))
                or any(not set(row.accessible_actor_ids)<=guaranteed for row in portal.boundaries)):
            raise ValueError('concrete Portal actor facts still require bodies present in every candidate')


def dynamic_faith_context_for_actors(context, actor_ids):
    """Bind declared initial facts to actual bodies without creating a body."""
    if context is None:return None
    actual=set(actor_ids)
    return replace(context,
        consciousness=tuple(row for row in context.consciousness if row.actor_id in actual),
        creatures=tuple(row for row in context.creatures if row.actor_id in actual),
        terminal_wounds=tuple(row for row in context.terminal_wounds if row.target_id in actual),
        terminal_restorations=tuple(row for row in context.terminal_restorations if row.target_id in actual),
        shallya_merciful_actor_ids=(None if context.shallya_merciful_actor_ids is None else
            tuple(actor for actor in context.shallya_merciful_actor_ids if actor in actual)))
