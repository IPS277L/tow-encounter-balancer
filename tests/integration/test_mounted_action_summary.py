"""All three actual actions survive trial/aggregate observation without relabelling."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_fight_as_one_native import source,Ones,raw
from tests.support.talent_sources import paid_talent
from tests.unit.test_talent_actor_source import npc
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeScenarioResult,PcAttackProof
from towr.domain.pc_mount_models import CombatMount,RiderKind
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import CombatActionSlotResult
from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step
from towr.simulation._pc_melee_observations import collect_pc_journal_counts
from towr.simulation._pc_melee_trial_observer import build_pc_melee_trial_record
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest,PcMeleeSimulationResult
from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation
from towr.simulation.pc_companion_statistics import companion_observations
from towr.simulation.pc_musician_statistics import musician_observations
from towr.simulation.pc_oath_statistics import oath_observations
from towr.simulation.pc_npc_ally_statistics import observe_npc_allies
from towr.simulation.pc_melee_simulation import _rapid_reload_observations,_immediate_attack_observations


class MountedActionSummaryTests(TestCase):
    def test_real_three_action_npc_chain_reaches_trial_and_summary_without_legacy_extra_policy(self):
        description=source(role='enemy',mount=CombatMount.GREAT_STAG)
        description=replace(description,party=tuple(replace(row,pc=replace(row.pc,toughness=3,
            weapon_skill=1,defence=1,agility=1,athletics=1)) for row in description.party),
            enemies=(replace(npc(),weapon_skill=6,melee=6,strength=6,toughness=20,
                talents=(paid_talent(TalentId.FIGHT_AS_ONE),),mount=CombatMount.GREAT_STAG,
                rider_kind=RiderKind.HUMAN).participant('minion1'),))
        class WoundNine(Ones):
            values=()
            def after_step(self,step):
                actual=raw(step)
                if (type(actual) is CombatActionSlotResult and step.state.round_state.active_turn.actor_id=='minion1'
                        and actual.slot.index==1):self.values=iter((1,1,1,1,1,1,1,9))
            def randint(self,low,high):return next(self.values,1) if self.values else super().randint(low,high)
        rng=WoundNine();steps=[]
        def consume(before,proof):
            step=complete_pc_melee_step(before,proof);steps.append(step);rng.after_step(step)
            return step.state
        def complete(after,stop,aftermath):return PcMeleeScenarioResult(description,tuple(steps),stop.outcome,stop.unsupported,aftermath=aftermath)
        result=_run_pc_melee_loop(prepare_pc_melee_state(description),rng,consume,complete)
        attacks=tuple(raw(step) for step in result.steps if type(raw(step)) is PcAttackProof
            and raw(step).request.actor_id=='minion1')
        self.assertEqual(tuple(row.execution.slot.index for row in attacks),(1,2,3))
        self.assertEqual(result.executed_actions,5)
        counts=collect_pc_journal_counts(result)
        self.assertEqual(counts.npc_extra['minion1'],0)
        request=PcMeleeSimulationRequest(description,42,1)
        record=build_pc_melee_trial_record(description,0,request.seed_for(0),result,counts,
            rapid_reload_counts=_rapid_reload_observations(result),immediate_attack_counts=_immediate_attack_observations(result),
            companion_counts=companion_observations(result),music_counts=musician_observations(result),
            oath_counts=oath_observations(result),npc_ally_counts=observe_npc_allies(result))
        self.assertEqual(record.executed_actions,5)
        summary=summarize_pc_melee_simulation(PcMeleeSimulationResult(request,(record,)))
        self.assertEqual(summary.total_action_count,5)
        self.assertEqual(summary.total_npc_extra_attack_count,0)
        with self.assertRaises(ValueError):replace(record,executed_actions=6)
        with self.assertRaises(ValueError):replace(summary,total_action_count=6)

