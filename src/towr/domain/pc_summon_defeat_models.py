"""C51: a scene GM outcome for actual Attack pairs involving a real summon."""
from towr.domain.injury_models import ProfileInjuryState
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_summon_registry_models import pc_summon


def summon_attack_pair(state, actor, target):
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    from towr.domain.faith_miracle_reinforcement_models import MiracleReinforcementArrival
    from towr.domain.pc_daemon_rift_models import daemon_defeat_disposition
    from towr.domain.pc_whistleblower_models import whistleblower_defeat_disposition
    if (daemon_defeat_disposition(state, actor, target) is not None
            or whistleblower_defeat_disposition(state,actor,target) is not None):
        return True
    return (pc_summon(state,actor) is not None or pc_summon(state,target) is not None
        or any(type(row.source.arrival) is MiracleReinforcementArrival
            for subject in (actor,target) if (row:=pc_reinforcement(state,subject)) is not None))


def _outcome(state, actor=None, target=None):
    if actor is not None and target is not None:
        from towr.domain.pc_daemon_rift_models import daemon_defeat_disposition
        if (disposition := daemon_defeat_disposition(state, actor, target)) is not None:
            return disposition
        from towr.domain.pc_whistleblower_models import whistleblower_defeat_disposition
        if (disposition := whistleblower_defeat_disposition(state,actor,target)) is not None:
            return disposition
    context=None if state.source.battlefield is None else state.source.battlefield.faith_context
    outcome=None if context is None else context.summon_defeat_disposition
    if outcome is None:
        raise ValueError('a possibly defeating summon Attack needs its explicit scene GM outcome before RNG')
    if type(outcome) is not NpcDefeatDisposition:
        raise TypeError('creature defeat requires its exact scene GM disposition enum before RNG')
    if outcome not in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
        raise ValueError('creature defeat permits only the scene GM killed or knocked_out outcome before RNG')
    return outcome


def validate_pc_summon_defeat_source(state, actor, kernel):
    if not summon_attack_pair(state,actor,kernel.target_id):return
    body=kernel.target_state
    if type(body) is not ProfileInjuryState:return
    from towr.domain.attack_models import ConditionImpactSpec
    from towr.domain.condition_models import Condition
    impact=kernel.attack.impact_spec
    if type(impact) is ConditionImpactSpec and impact.condition is not Condition.STAGGERED:
        return  # Net/Oil's special Condition does not itself inflict a Wound.
    if kernel.fixed_character_wound is not None:
        # A validated Headsman execution already has its mandatory printed
        # death source; C51 does not add a competing optional GM decision.
        from dataclasses import replace
        replace(kernel)
        return
    # A profile Wound is one plus the real positive extra-Wound sources.
    # Do not require a defeat outcome for a body that cannot yet be defeated.
    maximum=1+sum(source.count for source in kernel.additional_profile_wounds)
    if body.wound_limit-body.wounds<=maximum:_outcome(state, actor, kernel.target_id)


def pc_summon_profile_defeat_decision(state, attack):
    request=attack.request
    if not summon_attack_pair(state,request.actor_id,request.target_id):
        raise ValueError('summon defeat source cannot replace an unrelated original Attack pair')
    from towr.domain.pc_monstrosity_models import actual_profile_attack_wound
    result=actual_profile_attack_wound(state,attack)
    if result is None or not result.wounds_inflicted or not result.state.defeated:return None
    return MinionDefeatDecision(request.actor_id,request.target_id,_outcome(state, request.actor_id, request.target_id),True)
