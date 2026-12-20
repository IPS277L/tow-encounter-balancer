"""A genuine Shallya Miracle repairs a real injury under continuous Morr contact."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import patient_scene,commit,finish_turn,start_attack,strike,Constant
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_miracle_healing_models import MiracleBodyFunction,ShallyaMiracleRecovery
from towr.domain.faith_miracle_models import FaithMiracleOffer,MiracleCost,MiracleTiming
from towr.domain.faith_morr_death_models import MorrCharacterWound
from towr.domain.faith_morr_miracle_models import MorrMiracleHealing
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
from towr.domain.faith_terminal_wound_models import MorrLimb
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_briarroot_weapon_models import expected_briarroot_weapon_loss
from towr.domain.pc_heavy_wound_models import usable_hands,PcBodyFactKind
from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state,pc_melee_round_participants
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.turn_models import CombatSide,CombatRoundAdvanceRequest
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation
from towr.engine.pc_melee_runner import _Decisions
from towr.engine.pc_pending_resolution import resolve_pending_pc_step
from towr.rules.turn_resolution import advance_combat_round


def source():
    base=patient_scene(enemy_count=1)
    patient=replace(base.party[1],pc=replace(base.party[1].pc,weapon=PcMeleeWeapon.STAFF),
        combat_equipment=None,initial_weapon_hand=PcWeaponHand.LEFT)
    shallyan=replace(npc(),talents=faith_talents(3,deity=DeityId.SHALLYA),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),
        faith=FaithBattleSource('gm:miracle-ally-faith',True,0),reason=4,willpower=6,endurance=4)
    ally=shallyan.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES)
    enemy=replace(npc(),weapons=initial_generated_weapons(GeneratedWeapon.SWORD_OF_JUSTICE)).participant('minion1')
    context=base.battlefield.faith_context
    recovery=ShallyaMiracleRecovery('gm:morr-patient-regrowth','patient',(1,),0,(MorrLimb.LEFT_ARM,),True,True,
        MiracleBodyFunction(True,(WeaponGrip.LEFT,WeaponGrip.RIGHT),True,True))
    offer=FaithMiracleOffer('gm:shallya-under-morr',context.gm_confirmation_id,DeityId.SHALLYA,
        MiracleTiming.OWN_TURN,MiracleCost.ACTION,(recovery,),('ally',))
    context=replace(context,shallya_merciful_actor_ids=(),consciousness=(*context.consciousness,FaithConsciousnessFact('gm:ally-awake','ally',True)),
        creatures=(*context.creatures,FaithCreatureFact('ally',False)),miracle_offers=(offer,))
    return replace(base,party=(base.party[0],patient),enemies=(enemy,),npc_allies=(ally,),
        player_side_activation_order=('ally','pc','patient'),enemy_target_priority=('patient','pc','ally'),
        npc_defeat_decisions=(MinionDefeatDecision('ally','minion1',NpcDefeatDisposition.KNOCKED_OUT,True),
            MinionDefeatDecision('minion1','ally',NpcDefeatDisposition.KNOCKED_OUT,True)),
        battlefield=replace(base.battlefield,faith_context=context))


def protected_wounded_prefix():
    state=prepare_pc_melee_state(source())
    # Each priest pays a real first-round action. The Martyr target is the
    # enemy, so the patient's actual Wound stays on its own protected body.
    action=execute_pc_prayer_action(build_pc_prayer_action(state,'ally',PrayerId.MARTYR,('minion1',)))
    state=PcMeleeStep(state,PcPrayerEffectProof(action,prepare_pc_martyr(state,action))).state
    state=finish_turn(state)
    state=PcMeleeStep(state,execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','patient'))).state
    state=strike(start_attack(finish_turn(state)),attacker_value=10)
    while state.pending or state.pending_wound is not None:
        state=commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
    state=strike(start_attack(finish_turn(state)),values=(10,10))
    while state.pending or state.pending_wound is not None:
        state=commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
    dropped=expected_briarroot_weapon_loss(state)
    if dropped is not None:state=commit(state,dropped)
    state=finish_turn(state)
    return commit(state,advance_combat_round(CombatRoundAdvanceRequest(
        state.source.id+':r1:advance',state.round_state,pc_melee_round_participants(state))))


class PcMiracleMorrTests(TestCase):
    def test_actual_protected_wound_regrows_with_one_matching_mortality_receipt_and_keeps_contact(self):
        before=protected_wounded_prefix()
        patient=before.participant('patient')
        old=next(row for row in before.morr_protections if row.target_id=='patient')
        self.assertTrue(old.protected)
        self.assertEqual(old.state,patient.injury)
        self.assertEqual(len(patient.injury.wounds),1)
        self.assertEqual(patient.injury.wounds[0].table_total,20)
        self.assertEqual(patient.injury.wounds[0].roll_values,(10,10))
        self.assertTrue(any(fact.kind is PcBodyFactKind.LOST_ARM and fact.side is PcWeaponHand.LEFT
            and fact.wound_sequence==1 for fact in patient.body_facts))
        self.assertTrue(any(item.location is WeaponItemLocation.DROPPED for item in patient.weapon_inventory.items))
        original=next(row for row in old.entries if type(row) is MorrCharacterWound)
        self.assertEqual(original.completion.state.wounds[0].table_total,20)
        proof=build_pc_miracle(before,'ally','gm:shallya-under-morr')
        self.assertEqual(proof.recoveries[0].before,old.state)
        state=PcMeleeStep(before,proof).state
        restored=state.participant('patient')
        following=next(row for row in state.morr_protections if row.target_id=='patient')
        self.assertEqual(following.entries[:len(old.entries)],old.entries)
        receipts=tuple(row for row in following.entries[len(old.entries):] if type(row) is MorrMiracleHealing)
        self.assertEqual(len(receipts),1)
        healing=receipts[0]
        self.assertEqual(healing.proof,proof)
        self.assertEqual(healing.healing,proof.recoveries[0])
        self.assertEqual(healing.previous_state,old.state)
        self.assertEqual(healing.state,restored.injury)
        self.assertEqual(following.state,restored.injury)
        self.assertTrue(restored.injury.wounds[0].healed)
        self.assertEqual(restored.injury.wounds[0].roll_values,(10,10))
        self.assertEqual(len(restored.injury.wounds),1)
        self.assertEqual(set(usable_hands(restored)),{PcWeaponHand.LEFT,PcWeaponHand.RIGHT})
        self.assertEqual(restored.weapon_inventory,patient.weapon_inventory)
        self.assertEqual(state.briarroot_dropped_weapons,before.briarroot_dropped_weapons)
        self.assertEqual(restored.daily_wounds,patient.daily_wounds)
        self.assertEqual(restored.fate,patient.fate)
        self.assertEqual(state.participant('pc').fate,before.participant('pc').fate)
        self.assertFalse(hasattr(state.enemy('ally').state,'fate'))
        self.assertTrue(following.protected)
        self.assertFalse(following.dead)
        self.assertTrue(following.current_contact.active)
        self.assertFalse(following.current_contact.physically_broken)
        self.assertEqual(following.current_contact.activation,old.current_contact.activation)
        self.assertEqual(following.pending_causes,old.pending_causes)
        owner=next(row for row in state.faith_actors if row.actor_id=='ally')
        self.assertEqual(owner.observance.miracles.uses,(proof.payment,))
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,proof)
        with self.assertRaises(ValueError):build_pc_miracle(state,'ally','gm:shallya-under-morr')
