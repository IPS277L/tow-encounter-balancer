"""Actual allied defenders and printed Fearsome share the same retreat receipt."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_feigned_flight_native import scene
from tests.integration.test_feigned_flight_morr_native import missed_attack
from tests.integration.test_pc_morr_combat import start_attack,finish_turn
from tests.integration.test_pc_miracle_revival import settle
from tests.integration.test_casting_window_native import PrefixDice
from tests.support.talent_sources import paid_talent
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_feigned_flight_models import execute_pc_feigned_flight
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
from towr.domain.pc_mount_models import CombatMount,RiderKind,DEMIGRYPH_FEARSOME_RULE_ID,GREAT_STAG_FEARSOME_RULE_ID
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step


class FeignedFlightSourceNativeTests(TestCase):
    def assert_cold_once(self,step):
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,step.state)
        with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(step.state,step.proof)

    def test_allied_generated_defender_uses_its_actual_turn_and_physical_retreat(self):
        source=scene()
        enemy=npc().participant('minion1')
        ally=replace(npc(),talents=(paid_talent(TalentId.FEIGNED_FLIGHT),)).participant(
            'ally',side=CombatSide.PLAYERS_AND_ALLIES)
        source=replace(source,enemies=(enemy,),npc_allies=(ally,),enemy_target_priority=('ally','pc1'),
            npc_defeat_decisions=(MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KILLED,True),
                MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KILLED,True)))
        before=prepare_pc_melee_state(source)
        # Complete both actual player-side turns. Each real MISS must settle
        # its own mandatory Staggered before another turn may start.
        for actor in ('pc1','ally'):
            before=start_attack(before)
            self.assertEqual(before.round_state.active_turn.actor_id,actor)
            before=finish_turn(settle(missed_attack(before)))
        before=settle(missed_attack(start_attack(before)))
        proof=execute_pc_feigned_flight(before,PrefixDice(()),retreat=True)
        self.assertIsNotNone(proof)
        self.assertEqual(proof.actor_id,'ally')
        step=complete_pc_melee_step(before,proof)
        self.assertIsNotNone(proof.ground)
        self.assertIn('ally',step.state.battlefield.spatial.gave_ground_entity_ids)
        self.assertEqual(step.state.round_state,before.round_state)
        self.assertEqual(pc_actor_injury(step.state,'ally').wounds,pc_actor_injury(before,'ally').wounds)
        self.assert_cold_once(step)

    def test_real_fearsome_mount_breaks_a_feigned_defender_after_its_missed_attack(self):
        for mount,rule in ((CombatMount.DEMIGRYPH,DEMIGRYPH_FEARSOME_RULE_ID),
                (CombatMount.GREAT_STAG,GREAT_STAG_FEARSOME_RULE_ID)):
            with self.subTest(mount=mount):
                source=scene()
                source=replace(source,facts=replace(source.facts,unmounted=False),
                    party=(replace(source.party[0],mount=mount,rider_kind=RiderKind.HUMAN),))
                before=settle(missed_attack(start_attack(prepare_pc_melee_state(source))))
                proof=execute_pc_feigned_flight(before,PrefixDice(()),retreat=True)
                self.assertIsNotNone(proof)
                self.assertIsNotNone(proof.ground)
                application,=proof.after_give_ground_results
                self.assertEqual(application.source_rule_id,rule)
                step=complete_pc_melee_step(before,proof)
                self.assertTrue(step.state.enemy('minion1').state.injury.conditions.has(Condition.BROKEN))
                self.assertEqual(step.state.round_state,before.round_state)
                self.assert_cold_once(step)

