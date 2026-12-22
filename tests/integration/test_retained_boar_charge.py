"""A genuine retained boar obeys the named Lord of the Wild attack by charging."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_world_prayers import initial
from tests.integration.test_pc_beast_commands import pay_command
from tests.integration.test_native_monstrosity import Constant
from tests.support.talent_sources import free_talent
from tests.unit.test_ingestion_models import exposure
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_beast_goal_models import BeastCombatGoal,BeastGoalKind
from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentKind
from towr.domain.iron_gut_models import IngestionKind
from towr.domain.pc_mount_models import CombatMount,RiderKind,GIANT_BOAR_TUSKS_RULE_ID,GIANT_BOAR_RIDER_RULE_ID
from towr.domain.pc_actor_models import pc_companion
from towr.domain.pc_battlefield_models import battlefield_range
from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,PcAttackProof,pc_melee_proof_event
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
from towr.domain.talent_catalog import TalentId
from towr.engine.pc_melee_runner import _run_pc_melee_loop,complete_pc_melee_step
from towr.rules.charge_action_execution import CHARGE_MELEE_BONUS_RULE_ID


def scene():
    before,_=initial(PrayerId.LORD_OF_THE_WILD)
    source=before.source
    priest=source.party[0]
    priest=replace(priest,pc=replace(priest.pc,toughness=20),fate=replace(priest.fate,rating=0,session_spend_limit=0))
    enemy=replace(source.enemies[0].definition.generated_components,mount=CombatMount.GIANT_BOAR,rider_kind=RiderKind.ORC,
        toughness=10,talents=(free_talent(TalentId.BACK_IN_THE_SADDLE),),injury_policy=TargetInjuryPolicy.CHAMPION,
        endurance=3).participant('minion1')
    context=source.battlefield.faith_context
    world=context.world
    offer=replace(world.beast_orders[0],beast_id='minion1:mount',combat_goal=BeastCombatGoal(BeastGoalKind.ATTACK,target_id='pc'))
    world=replace(world,actor_ids=(*world.actor_ids,'minion1:mount'),beast_orders=(offer,))
    toxin=exposure('actual-poison',target='minion1',anchor_actor_id='minion1',kind=IngestionKind.OTHER_POISON,
        rating=20,failure_conditions=(),acquired_ailment=FaithAilment('prone-ongoing','gm:actual-poison',
            FaithAilmentKind.POISON,frozenset((Condition.PRONE,Condition.DEFENCELESS))))
    return replace(source,party=(priest,),enemies=(enemy,),max_rounds=2,
        facts=replace(source.facts,unmounted=False,all_opponents_close=False),battlefield=replace(source.battlefield,
            initial_range=R.MEDIUM,toxin_exposures=(toxin,),faith_context=replace(context,world=world))),offer


class RetainedBoarChargeTests(TestCase):
    def test_paid_attack_command_uses_actual_detached_tusks_charge(self):
        source,offer=scene()
        paid=pay_command(prepare_pc_melee_state(source),offer)
        rows=[]
        class Reached(Exception):pass
        def consume(before,proof):
            step=complete_pc_melee_step(before,proof)
            rows.append(step)
            actual=pc_melee_proof_event(proof)
            if type(actual) is PcAttackProof and actual.request.actor_id==offer.beast_id:raise Reached
            return step.state
        with self.assertRaises(Reached):
            _run_pc_melee_loop(paid,Constant(1),consume,lambda *args:self.fail('command never reached actual boar attack'))
        attack=rows[-1]
        proof=pc_melee_proof_event(attack.proof)
        charge=next(row for row in rows if type(pc_melee_proof_event(row.proof)) is PcBattlefieldChargeProof
            and pc_melee_proof_event(row.proof).actor_id==offer.beast_id)
        self.assertEqual(pc_companion(attack.source,offer.beast_id).retained_since_round,1)
        self.assertEqual(attack.source.round_state.round_number,2)
        self.assertIs(battlefield_range(charge.source.battlefield,offer.beast_id,'pc'),R.MEDIUM)
        self.assertIs(battlefield_range(attack.source.battlefield,offer.beast_id,'pc'),R.CLOSE)
        self.assertEqual(proof.request.charge_movement,pc_melee_proof_event(charge.proof).result)
        self.assertIsNone(proof.mount_attack)
        self.assertEqual(proof.fate_decline.actor_id,'pc')
        self.assertIsNone(proof.glorious)
        self.assertEqual(attack.state.participant('pc').fate,attack.source.participant('pc').fate)
        kernel=proof.request.kernel_request.attack
        modifiers={row.rule_id:row.amount for row in kernel.attacker_test.dice_modifiers}
        self.assertEqual(modifiers[CHARGE_MELEE_BONUS_RULE_ID],1)
        self.assertEqual(modifiers[GIANT_BOAR_TUSKS_RULE_ID],1)
        self.assertNotIn(GIANT_BOAR_RIDER_RULE_ID,modifiers)
        self.assertEqual(tuple((row.rule_id,row.amount) for row in kernel.impact_spec.damage_modifiers),((GIANT_BOAR_TUSKS_RULE_ID,1),))
        self.assertTrue(proof.execution.slot.closed)
        self.assertEqual(PcMeleeStep(attack.source,attack.proof).state.round_state,attack.state.round_state)
