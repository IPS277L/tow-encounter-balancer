"""Source capacity for mounted actions, separate from legacy Attack policies.

These are aggregate upper bounds, never evidence that an action occurred.
The native slot receipts remain the only source of executed action totals.
"""
from towr.domain.pc_mount_models import CombatMount,MONSTROSITY_MOUNTS,initial_pc_mounts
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
    if mount.mount in MONSTROSITY_MOUNTS:return 1
    from towr.domain.pc_platter_models import PlatterArrivalKind
    offered = any(offer.beast_id == actor_id or (offer.beast_arrival_source is not None
        and offer.beast_arrival_source.kind is PlatterArrivalKind.MOUNT_COMPANION
        and offer.beast_arrival_source.owner_id == mount.actor_id) for offer in _attack_offers(scenario))
    if not offered:return 0
    return 2 if mount.mount is CombatMount.GREAT_STAG else 1


def reinforcement_extra_action_capacity(component, *, mounted=False):
    """At most one ordinary ability follow-up, or the mounted chain."""
    from towr.domain.npc_support_models import npc_support_source
    from towr.domain.pc_waaagh_models import furious_charge_source
    definition = getattr(component, 'definition', None)
    if definition is None:
        support = getattr(component, 'support', None)
        talents = getattr(component, 'talents', ())
    else:
        support = npc_support_source(definition)
        talents = definition.talents
    rapid = getattr(support, 'rapid_reload', False) or has_talent(talents, TalentId.RAPID_RELOAD)
    return max(mounted_extra_action_capacity(component) if mounted else 0,
        int(furious_charge_source(definition or component)), int(rapid))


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
            actions = reinforcement_extra_action_capacity(component, mounted=True)
            total+=1+actions
            mount=getattr(component,'mount',None)
            if (mount in MONSTROSITY_MOUNTS or mount is not None and command and (
                    has_talent(component.talents,TalentId.BACK_IN_THE_SADDLE) or context.portal_scene is not None)):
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
    budget+=spectral_action_budget(scenario,started_rounds,trials=trials)
    return budget

def daemon_action_budget(scenario, magic_counts, started_rounds):
    """Bound possible daemon actions by the declared combat branch and Miscasts."""
    from towr.domain.miscast_effect_models import MiscastDaemonInitialCourse

    scene = scenario.battlefield
    if scene is None or not scene.daemon_rifts:
        return 0
    capacities = {row.caster_id:1+reinforcement_extra_action_capacity(row.npc)
        for row in scene.daemon_rifts if row.course is MiscastDaemonInitialCourse.ACT_IMMEDIATELY}
    double = {row.caster_id for row in scene.bilocations}
    per_arrival = min(scenario.max_rounds, started_rounds)
    return sum((row.miscasts - row.unsupported_miscasts) * per_arrival * capacities[row.actor_id]
        * (1 + int(row.actor_id in double)) for row in magic_counts or () if row.actor_id in capacities)


def skeleton_action_budget(scenario, started_rounds, *, trials=1):
    """Bound independent skeleton turns by actual declarations and Wizard capacity."""
    from towr.domain.pc_magic_actor_models import source_actor_wizard
    from towr.domain.pc_magic_source_models import PcSpellId, wizard_knows_spell

    scene = scenario.battlefield
    if scene is None or not scene.necromancy_corpses:
        return 0
    budget = 0
    for actor in (*scenario.pc_activation_order,*scenario.npc_activation_order):
        initial = sum(len(row.target_item_ids) for row in scenario.ongoing_spells
            if row.spell_id is PcSpellId.RAISE_THE_DEAD and row.instance.caster_id == actor)
        wizard = source_actor_wizard(scenario,actor)
        if wizard_knows_spell(wizard,PcSpellId.RAISE_THE_DEAD):
            available = sum(row.raising is not None and actor in row.ritual_access_actor_ids
                for row in scene.necromancy_corpses)
            budget += initial * min(started_rounds,trials)
            budget += min(wizard.wizard_level,available) * max(0,started_rounds-trials)
        else:
            budget += initial * started_rounds
    return budget

def spectral_action_budget(scenario, started_rounds, *, trials):
    """Spectral bodies can act after detachment and grant real mounted follow-ups."""
    from towr.domain.pc_magic_actor_models import source_actor_wizard
    from towr.domain.pc_magic_source_models import PcSpellId, wizard_knows_spell
    from towr.domain.pc_spectral_steed_models import initial_spectral_sources

    scene = scenario.battlefield
    if scene is None or not scene.spectral_steeds:
        return 0
    initial = {steed.rider_id:steed for steed in initial_spectral_sources(scenario)}
    choices = {}
    for steed in scene.spectral_steeds:
        if wizard_knows_spell(source_actor_wizard(scenario,steed.caster_id),PcSpellId.SPECTRAL_STEED):
            choices.setdefault(steed.rider_id,[]).append(steed)
    budget = 0
    for actor in initial.keys() | choices.keys():
        member = scenario.participant(actor) if actor in scenario.pc_activation_order else scenario.enemy(actor).definition.generated_components
        fight = member is not None and has_talent(member.talents,TalentId.FIGHT_AS_ONE)
        def capacity(steed):
            return 1 + int(fight) + int(steed.mount is CombatMount.GREAT_STAG)
        first = capacity(initial[actor]) if actor in initial else 0
        later = max((first,*(capacity(steed) for steed in choices.get(actor,()))))
        budget += first * min(started_rounds,trials) + later * max(0,started_rounds-trials)
    return budget


def whistleblower_action_budget(scenario,started_rounds,*,trials=1):
    """Finite called Watch may take a remaining turn in their arrival round."""
    scene=scenario.battlefield
    if scene is None:
        return 0
    return sum(sum(1+reinforcement_extra_action_capacity(spec.npc)
        for spec in call.reinforcements)*max(0,started_rounds-(call.round_number-1)*trials)
        for call in scene.whistleblower_calls)
