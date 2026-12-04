"""Source capacity for mounted actions, separate from legacy Attack policies.

These are aggregate upper bounds, never evidence that an action occurred.
The native slot receipts remain the only source of executed action totals.
"""
from towr.domain.pc_mount_models import CombatMount,initial_pc_mounts
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import has_talent
from towr.domain.pc_companion_models import mount_companion_actor_id


def mounted_extra_action_capacity(component):
    """At most two additional actions for the explicit Great Stag chain."""
    mount=getattr(component,'mount',None)
    if mount is None:return 0
    fight=has_talent(component.talents,TalentId.FIGHT_AS_ONE)
    return int(fight)+int(mount is CombatMount.GREAT_STAG)


def _attack_offers(scenario):
    context=None if scenario.battlefield is None else scenario.battlefield.faith_context
    world=None if context is None else context.world
    if world is None:return ()
    from towr.domain.faith_models import faith_access
    from towr.domain.faith_catalog import PrayerId
    from towr.domain.faith_beast_goal_models import BeastGoalKind
    owners=(*((row.actor_id,row) for row in scenario.party),
        *((row.state.actor_id,row.definition.generated_components) for row in scenario.npc_sources))
    priests={actor for actor,owner in owners if getattr(owner,'faith',None) is not None
        and PrayerId.LORD_OF_THE_WILD in faith_access(owner.talents,owner.faith.miracles_spent).prayers}
    return tuple(offer for offer in world.beast_orders if priests.intersection(offer.accessible_actor_ids)
        and any(goal is not None and goal.kind is BeastGoalKind.ATTACK
            for goal in (offer.combat_goal,offer.misunderstood_goal)))


def companion_attack_capacity(scenario,actor_id):
    """Only a real initial animal with a declared Attack command can act."""
    mount=next((row for row in initial_pc_mounts(scenario)
        if mount_companion_actor_id(row.actor_id)==actor_id),None)
    if mount is None:return 0
    offered=any(offer.beast_id==actor_id for offer in _attack_offers(scenario))
    if not offered:return 0
    return 2 if mount.mount is CombatMount.GREAT_STAG else 1


def reinforcement_action_capacity(scenario):
    """Finite per-round potential, bounded by each original owner's paid uses.

    Several alternative offers do not multiply one owner's lifetime resource.
    An actual native invocation is still required before any body can act.
    """
    context=None if scenario.battlefield is None else scenario.battlefield.faith_context
    if context is None or not context.miracle_offers:return 0
    from towr.domain.faith_models import faith_access
    command=bool(_attack_offers(scenario))
    def offer_capacity(offer):
        total=0
        for spec in offer.reinforcements:
            component=spec.npc
            total+=1+mounted_extra_action_capacity(component)
            mount=getattr(component,'mount',None)
            if (mount is not None and command and (has_talent(component.talents,TalentId.BACK_IN_THE_SADDLE)
                    or context.portal_scene is not None)):
                total+=2 if mount is CombatMount.GREAT_STAG else 1
        return total
    owners=(*( (row.actor_id,row) for row in scenario.party),
        *((row.state.actor_id,row.definition.generated_components) for row in scenario.npc_sources))
    total=0
    for actor,owner in owners:
        faith=getattr(owner,'faith',None)
        if faith is None:continue
        access=faith_access(owner.talents,faith.miracles_spent)
        choices=tuple(offer_capacity(offer) for offer in context.miracle_offers
            if offer.deity is access.deity and (not offer.actor_ids or actor in offer.actor_ids))
        total+=access.available_miracles*max(choices,default=0)
    return total


def mounted_action_budget(scenario,started_rounds,companion_counts,*,trials=1):
    """Additional capacity without double-counting measured passive actions."""
    if type(started_rounds) is not int or started_rounds<0:
        raise ValueError('mounted action capacity requires actual nonnegative started rounds')
    if type(trials) is not int or trials<0:
        raise ValueError('mounted action capacity requires actual nonnegative trials')
    owners=(*scenario.party,*(row.definition.generated_components for row in scenario.enemies
        if row.definition.generated_components is not None))
    budget=sum(mounted_extra_action_capacity(owner) for owner in owners)*started_rounds
    for row in companion_counts or ():
        capacity=companion_attack_capacity(scenario,row.actor_id)
        if capacity:
            budget+=max(0,capacity*row.started_turns-row.recover_actions-row.movement_actions)
    budget+=reinforcement_action_capacity(scenario)*max(0,started_rounds-trials)
    return budget
