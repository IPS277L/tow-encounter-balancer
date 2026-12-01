"""Real native Beacon payments and recovery for PCs and either NPC side."""
from dataclasses import replace
from copy import deepcopy
from unittest import TestCase
from tests.support.faith_prayers import declined_prayer_effect

from tests.integration.test_pc_morr_combat import Constant,commit,finish_turn,start_attack,strike,patient_scene
from tests.unit.test_pc_prayer_action import description,profile_priest_scene
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_morr_prayer_conditions_models import MorrBeaconConditionChange,MorrBeaconPhase
from towr.domain.faith_prayer_test_models import PrayerTestResult
from towr.domain.faith_rally_prayer_models import BeaconWillpowerSource,BeaconRallyResult
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
from towr.domain.pc_melee_result_models import (
    prepare_pc_melee_state,PcMeleeStep,pc_melee_next_actor,pc_melee_round_participants,
    build_pc_wound_completion,PcWoundCompletionProof,PcFateDecline,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_prayer_rally_models import (
    PcBeaconPrayerEffect,prepare_pc_beacon,pc_beacon_test_request,
)
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.turn_models import CombatRoundAdvanceRequest
from towr.rules.test_resolution import resolve_test,KeepAllFailures
from towr.rules.turn_resolution import advance_combat_round
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle


def unarmed_npc():
    # Empty physical inventory invokes the actual common Unarmed/Brawn attack.
    return replace(npc(),weapons=(),brawn=4)


def sigmarite():
    return replace(unarmed_npc(),talents=faith_talents(2,deity=DeityId.SIGMAR),
        faith=FaithBattleSource('gm:beacon-priest',True,0),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),reason=4,willpower=5)


def beacon(state,actor,selected=(),*,die=1):
    action=execute_pc_prayer_action(build_pc_prayer_action(state,actor,PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE,(actor,)))
    preparation=prepare_pc_beacon(state,action)
    request=pc_beacon_test_request(state,action,preparation)
    test=PrayerTestResult(request,resolve_test(request.test,Constant(die),decisions=KeepAllFailures()))
    result=BeaconRallyResult(BeaconWillpowerSource(preparation,request,preparation.owner_conditions_after_broken),test,selected)
    return declined_prayer_effect(action,PcBeaconPrayerEffect(result))


def protected_enemy_scene():
    base=patient_scene(enemy_count=1)
    enemy_ids=('minion1','priest')
    party=tuple(replace(member,target_priority=enemy_ids,defeat_decisions=tuple(
        replace(member.defeat_decisions[0],target_id=target) for target in enemy_ids)) for member in base.party)
    context=replace(base.battlefield.faith_context,
        consciousness=(*base.battlefield.faith_context.consciousness,FaithConsciousnessFact('gm:beacon-awake','priest',True)),
        creatures=(*base.battlefield.faith_context.creatures,FaithCreatureFact('priest',False)))
    return replace(base,party=party,enemies=(unarmed_npc().participant('minion1'),sigmarite().participant('priest')),
        enemy_activation_order=enemy_ids,battlefield=replace(base.battlefield,faith_context=context))


class PcBeaconPrayerTests(TestCase):
    def test_actual_killed_ally_is_excluded_but_knocked_out_ally_is_not_declared_dead(self):
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
        from towr.domain.pc_melee_result_models import PcProfileWoundProof
        from towr.domain.pc_demigryph_models import latest_pc_kernel_attack
        from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
        for disposition in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            with self.subTest(disposition=disposition):
                base=description(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE);member=base.party[0]
                ids=('minion1','priest')
                member=replace(member,talents=(),faith=None,talent_facts=None,
                    pc=replace(member.pc,weapon=PcMeleeWeapon.STAFF),initial_weapon_hand=PcWeaponHand.LEFT,
                    combat_equipment=None,target_priority=ids,defeat_decisions=tuple(
                        replace(member.defeat_decisions[0],target_id=target,disposition=disposition) for target in ids))
                context=replace(base.battlefield.faith_context,
                    consciousness=(*base.battlefield.faith_context.consciousness,
                        FaithConsciousnessFact('gm:rally-priest-awake','priest',True)),
                    creatures=tuple(FaithCreatureFact(actor,False) for actor in ids))
                base=replace(base,party=(member,),enemies=(npc().participant('minion1'),sigmarite().participant('priest')),
                    enemy_activation_order=('priest','minion1'),battlefield=replace(base.battlefield,faith_context=context))
                struck=strike(start_attack(prepare_pc_melee_state(base)))
                actual_attack=latest_pc_kernel_attack(struck)
                defeated=commit(struck,PcProfileWoundProof(struck.pending[0],pc_profile_wound_decision(struck,actual_attack)))
                self.assertTrue(defeated.enemy('minion1').state.injury.defeated)
                before=finish_turn(defeated)
                proof=beacon(before,'priest')
                preparation=proof.effect.result.source.preparation
                dead=disposition is NpcDefeatDisposition.KILLED
                self.assertEqual(preparation.excluded_dead_actor_ids,('minion1',) if dead else ())
                self.assertEqual(set(row.actor_id for row in preparation.targets),{'priest'} if dead else {'minion1','priest'})
                after=PcMeleeStep(before,proof).state
                self.assertEqual(after.enemy('minion1'),before.enemy('minion1'))
                self.assertNotEqual(after.round_state.active_turn.actor_id,'minion1')
                self.assertEqual(after.round_state.active_turn.actor_id,'priest')
                if not dead:
                    forged=replace(preparation,excluded_dead_actor_ids=('minion1',),
                        targets=tuple(row for row in preparation.targets if row.actor_id!='minion1'))
                    result=replace(proof.effect.result,source=replace(proof.effect.result.source,preparation=forged))
                    with self.assertRaisesRegex(ValueError,'actual allied Conditions'):
                        PcPrayerEffectProof(proof.action,PcBeaconPrayerEffect(result))

    def test_real_beacon_test_consumes_crushed_rib_grim_without_healing_the_injury(self):
        from towr.domain.crushed_rib_test_models import CRUSHED_RIB_TEST_RULE_ID
        from towr.domain.injury_models import WoundRestrictionEffect,WoundRestriction
        from towr.domain.test_models import TestQuality
        base=description(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE);member=base.party[0]
        ids=('minion1','minion2')
        member=replace(member,pc=replace(member.pc,reason=4,willpower=5),combat_equipment=(),
            target_priority=ids,defeat_decisions=tuple(replace(member.defeat_decisions[0],target_id=target) for target in ids))
        context=replace(base.battlefield.faith_context,creatures=tuple(FaithCreatureFact(actor,False) for actor in ids))
        base=replace(base,max_rounds=2,party=(member,),enemy_activation_order=ids,
            enemies=(unarmed_npc().participant('minion1'),npc().participant('minion2')),
            battlefield=replace(base.battlefield,faith_context=context))
        state=prepare_pc_melee_state(base)
        state=PcMeleeStep(state,beacon(state,'pc')).state
        state=strike(start_attack(finish_turn(state)))
        pending=strike(start_attack(finish_turn(state)),(10,))
        completed=complete_character_wound_lifecycle(build_pc_wound_completion(pending))
        wounded=commit(pending,PcWoundCompletionProof(completed,PcFateDecline(
            'pc',pending.pending_wound.request_id,'wound',member.fate_policy)))
        ended=finish_turn(wounded)
        before=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(
            base.id+':r1:advance',ended.round_state,pc_melee_round_participants(ended))))
        self.assertEqual(before.participant('pc').injury.wounds[0].table_total,10)
        proof=beacon(before,'pc')
        self.assertTrue(any(mod.rule_id==CRUSHED_RIB_TEST_RULE_ID and mod.quality is TestQuality.GRIM
            for mod in proof.effect.result.test.source.test.quality_modifiers))
        after=PcMeleeStep(before,proof).state
        self.assertFalse(any(type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
            for effect in after.participant('pc').injury.active_wound_effects))
        self.assertEqual(after.participant('pc').injury.wounds,before.participant('pc').injury.wounds)
        self.assertFalse(after.participant('pc').injury.wounds[0].healed)
        self.assertTrue(after.participant('pc').injury.conditions.has(Condition.DRAINED))
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertEqual(after.participant('pc').daily_wounds,before.participant('pc').daily_wounds)

    def test_pc_actual_next_turn_recovers_own_real_unarmed_stagger_without_healing(self):
        base=description(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE)
        member=base.party[0]
        base=replace(base,max_rounds=2,party=(replace(member,pc=replace(member.pc,reason=4,willpower=5),combat_equipment=()),),
            enemies=(unarmed_npc().participant('minion1'),))
        state=prepare_pc_melee_state(base)
        # The priest spends its first real action praying. Sigmar's own
        # Attack Favour remains outside this native Beacon continuation.
        state=PcMeleeStep(state,beacon(state,'pc')).state
        state=strike(start_attack(finish_turn(state)))
        ended=finish_turn(state)
        before=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(
            base.id+':r1:advance',ended.round_state,pc_melee_round_participants(ended))))
        self.assertTrue(before.participant('pc').injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(before.participant('pc').injury.wounds,())
        proof=beacon(before,'pc',('pc',))
        after=PcMeleeStep(before,proof).state
        self.assertFalse(after.participant('pc').injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(after.participant('pc').injury.wounds,())
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
        self.assertEqual(after.participant('pc').daily_wounds,before.participant('pc').daily_wounds)
        self.assertEqual(after.participant('pc').weapon_inventory,before.participant('pc').weapon_inventory)
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(tuple(row.actor_id for row in proof.effect.result.after),('pc',))

    def test_allied_npc_pays_one_real_slot_without_fate_or_changes_to_other_side(self):
        before=prepare_pc_melee_state(profile_priest_scene(deity=DeityId.SIGMAR))
        self.assertEqual(pc_melee_next_actor(before),'ally')
        proof=beacon(before,'ally',die=10)
        after=PcMeleeStep(before,proof).state
        self.assertEqual(proof.effect.result.test.test.effective_successes,0)
        self.assertEqual(tuple(row.actor_id for row in proof.effect.result.after),('ally','pc'))
        self.assertEqual(after.party,before.party)
        self.assertEqual(after.enemies,before.enemies)
        self.assertFalse(hasattr(after.enemy('ally').state,'fate'))
        self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
        self.assertEqual(after.round_state.active_turn.actor_id,'ally')
        with self.assertRaises(ValueError):replace(proof.effect.result,selected_staggered_ids=('minion1',))
        request=proof.effect.result.source.test
        request=replace(request,test=replace(request.test,profile=replace(request.test.profile,characteristic=3)))
        wrong_test=PrayerTestResult(request,resolve_test(request.test,Constant(10),decisions=KeepAllFailures()))
        wrong_result=BeaconRallyResult(replace(proof.effect.result.source,test=request),wrong_test,())
        with self.assertRaisesRegex(ValueError,'post-Broken Willpower'):
            PcPrayerEffectProof(proof.action,PcBeaconPrayerEffect(wrong_result))

    def test_opposition_beacon_removes_actual_allied_stagger_inside_existing_morr_ledger(self):
        initial=prepare_pc_melee_state(protected_enemy_scene())
        paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'pc','minion1'))
        state=PcMeleeStep(initial,paid).state
        state=strike(start_attack(finish_turn(state)))
        self.assertTrue(state.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        state=strike(start_attack(finish_turn(state)))
        before=finish_turn(state)
        self.assertEqual(pc_melee_next_actor(before),'priest')
        prior=before.morr_protections[0]
        proof=beacon(before,'priest',('minion1',))
        after=PcMeleeStep(before,proof).state
        ledger=after.morr_protections[0]
        self.assertFalse(after.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(after.enemy('minion1').state.injury,ledger.state)
        self.assertEqual(ledger.state.wounds,prior.state.wounds)
        self.assertEqual(ledger.pending_causes,prior.pending_causes)
        self.assertEqual(ledger.current_contact,prior.current_contact)
        self.assertEqual(after.party,before.party)
        self.assertFalse(hasattr(after.enemy('priest').state,'fate'))
        receipts=tuple(row for row in ledger.entries if type(row) is MorrBeaconConditionChange)
        self.assertEqual(tuple(row.phase for row in receipts),(MorrBeaconPhase.BEFORE_TEST,MorrBeaconPhase.AFTER_TEST))
        self.assertTrue(all(row.result==proof.effect.result for row in receipts))
        from towr.domain.faith_morr_death_models import append_morr_mortality
        with self.assertRaises(ValueError):append_morr_mortality(ledger,receipts[-1])
        prefix=append_morr_mortality(prior,receipts[0])
        forged=deepcopy(receipts[-1])
        object.__setattr__(forged.state,'defeated',0)
        with self.assertRaises((TypeError,ValueError)):append_morr_mortality(prefix,forged)
        with self.assertRaises(ValueError):replace(proof.effect.result.source.preparation,
            targets=proof.effect.result.source.preparation.targets[:1])
