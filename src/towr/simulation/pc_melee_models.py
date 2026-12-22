"""Indexed, source-bound observations for the bounded PC encounter (ADR-0065)."""
from towr.simulation.pc_npc_ally_statistics import PcNpcAllyCount,validate_npc_ally_counts
from towr.simulation.pc_aftermath_statistics import PcAftermathCount, validate_aftermath_counts
from towr.simulation.pc_ranged_statistics import PcRangedCount,validate_pc_ranged_counts

from towr.simulation.pc_npc_ranged_statistics import PcNpcRangedCount,validate_npc_ranged_counts
from towr.simulation.pc_extra_attack_statistics import PcExtraAttackCount,validate_pc_extra_attack_counts
from towr.simulation.pc_rapid_reload_statistics import (
    PcRapidReloadCount, rapid_reload_count_by_actor, validate_rapid_reload_counts,
    validate_npc_aim_counts,
)
from towr.simulation.pc_immediate_attack_statistics import (
    PcImmediateAttackCount, validate_immediate_attack_counts,
)
from towr.simulation.pc_companion_statistics import PcCompanionCount, validate_companion_counts
from towr.simulation.pc_musician_statistics import PcMusicianCount, validate_musician_counts
from towr.simulation.pc_oath_statistics import PcOathCount, validate_oath_counts, validate_oath_fate_budget

from collections import Counter
from dataclasses import dataclass, field, replace
from hashlib import sha256

from towr.domain.pc_melee_models import PcMeleeScenario, PcMeleeWeapon, validate_pc_melee_scenario_admission
from towr.domain.pc_combat_equipment_models import pc_initial_weapon_kinds
from towr.domain.pc_melee_result_models import PcMeleeOutcome


SEED_SCHEME = 'towr:pc-melee-trial:v1'


def pc_has_aim_capability(scenario) -> bool:
    return any(member.pc.awareness is not None
        for member in scenario.party)


@dataclass(frozen=True, slots=True)
class PcAimCount:
    actor_id: str
    count: int

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('Aim observation requires an exact actor ID')
        if type(self.count) is not int:
            raise TypeError('Aim observation count requires an exact integer')
        if self.count < 0:
            raise ValueError('Aim observation count cannot be negative')


@dataclass(frozen=True, slots=True)
class PcAimCounts:
    action_counts: tuple[PcAimCount, ...]
    second_action_spend_counts: tuple[PcAimCount, ...]

    def __post_init__(self):
        for rows in (self.action_counts,self.second_action_spend_counts):
            if type(rows) is not tuple or any(type(row) is not PcAimCount for row in rows):
                raise TypeError('Aim observations require exact ordered typed rows')
            for row in rows:
                replace(row)
        ids = tuple(row.actor_id for row in self.action_counts)
        if len(set(ids)) != len(ids) or ids != tuple(row.actor_id for row in self.second_action_spend_counts):
            raise ValueError('Aim and Second Action observations require the same distinct actor order')

    @property
    def total_action_count(self):
        return sum(row.count for row in self.action_counts)

    @property
    def total_second_action_spend_count(self):
        return sum(row.count for row in self.second_action_spend_counts)


def validate_aim_counts(counts, scenario, *, trials, actions, started_rounds, glorious_counts):
    if not pc_has_aim_capability(scenario):
        if counts is not None:
            raise ValueError('Aim observations require an Aim-capable source')
        return
    if type(counts) is not PcAimCounts:
        raise TypeError('Aim-capable source requires typed Aim observations')
    replace(counts)
    if tuple(row.actor_id for row in counts.action_counts) != tuple(member.actor_id for member in scenario.party):
        raise ValueError('Aim observations must cover every PC in source order')
    if counts.total_action_count+counts.total_second_action_spend_count > actions:
        raise ValueError('Aim and its funded Attack require separate executed actions')
    if type(glorious_counts) is not tuple or any(type(row) is not PcGloriousSpendCount for row in glorious_counts):
        raise TypeError('joint Fate observations require exact typed Glorious rows')
    for row in glorious_counts:
        replace(row)
    if tuple(row.actor_id for row in glorious_counts) != tuple(member.actor_id for member in scenario.party):
        raise ValueError('joint Fate observations require complete source-ordered Glorious rows')
    glorious = {row.actor_id:row.count for row in glorious_counts}
    from towr.simulation.pc_bilocation_statistics import bilocation_channel_budget
    from towr.domain.pc_ranald_luck_models import scenario_pc_fate_source
    for member,aim,second in zip(scenario.party,counts.action_counts,counts.second_action_spend_counts,strict=True):
        fate = scenario_pc_fate_source(scenario, member.actor_id)
        spendable = fate.remaining_spends+fate.remaining_temporary_spends
        extra = bilocation_channel_budget(scenario,member.actor_id,started_rounds,trials=trials)
        if aim.count > min(started_rounds,trials*scenario.max_rounds)+extra:
            raise ValueError('Aim count exceeds the one-Aim-per-own-turn budget')
        if aim.count and member.pc.awareness is None:
            raise ValueError('Aim counts require this actor actual ranged Awareness source')
        if PcMeleeWeapon.HOCHLAND_LONG_RIFLE not in pc_initial_weapon_kinds(member) and second.count:
            raise ValueError('only the admitted Hochland actor can fund this Second Action')
        if second.count > aim.count:
            raise ValueError('Second Action count requires its actual preceding Aim')
        policy = member.aim_second_action_policy
        if policy is None:
            if second.count:
                raise ValueError('Second Action count requires its explicit policy')
        else:
            reserve = policy.minimum_remaining_session_spends
            available = max(0,spendable-reserve)
            available += int(fate.lucky_free_spend_available and spendable >= reserve)
            if second.count > trials*available:
                raise ValueError('Second Action count exceeds the selected reserve/funding budget')
        resource = fate.total_remaining_spends
        if second.count+glorious.get(member.actor_id,0) > trials*resource:
            raise ValueError('Glorious and Second Action cannot spend the same Fate resource')


@dataclass(frozen=True, slots=True)
class PcNpcExitCount:
    """Actual exits observed for one source NPC, distinct from lethal defeat."""

    actor_id: str
    count: int

    def __post_init__(self) -> None:
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('NPC exit count requires a nonempty actor ID')
        if type(self.count) is not int:
            raise TypeError('NPC exit count must be an integer')
        if self.count < 0:
            raise ValueError('NPC exit count must be nonnegative')


@dataclass(frozen=True, slots=True)
class PcNpcHelpActionCount:
    """Executed Help actions for one source NPC, including explicit zero counts."""

    actor_id: str
    count: int

    def __post_init__(self) -> None:
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('NPC Help count requires a nonempty actor ID')
        if type(self.count) is not int:
            raise TypeError('NPC Help count must be an integer')
        if self.count < 0:
            raise ValueError('NPC Help count must be nonnegative')


@dataclass(frozen=True, slots=True)
class PcNpcRecoverActionCount:
    """Executed Recover actions for one source NPC, including explicit zero counts."""

    actor_id: str
    count: int

    def __post_init__(self) -> None:
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('NPC Recover count requires a nonempty actor ID')
        if type(self.count) is not int:
            raise TypeError('NPC Recover count must be an integer')
        if self.count < 0:
            raise ValueError('NPC Recover count must be nonnegative')


@dataclass(frozen=True, slots=True)
class PcNpcWarpedFormCount:
    """Committed end-phase cost/heal activations, independent of actions."""

    actor_id: str
    count: int

    def __post_init__(self) -> None:
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('NPC Warped Form count requires a nonempty actor ID')
        if type(self.count) is not int:
            raise TypeError('NPC Warped Form count must be an integer')
        if self.count < 0:
            raise ValueError('NPC Warped Form count must be nonnegative')


def validate_npc_warped_form_counts(counts,scenario,*,trials:int,activation_trials:int|None,
                                   actions:int,started_rounds:int) -> None:
    if type(counts) is not tuple:
        raise TypeError('NPC Warped Form counts require a source-ordered tuple')
    for item in counts:
        if type(item) is not PcNpcWarpedFormCount:
            raise TypeError('NPC Warped Form counts require typed observations')
        replace(item)
    if tuple(item.actor_id for item in counts)!=tuple(enemy.state.actor_id for enemy in scenario.enemies):
        raise ValueError('NPC Warped Form counts must cover every source NPC in order')
    total=sum(item.count for item in counts)
    if activation_trials is None:
        activation_trials=int(total>0)
    if type(activation_trials) is not int:
        raise TypeError('NPC Warped Form trial count must be an integer')
    if (not 0<=activation_trials<=trials or not activation_trials<=total<=actions
            or (total>0)!=(activation_trials>0)):
        raise ValueError('NPC Warped Form counts contradict trials/own completed actions')
    from towr.domain.brute_wound_models import brute_wound_source, BruteRegenerationKind
    actors={policy.actor_id for policy in scenario.npc_warped_form_policies}
    if scenario.battlefield is not None:
        actors.update(enemy.state.actor_id for enemy in scenario.enemies
            if (source := brute_wound_source(enemy.definition)) is not None
            and source.regeneration is BruteRegenerationKind.WARPED_FORM)
    budget=min(started_rounds-(trials-activation_trials),activation_trials*scenario.max_rounds)
    for item in counts:
        if (item.count and item.actor_id not in actors) or item.count>budget:
            raise ValueError('NPC Warped Form count exceeds its selected actor/end-phase budget')


def warped_form_target_budget(scenario,counts,*,pc_targets:bool,actions:int,started_rounds:int) -> int:
    """Additional injury opportunities from actual source-bound wave activations."""
    by_actor={item.actor_id:item.count for item in counts}
    pc_ids=set(scenario.pc_activation_order)
    if scenario.battlefield is None:
        return sum(by_actor[policy.actor_id]*sum((actor in pc_ids)==pc_targets
            for actor in policy.close_actor_ids) for policy in scenario.npc_warped_form_policies)
    # Actual Close is determined during replay. These are upper bounds for
    # observations of original actors, including harm from uncounted allies
    # and later arrivals. They neither grant a wave nor invent its targets.
    from towr.domain.brute_wound_models import brute_wound_source, BruteRegenerationKind
    allies=sum((source := brute_wound_source(ally.definition)) is not None
        and source.regeneration is BruteRegenerationKind.WARPED_FORM for ally in scenario.npc_allies)
    scene = scenario.battlefield
    context = scene.faith_context
    arrivals = (*(row.npc for row in scene.daemon_rifts),
        *(spec.npc for offer in (() if context is None else context.miracle_offers)
            for spec in offer.reinforcements))
    from towr.domain.faith_creature_source_models import FullCreatureSource
    arriving_warp = any((source := brute_wound_source(npc.definition) if type(npc) is FullCreatureSource
            else npc.brute_wounds) is not None
        and source.regeneration is BruteRegenerationKind.WARPED_FORM for npc in arrivals)
    unobserved = min(actions,max(0,allies*started_rounds + (actions if arriving_warp else 0)))
    observed = sum(by_actor.values())
    targets = len(pc_ids) if pc_targets else len(scenario.enemies)
    return observed*max(0,targets-int(not pc_targets)) + min(unobserved,actions-observed)*targets


@dataclass(frozen=True, slots=True)
class PcNpcExtraAttackCount:
    """Executed second-slot Attacks for one source NPC."""

    actor_id: str
    count: int

    def __post_init__(self) -> None:
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('NPC extra Attack count requires a nonempty actor ID')
        if type(self.count) is not int:
            raise TypeError('NPC extra Attack count must be an integer')
        if self.count < 0:
            raise ValueError('NPC extra Attack count must be nonnegative')


def validate_npc_extra_attack_counts(counts,scenario,*,trials:int,extra_trials:int|None,
                                     actions:int,started_rounds:int) -> None:
    if type(counts) is not tuple:
        raise TypeError('NPC extra Attack counts require a source-ordered tuple')
    for item in counts:
        if type(item) is not PcNpcExtraAttackCount:
            raise TypeError('NPC extra Attack counts require typed observations')
        replace(item)
    if tuple(item.actor_id for item in counts)!=tuple(enemy.state.actor_id for enemy in scenario.enemies):
        raise ValueError('NPC extra Attack counts must cover every source NPC in order')
    total=sum(item.count for item in counts)
    if extra_trials is None:
        extra_trials=int(total>0)
    if type(extra_trials) is not int:
        raise TypeError('NPC extra Attack trial count must be an integer')
    if (not 0<=extra_trials<=trials or not extra_trials<=total or 2*total>actions
            or (total>0)!=(extra_trials>0)):
        raise ValueError('NPC extra Attack counts contradict trials/primary and extra actions')
    budget=min(started_rounds-(trials-extra_trials),extra_trials*scenario.max_rounds)
    from towr.domain.weapon_catalog import WeaponKind
    eligible=set(scenario.npc_extra_attack_actor_ids)
    eligible.update(enemy.state.actor_id for enemy in scenario.enemies
        if enemy.definition.generated_components is not None
        and any(item.kind is WeaponKind.DUELLIST_BLADES
            for item in enemy.definition.generated_components.weapons))
    from towr.domain.pc_waaagh_models import furious_charge_source
    eligible.update(enemy.state.actor_id for enemy in scenario.enemies if furious_charge_source(enemy.definition))
    from towr.domain.ogre_models import ogre_source
    eligible.update(enemy.state.actor_id for enemy in scenario.enemies if ogre_source(enemy.definition))
    eligible.update(enemy.state.actor_id for enemy in scenario.enemies
        if (natural:=enemy.definition.natural_combat) is not None
        and (natural.pin_and_tear is not None or natural.enduring_strength or natural.crown_of_antlers))
    for item in counts:
        if (item.count and item.actor_id not in eligible) or item.count>budget:
            raise ValueError('NPC extra Attack count exceeds its selected actor/round budget')


def validate_npc_help_counts(counts,scenario,*,trials:int,help_trials:int|None,
                             actions:int,started_rounds:int) -> None:
    if type(counts) is not tuple:
        raise TypeError('NPC Help counts require a source-ordered tuple')
    for item in counts:
        if type(item) is not PcNpcHelpActionCount:
            raise TypeError('NPC Help counts require typed observations')
        replace(item)
    if tuple(item.actor_id for item in counts)!=tuple(enemy.state.actor_id for enemy in scenario.enemies):
        raise ValueError('NPC Help counts must cover every source NPC in order')
    total=sum(item.count for item in counts)
    if help_trials is None:
        help_trials=int(total>0)
    if type(help_trials) is not int:
        raise TypeError('NPC Help trial count must be an integer')
    if not 0<=help_trials<=trials or not help_trials<=total<=actions or (total>0)!=(help_trials>0):
        raise ValueError('NPC Help counts contradict trials/actions')
    helpers={policy.helper_id for policy in scenario.npc_help_policies}
    from towr.domain.npc_support_models import npc_support_source
    helpers.update(enemy.state.actor_id for enemy in scenario.enemies
        if enemy.definition.generated_components is not None
        or (source := npc_support_source(enemy.definition)) is not None and source.automatic_help is not None)
    # Every non-Help trial still starts at least one round. Each configured NPC
    # can execute at most one ordinary action per started round in this family.
    budget=min(started_rounds-(trials-help_trials),help_trials*scenario.max_rounds)
    for item in counts:
        if (item.count and item.actor_id not in helpers) or item.count>budget:
            raise ValueError('NPC Help count exceeds its configured role/round budget')


def validate_npc_recover_counts(counts,scenario,*,trials:int,recover_trials:int|None,
                             actions:int,started_rounds:int,warped_form_counts) -> None:
    if type(counts) is not tuple:
        raise TypeError('NPC Recover counts require a source-ordered tuple')
    for item in counts:
        if type(item) is not PcNpcRecoverActionCount:
            raise TypeError('NPC Recover counts require typed observations')
        replace(item)
    if tuple(item.actor_id for item in counts)!=tuple(enemy.state.actor_id for enemy in scenario.enemies):
        raise ValueError('NPC Recover counts must cover every source NPC in order')
    total=sum(item.count for item in counts)
    if recover_trials is None:
        recover_trials=int(total>0)
    if type(recover_trials) is not int:
        raise TypeError('NPC Recover trial count must be an integer')
    wave_wound_budget=warped_form_target_budget(scenario,warped_form_counts,pc_targets=False,
        actions=actions,started_rounds=started_rounds)
    from towr.domain.pc_weighted_net_models import initial_weighted_nets
    ordinary_recover=(scenario.battlefield is not None or bool(initial_weighted_nets(scenario))
        or any(enemy.definition.generated_components is not None for enemy in scenario.enemies))
    if (not 0<=recover_trials<=trials or not recover_trials<=total<=actions
            or (not ordinary_recover and 2*total>actions+wave_wound_budget)
            or (total>0)!=(recover_trials>0)):
        raise ValueError('NPC Recover counts contradict trials/actions')
    actors={policy.actor_id for policy in scenario.npc_flagellant_policies if policy.recover_when_wounded}
    if ordinary_recover:
        actors = {enemy.state.actor_id for enemy in scenario.enemies}
    # Every non-Recover trial still starts at least one round. Each configured NPC
    # can execute at most one ordinary action per started round in this family.
    budget=min(started_rounds-(trials-recover_trials),recover_trials*scenario.max_rounds)
    from towr.simulation.pc_bilocation_statistics import bilocation_channel_budget
    for item in counts:
        channels=bilocation_channel_budget(scenario,item.actor_id,started_rounds,trials=trials)
        if (item.count and item.actor_id not in actors) or item.count>budget+channels:
            raise ValueError('NPC Recover count exceeds its configured role/round budget')


def validate_npc_exit_counts(counts,scenario,*,trials:int,exit_trials:int|None) -> None:
    from towr.domain.pc_npc_wound_models import OFFICIAL_DEFINITION_IDS
    from towr.domain.faith_beast_goal_models import BeastGoalKind
    context=None if scenario.battlefield is None else scenario.battlefield.faith_context
    world=None if context is None else context.world
    commanded=set() if world is None else {offer.beast_id for offer in world.beast_orders
        if any(goal is not None and goal.kind is BeastGoalKind.LEAVE
            for goal in (offer.combat_goal,offer.misunderstood_goal))}
    rift_witnesses = {actor for row in (() if scenario.battlefield is None else scenario.battlefield.fascinating_rifts)
        for actor in row.witness_ids}
    from towr.domain.pc_persuade_models import PersuadeOutcome
    persuaded={row.target_id for row in (() if scenario.battlefield is None else scenario.battlefield.persuade_opportunities)
        if row.outcome is PersuadeOutcome.WITHDRAW}
    if type(counts) is not tuple:
        raise TypeError('NPC exit counts require a source-ordered tuple')
    for item in counts:
        if type(item) is not PcNpcExitCount:
            raise TypeError('NPC exit counts require typed observations')
        replace(item)
    if tuple(item.actor_id for item in counts) != tuple(enemy.state.actor_id for enemy in scenario.enemies):
        raise ValueError('NPC exit counts must cover every source NPC in order')
    total=sum(item.count for item in counts)
    if exit_trials is None:
        exit_trials=int(total>0)
    if type(exit_trials) is not int:
        raise TypeError('NPC exit trial count must be an integer')
    if not 0<=exit_trials<=trials:
        raise ValueError('NPC exit trial count contradicts the batch denominator')
    eligible=0
    for enemy,item in zip(scenario.enemies,counts,strict=True):
        allowed=(scenario.npc_broken_exit_policy is not None
            and enemy.definition.id in OFFICIAL_DEFINITION_IDS)
        allowed=allowed or enemy.state.actor_id in commanded or enemy.state.actor_id in rift_witnesses or enemy.state.actor_id in persuaded
        eligible+=int(allowed)
        if item.count>exit_trials or (item.count and not allowed):
            raise ValueError('NPC exit count contradicts the selected source/batch')
    if not exit_trials<=total<=eligible*exit_trials:
        raise ValueError('NPC exit totals contradict the number of trials with an exit')


@dataclass(frozen=True, slots=True)
class PcNearMissBurnCount:
    """New Near Miss burns during this battle, excluding supplied history."""

    actor_id: str
    count: int

    def __post_init__(self) -> None:
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('Near Miss count requires a nonempty actor ID')
        if type(self.count) is not int:
            raise TypeError('Near Miss count must be an integer')
        if self.count < 0:
            raise ValueError('Near Miss count must be nonnegative')


def near_miss_burn_budget(member) -> int:
    if member.near_miss_policy is None:
        return 0
    return max(0, member.fate.rating - member.near_miss_policy.minimum_rating_to_keep)


@dataclass(frozen=True, slots=True)
class PcGloriousSpendCount:
    """New Glorious session spends during this battle, excluding supplied history."""

    actor_id: str
    count: int

    def __post_init__(self) -> None:
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('Glorious count requires a nonempty actor ID')
        if type(self.count) is not int:
            raise TypeError('Glorious count must be an integer')
        if self.count < 0:
            raise ValueError('Glorious count must be nonnegative')


def glorious_spend_budget(member, *, fate=None) -> int:
    if member.glorious_policy is None:
        return 0
    reserve = member.glorious_policy.minimum_remaining_spends
    fate = member.fate if fate is None else fate
    spendable = fate.remaining_spends+fate.remaining_temporary_spends
    return (max(0,spendable-reserve)
        + int(fate.lucky_free_spend_available and spendable >= reserve))


def validate_glorious_counts(counts, scenario, *, trials: int, spend_trials: int | None) -> None:
    if type(counts) is not tuple:
        raise TypeError('Glorious counts require a source-ordered tuple')
    for item in counts:
        if type(item) is not PcGloriousSpendCount:
            raise TypeError('Glorious counts require typed observations')
        replace(item)
    if tuple(item.actor_id for item in counts) != tuple(m.actor_id for m in scenario.party):
        raise ValueError('Glorious counts must cover the full source-ordered party')
    total = sum(item.count for item in counts)
    if spend_trials is None:
        spend_trials = int(total > 0)
    if type(spend_trials) is not int:
        raise TypeError('Glorious trial count must be an integer')
    if not 0 <= spend_trials <= trials or spend_trials > total or (total > 0) != (spend_trials > 0):
        raise ValueError('Glorious counts contradict the batch denominator')
    for member,item in zip(scenario.party,counts,strict=True):
        from towr.domain.pc_ranald_luck_models import scenario_pc_fate_source
        fate = scenario_pc_fate_source(scenario, member.actor_id)
        if item.count > spend_trials*glorious_spend_budget(member, fate=fate):
            raise ValueError('Glorious count exceeds the selected session resource budget')


@dataclass(frozen=True, slots=True)
class PcHelpActionCount:
    actor_id: str
    count: int

    def __post_init__(self) -> None:
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('Help count requires a nonempty actor ID')
        if type(self.count) is not int:
            raise TypeError('Help count must be an integer')
        if self.count < 0:
            raise ValueError('Help count must be nonnegative')


def validate_help_counts(counts,scenario,*,trials:int,help_trials:int|None,
                         actions:int,started_rounds:int) -> None:
    from towr.domain.pc_melee_models import PcMeleePolicy
    if type(counts) is not tuple:
        raise TypeError('Help counts require a source-ordered tuple')
    for item in counts:
        if type(item) is not PcHelpActionCount:
            raise TypeError('Help counts require typed observations')
        replace(item)
    if tuple(item.actor_id for item in counts) != tuple(member.actor_id for member in scenario.party):
        raise ValueError('Help counts must cover the full source-ordered party')
    total = sum(item.count for item in counts)
    if help_trials is None:
        help_trials = int(total>0)
    if type(help_trials) is not int:
        raise TypeError('Help trial count must be an integer')
    if not 0 <= help_trials <= trials or not help_trials <= total <= actions or (total>0)!=(help_trials>0):
        raise ValueError('Help counts contradict trials/actions')
    scene = scenario.battlefield
    declared = Counter(row.helper_id for row in (*scene.casting_help, *scene.medical_help,
        *scene.reload_help, *scene.aim_help, *scene.distract_help, *scene.scrutiny_help,
        *scene.insight_help, *scene.perception_help, *scene.spite_bargain_help, *scene.hold_line_help,
        *scene.arcane_observation_help, *scene.move_quietly_help, *scene.control_help,
        *scene.action_help)) if scene else {}
    for member,item in zip(scenario.party,counts,strict=True):
        eligible_rounds = scenario.max_rounds if (
            member.policy is PcMeleePolicy.HELP_ALLY_OR_ATTACK_OR_RECOVER_SELF
            or (member.policy is PcMeleePolicy.AUTOMATIC_COMBAT
                and (len(scenario.party)>1 or scenario.npc_allies))) else declared.get(member.actor_id, 0)
        budget = min(started_rounds-(trials-help_trials),help_trials*eligible_rounds)
        if item.count>budget:
            raise ValueError('Help count exceeds the selected role/turn budget')


@dataclass(frozen=True, slots=True)
class PcAllyRecoverActionCount:
    actor_id: str
    count: int

    def __post_init__(self) -> None:
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('ally Recover count requires a nonempty actor ID')
        if type(self.count) is not int:
            raise TypeError('ally Recover count must be an integer')
        if self.count < 0:
            raise ValueError('ally Recover count must be nonnegative')


def validate_ally_recover_counts(counts,scenario,*,trials:int,recover_trials:int|None,
                                 actions:int,started_rounds:int) -> None:
    from towr.domain.pc_melee_models import PcMeleePolicy
    if type(counts) is not tuple:
        raise TypeError('ally Recover counts require a source-ordered tuple')
    for item in counts:
        if type(item) is not PcAllyRecoverActionCount:
            raise TypeError('ally Recover counts require typed observations')
        replace(item)
    if tuple(item.actor_id for item in counts)!=tuple(member.actor_id for member in scenario.party):
        raise ValueError('ally Recover counts must cover the full source-ordered party')
    total=sum(item.count for item in counts)
    if recover_trials is None:
        recover_trials=int(total>0)
    if type(recover_trials) is not int:
        raise TypeError('ally Recover trial count must be an integer')
    if not 0<=recover_trials<=trials or not recover_trials<=total<=actions or (total>0)!=(recover_trials>0):
        raise ValueError('ally Recover counts contradict trials/actions')
    for member,item in zip(scenario.party,counts,strict=True):
        budget=0
        if member.policy is PcMeleePolicy.RECOVER_ALLY_OR_ATTACK_OR_RECOVER_SELF:
            # Fresh PCs start healthy; before the ally's first turn no removable
            # condition can exist (all PC turns precede the NPC side).
            before_ally=scenario.pc_activation_order.index(member.actor_id)<scenario.pc_activation_order.index(
                member.ally_recover_policy.beneficiary_id)
            unavailable_rounds=trials if before_ally else trials-recover_trials
            budget=min(started_rounds-unavailable_rounds,
                recover_trials*(scenario.max_rounds-int(before_ally)))
        elif member.policy is PcMeleePolicy.AUTOMATIC_COMBAT and len(scenario.party)>1:
            # Any earlier PC may already have gained Staggered from its own miss.
            first = scenario.pc_activation_order.index(member.actor_id)==0
            unavailable_rounds=trials if first else trials-recover_trials
            budget=min(started_rounds-unavailable_rounds,
                recover_trials*(scenario.max_rounds-int(first)))
        if item.count>budget:
            raise ValueError('ally Recover count exceeds the selected role/turn budget')


@dataclass(frozen=True, slots=True)
class PcMagicCount:
    actor_id: str
    casting_actions: int
    spell_casts: int
    miscasts: int
    unsupported_miscasts: int

    def __post_init__(self) -> None:
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('magic observations require an exact actor ID')
        for name in ('casting_actions', 'spell_casts', 'miscasts', 'unsupported_miscasts'):
            value = getattr(self, name)
            if type(value) is not int:
                raise TypeError('magic observations require exact integer counts')
            if value < 0:
                raise ValueError('magic observation counts cannot be negative')
        if self.spell_casts > self.casting_actions:
            raise ValueError('spell casts require preceding Casting actions')
        if self.unsupported_miscasts > self.miscasts:
            raise ValueError('unsupported Miscasts require actual Miscast rolls')


def validate_magic_counts(counts, scenario, *, trials: int, actions: int,
                          started_rounds: int, unsupported_trials: int) -> None:
    from towr.simulation.pc_bilocation_statistics import bilocation_channel_budget
    from towr.domain.pc_magic_actor_models import magic_count_actors
    actors = magic_count_actors(scenario)
    if not actors:
        if counts is not None:
            raise ValueError('magic observations require Wizard source facts')
        return
    if type(counts) is not tuple or any(type(row) is not PcMagicCount for row in counts):
        raise TypeError('Wizard sources require exact ordered magic observations')
    for row in counts:
        replace(row)
    if tuple(row.actor_id for row in counts) != actors:
        raise ValueError('magic observations must cover every magic actor in complete source order')
    if sum(row.casting_actions for row in counts) > actions:
        raise ValueError('Casting observations exceed the executed action budget')
    if sum(row.unsupported_miscasts for row in counts) > unsupported_trials:
        raise ValueError('unsupported Miscast observations exceed actual unsupported outcomes')
    for row in counts:
        budget = min(started_rounds, trials * scenario.max_rounds)
        from towr.domain.talent_models import has_talent
        from towr.domain.talent_catalog import TalentId
        talents=(scenario.participant(row.actor_id).talents if row.actor_id in scenario.pc_activation_order
            else scenario.enemy(row.actor_id).definition.talents)
        # One accepted countercasting reaction per round is outside the own
        # turn. It may add one real Miscast, never another Casting action.
        from towr.domain.pc_magic_actor_models import source_actor_wizard
        has_wizard=source_actor_wizard(scenario,row.actor_id) is not None
        has_petty=has_talent(talents,TalentId.TOUCHED_BY_THE_WINDS) and scenario.battlefield is not None and any(
            spell.actor_id == row.actor_id for spell in scenario.battlefield.improvised_spells)
        from towr.domain.pc_taal_ring_models import source_ring
        description=(scenario.participant(row.actor_id) if row.actor_id in scenario.pc_activation_order
            else scenario.enemy(row.actor_id).definition.generated_components)
        has_ring=source_ring(description) is not None
        can_cast=has_wizard or has_petty or has_ring
        has_dispeller=has_talent(talents,TalentId.DISPELLER)
        can_dispel=has_dispeller and any(row.actor_id in spell.accessible_actor_ids for spell in scenario.ongoing_spells)
        own_magic_slots=(2 if row.actor_id in scenario.pc_activation_order else 1) if can_dispel else int(can_cast)
        channels=bilocation_channel_budget(scenario,row.actor_id,started_rounds,trials=trials)
        miscast_budget=budget*(own_magic_slots+int(has_dispeller)+int(has_ring and (has_wizard or has_petty)))+channels
        scene = scenario.battlefield
        if can_cast and scene is not None:
            # A declared voluntary Miscast occurs before an ordinary action.
            # The same turn may then contain a fresh Casting Test and Miscast.
            miscast_budget += sum(trials if choice.round_number == 1
                else min(trials, max(0, started_rounds - trials) // (choice.round_number - 1))
                for choice in scene.casting_abandonments if choice.actor_id == row.actor_id)
        if (has_wizard or has_ring) and any(spell.instance.caster_id==row.actor_id for spell in scenario.ongoing_spells):
            # Maintaining is not once/round: each other actor's actual paid
            # ability can be opposed. Automatic PC slots are at most2 (Fate),
            # NPC slots1; the aggregate bound also retains actual action count.
            eligible=sum((2 if actor in scenario.pc_activation_order else 1)
                for actor in actors if actor!=row.actor_id and any(spell.instance.caster_id==row.actor_id
                    and actor in spell.accessible_actor_ids for spell in scenario.ongoing_spells) and has_talent(
                    scenario.participant(actor).talents if actor in scenario.pc_activation_order
                    else scenario.enemy(actor).definition.talents,TalentId.DISPELLER))
            miscast_budget+=min(actions,budget*eligible)
        if row.casting_actions > budget*int(can_cast)+channels or row.miscasts > miscast_budget:
            raise ValueError('Casting or Miscast observations exceed the actor turn budget')


@dataclass(frozen=True, slots=True)
class PcPotionUseCount:
    actor_id: str
    item_id: str
    count: int

    def __post_init__(self) -> None:
        if any(type(value) is not str or not value.strip() for value in (self.actor_id, self.item_id)):
            raise TypeError('potion use requires exact nonempty actor and item IDs')
        if type(self.count) is not int:
            raise TypeError('potion use count must be an exact integer')
        if self.count < 0:
            raise ValueError('potion use count cannot be negative')


def scenario_potion_inventory(scenario):
    return (*((member.actor_id,item) for member in scenario.party for item in member.consumables),
        *((npc.state.actor_id,item) for npc in scenario.npc_sources
            for item in getattr(npc.definition.generated_components,'consumables',())))


def validate_potion_use_counts(counts, scenario, *, trials: int, actions: int,
                              started_rounds: int) -> None:
    from towr.domain.pc_melee_models import PcMeleePolicy
    from towr.domain.potion_models import ConsumableKind
    inventory = scenario_potion_inventory(scenario)
    if not inventory:
        if counts is not None:
            raise ValueError('potion observations require a source inventory')
        return
    if type(counts) is not tuple or any(type(row) is not PcPotionUseCount for row in counts):
        raise TypeError('potion observations require exact source-ordered typed rows')
    for row in counts:
        replace(row)
    if tuple((row.actor_id, row.item_id) for row in counts) != tuple(
            (actor, item.id) for actor, item in inventory):
        raise ValueError('potion observations must cover every source item in party/inventory order')
    if sum(row.count for row in counts) > actions:
        raise ValueError('each potion use requires its own executed Recover action')
    by_actor = Counter()
    enhancements = Counter()
    for (actor, item), row in zip(inventory, counts, strict=True):
        if row.count > item.quantity * trials:
            raise ValueError('potion use exceeds the actual source stock')
        if row.count and actor in scenario.pc_activation_order and scenario.participant(actor).policy is not PcMeleePolicy.AUTOMATIC_COMBAT:
            raise ValueError('potion use requires an automatic potion-capable policy')
        by_actor[actor] += row.count
        if item.kind is ConsumableKind.ENHANCEMENT:
            enhancements[actor, item.characteristic] += row.count
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment
    boundaries = {row.round_number for row in scenario.battlefield.environment_boundaries
        if row.moment is EnvironmentMoment.SUNSET and 1 < row.round_number <= scenario.max_rounds} if scenario.battlefield else set()
    if any(count > trials * (1+len(boundaries)) for count in enhancements.values()):
        raise ValueError('automatic tactics use enhancement at most once per Characteristic between sunsets')
    from towr.simulation.pc_bilocation_statistics import bilocation_channel_budget
    if any(count > min(started_rounds, trials * scenario.max_rounds)
            + bilocation_channel_budget(scenario,actor,started_rounds,trials=trials) for actor,count in by_actor.items()):
        raise ValueError('potion use exceeds the actor turn budget')


def validate_automatic_action_budget(help_counts,recover_counts,scenario,*,started_rounds,
                                     potion_counts=None, magic_counts=None,
                                     pc_extra_counts=None, aim_counts=None,rapid_reload_counts=None,
                                     pc_ranged_counts=None,music_counts=None,oath_counts=None,trials=1):
    """An automatic PC cannot count two support actions in its one turn."""
    from towr.domain.pc_melee_models import PcMeleePolicy
    from towr.simulation.pc_bilocation_statistics import bilocation_channel_budget
    potions = Counter()
    for row in potion_counts or ():
        potions[row.actor_id] += row.count
    casting = {row.actor_id: row.casting_actions for row in magic_counts or ()}
    extras = {row.actor_id: row.count for row in pc_extra_counts or ()}
    aiming = {row.actor_id: row.count for row in aim_counts.action_counts} if aim_counts is not None else {}
    rapid=rapid_reload_count_by_actor(rapid_reload_counts,scenario)
    ranged={row.actor_id:row.shots+row.reload_actions for row in pc_ranged_counts or ()}
    reloaded={row.actor_id:row.reload_actions for row in pc_ranged_counts or ()}
    seconds={row.actor_id:row.count for row in aim_counts.second_action_spend_counts} if aim_counts is not None else {}
    music={row.actor_id:row.actions+row.pickups for row in music_counts or ()}
    prayers={row.actor_id:row.prayers for row in oath_counts or ()}
    for member,helped,recovered in zip(scenario.party,help_counts,recover_counts,strict=True):
        actor=member.actor_id
        channels=bilocation_channel_budget(scenario,actor,started_rounds,trials=trials)
        casts=casting.get(actor,0)
        aims=aiming.get(actor,0)
        standard=helped.count+recovered.count+potions[actor]+casts+music.get(actor,0)+prayers.get(actor,0)
        budget=started_rounds+rapid.get(actor,0)
        support_seconds=seconds.get(actor,0) if music.get(actor,0) or prayers.get(actor,0) else 0
        # A Duellist pair consumes the standard Attack and the only second
        # action. It cannot share that source turn with Aim/Help/Recover/Cast.
        counted=standard+extras.get(actor,0)+aims
        if pc_extra_counts is not None and counted>budget+min(channels,casts+aims+potions[actor])+support_seconds:
            raise ValueError('Duellist pairs and other standard actions exceed the same actor turn budget')
        if (member.policy is PcMeleePolicy.AUTOMATIC_COMBAT
                and standard>started_rounds+min(channels,casts+potions[actor])+support_seconds):
            raise ValueError('automatic Help, ally Recover, potions and Casting exceed the same actor turn budget')
        allowance=min(channels,casts+aims+reloaded.get(actor,0)+potions[actor])
        if counted+ranged.get(actor,0)>budget+seconds.get(actor,0)+allowance:
            raise ValueError('PC observed actions exceed the same actor standard and actual second-action budget')


def validate_npc_action_budget(extra_counts,help_counts,recover_counts,*,started_rounds,ranged_counts=None,
                              scenario=None,trials=1,
                              rapid_reload_counts=None,npc_aim_counts=None,music_counts=None,oath_counts=None):
    """An ability Attack pair cannot borrow another actor's unused turn."""
    helped={row.actor_id:row.count for row in help_counts}
    recovered={row.actor_id:row.count for row in recover_counts}
    ranged={row.actor_id:row.shots+row.reload_actions for row in ranged_counts or ()}
    reloaded={row.actor_id:row.reload_actions for row in ranged_counts or ()}
    rapid={row.actor_id:row.count for row in rapid_reload_counts or ()}
    aimed={row.actor_id:row.count for row in npc_aim_counts or ()}
    music={row.actor_id:row.actions+row.pickups for row in music_counts or ()}
    prayers={row.actor_id:row.prayers for row in oath_counts or ()}
    from towr.simulation.pc_bilocation_statistics import bilocation_channel_budget
    for row in extra_counts:
        channels=0 if scenario is None else bilocation_channel_budget(scenario,row.actor_id,started_rounds,trials=trials)
        allowance=min(channels,recovered[row.actor_id]+reloaded.get(row.actor_id,0)+aimed.get(row.actor_id,0))
        if (row.count+helped[row.actor_id]+recovered[row.actor_id]+ranged.get(row.actor_id,0)
                +aimed.get(row.actor_id,0)+music.get(row.actor_id,0)+prayers.get(row.actor_id,0)>started_rounds+rapid.get(row.actor_id,0)+allowance):
            raise ValueError('NPC Attack pairs and other actions exceed the same actor turn budget')


def validate_near_miss_counts(counts, scenario, *, trials: int,
                              burn_trials: int | None, actions: int) -> None:
    if type(counts) is not tuple:
        raise TypeError('Near Miss counts require a source-ordered tuple')
    for item in counts:
        if type(item) is not PcNearMissBurnCount:
            raise TypeError('Near Miss counts require typed observations')
        replace(item)
    if tuple(item.actor_id for item in counts) != tuple(m.actor_id for m in scenario.party):
        raise ValueError('Near Miss counts must cover the full source-ordered party')
    total = sum(item.count for item in counts)
    if burn_trials is None:
        burn_trials = int(total > 0)
    if type(burn_trials) is not int:
        raise TypeError('Near Miss trial count must be an integer')
    if not 0 <= burn_trials <= trials:
        raise ValueError('Near Miss trial count exceeds the batch')
    if not burn_trials <= total <= actions or (total > 0) != (burn_trials > 0):
        raise ValueError('Near Miss counts contradict trials/actions')
    for member, item in zip(scenario.party, counts, strict=True):
        if item.count > burn_trials * near_miss_burn_budget(member):
            raise ValueError('Near Miss count exceeds the selected resource budget')


def _uint64(value: int, name: str) -> None:
    if type(value) is not int:
        raise TypeError(f'{name} must be an integer')
    if not 0 <= value < 1 << 64:
        raise ValueError(f'{name} must be in [0, 2**64)')


def pc_melee_trial_seed(master_seed: int, trial_index: int) -> int:
    _uint64(master_seed, 'master_seed')
    _uint64(trial_index, 'trial_index')
    payload = SEED_SCHEME.encode('ascii') + b'\0' + master_seed.to_bytes(8, 'big') + trial_index.to_bytes(8, 'big')
    return int.from_bytes(sha256(payload).digest(), 'big')


@dataclass(frozen=True, slots=True)
class PcMeleeSimulationRequest:
    scenario: PcMeleeScenario
    master_seed: int
    trials: int

    def __post_init__(self) -> None:
        validate_pc_melee_scenario_admission(self.scenario)
        _uint64(self.master_seed, 'master_seed')
        _uint64(self.trials, 'trials')
        if self.trials == 0:
            raise ValueError('a simulation needs at least one trial')

    def seed_for(self, trial_index: int) -> int:
        _uint64(trial_index, 'trial_index')
        if trial_index >= self.trials:
            raise ValueError('trial index is outside the requested batch')
        return pc_melee_trial_seed(self.master_seed, trial_index)


@dataclass(frozen=True, slots=True)
class PcMeleeTrialRecord:
    """Compact observation; no final owner or journal is retained."""

    source_scenario: PcMeleeScenario
    trial_index: int
    seed: int
    outcome: PcMeleeOutcome
    executed_actions: int
    started_rounds: int
    completed_rounds: int
    defeated_pc_ids: tuple[str, ...]
    near_miss_burn_counts: tuple[PcNearMissBurnCount, ...]
    glorious_spend_counts: tuple[PcGloriousSpendCount, ...]
    help_action_counts: tuple[PcHelpActionCount, ...]
    ally_recover_action_counts: tuple[PcAllyRecoverActionCount, ...]
    npc_exit_counts: tuple[PcNpcExitCount, ...]
    npc_help_action_counts: tuple[PcNpcHelpActionCount, ...]
    npc_extra_attack_counts: tuple[PcNpcExtraAttackCount, ...]
    npc_recover_action_counts: tuple[PcNpcRecoverActionCount, ...]
    npc_warped_form_counts: tuple[PcNpcWarpedFormCount, ...]
    aim: PcAimCounts | None = field(default=None, kw_only=True)
    potion_use_counts: tuple[PcPotionUseCount, ...] | None = field(default=None, kw_only=True)
    magic_counts: tuple[PcMagicCount, ...] | None = field(default=None, kw_only=True)
    npc_ranged_counts: tuple[PcNpcRangedCount, ...] | None = field(default=None,kw_only=True)
    pc_ranged_counts: tuple[PcRangedCount,...] | None = field(default=None,kw_only=True)
    pc_extra_attack_counts: tuple[PcExtraAttackCount,...] | None = field(default=None,kw_only=True)
    rapid_reload_counts: tuple[PcRapidReloadCount,...] | None = field(default=None,kw_only=True)
    npc_aim_counts: tuple[PcAimCount,...] | None = field(default=None,kw_only=True)
    immediate_attack_counts: tuple[PcImmediateAttackCount,...] | None = field(default=None,kw_only=True)
    companion_counts: tuple[PcCompanionCount,...] | None = field(default=None,kw_only=True)
    music_counts: tuple[PcMusicianCount,...] | None = field(default=None,kw_only=True)
    oath_counts: tuple[PcOathCount,...] | None = field(default=None,kw_only=True)
    npc_ally_counts: tuple[PcNpcAllyCount,...] | None = field(default=None,kw_only=True)
    aftermath_counts: tuple[PcAftermathCount, ...] | None = field(default=None, kw_only=True)
    rift_departed_pc_ids: tuple[str, ...] = field(default=(), kw_only=True)
    retreated_pc_ids: tuple[str,...] = field(default=(),kw_only=True)
    group_retreat_completed: bool = field(default=False,kw_only=True)

    def __post_init__(self) -> None:
        validate_pc_melee_scenario_admission(self.source_scenario)
        concluded = self.outcome in (PcMeleeOutcome.OBJECTIVE_ACHIEVED, PcMeleeOutcome.PARTY_DEFEATED)
        validate_aftermath_counts(self.source_scenario, self.aftermath_counts, int(concluded))
        _uint64(self.trial_index, 'trial_index')
        if type(self.seed) is not int:
            raise TypeError('trial seed must be an integer')
        if not 0 <= self.seed < 1 << 256:
            raise ValueError('trial seed must be a nonnegative 256-bit integer')
        if not isinstance(self.outcome, PcMeleeOutcome):
            raise TypeError('trial outcome must be a PcMeleeOutcome')
        for name in ('executed_actions', 'started_rounds', 'completed_rounds'):
            value = getattr(self, name)
            if type(value) is not int:
                raise TypeError(f'{name} must be an integer')
            if value < 0:
                raise ValueError(f'{name} must be nonnegative')
        if not 1 <= self.started_rounds <= self.source_scenario.max_rounds:
            raise ValueError('started rounds must fit the source budget')
        if not 0 <= self.completed_rounds <= self.started_rounds or self.started_rounds-self.completed_rounds > 1:
            raise ValueError('completed rounds contradict started rounds')
        validate_npc_extra_attack_counts(self.npc_extra_attack_counts,self.source_scenario,trials=1,
            extra_trials=None,actions=self.executed_actions,started_rounds=self.started_rounds)
        validate_aim_counts(self.aim,self.source_scenario,trials=1,actions=self.executed_actions,
            started_rounds=self.started_rounds,glorious_counts=self.glorious_spend_counts)
        seconds = self.aim.total_second_action_spend_count if self.aim is not None else 0
        extras=sum(item.count for item in self.npc_extra_attack_counts)
        validate_pc_extra_attack_counts(self.pc_extra_attack_counts,self.source_scenario,trials=1,
            extra_trials=None,actions=self.executed_actions,started_rounds=self.started_rounds)
        pc_extras=sum(item.count for item in self.pc_extra_attack_counts or ())
        validate_npc_aim_counts(self.npc_aim_counts,self.source_scenario,trials=1,
            actions=self.executed_actions,started_rounds=self.started_rounds)
        validate_rapid_reload_counts(self.rapid_reload_counts,self.source_scenario,trials=1,
            actions=self.executed_actions,started_rounds=self.started_rounds,
            pc_ranged_counts=self.pc_ranged_counts,npc_ranged_counts=self.npc_ranged_counts,
            aim_counts=self.aim,npc_aim_counts=self.npc_aim_counts,
            pc_extra_counts=self.pc_extra_attack_counts,npc_extra_counts=self.npc_extra_attack_counts)
        rapid=sum(row.count for row in self.rapid_reload_counts or ())
        validate_immediate_attack_counts(self.immediate_attack_counts,self.source_scenario,
            actions=self.executed_actions,started_rounds=self.started_rounds)
        validate_companion_counts(self.companion_counts,self.source_scenario,trials=1,started_rounds=self.started_rounds)
        validate_musician_counts(self.music_counts,self.source_scenario,trials=1,
            started_rounds=self.started_rounds,actions=self.executed_actions)
        validate_oath_counts(self.oath_counts,self.source_scenario,trials=1,
            started_rounds=self.started_rounds,actions=self.executed_actions)
        companion_actions=sum(row.recover_actions+row.movement_actions for row in self.companion_counts or ())
        validate_npc_ally_counts(self.npc_ally_counts,self.source_scenario,trials=1,
            started_rounds=self.started_rounds,actions=self.executed_actions)
        allied_actions=sum(row.actions for row in self.npc_ally_counts or ())
        actors = len(self.source_scenario.party) + len(self.source_scenario.enemies)
        from towr.simulation.pc_mounted_action_statistics import daemon_action_budget, mounted_action_budget, skeleton_action_budget, whistleblower_action_budget
        from towr.simulation.pc_bilocation_statistics import bilocation_channels_in_budget
        mounted_actions=mounted_action_budget(self.source_scenario,self.started_rounds,self.companion_counts)
        channels=bilocation_channels_in_budget(self.source_scenario,self.magic_counts,self.started_rounds,trials=1)
        daemon_actions = daemon_action_budget(self.source_scenario, self.magic_counts, self.started_rounds)
        skeleton_actions = skeleton_action_budget(self.source_scenario, self.started_rounds)
        watch_actions = whistleblower_action_budget(self.source_scenario, self.started_rounds)
        if not self.completed_rounds <= self.executed_actions <= actors*self.started_rounds+allied_actions+extras+pc_extras+seconds+rapid+companion_actions+mounted_actions+channels+daemon_actions+skeleton_actions+watch_actions:
            raise ValueError('actions contradict the round/actor budget')
        if self.outcome is PcMeleeOutcome.ROUND_LIMIT and self.completed_rounds != self.source_scenario.max_rounds:
            raise ValueError('round limit must complete the full source budget')
        if self.outcome in (PcMeleeOutcome.OBJECTIVE_ACHIEVED, PcMeleeOutcome.PARTY_DEFEATED) and not self.executed_actions and not self.group_retreat_completed:
            raise ValueError('terminal defeat requires an executed action or actual group Retreat')
        if type(self.defeated_pc_ids) is not tuple or any(type(actor) is not str for actor in self.defeated_pc_ids):
            raise TypeError('confirmed PC deaths require an ordered tuple of actor IDs')
        ids = tuple(member.actor_id for member in self.source_scenario.party)
        if tuple(actor for actor in ids if actor in self.defeated_pc_ids) != self.defeated_pc_ids:
            raise ValueError('confirmed PC deaths must be a unique source-ordered party subset')
        departed = self.rift_departed_pc_ids
        scene = self.source_scenario.battlefield
        if (type(departed) is not tuple or tuple(actor for actor in ids if actor in departed) != departed
                or set(departed) & set(self.defeated_pc_ids)
                or departed and (scene is None or any(not any(actor in row.witness_ids for row in scene.fascinating_rifts)
                    for actor in departed))):
            raise ValueError('departures require distinct source-ordered living Rift witnesses')
        retreated=self.retreated_pc_ids
        if (type(self.group_retreat_completed) is not bool or self.group_retreat_completed and (scene is None or scene.group_retreat is None
                    or self.outcome is not PcMeleeOutcome.PARTY_DEFEATED) or retreated and not self.group_retreat_completed):
            raise ValueError('completed group Retreat requires actual scenario and terminal party defeat')
        if (type(retreated) is not tuple or tuple(actor for actor in ids if actor in retreated)!=retreated
                or set(retreated)&(set(departed)|set(self.defeated_pc_ids))
                or retreated and (scene is None or scene.group_retreat is None)):
            raise ValueError('Retreat departures require their actual declared source and distinct living participants')
        if (set(self.defeated_pc_ids) | set(departed) | set(retreated) == set(ids)) != (self.outcome is PcMeleeOutcome.PARTY_DEFEATED):
            raise ValueError('PC deaths and departures must agree with the party-defeated outcome')
        validate_npc_warped_form_counts(self.npc_warped_form_counts,self.source_scenario,trials=1,
            activation_trials=None,actions=self.executed_actions,started_rounds=self.started_rounds)
        from towr.domain.retreat_models import RetreatAlternativePrice
        blood=int(scene is not None and scene.group_retreat is not None and scene.group_retreat.alternative_price is RetreatAlternativePrice.BLOOD)
        pc_injury_budget=self.executed_actions+blood+warped_form_target_budget(
            self.source_scenario,self.npc_warped_form_counts,pc_targets=True,
            actions=self.executed_actions,started_rounds=self.started_rounds)
        npc_injury_budget=self.executed_actions+warped_form_target_budget(
            self.source_scenario,self.npc_warped_form_counts,pc_targets=False,
            actions=self.executed_actions,started_rounds=self.started_rounds)
        if len(self.defeated_pc_ids) > pc_injury_budget:
            raise ValueError('confirmed deaths cannot exceed actual source injury opportunities')
        validate_near_miss_counts(self.near_miss_burn_counts, self.source_scenario,
            trials=1, burn_trials=None,
            actions=pc_injury_budget)
        validate_glorious_counts(self.glorious_spend_counts,self.source_scenario,
            trials=1,spend_trials=None)
        validate_oath_fate_budget(self.oath_counts,self.source_scenario,self.glorious_spend_counts,
            self.aim,trials=1)
        validate_help_counts(self.help_action_counts,self.source_scenario,trials=1,help_trials=None,
            actions=self.executed_actions,started_rounds=self.started_rounds)
        validate_ally_recover_counts(self.ally_recover_action_counts,self.source_scenario,trials=1,
            recover_trials=None,actions=self.executed_actions,started_rounds=self.started_rounds)
        validate_potion_use_counts(self.potion_use_counts,self.source_scenario,trials=1,
            actions=self.executed_actions,started_rounds=self.started_rounds)
        validate_pc_ranged_counts(self.pc_ranged_counts,self.source_scenario,
            actions=self.executed_actions,started_rounds=self.started_rounds,help_counts=self.help_action_counts,
            rapid_reload_counts=self.rapid_reload_counts)
        validate_npc_ranged_counts(self.npc_ranged_counts,self.source_scenario,
            actions=self.executed_actions,started_rounds=self.started_rounds,rapid_reload_counts=self.rapid_reload_counts)
        validate_magic_counts(self.magic_counts,self.source_scenario,trials=1,
            actions=self.executed_actions,started_rounds=self.started_rounds,
            unsupported_trials=int(self.outcome is PcMeleeOutcome.UNSUPPORTED_PATH))
        validate_automatic_action_budget(self.help_action_counts,self.ally_recover_action_counts,
            self.source_scenario,started_rounds=self.started_rounds,potion_counts=self.potion_use_counts,
            magic_counts=self.magic_counts,pc_extra_counts=self.pc_extra_attack_counts,aim_counts=self.aim,
            rapid_reload_counts=self.rapid_reload_counts,pc_ranged_counts=self.pc_ranged_counts,
            music_counts=self.music_counts,oath_counts=self.oath_counts)
        validate_npc_help_counts(self.npc_help_action_counts,self.source_scenario,trials=1,
            help_trials=None,actions=self.executed_actions,started_rounds=self.started_rounds)
        validate_npc_recover_counts(self.npc_recover_action_counts,self.source_scenario,trials=1,
            recover_trials=None,actions=self.executed_actions,started_rounds=self.started_rounds,
            warped_form_counts=self.npc_warped_form_counts)
        validate_npc_action_budget(self.npc_extra_attack_counts,self.npc_help_action_counts,
            self.npc_recover_action_counts,started_rounds=self.started_rounds,ranged_counts=self.npc_ranged_counts,
            scenario=self.source_scenario,
            rapid_reload_counts=self.rapid_reload_counts,npc_aim_counts=self.npc_aim_counts,
            music_counts=self.music_counts,oath_counts=self.oath_counts)
        if sum(item.count for item in (*self.help_action_counts,*self.ally_recover_action_counts,
                *self.npc_help_action_counts,*self.npc_recover_action_counts,*(row for row in self.potion_use_counts or () if row.actor_id in self.source_scenario.pc_activation_order)))+2*(extras+pc_extras)+(self.aim.total_action_count if self.aim is not None else 0)+sum(row.count for row in self.npc_aim_counts or ())+sum(row.casting_actions for row in self.magic_counts or ())+sum(row.shots+row.reload_actions for row in self.npc_ranged_counts or ())+sum(row.shots+row.reload_actions for row in self.pc_ranged_counts or ())+sum(row.actions+row.pickups for row in self.music_counts or ())+sum(row.prayers for row in self.oath_counts or ())>self.executed_actions:
            raise ValueError('Help, ally Recover and primary/extra Attacks cannot consume the same action')
        validate_npc_exit_counts(self.npc_exit_counts,self.source_scenario,trials=1,exit_trials=None)
        if sum(item.count for item in self.npc_exit_counts)>npc_injury_budget:
            raise ValueError('NPC exits exceed actual source injury opportunities')

    @property
    def total_immediate_attack_count(self) -> int:
        return sum(row.count for row in self.immediate_attack_counts or ())


@dataclass(frozen=True, slots=True)
class PcMeleeOutcomeCounts:
    objective_achieved: int
    party_defeated: int
    round_limit: int
    unsupported_path: int

    def __post_init__(self) -> None:
        for name in self.__dataclass_fields__:
            value = getattr(self, name)
            if type(value) is not int:
                raise TypeError('outcome counts must be integers')
            if value < 0:
                raise ValueError('outcome counts must be nonnegative')


@dataclass(frozen=True, slots=True)
class PcMeleeSimulationResult:
    source_request: PcMeleeSimulationRequest
    records: tuple[PcMeleeTrialRecord, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.source_request, PcMeleeSimulationRequest):
            raise TypeError('simulation result requires its typed source request')
        replace(self.source_request)
        if not isinstance(self.records, (tuple, list)):
            raise TypeError('records require an ordered tuple or list')
        if not all(isinstance(record, PcMeleeTrialRecord) for record in self.records):
            raise TypeError('records must contain PcMeleeTrialRecord values')
        records = tuple(sorted(self.records, key=lambda record: record.trial_index))
        if len(records) != self.source_request.trials:
            raise ValueError('simulation must account for every requested trial')
        for index, record in enumerate(records):
            replace(record)
            if record.trial_index != index or record.seed != self.source_request.seed_for(index):
                raise ValueError('missing/duplicate trial index or foreign seed')
            if record.source_scenario != self.source_request.scenario:
                raise ValueError('trial belongs to another complete scenario')
        object.__setattr__(self, 'records', records)

    @property
    def outcome_counts(self) -> PcMeleeOutcomeCounts:
        counts = Counter(record.outcome for record in self.records)
        return PcMeleeOutcomeCounts(*(counts[outcome] for outcome in (
            PcMeleeOutcome.OBJECTIVE_ACHIEVED, PcMeleeOutcome.PARTY_DEFEATED,
            PcMeleeOutcome.ROUND_LIMIT, PcMeleeOutcome.UNSUPPORTED_PATH)))

    @property
    def total_action_count(self) -> int:
        return sum(record.executed_actions for record in self.records)

    @property
    def total_immediate_attack_count(self) -> int:
        return sum(record.total_immediate_attack_count for record in self.records)

    @property
    def total_started_round_count(self) -> int:
        return sum(record.started_rounds for record in self.records)

    @property
    def total_completed_round_count(self) -> int:
        return sum(record.completed_rounds for record in self.records)
