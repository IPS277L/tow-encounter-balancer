"""Real incoming lost-arm Wound, paid Miracle recovery and native replay."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_martyr_native import scene
from tests.integration.test_pc_morr_combat import commit,finish_turn,start_attack,strike,Constant
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from tests.support.generated_weapon_sources import initial_generated_weapons
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_miracle_models import FaithMiracleOffer,MiracleCost,MiracleTiming
from towr.domain.faith_miracle_healing_models import ShallyaMiracleRecovery,MiracleBodyFunction
from towr.domain.faith_terminal_wound_models import MorrLimb
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.pc_heavy_wound_models import usable_hands,PcBodyFactKind
from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,prepare_pc_melee_state,pc_melee_round_participants,
)
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.talent_models import DeityId
from towr.domain.turn_models import CombatRoundAdvanceRequest
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation
from towr.engine.pc_melee_runner import _Decisions
from towr.engine.pc_pending_resolution import resolve_pending_pc_step
from towr.rules.turn_resolution import advance_combat_round


def miracle_source():
    base=scene()
    priest=replace(base.party[0],talents=faith_talents(3,deity=DeityId.SHALLYA))
    patient=replace(base.party[1],pc=replace(base.party[1].pc,weapon=PcMeleeWeapon.STAFF),
        combat_equipment=None,initial_weapon_hand=PcWeaponHand.LEFT)
    # This actual existing weapon grants the first Wound two table dice.
    # The source supplies no invented dice modifier or prior injury.
    enemy=replace(npc(),weapons=initial_generated_weapons(GeneratedWeapon.SWORD_OF_JUSTICE)).participant('minion1')
    context=base.battlefield.faith_context
    outcomes=(
        ShallyaMiracleRecovery('gm:regrow-arm','patient',(1,),0,(MorrLimb.LEFT_ARM,),True,True,
            MiracleBodyFunction(True,(WeaponGrip.LEFT,WeaponGrip.RIGHT),True,True)),
        ShallyaMiracleRecovery('gm:heal-stump','patient',(1,),0,(),True,True),
    )
    offers=tuple(FaithMiracleOffer(identifier,context.gm_confirmation_id,DeityId.SHALLYA,
        MiracleTiming.OWN_TURN,cost,(outcome,),('pc',)) for identifier,cost,outcome in (
            ('gm:action-regrowth',MiracleCost.ACTION,outcomes[0]),('gm:free-healing',MiracleCost.FREE,outcomes[1])))
    return replace(base,party=(priest,patient),enemies=(enemy,),
        battlefield=replace(base.battlefield,faith_context=replace(context,miracle_offers=offers)))


def wounded_prefix():
    state=prepare_pc_melee_state(miracle_source())
    # The genuine Prayer is deliberately on the enemy, so the patient's
    # later actual Wound is not redirected to this priest.
    action=execute_pc_prayer_action(build_pc_prayer_action(state,'pc',PrayerId.MARTYR,('minion1',)))
    state=PcMeleeStep(state,PcPrayerEffectProof(action,prepare_pc_martyr(state,action))).state
    state=strike(start_attack(finish_turn(state)),attacker_value=10)
    while state.pending or state.pending_wound is not None:
        state=commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
    state=strike(start_attack(finish_turn(state)),values=(10,10))
    while state.pending or state.pending_wound is not None:
        state=commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
    from towr.domain.pc_briarroot_weapon_models import expected_briarroot_weapon_loss
    dropped=expected_briarroot_weapon_loss(state)
    if dropped is not None:state=commit(state,dropped)
    ended=finish_turn(state)
    return commit(ended,advance_combat_round(CombatRoundAdvanceRequest(
        state.source.id+':r1:advance',ended.round_state,pc_melee_round_participants(ended))))


class PcMiracleNativeTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before=wounded_prefix()

    def test_automatic_selection_uses_actual_repair_and_does_not_spend_while_planning(self):
        from towr.domain.pc_miracle_models import select_pc_miracle
        before=self.before
        selected=select_pc_miracle(before,'pc')
        self.assertEqual(selected.offer.id,'gm:action-regrowth')
        self.assertEqual(before.faith_actors[0].observance.miracles.access.miracles_spent,0)
        after=PcMeleeStep(before,selected).state
        self.assertIsNone(select_pc_miracle(after,'pc'))
        self.assertEqual(after.faith_actors[0].observance.miracles.access.miracles_spent,1)

    def assert_actual_lost_arm(self):
        patient=self.before.participant('patient')
        self.assertEqual(len(patient.injury.wounds),1)
        self.assertEqual(patient.injury.wounds[0].table_total,20)
        self.assertEqual(patient.injury.wounds[0].roll_values,(10,10))
        self.assertFalse(patient.injury.wounds[0].healed)
        self.assertTrue(any(fact.kind is PcBodyFactKind.LOST_ARM and fact.side is PcWeaponHand.LEFT
            and fact.wound_sequence==1 for fact in patient.body_facts))
        self.assertNotIn(PcWeaponHand.LEFT,usable_hands(patient))
        self.assertTrue(any(item.location is WeaponItemLocation.DROPPED for item in patient.weapon_inventory.items))
        return patient

    def test_action_regrows_actual_lost_arm_and_preserves_resources_items_and_full_source(self):
        patient=self.assert_actual_lost_arm()
        before=self.before
        proof=build_pc_miracle(before,'pc','gm:action-regrowth')
        self.assertIs(proof.source,before)
        self.assertIsNotNone(proof.reservation)
        self.assertEqual(proof.payment.scope_id,proof.offer.id)
        self.assertEqual(proof.recoveries[0].limb_sources,((1,MorrLimb.LEFT_ARM),))
        state=PcMeleeStep(before,proof).state
        restored=state.participant('patient')
        self.assertTrue(restored.injury.wounds[0].healed)
        self.assertEqual(restored.injury.wounds[0].roll_values,(10,10))
        self.assertEqual(set(usable_hands(restored)),{PcWeaponHand.LEFT,PcWeaponHand.RIGHT})
        self.assertEqual(restored.weapon_inventory,patient.weapon_inventory)
        self.assertEqual(restored.fate,patient.fate)
        self.assertEqual(restored.daily_wounds,patient.daily_wounds)
        self.assertEqual(state.participant('pc').fate,before.participant('pc').fate)
        self.assertEqual(len(state.round_state.active_turn.action_slots),1)
        self.assertTrue(state.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(state.faith_actors[0].observance.miracles.access.miracles_spent,1)
        self.assertEqual(state.faith_actors[0].observance.miracles.uses,(proof.payment,))
        self.assertEqual(state.history,(*before.history,proof))
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,proof)
        with self.assertRaises(ValueError):build_pc_miracle(state,'pc','gm:action-regrowth')
        forged=deepcopy(proof)
        object.__setattr__(forged.recoveries[0],'after',forged.recoveries[0].before)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(before,forged)
        self.assertEqual(replace(deepcopy(state)),state)

    def test_free_healing_uses_one_real_miracle_without_slot_or_implicit_regrowth(self):
        patient=self.assert_actual_lost_arm()
        before=self.before
        proof=build_pc_miracle(before,'pc','gm:free-healing')
        self.assertIsNone(proof.reservation)
        self.assertEqual(proof.round_state.active_turn.action_slots,())
        with self.assertRaises(ValueError):build_pc_miracle(before,'patient','gm:free-healing')
        with self.assertRaises(ValueError):build_pc_miracle(before,'pc','unknown:offer')
        state=PcMeleeStep(before,proof).state
        healed=state.participant('patient')
        self.assertTrue(healed.injury.wounds[0].healed)
        self.assertEqual(usable_hands(healed),usable_hands(patient))
        self.assertEqual(healed.body_facts,patient.body_facts)
        self.assertEqual(healed.weapon_inventory,patient.weapon_inventory)
        self.assertEqual(healed.fate,patient.fate)
        self.assertEqual(healed.daily_wounds,patient.daily_wounds)
        self.assertEqual(state.round_state.active_turn.action_slots,())
        self.assertEqual(state.faith_actors[0].observance.miracles.uses,(proof.payment,))
        with self.assertRaises(ValueError):build_pc_miracle(state,'pc','gm:action-regrowth')
