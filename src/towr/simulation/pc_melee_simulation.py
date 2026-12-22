"""Independent PC encounters; retain observations, discard the battle journal."""
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.simulation.pc_npc_ally_statistics import observe_npc_allies
from towr.simulation.pc_ranged_statistics import PcRangedCount,pc_ranged_count_actors

from towr.simulation.pc_npc_ranged_statistics import PcNpcRangedCount
from towr.simulation.pc_extra_attack_statistics import PcExtraAttackCount,pc_extra_attack_actors
from towr.simulation.pc_rapid_reload_statistics import (
    PcRapidReloadCount, rapid_reload_count_actors, npc_aim_count_actors,
)
from towr.simulation.pc_immediate_attack_statistics import (
    PcImmediateAttackCount, immediate_attack_count_actors,
)
from towr.simulation.pc_companion_statistics import companion_observations
from towr.simulation.pc_musician_statistics import musician_observations
from towr.simulation.pc_oath_statistics import oath_observations

from collections.abc import Callable
from dataclasses import replace
from random import Random

from towr.domain.fate_models import FateSpendKind
from towr.domain.pc_melee_models import validate_pc_melee_scenario_admission
from towr.domain.pc_melee_result_models import PcMeleeScenarioResult, PcAttackProof
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.rules.dice import RandomSource
from towr.simulation.pc_melee_models import (
    PcMeleeSimulationRequest, PcMeleeSimulationResult, PcMeleeTrialRecord, PcNearMissBurnCount, PcGloriousSpendCount,
    PcAimCount, PcAimCounts, pc_has_aim_capability, PcPotionUseCount, PcMagicCount,
    PcHelpActionCount, PcAllyRecoverActionCount, PcNpcExitCount, PcNpcHelpActionCount, PcNpcExtraAttackCount, PcNpcRecoverActionCount, PcNpcWarpedFormCount,
)


def _rapid_reload_observations(result):
    from towr.domain.pc_aim_models import PcAimProof
    from towr.domain.pc_npc_aim_models import PcNpcAimProof
    actors=rapid_reload_count_actors(result.source)
    if not actors:
        return None
    counts=dict.fromkeys(actors,0)
    seen=set()
    for step in result.steps:
        proof=pc_melee_proof_event(step.proof)
        slot=(proof.execution.slot if type(proof) is PcAttackProof else proof.result.slot
            if type(proof) in (PcAimProof,PcNpcAimProof) else None)
        if slot is None or slot.rapid_reload is None:
            continue
        replace(slot)
        grant=slot.rapid_reload
        if grant.actor_id not in counts:
            non_roster = {ally.state.actor_id for ally in result.source.npc_allies}
            non_roster.update(row.source.actor_id for row in result.state.reinforcements)
            if grant.actor_id in non_roster:
                continue  # Allied and arrived NPC actions are outside original-roster counters.
        if slot.index!=2 or not slot.executed or grant.actor_id not in counts:
            raise ValueError('Rapid Reload observation lacks its actual executed owned action2')
        key=(grant.actor_id,grant.round_number,grant.slot_request_id)
        if key in seen:
            raise ValueError('one Rapid Reload grant cannot be observed twice')
        seen.add(key)
        counts[grant.actor_id]+=1
    return tuple(PcRapidReloadCount(actor,counts[actor]) for actor in actors)


def _immediate_attack_observations(result):
    """Observe actual free strikes only after the caller validates full replay."""
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    actors = immediate_attack_count_actors(result.source)
    counts = dict.fromkeys(actors, 0)
    seen = set()
    for step in result.steps:
        proof = pc_melee_proof_event(step.proof)
        if type(proof) is not PcImmediateStrikeProof:
            continue
        replace(proof)
        request = proof.request
        if request.actor_id in tuple(ally.state.actor_id for ally in result.source.npc_allies):continue
        from towr.domain.pc_interceptor_models import PcInterceptorDecisionProof
        expected_id=(request.grant.id+':strike' if type(request.decision) is PcInterceptorDecisionProof else request.grant.id)
        if request.actor_id not in counts:
            initial=(*result.source.pc_activation_order,*result.source.npc_activation_order)
            if request.actor_id not in initial:
                # Arrivals keep their genuine native receipts; the public
                # aggregate retains the initial-owner roster of this family.
                from towr.domain.pc_actor_models import pc_actor_npc_snapshot
                pc_actor_npc_snapshot(result.state,request.actor_id)
                continue
        if request.actor_id not in counts or request.id != expected_id:
            raise ValueError('immediate Attack observation requires its actual owner and grant')
        if request.grant.id in seen:
            raise ValueError('one immediate Attack grant cannot be observed twice')
        seen.add(request.grant.id)
        counts[request.actor_id] += 1
    return tuple(PcImmediateAttackCount(actor, counts[actor]) for actor in actors) if actors else None


def run_pc_melee_trial(request: PcMeleeSimulationRequest, trial_index: int, *,
                       rng_factory: Callable[[int], RandomSource] = Random) -> PcMeleeTrialRecord:
    if not isinstance(request, PcMeleeSimulationRequest):
        raise TypeError('trial requires a PcMeleeSimulationRequest')
    replace(request)
    if not callable(rng_factory):
        raise TypeError('rng_factory must be callable')
    seed = request.seed_for(trial_index)
    result = run_pc_melee_scenario(request.scenario, rng_factory(seed))
    if type(result) is not PcMeleeScenarioResult:
        raise TypeError('PC encounter runner must return a typed result')
    # Admit the actual journal before collecting transient receipt counters.
    # Projection verifies proofs without executing tests or consuming RNG again.
    replace(result)
    validate_pc_melee_scenario_admission(result.source)
    if result.source != request.scenario:
        raise ValueError('PC encounter result belongs to another source')
    from towr.simulation._pc_melee_observations import collect_pc_journal_counts
    counts=collect_pc_journal_counts(result)
    from towr.simulation._pc_melee_trial_observer import build_pc_melee_trial_record
    return build_pc_melee_trial_record(request.scenario,trial_index,seed,result,counts,
        rapid_reload_counts=_rapid_reload_observations(result),
        immediate_attack_counts=_immediate_attack_observations(result),
        companion_counts=companion_observations(result), music_counts=musician_observations(result),
        oath_counts=oath_observations(result), npc_ally_counts=observe_npc_allies(result))


def _run_prepared_pc_trial(request,trial_index,prepared,*,rng_factory=Random):
    """One owned internal run; external journal admission remains above."""
    from towr.engine.pc_prepared import run_prepared_pc_melee
    from towr.simulation._pc_melee_trial_observer import PcMeleeTrialObserver
    seed=request.seed_for(trial_index)
    observer=PcMeleeTrialObserver(request.scenario)
    result=run_prepared_pc_melee(prepared,rng_factory(seed),on_transition=observer.observe)
    try:
        return observer.record(trial_index,seed,result)
    finally:
        result.close()


def _outward_simulation_request(original,snapshot):
    """Preserve public source identity unless caller code changed its input."""
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if original != snapshot:
        return snapshot
    try:
        validate_pc_melee_source_types(original,snapshot)
    except (TypeError,ValueError):
        return snapshot
    return original



def run_pc_melee_simulation(request: PcMeleeSimulationRequest, *,
                            rng_factory: Callable[[int], RandomSource] = Random,
                            on_trial_complete: Callable[[PcMeleeTrialRecord], None] | None = None) -> PcMeleeSimulationResult:
    if not isinstance(request, PcMeleeSimulationRequest):
        raise TypeError('simulation requires a PcMeleeSimulationRequest')
    replace(request)
    if not callable(rng_factory):
        raise TypeError('rng_factory must be callable')
    if on_trial_complete is not None and not callable(on_trial_complete):
        raise TypeError('on_trial_complete must be callable')
    from copy import deepcopy
    from towr.engine.pc_prepared import prepare_pc_melee_scenario
    # Callback/RNG closures can retain the caller's request. They never receive
    # the private prepared source or the records retained for final aggregation.
    original_request=request
    request=deepcopy(request)
    prepared=prepare_pc_melee_scenario(request.scenario)
    records = []
    for index in range(request.trials):
        record = _run_prepared_pc_trial(request,index,prepared,rng_factory=rng_factory)
        records.append(record)
        if on_trial_complete is not None:
            on_trial_complete(deepcopy(record))
    return PcMeleeSimulationResult(_outward_simulation_request(original_request,request),tuple(records))
