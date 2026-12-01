"""Actual physical flash, source-preserving expiry and genuine caster clocks."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source
from tests.integration.test_pc_morr_combat import (
    commit,finish_turn,start_attack,strike,patient_scene,equipped_terminal_scene,
    paid_patient,complete_wound,terminal_patient_turn,
)
from tests.integration.test_pc_morr_wound_follow_ups import respond
from tests.integration.test_pc_beacon_prayer import unarmed_npc
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_pc_prayer_action import description,profile_priest_scene
from towr.domain.condition_models import Condition
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_morr_prayer_conditions_models import MorrBlazingApplication,MorrBlazingExpiry
from towr.domain.faith_observance_models import FaithObservanceKind
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
from towr.domain.pc_melee_result_models import (
    PcMeleeStep,prepare_pc_melee_state,pc_melee_round_participants,PcProfileWoundProof,
)
from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof,PcOngoingPrayerEffect
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.pc_prayer_condition_models import (
    PcBlazingPrayerEffect,prepare_pc_blazing,pc_blazing_deadlines,pc_prayer_blinded_conditions,
)
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.turn_models import CombatRoundAdvanceRequest
from towr.rules.turn_resolution import advance_combat_round


def sun_priest():
    return replace(unarmed_npc(),talents=faith_talents(2,deity=DeityId.MYRMIDIA),
        faith=FaithBattleSource('gm:sun-priest',True,0),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),reason=4,willpower=5)


def flash(state,actor):
    action=execute_pc_prayer_action(build_pc_prayer_action(state,actor,PrayerId.BLAZING_SUN,(actor,)))
    proof=PcPrayerEffectProof(action,PcBlazingPrayerEffect(prepare_pc_blazing(state,action)))
    return PcMeleeStep(state,proof).state


def shield(state,actor):
    action=execute_pc_prayer_action(build_pc_prayer_action(state,actor,PrayerId.SHIELD_OF_MYRMIDIA,(actor,)))
    paid=PaidPrayerEffectSource(action.prayer,action.prayer.observance,state.battlefield)
    return PcMeleeStep(state,PcPrayerEffectProof(action,PcOngoingPrayerEffect(paid))).state


def advance(state):
    return commit(state,advance_combat_round(CombatRoundAdvanceRequest(
        state.source.id+':r'+str(state.round_state.round_number)+':advance',state.round_state,pc_melee_round_participants(state))))


def two_player_suns():
    base=description(PrayerId.BLAZING_SUN);first=replace(base.party[0],combat_equipment=())
    second=replace(first,actor_id='second',pc=replace(first.pc,id='second-profile'),
        fate=replace(first.fate,actor_id='second'),defeat_decisions=tuple(
            replace(decision,attacker_id='second') for decision in first.defeat_decisions))
    context=replace(base.battlefield.faith_context,consciousness=(*base.battlefield.faith_context.consciousness,
        FaithConsciousnessFact('gm:second-awake','second',True)))
    return replace(base,party=(first,second),pc_activation_order=('pc','second'),enemy_target_priority=('pc','second'),
        enemies=(unarmed_npc().participant('minion1'),),max_rounds=3,
        battlefield=replace(base.battlefield,faith_context=context))


def morr_sun_scene():
    base=source();member=base.party[0];ids=('minion1','sun')
    member=replace(member,combat_equipment=(),target_priority=ids,defeat_decisions=tuple(
        replace(member.defeat_decisions[0],target_id=target) for target in ids))
    context=replace(base.battlefield.faith_context,consciousness=(*base.battlefield.faith_context.consciousness,
        FaithConsciousnessFact('gm:sun-awake','sun',True)),creatures=tuple(FaithCreatureFact(actor,False) for actor in ids))
    return replace(base,party=(member,),enemies=(unarmed_npc().participant('minion1'),sun_priest().participant('sun')),
        enemy_activation_order=('sun','minion1'),max_rounds=3,battlefield=replace(base.battlefield,faith_context=context))


class PcBlazingPrayerTests(TestCase):
    def test_pc_flashes_preserve_the_other_sun_until_each_actual_caster_next_turn_end(self):
        state=prepare_pc_melee_state(two_player_suns())
        state=flash(state,'pc')
        self.assertFalse(state.participant('pc').injury.conditions.has(Condition.BLINDED))
        self.assertTrue(state.participant('second').injury.conditions.has(Condition.BLINDED))
        self.assertTrue(state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))
        state=flash(finish_turn(state),'second')
        state=strike(start_attack(finish_turn(state)))
        state=advance(finish_turn(state))
        state=shield(state,'pc')
        self.assertTrue(state.participant('second').injury.conditions.has(Condition.BLINDED))
        state=finish_turn(state)
        self.assertFalse(state.participant('second').injury.conditions.has(Condition.BLINDED))
        self.assertTrue(state.participant('pc').injury.conditions.has(Condition.BLINDED))
        self.assertTrue(state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))
        self.assertEqual(tuple(deadline.expired for _,deadline in pc_blazing_deadlines(state)),(True,False))
        state=finish_turn(shield(state,'second'))
        self.assertFalse(state.participant('pc').injury.conditions.has(Condition.BLINDED))
        self.assertFalse(state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))
        self.assertTrue(all(deadline.expired for _,deadline in pc_blazing_deadlines(state)))

    def test_allied_npc_flash_has_no_fate_and_a_later_breach_does_not_undo_physical_blindness(self):
        base=profile_priest_scene(deity=DeityId.MYRMIDIA)
        state=flash(prepare_pc_melee_state(base),'ally')
        self.assertTrue(state.participant('pc').injury.conditions.has(Condition.BLINDED))
        self.assertTrue(state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))
        self.assertFalse(state.enemy('ally').state.injury.conditions.has(Condition.BLINDED))
        self.assertFalse(hasattr(state.enemy('ally').state,'fate'))
        from towr.domain.faith_observance_models import FaithObservanceEvent
        from towr.domain.pc_faith_observation_models import PcFaithGmJudgementProof
        event=FaithObservanceEvent('gm:ally-breach','ally',state.source.id,FaithObservanceKind.BREACH,
            'gm:ally-breach-source',state.source.battlefield.faith_context.gm_confirmation_id)
        state=PcMeleeStep(state,PcFaithGmJudgementProof(event,len(state.history))).state
        self.assertTrue(state.participant('pc').injury.conditions.has(Condition.BLINDED))
        self.assertEqual(pc_prayer_blinded_conditions(state,'pc'),frozenset((Condition.BLINDED,)))

    def test_opposition_flash_and_expiry_share_the_existing_morr_body_without_health_changes(self):
        initial=prepare_pc_melee_state(morr_sun_scene())
        paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'pc','minion1'))
        state=PcMeleeStep(initial,paid).state
        state=flash(finish_turn(state),'sun')
        self.assertTrue(state.morr_protections[0].state.conditions.has(Condition.BLINDED))
        self.assertIs(type(state.morr_protections[0].entries[-1]),MorrBlazingApplication)
        state=strike(start_attack(finish_turn(state)))
        state=advance(finish_turn(state))
        paid=execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','minion1'))
        state=PcMeleeStep(state,paid).state
        state=shield(finish_turn(state),'sun')
        before=state.morr_protections[0]
        state=finish_turn(state)
        ledger=state.morr_protections[0]
        self.assertFalse(state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))
        self.assertEqual(ledger.state,state.enemy('minion1').state.injury)
        self.assertEqual(ledger.state.wounds,before.state.wounds)
        self.assertEqual(ledger.pending_causes,before.pending_causes)
        self.assertEqual(ledger.current_contacts,before.current_contacts)
        self.assertIs(type(ledger.entries[-1]),MorrBlazingExpiry)
        self.assertTrue(ledger.entries[-1].deadline.expired)

    def test_wound_blindness_added_after_the_flash_survives_its_actual_expiry(self):
        base=patient_scene(enemy_count=1);caster=base.party[0]
        caster=replace(caster,talents=faith_talents(2,deity=DeityId.MYRMIDIA),combat_equipment=())
        base=replace(base,party=(caster,base.party[1]))
        state=flash(prepare_pc_melee_state(base),'pc')
        state=strike(start_attack(finish_turn(state)))
        state=complete_wound(strike(start_attack(finish_turn(state)),(7,)))
        state,_=respond(state,10)
        self.assertTrue(state.participant('patient').injury.conditions.has(Condition.BLINDED))
        state=advance(finish_turn(state))
        state=finish_turn(shield(state,'pc'))
        self.assertTrue(state.participant('patient').injury.conditions.has(Condition.BLINDED))
        self.assertFalse(state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))
        self.assertFalse(state.participant('patient').injury.wounds[0].healed)

    def test_actual_empty_terminal_caster_turn_expires_flash_without_an_action_slot(self):
        base=equipped_terminal_scene(overload=True)
        patient=replace(base.party[1],talents=faith_talents(2,deity=DeityId.MYRMIDIA),
            faith=FaithBattleSource('gm:patient-priest',True,0),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
        context=replace(base.battlefield.faith_context,consciousness=(*base.battlefield.faith_context.consciousness,
            FaithConsciousnessFact('gm:patient-awake','patient',True)))
        base=replace(base,party=(base.party[0],patient),battlefield=replace(base.battlefield,faith_context=context))
        state=flash(finish_turn(paid_patient(base)),'patient')
        for dice in ((1,),(1,1),(10,9,6)):
            state=complete_wound(strike(start_attack(finish_turn(state)),dice))
        patient_turn,closed=terminal_patient_turn(finish_turn(state))
        self.assertEqual(patient_turn.round_state.active_turn.actor_id,'patient')
        self.assertEqual(closed.history[-1].result.completed_turn.action_slots,())
        self.assertTrue(pc_blazing_deadlines(closed)[0][1].expired)
        self.assertFalse(closed.participant('pc').injury.conditions.has(Condition.BLINDED))

    def test_confirmed_killed_caster_expires_at_its_ghost_slot_without_a_turn_or_action(self):
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
        from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
        base=morr_sun_scene();member=base.party[0]
        ids=('minion1','sun','support')
        member=replace(member,talents=(),faith=None,talent_facts=None,
            pc=replace(member.pc,weapon=PcMeleeWeapon.STAFF,weapon_skill=5,strength=5),initial_weapon_hand=PcWeaponHand.LEFT,
            combat_equipment=None,target_priority=ids,defeat_decisions=tuple(
                replace(member.defeat_decisions[0],target_id=target,disposition=NpcDefeatDisposition.KILLED) for target in ids))
        support=replace(sun_priest(),faith=FaithBattleSource('gm:support-priest',True,0))
        context=replace(base.battlefield.faith_context,consciousness=(*base.battlefield.faith_context.consciousness,
            FaithConsciousnessFact('gm:support-awake','support',True)),
            creatures=(*base.battlefield.faith_context.creatures,FaithCreatureFact('support',False)))
        base=replace(base,party=(member,),enemies=(*base.enemies,support.participant('support')),
            enemy_activation_order=('sun','support','minion1'),battlefield=replace(base.battlefield,faith_context=context))
        struck=strike(start_attack(prepare_pc_melee_state(base)))
        state=commit(struck,PcProfileWoundProof(struck.pending[0],pc_profile_wound_decision(struck,latest_pc_kernel_attack(struck))))
        state=flash(finish_turn(state),'sun')
        state=flash(finish_turn(state),'support')
        state=advance(finish_turn(state))
        struck=strike(start_attack(state))
        self.assertEqual(latest_pc_kernel_attack(struck).request.target_id,'sun')
        killed=commit(struck,PcProfileWoundProof(struck.pending[0],pc_profile_wound_decision(struck,latest_pc_kernel_attack(struck))))
        self.assertTrue(killed.enemy('sun').state.injury.defeated)
        self.assertTrue(killed.participant('pc').injury.conditions.has(Condition.BLINDED))
        expired=finish_turn(killed)
        self.assertTrue(pc_blazing_deadlines(expired)[0][1].expired)
        self.assertIsNone(expired.round_state.active_turn)
        self.assertEqual(expired.round_state.completed_turn_entity_ids,('pc',))
        self.assertIn('sun',expired.round_state.excluded_turn_entity_ids)
        self.assertFalse(expired.enemy('support').state.injury.conditions.has(Condition.BLINDED))
        self.assertTrue(expired.participant('pc').injury.conditions.has(Condition.BLINDED),
            'the separate support priest flash has not reached its own next-turn deadline')
        self.assertEqual(expired.enemy('sun').state.injury,killed.enemy('sun').state.injury)
