"""A paid Lord of the Wild command uses the genuinely retained animal body."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_beast_commands import pay_command
from tests.integration.test_pc_world_prayers import initial
from tests.support.talent_sources import free_talent
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_beast_goal_models import BeastCombatGoal,BeastGoalKind
from towr.domain.pc_mount_models import CombatMount,RiderKind
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,PcAttackProof,PcWoundCompletionProof
from towr.domain.pc_faith_combat_models import PcFaithCombatProof
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_catalog import TalentId
from towr.domain.turn_models import CombatActionSlotResult
from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step


def raw(step):return step.proof.proof if type(step.proof) is PcFaithCombatProof else step.proof


def description():
    before,_=initial(PrayerId.LORD_OF_THE_WILD)
    scene=before.source;member=scene.party[0]
    member=replace(member,pc=replace(member.pc,weapon_skill=1,defence=1,toughness=3),
        mount=CombatMount.GREAT_STAG,rider_kind=RiderKind.HUMAN,
        talents=(*member.talents,free_talent(TalentId.BACK_IN_THE_SADDLE)),
        fate=replace(member.fate,rating=0,session_spend_limit=0))
    enemy=replace(npc(),weapon_skill=6,melee=6,strength=6,toughness=5,
        mount=CombatMount.DEMIGRYPH,rider_kind=RiderKind.HUMAN,
        injury_policy=TargetInjuryPolicy.CHAMPION,endurance=3).participant('minion1')
    context=scene.battlefield.faith_context;world=context.world
    offer=replace(world.beast_orders[0],beast_id='pc:mount',
        combat_goal=BeastCombatGoal(BeastGoalKind.ATTACK,target_id='minion1'))
    world=replace(world,actor_ids=tuple(dict.fromkeys((*world.actor_ids,'pc:mount'))),beast_orders=(offer,))
    return replace(scene,party=(member,),enemies=(enemy,),max_rounds=2,
        facts=replace(scene.facts,unmounted=False),
        battlefield=replace(scene.battlefield,faith_context=replace(context,world=world))),offer


class Reached(Exception):pass


class RetainedGreatStagAttackTests(TestCase):
    def _prefix(self,active=True):
        scene,offer=description()
        if not active:
            offer=replace(offer,beast_id='beast',combat_goal=None)
            context=scene.battlefield.faith_context
            scene=replace(scene,battlefield=replace(scene.battlefield,faith_context=replace(context,
                world=replace(context.world,beast_orders=(offer,)))))
        before=prepare_pc_melee_state(scene)
        state=pay_command(before,offer)
        paid=PcMeleeStep(before,state.history[-1])
        self.assertEqual(paid.state,state)
        rows=[paid]
        class Dice:
            values=iter(())
            count=0
            def randint(self,low,high):
                if (low,high)!=(1,10):raise AssertionError('only actual d10 Tests expected')
                return next(self.values,1)
            def after(self,step):
                from towr.domain.pc_demigryph_models import PcDemigryphIntentProof
                proof=raw(step)
                if type(proof) is PcDemigryphIntentProof:
                    self.values=iter((1,1,1,1,1,1,10,9))
                if type(proof) is PcWoundCompletionProof and proof.completion.wound_result.request_id.startswith('pc-melee:r1:minion1:'):
                    self.count+=1
                    if self.count==1:self.values=iter((*([1]*10),10,8,9))
                if type(proof) is CombatActionSlotResult and step.state.round_state.active_turn.actor_id=='pc:mount' and proof.slot.index==1:
                    self.values=iter((1,1,1,1,10,10,10,10,10,10,9))
        rng=Dice()
        def consume(before,proof):
            step=complete_pc_melee_step(before,proof);rows.append(step);rng.after(step)
            actual=raw(step)
            from towr.domain.pc_melee_result_models import PcTurnEndProof
            if active and type(actual) is PcTurnEndProof and actual.result.completed_turn.actor_id=='pc:mount':raise Reached
            from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
            if not active and type(actual) is PcCompanionWaitProof and actual.result.completed_turn.actor_id=='pc:mount':raise Reached
            return step.state
        def terminal(state,stop):raise AssertionError(('expected commanded retained Crown',stop,
            [(type(raw(row)).__name__,getattr(raw(row),'actor_id',None),
            (raw(row).completion.wound_result.table_roll.total) if type(raw(row)) is PcWoundCompletionProof else
            (raw(row).execution.resolution.attack.attacker_test.trace.rolled_dice,
             raw(row).execution.resolution.attack.defender_test.trace.rolled_dice if raw(row).execution.resolution.attack.defender_test else 0) if type(raw(row)) is PcAttackProof else '') for row in rows]))
        try:_run_pc_melee_loop(state,rng,consume,terminal)
        except Reached:pass
        else:self.fail('retained animal never completed its actual selected continuation')
        return rows

    def test_paid_command_preserves_body_then_uses_own_antlers_and_crown_trample(self):
        rows=self._prefix()
        attacks=tuple(row for row in rows if type(raw(row)) is PcAttackProof and raw(row).request.actor_id=='pc:mount')
        self.assertEqual(len(attacks),2)
        self.assertIsNone(raw(attacks[0]).mount_attack)
        self.assertIsNone(raw(attacks[0]).request.mount_attacker)
        self.assertEqual(raw(attacks[1]).weapon_intent.attack_skill.value,'brawn')
        self.assertTrue(raw(attacks[1]).execution.slot.crown_of_antlers.is_companion)
        self.assertFalse(attacks[0].source.mounts[0].mounted)
        self.assertEqual(attacks[0].source.companions[0].snapshot.state.injury.wounds,0)
        self.assertEqual(attacks[0].source.participant('pc').fate,attacks[-1].state.participant('pc').fate)
        cold_source,cold_proof=deepcopy((attacks[-1].source,attacks[-1].proof))
        cold=PcMeleeStep(cold_source,cold_proof).state
        self.assertEqual(cold.round_state,attacks[-1].state.round_state)
        self.assertEqual(cold.companions,attacks[-1].state.companions)
        self.assertEqual(cold.party,attacks[-1].state.party)
        self.assertEqual(cold.enemies,attacks[-1].state.enemies)
        from types import SimpleNamespace
        from towr.simulation.pc_companion_statistics import companion_observations
        final=rows[-1].state
        counts=companion_observations(SimpleNamespace(source=final.source,state=final,steps=tuple(rows),
            started_rounds=final.round_state.round_number))
        own=next(row for row in counts if row.actor_id=='pc:mount')
        self.assertEqual(own.started_turns,1)
        self.assertEqual(own.waits,0)
        # Pure prepared alternative, not a forged native history: the same paid
        # command would choose the animal's own Recover after a later MISS.
        from towr.domain.condition_models import Condition
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_companion_turn_models import companion_uses_recovery_turn,build_companion_recover
        from towr.domain.turn_models import CombatTurnStartResult,CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant
        from towr.rules.turn_resolution import reserve_combat_action_slot
        from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
        from towr.domain.pc_battlefield_movement_models import battlefield_recovered_injury
        start=next(row.state for row in rows if type(raw(row)) is CombatTurnStartResult
            and raw(row).turn.actor_id=='pc:mount')
        body=next(row for row in start.companions if row.snapshot.state.actor_id=='pc:mount')
        staggered=replace(body,snapshot=replace(body.snapshot,state=replace(body.snapshot.state,
            injury=replace(body.snapshot.state.injury,conditions=body.snapshot.state.injury.conditions.with_condition(Condition.STAGGERED)))))
        bodies=tuple(staggered if row.rider_id==staggered.rider_id else row for row in start.companions)
        prepared=MorrPhysicalView(start,dict(companions=bodies))
        self.assertTrue(companion_uses_recovery_turn(prepared))
        reserved=reserve_combat_action_slot(CombatActionSlotRequest('prepared:own-recover',start.round_state,'pc:mount',
            CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD))
        prepared=MorrPhysicalView(prepared,dict(round_state=reserved.state))
        request=build_companion_recover(prepared)
        after=battlefield_recovered_injury(staggered.snapshot.state.injury,expected_pc_standard_recover(request))
        self.assertFalse(after.conditions.has(Condition.STAGGERED))

    def test_a_narrative_order_does_not_turn_the_passive_retained_body_into_an_attacker(self):
        rows=self._prefix(False)
        self.assertFalse(any(type(raw(row)) is PcAttackProof and raw(row).request.actor_id=='pc:mount' for row in rows))
        self.assertFalse(rows[-1].source.mounts[0].mounted)
        self.assertEqual(rows[-1].source.companions[0].retained_since_round,1)
        self.assertEqual(rows[-1].source.companions,rows[-1].state.companions)
        cold_source,cold_proof=deepcopy((rows[-1].source,rows[-1].proof))
        cold=PcMeleeStep(cold_source,cold_proof).state
        self.assertEqual(cold.round_state,rows[-1].state.round_state)
        self.assertEqual(cold.companions,rows[-1].state.companions)
