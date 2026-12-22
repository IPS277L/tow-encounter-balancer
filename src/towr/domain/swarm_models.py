"""Finite Swarm injury and extermination (GM1.1 VII134/160; PG1.4 V110)."""
from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.injury_models import ProfileInjuryState

from towr.domain.exacting_test_models import ExactingTestProgress


SWARM_RULE_ID = 'RULE-NPC-025:swarm'
SWARM_EXTERMINATION_RULE_ID = SWARM_RULE_ID + ':extermination'
SWARM_SERIES_RULE_ID = SWARM_RULE_ID + ':theyre-everywhere'


@dataclass(frozen=True, slots=True)
class SwarmSource:
    extermination_successes: int
    gm_confirmation_id: str
    protection_threshold: int | None = None

    def __post_init__(self):
        if type(self.extermination_successes) is not int or self.extermination_successes < 1:
            raise ValueError('Swarm requires its actual positive extermination threshold')
        if type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip():
            raise TypeError('Swarm requires an exact confirmed source')
        if self.protection_threshold is not None and (type(self.protection_threshold) is not int
                or not 1 <= self.protection_threshold <= 10):
            raise TypeError('Swarm Protection override requires the actual threshold in 1..10')


class SwarmDefeatKind(str, Enum):
    EXTERMINATION = 'extermination'
    HAZARD = 'hazard'
    ZONE_ATTACK = 'zone_attack'
    VEHICLE_WRECK = 'vehicle_wreck'


@dataclass(frozen=True, slots=True)
class SwarmDefeatCause:
    source_id: str
    kind: SwarmDefeatKind

    def __post_init__(self):
        if type(self.source_id) is not str or not self.source_id.strip():
            raise TypeError('Swarm defeat retains its actual completed source identifier')
        if type(self.kind) is not SwarmDefeatKind:
            raise TypeError('Swarm defeat requires its exact printed cause kind')

    @property
    def rule_id(self):
        return SWARM_RULE_ID + ':' + self.kind.value


@dataclass(frozen=True, slots=True)
class SwarmExterminationImpactSpec:
    actor_id: str
    target_id: str
    rule_id: str = SWARM_EXTERMINATION_RULE_ID

    def __post_init__(self):
        if (any(type(value) is not str or not value.strip() for value in (self.actor_id,self.target_id))
                or self.actor_id == self.target_id or self.rule_id != SWARM_EXTERMINATION_RULE_ID):
            raise ValueError('Extermination requires an actual distinct contributor and Swarm target')


def initial_profile_swarm_state(actor_id, source):
    from towr.domain.condition_models import Condition, ConditionImmunity, ConditionState
    from towr.domain.injury_models import ProfileInjuryState
    if type(source) is not SwarmSource:
        raise TypeError('Swarm injury requires its actual source')
    replace(source)
    if type(actor_id) is not str or not actor_id.strip():
        raise TypeError('Swarm requires its actual actor identifier')
    conditions = ConditionState(immunities=tuple(ConditionImmunity(condition,source_swarm=source)
        for condition in Condition))
    return ProfileInjuryState(0,1,conditions,
        swarm_progress=ExactingTestProgress(actor_id+':extermination',source.extermination_successes))


def is_swarm_injury(injury):
    return getattr(injury,'swarm_progress',None) is not None


def swarm_progress_value(injury, distribution):
    """Expected fraction of one Swarm's extermination target for advice only."""
    progress = injury.swarm_progress
    remaining = progress.required_successes-progress.accumulated_successes
    return sum(chance*min(remaining,successes)/progress.required_successes
        for successes,chance in enumerate(distribution))


def swarm_direct_defeat(injury, source_id, kind):
    """Apply one actual terminal source without inventing a Wound."""
    from towr.domain.injury_models import ProfileInjuryState
    if type(injury) is not ProfileInjuryState or not is_swarm_injury(injury) or injury.defeated:
        raise ValueError('Swarm defeat requires its actual surviving Swarm body')
    return replace(injury,defeated=True,defeat_cause=SwarmDefeatCause(source_id,kind))


def complete_swarm_progress(injury, result):
    from towr.domain.exacting_test_models import ExactingTestContributionResult
    if (not is_swarm_injury(injury) or injury.defeated or type(result) is not ExactingTestContributionResult
            or result.previous_progress != injury.swarm_progress):
        raise ValueError('Swarm extermination retains its actual incomplete Exacting Test')
    if result.progress.completed:
        return replace(injury,swarm_progress=result.progress,defeated=True,
            defeat_cause=SwarmDefeatCause(result.request_id,SwarmDefeatKind.EXTERMINATION))
    return replace(injury,swarm_progress=result.progress)


def swarm_paid_attack(state,actor,target,action_id):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.turn_models import CombatActionKind,ManoeuvreKind
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id!=actor or not is_swarm_injury(pc_actor_injury(state,target)):
        return False
    slot=len(turn.action_slots) or 1
    if turn.action_slots and (turn.action_slots[-1].closed or (
            turn.action_slots[-1].declaration.kind is not CombatActionKind.ATTACK
            and turn.action_slots[-1].declaration.manoeuvre is not ManoeuvreKind.CHARGE)):
        return False
    return action_id == pc_melee_action_id(state,actor)+(f':attack{slot}' if slot>1 else '')


@dataclass(frozen=True,slots=True)
class SwarmMagicDefeat:
    target_id: str
    previous: "ProfileInjuryState"
    state: "ProfileInjuryState"

    def __post_init__(self):
        if type(self.target_id) is not str or not self.target_id.strip():
            raise ValueError("Swarm magical defeat needs its actual target")
        if not is_swarm_injury(self.previous) or not is_swarm_injury(self.state) or self.previous.defeated or not self.state.defeated:
            raise ValueError('Swarm magical defeat retains its actual surviving and defeated progress')
        if self.state != swarm_direct_defeat(self.previous,self.state.defeat_cause.source_id,self.state.defeat_cause.kind):
            raise ValueError('Swarm magical defeat cannot alter its actual progress')
