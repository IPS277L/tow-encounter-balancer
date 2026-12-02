"""Morr returns genuinely killed PCs/Profile NPCs without erasing the former life."""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source as priest_source
from tests.integration.test_pc_morr_combat import patient_scene,commit,finish_turn,start_attack,strike,Constant
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_miracle_healing_models import MiracleBodyFunction
from towr.domain.faith_miracle_models import FaithMiracleOffer,MiracleCost,MiracleTiming
from towr.domain.faith_miracle_revival_models import MorrMiracleReturn
from towr.domain.faith_scene_models import FaithCreatureFact
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_briarroot_weapon_models import expected_briarroot_weapon_loss
from towr.domain.pc_faith_models import actor_faith
from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,PcWoundCompletionProof,PcProfileWoundProof,prepare_pc_melee_state,
    pc_melee_action_id,pc_melee_next_actor,pc_melee_round_participants,
)
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_miracle_life_models import (
    MorrReturnedBodyApplication,current_morr_return,confirmed_current_death,
)
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer,_actual_turn_start
from towr.domain.talent_models import DeityId
from towr.domain.turn_models import CombatRoundAdvanceRequest,CombatTurnStartRequest,CombatTurnStartResult
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.engine.pc_melee_runner import _Decisions
from towr.engine.pc_action_execution import resolve_reserved_pc_step
from towr.engine.pc_pending_resolution import resolve_pending_pc_step
from towr.rules.turn_resolution import advance_combat_round,start_combat_turn


def returned_function():return MiracleBodyFunction(True,(WeaponGrip.LEFT,WeaponGrip.RIGHT),True,True)


def settle(state):
    while True:
        if state.pending or state.pending_wound is not None:
            state=commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
            continue
        dropped=expected_briarroot_weapon_loss(state)
        if dropped is not None:
            state=commit(state,dropped)
            continue
        return state


def advance(state):
    ended=finish_turn(state)
    return commit(ended,advance_combat_round(CombatRoundAdvanceRequest(
        state.source.id+':r'+str(ended.round_state.round_number)+':advance',
        ended.round_state,pc_melee_round_participants(ended))))


def start(state,actor):
    if pc_melee_next_actor(state)!=actor:raise AssertionError('the actual round queue selected another actor')
    return commit(state,start_combat_turn(CombatTurnStartRequest(
        pc_melee_action_id(state,actor)+':start',state.round_state,actor)))


def pc_source():
    base=patient_scene(enemy_count=1)
    priest=replace(base.party[0],talents=faith_talents(3,deity=DeityId.MORR))
    patient=replace(base.party[1],pc=replace(base.party[1].pc,weapon=PcMeleeWeapon.STAFF),
        combat_equipment=None,initial_weapon_hand=PcWeaponHand.LEFT)
    left=initial_generated_weapons(GeneratedWeapon.SWORD_OF_JUSTICE,item_id='left-justice')[0]
    enemy=replace(npc(),weapons=(left,)).participant('minion1')
    context=base.battlefield.faith_context
    outcome=MorrMiracleReturn('gm:patient-last-battle','patient',(),0,(),returned_function(),True)
    offer=FaithMiracleOffer('gm:return-patient',context.gm_confirmation_id,DeityId.MORR,
        MiracleTiming.OWN_TURN,MiracleCost.ACTION,(),('pc',),returns=(outcome,))
    return replace(base,party=(priest,patient),enemies=(enemy,),max_rounds=4,
        battlefield=replace(base.battlefield,faith_context=replace(context,miracle_offers=(offer,))))


def pc_revival_prefix(description=None):
    state=prepare_pc_melee_state(pc_source() if description is None else description)
    # The enemy is the ward's patient. The later PC death is genuine and
    # never protected, while the other PC keeps the encounter nonterminal.
    paid=execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','minion1'))
    state=PcMeleeStep(state,paid).state
    state=settle(strike(start_attack(finish_turn(state)),attacker_value=10))
    # One Sword of Justice adds one die. A genuine prior untreated Wound
    # supplies the third die on the following round's fatal hit.
    state=settle(strike(start_attack(finish_turn(state)),values=(1,1)))
    state=advance(state)
    paid=execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','minion1'))
    state=PcMeleeStep(state,paid).state
    patient_turn=start_attack(finish_turn(state))
    state=settle(commit(patient_turn,resolve_reserved_pc_step(patient_turn,Constant(10),_Decisions())))
    state=settle(strike(start_attack(finish_turn(state)),values=(9,9,9)))
    return advance(state)


def profile_source():
    base=priest_source(held=True,rank=3,deity=DeityId.MORR)
    ids=('minion1','minion2')
    priest=replace(base.party[0],target_priority=ids,defeat_decisions=tuple(
        replace(base.party[0].defeat_decisions[0],target_id=actor,disposition=NpcDefeatDisposition.KILLED)
        for actor in ids))
    enemies=tuple(npc().participant(actor) for actor in ids)
    context=base.battlefield.faith_context
    outcome=MorrMiracleReturn('gm:profile-last-battle','minion1',(),1,(),returned_function(),True)
    offer=FaithMiracleOffer('gm:return-profile',context.gm_confirmation_id,DeityId.MORR,
        MiracleTiming.OWN_TURN,MiracleCost.FREE,(),('pc',),returns=(outcome,))
    context=replace(context,creatures=tuple(FaithCreatureFact(actor,False) for actor in ids),miracle_offers=(offer,))
    return replace(base,party=(priest,),enemies=enemies,enemy_activation_order=ids,
        battlefield=replace(base.battlefield,faith_context=context),max_rounds=2)


def profile_revival_prefix():
    state=prepare_pc_melee_state(profile_source())
    return settle(strike(start_attack(state)))


def revived_pc():
    before=pc_revival_prefix()
    proof=build_pc_miracle(before,'pc','gm:return-patient')
    return before,proof,PcMeleeStep(before,proof).state


def revived_profile():
    before=profile_revival_prefix()
    proof=build_pc_miracle(before,'pc','gm:return-profile')
    return before,proof,PcMeleeStep(before,proof).state


def pc_first_returned_turn():
    """The same actual return, followed by its real first R4 turn and ward."""
    before,proof,returned=revived_pc()
    ended=finish_turn(returned)
    if pc_melee_next_actor(ended)!='minion1':
        raise AssertionError('the returned actor entered its first round too early')
    state=advance(settle(strike(start_attack(ended),attacker_value=10)))
    if state.round_state.round_number!=4:
        raise AssertionError('the genuine return must wait until the fourth round')
    paid=execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','patient'))
    ward=PcMeleeStep(state,paid).state
    first=start(finish_turn(ward),'patient')
    return before,proof,returned,ward,first


def assert_returned_body_price_is_native(case,state,proof):
    member=state.participant('patient')
    body=next(row for row in member.terminal_body if type(row) is MorrReturnedBodyApplication)
    unpaid=copy(proof)
    object.__setattr__(unpaid,'payment',replace(proof.payment,
        use_id=proof.payment.use_id+':unpaid-alias'))
    # Anatomy accepts its unchanged pure transition. The complete cold native
    # frame must still bind that body to the real paid historical intervention.
    bad_body=replace(body,proof=unpaid)
    case.assertEqual(bad_body.transition,body.transition)
    bad_member=replace(member,terminal_body=tuple(bad_body if row is body else row
        for row in member.terminal_body))
    with case.assertRaises((TypeError,ValueError)):
        replace(state,party=tuple(bad_member if row.actor_id=='patient' else row for row in state.party))


def assert_returned_ward_price_is_native(case,state):
    ward=next(row for row in state.morr_protections if row.target_id=='patient')
    initial=ward.initial_returned_life
    case.assertIsNotNone(initial)
    unpaid=copy(initial.prayer)
    object.__setattr__(unpaid,'reservation',replace(initial.prayer.reservation,
        request_id=initial.prayer.reservation.request_id+':unpaid-alias'))
    bad_initial=replace(initial,prayer=unpaid)
    bad_ward=replace(ward,initial_returned_life=bad_initial)
    case.assertEqual(bad_ward.state,ward.state)
    with case.assertRaises((TypeError,ValueError)):
        replace(state,morr_protections=tuple(bad_ward if row is ward else row for row in state.morr_protections))


class PcMiracleRevivalTests(TestCase):
    def test_actual_dead_pc_keeps_former_wounds_resources_and_waits_until_next_round(self):
        before,proof,state,ward,first=pc_first_returned_turn()
        self.assertEqual(_actual_turn_start(state,'pc'),proof.turn_start)
        from towr.domain.pc_rapid_reload_models import actor_moved_this_turn
        self.assertFalse(actor_moved_this_turn(state,'pc'))
        from towr.domain.pc_prayer_condition_models import pc_prayer_clock_boundaries,pc_prayer_clock_events
        from towr.domain.faith_prayer_duration_models import PrayerTurnStartEvidence
        self.assertIsNotNone(proof.turn_start)
        self.assertEqual(pc_prayer_clock_boundaries(before,proof),(PrayerTurnStartEvidence(
            before.source.id,CombatTurnStartRequest(proof.turn_start.request_id,
                before.round_state,'pc'),proof.turn_start),))
        self.assertEqual(dict(pc_prayer_clock_events(state))[len(before.history)],
            pc_prayer_clock_boundaries(before,proof))
        assert_returned_body_price_is_native(self,state,proof)
        corpse=before.participant('patient');returned=state.participant('patient')
        self.assertTrue(corpse.injury.dead)
        self.assertTrue(before.live_party)
        lethal=next(row for row in before.history if type(row) is PcWoundCompletionProof
            and row.completion.source_request.roll.source_request.target_id=='patient'
            and row.completion.state.dead)
        self.assertTrue(lethal.completion.state.dead)
        self.assertEqual(tuple((row.table_total,row.roll_values) for row in lethal.completion.state.wounds),
            ((2,(1,1)),(27,(9,9,9))))
        self.assertEqual(len(proof.returns),1)
        actual=proof.returns[0]
        self.assertEqual(actual.before,corpse.injury)
        self.assertEqual(actual.death_source_id,confirmed_current_death(before,'patient'))
        self.assertFalse(returned.injury.dead)
        self.assertEqual(returned.injury.wounds,corpse.injury.wounds)
        self.assertTrue(all(not row.healed for row in returned.injury.wounds))
        self.assertEqual(returned.fate,corpse.fate)
        self.assertEqual(returned.daily_wounds,corpse.daily_wounds)
        self.assertEqual(returned.weapon_inventory,corpse.weapon_inventory)
        self.assertEqual(state.briarroot_dropped_weapons,before.briarroot_dropped_weapons)
        self.assertEqual(state.history[:len(before.history)],before.history)
        body=next(row for row in returned.terminal_body if type(row) is MorrReturnedBodyApplication)
        self.assertEqual(body.proof,proof)
        self.assertEqual(body.transition,actual)
        self.assertTrue(body.conscious)
        self.assertFalse(body.head_severed)
        self.assertEqual(body.first_round,4)
        self.assertIsNone(confirmed_current_death(state,'patient'))
        self.assertEqual(current_morr_return(state.history,'patient'),(proof,0))
        self.assertEqual(actor_faith(state,'pc').observance.miracles.uses,(proof.payment,))
        self.assertEqual(ward.round_state.round_number,4)
        assert_returned_ward_price_is_native(self,ward)
        state=first
        self.assertEqual(state.round_state.active_turn.actor_id,'patient')
        self.assertEqual(state.round_state.round_number,body.first_round)
        new_starts=tuple(row for row in state.history[len(before.history):]
            if type(row) is CombatTurnStartResult and row.turn.actor_id=='patient')
        self.assertEqual(len(new_starts),1)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,proof)
        from tests.integration.test_pc_miracle_life_end import assert_last_enemy_defeat_expires
        assert_last_enemy_defeat_expires(self,proof,ward,state)

    def test_actual_killed_profile_keeps_items_history_and_returns_to_original_next_round_order(self):
        before,proof,state=revived_profile()
        corpse=before.enemy('minion1')
        self.assertTrue(corpse.state.injury.defeated)
        self.assertTrue(before.live_enemies)
        killed=next(row for row in before.history if type(row) is PcProfileWoundProof)
        self.assertEqual(killed.decision.disposition,NpcDefeatDisposition.KILLED)
        self.assertEqual(proof.returns[0].death_source_id,confirmed_current_death(before,'minion1'))
        self.assertEqual(proof.returns[0].before,corpse.state.injury)
        self.assertEqual(state.enemy('minion1').state.injury.wounds,0)
        self.assertFalse(state.enemy('minion1').state.injury.defeated)
        self.assertEqual(state.enemy('minion1').definition,corpse.definition)
        self.assertEqual(state.enemy('minion1').state.weapon_inventory,corpse.state.weapon_inventory)
        self.assertFalse(hasattr(state.enemy('minion1').state,'fate'))
        self.assertEqual(state.participant('pc').fate,before.participant('pc').fate)
        self.assertEqual(state.history[:len(before.history)],before.history)
        self.assertIsNone(proof.reservation)
        self.assertIsNone(confirmed_current_death(state,'minion1'))
        self.assertEqual(current_morr_return(state.history,'minion1'),(proof,0))
        self.assertEqual(actor_faith(state,'pc').observance.miracles.uses,(proof.payment,))
        ended=finish_turn(state)
        self.assertEqual(pc_melee_next_actor(ended),'minion2')
        ended=settle(strike(start_attack(ended),attacker_value=10))
        state=advance(ended)
        self.assertEqual(state.round_state.round_number,2)
        state=settle(strike(start_attack(state),attacker_value=10))
        state=start(finish_turn(state),'minion1')
        self.assertEqual(state.round_state.active_turn.actor_id,'minion1')
        self.assertEqual(state.round_state.round_number,2)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,proof)
