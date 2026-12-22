"""Compact observations from canonical transitions of an engine-owned trial.

Only counters, receipt identities, the initial clock and the latest frame are
retained. Required mechanical proof history remains owned by the engine.
External journal admission stays in the reference trial runner.
"""
from dataclasses import dataclass
from types import SimpleNamespace

from towr.domain.fate_models import FateSpendKind
from towr.domain.pc_magic_actor_models import magic_count_actors
from towr.domain.pc_magic_models import PcMagicUnsupported
from towr.simulation._pc_melee_observations import PcJournalCounts, observe_pc_journal_step
from towr.simulation.pc_aftermath_statistics import observe_aftermath
from towr.simulation.pc_companion_statistics import companion_count_sources, companion_observations
from towr.simulation.pc_musician_statistics import PcMusicianObserver
from towr.simulation.pc_npc_ally_statistics import PcNpcAllyObserver
from towr.simulation.pc_oath_statistics import oath_count_actors, oath_observations
from towr.simulation.pc_ranged_statistics import PcRangedCount, pc_ranged_count_actors
from towr.simulation.pc_npc_ranged_statistics import PcNpcRangedCount
from towr.simulation.pc_extra_attack_statistics import PcExtraAttackCount, pc_extra_attack_actors
from towr.simulation.pc_rapid_reload_statistics import rapid_reload_count_actors, npc_aim_count_actors
from towr.simulation.pc_immediate_attack_statistics import immediate_attack_count_actors
from towr.simulation.pc_melee_models import (
    PcMeleeTrialRecord, PcNearMissBurnCount, PcGloriousSpendCount,
    PcAimCount, PcAimCounts, pc_has_aim_capability, PcPotionUseCount, PcMagicCount,
    PcHelpActionCount, PcAllyRecoverActionCount, PcNpcExitCount, PcNpcHelpActionCount,
    PcNpcExtraAttackCount, PcNpcRecoverActionCount, PcNpcWarpedFormCount,
)


def build_pc_melee_trial_record(scenario, trial_index, seed, result, counts, *,
        rapid_reload_counts, immediate_attack_counts, companion_counts,
        music_counts, oath_counts, npc_ally_counts):
    """One wiring owner for reference-journal and streaming observations."""
    aim = None
    if pc_has_aim_capability(scenario):
        aim = PcAimCounts(tuple(PcAimCount(member.actor_id,counts.aim[member.actor_id])
                for member in scenario.party),
            tuple(PcAimCount(member.actor_id,
                sum(spend.kind is FateSpendKind.SECOND_ACTION for spend in result.state.participant(member.actor_id).fate.spends)
                -sum(spend.kind is FateSpendKind.SECOND_ACTION for spend in member.fate.spends))
                for member in scenario.party))
    from towr.simulation.pc_melee_models import scenario_potion_inventory
    inventory=scenario_potion_inventory(scenario)
    potion_counts = (tuple(PcPotionUseCount(actor,item.id,counts.potion[actor,item.id])
        for actor,item in inventory) if inventory else None)
    magic_counts = None
    magic_actors=magic_count_actors(scenario)
    if magic_actors:
        magic_counts = tuple(PcMagicCount(actor,
            counts.casting_starts[actor],counts.casting_completions[actor],counts.miscasts[actor],
            int(type(result.unsupported) is PcMagicUnsupported
                and result.unsupported.reason=='pc_magic_miscast_unresolved'
                and result.unsupported.actor_id==actor)) for actor in magic_actors)
    npc_aim_actors=npc_aim_count_actors(scenario)
    ranged_actors=pc_ranged_count_actors(scenario)
    ranged_npcs=tuple(policy.actor_id for policy in scenario.npc_ranged_policies
        if policy.actor_id in scenario.enemy_activation_order)
    from towr.domain.pc_fascinating_rift_models import rift_departed_actor_ids
    rift_departures = rift_departed_actor_ids(result.state)
    from towr.domain.pc_group_retreat_models import retreat_departed_pc_ids,group_retreat_completed
    retreat_departures=retreat_departed_pc_ids(result.state)
    deaths = result.defeated_pc_ids
    return PcMeleeTrialRecord(scenario, trial_index, seed, result.outcome,
        result.executed_actions, result.started_rounds, result.completed_rounds, deaths,
        tuple(PcNearMissBurnCount(member.actor_id,
            len(result.state.participant(member.actor_id).fate.burns)-len(member.fate.burns))
            for member in scenario.party),
        tuple(PcGloriousSpendCount(member.actor_id,
            sum(spend.kind is FateSpendKind.GLORIOUS_TEST for spend in result.state.participant(member.actor_id).fate.spends)
            -sum(spend.kind is FateSpendKind.GLORIOUS_TEST for spend in member.fate.spends))
            for member in scenario.party),
        tuple(PcHelpActionCount(member.actor_id,counts.pc_help[member.actor_id])
            for member in scenario.party),
        tuple(PcAllyRecoverActionCount(member.actor_id,counts.ally_recover[member.actor_id])
            for member in scenario.party),
        tuple(PcNpcExitCount(enemy.state.actor_id,int(enemy.state.actor_id in result.exited_npc_ids))
            for enemy in scenario.enemies),
        tuple(PcNpcHelpActionCount(enemy.state.actor_id,counts.npc_help[enemy.state.actor_id])
            for enemy in scenario.enemies),
        tuple(PcNpcExtraAttackCount(enemy.state.actor_id,counts.npc_extra[enemy.state.actor_id])
            for enemy in scenario.enemies),
        tuple(PcNpcRecoverActionCount(enemy.state.actor_id,counts.npc_recover[enemy.state.actor_id])
            for enemy in scenario.enemies),
        tuple(PcNpcWarpedFormCount(enemy.state.actor_id,counts.warped_form[enemy.state.actor_id])
            for enemy in scenario.enemies), aim=aim,potion_use_counts=potion_counts,
        rift_departed_pc_ids=tuple(member.actor_id for member in scenario.party
            if member.actor_id in rift_departures and member.actor_id not in deaths),
        retreated_pc_ids=tuple(member.actor_id for member in scenario.party if member.actor_id in retreat_departures and member.actor_id not in deaths),
        group_retreat_completed=group_retreat_completed(result.state),
        magic_counts=magic_counts,
        rapid_reload_counts=rapid_reload_counts,
        immediate_attack_counts=immediate_attack_counts,
        companion_counts=companion_counts,
        music_counts=music_counts,
        oath_counts=oath_counts,
        npc_aim_counts=(tuple(PcAimCount(actor,counts.npc_aim[actor]) for actor in npc_aim_actors)
            if npc_aim_actors else None),
        pc_extra_attack_counts=(tuple(PcExtraAttackCount(member.actor_id,counts.pc_extra[member.actor_id])
            for member in scenario.party) if pc_extra_attack_actors(scenario) else None),
        pc_ranged_counts=(tuple(PcRangedCount(actor,counts.pc_shots[actor],counts.pc_bonus_shots[actor],
            counts.pc_ranged_help[actor],counts.pc_bonus_help[actor],counts.pc_reload[actor],counts.pc_swaps[actor])
            for actor in ranged_actors) if ranged_actors else None),
        npc_ally_counts=npc_ally_counts,
        aftermath_counts=observe_aftermath(result),
        npc_ranged_counts=(tuple(PcNpcRangedCount(actor,counts.npc_shots[actor],counts.npc_bonus_shots[actor],
            counts.npc_reload[actor]) for actor in ranged_npcs) if ranged_npcs else None))


@dataclass(frozen=True, slots=True)
class _TransitionObservation:
    source: object
    proof: object
    state: object


@dataclass(frozen=True, slots=True)
class _ProofObservation:
    proof: object
    source: object


class PcMeleeTrialObserver:
    """A single append-only trial; never retain its full before/after journal."""

    def __init__(self, scenario):
        self.scenario = scenario
        self.counts = PcJournalCounts()
        self._ranged_actors = pc_ranged_count_actors(scenario)
        self._music = PcMusicianObserver(scenario)
        self._allies = PcNpcAllyObserver(scenario)
        self._has_companions = bool(companion_count_sources(scenario))
        self._has_oaths = bool(oath_count_actors(scenario))
        self._has_rapid = bool(rapid_reload_count_actors(scenario))
        self._has_immediate = bool(immediate_attack_count_actors(scenario))
        self._initial_clock = None
        self._source_owner = None
        self._last_after = None
        self._observed = 0
        self._closed = False

    @property
    def observed_transitions(self):
        return self._observed

    def observe(self, before, proof, after):
        if self._closed:
            raise ValueError('a completed trial cannot receive another transition')
        if self._last_after is not None and before is not self._last_after:
            raise ValueError('trial observations must follow their actual preceding frame')
        if (len(before.history) != self._observed or len(after.history) != self._observed + 1
                or after.history[-1] is not proof):
            raise ValueError('trial observation must append exactly its actual canonical proof')
        if self._source_owner is None:
            if before.source != self.scenario:
                raise ValueError('trial observation belongs to another complete scenario')
            self._source_owner = before.source
            self._initial_clock = before.round_state
        if before.source is not self._source_owner or after.source is not self._source_owner:
            raise ValueError('trial observation changed the actual encounter owner')
        step = _TransitionObservation(before, proof, after)
        observe_pc_journal_step(self.counts, self._ranged_actors, step)
        self._music.observe(step)
        self._allies.observe(step)
        self._last_after = after
        self._observed += 1

    def record(self, trial_index, seed, summary):
        if (not self._observed or summary.state is not self._last_after
                or summary.source != self.scenario
                or len(summary.state.history) != self._observed):
            raise ValueError('trial summary must finish its complete actual observed prefix')
        # These existing specialized owners only need proof receipts, the
        # initial round clock and the final body/resource banks. The wrappers
        # are transient and carry no historical participant/state frames.
        needed = self._has_companions or self._has_oaths or self._has_rapid or self._has_immediate
        initial = SimpleNamespace(round_state=self._initial_clock)
        proofs = tuple(_ProofObservation(proof, initial) for proof in summary.state.history) if needed else ()
        view = SimpleNamespace(source=self.scenario, state=summary.state, steps=proofs,
            started_rounds=summary.started_rounds, executed_actions=summary.executed_actions)
        from towr.simulation.pc_melee_simulation import (
            _rapid_reload_observations, _immediate_attack_observations,
        )
        record = build_pc_melee_trial_record(self.scenario, trial_index, seed, summary, self.counts,
            rapid_reload_counts=_rapid_reload_observations(view) if self._has_rapid else None,
            immediate_attack_counts=_immediate_attack_observations(view) if self._has_immediate else None,
            companion_counts=companion_observations(view) if self._has_companions else None,
            music_counts=self._music.counts(),
            oath_counts=oath_observations(view) if self._has_oaths else None,
            npc_ally_counts=self._allies.counts(summary.state))
        self._closed = True
        self._last_after = None
        self._source_owner = None
        self._initial_clock = None
        return record

