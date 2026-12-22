"""Paid Last Rites in actual journals; no invented Attack, corpse or Wound."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_pc_last_rites_sources import scene
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_undead_prayer_models import FaithCorpseFact
from towr.domain.injury_models import LastRitesMinionDestructionCause
from towr.domain.pc_last_rites_models import (
    execute_pc_last_rites_effect,expected_pc_last_rites_ack,
    pc_last_rites_necromancy_permitted,pc_last_rites_consecrations,
)
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.resolution_models import TargetInjuryPolicy


class NoDice:
    def randint(self,*args):raise AssertionError('corpse/Minion Last Rites never rolls Wound dice')


def pray(before,actor='pc',target='minion1',dice=None):
    action=execute_pc_prayer_action(build_pc_prayer_action(before,actor,PrayerId.LAST_RITES,(target,)))
    effect=execute_pc_last_rites_effect(before,action,NoDice() if dice is None else SequenceRandom(dice))
    proof=PcPrayerEffectProof(action,effect)
    return PcMeleeStep(before,proof).state,proof


def complete_character(before,*,near_miss=False):
    from tests.integration.test_pc_morr_combat import commit
    from towr.domain.pc_melee_result_models import build_pc_wound_completion,PcWoundCompletionProof,PcFateDecline
    from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
    target=before.pending_actor_id
    completion=complete_character_wound_lifecycle(build_pc_wound_completion(before))
    decline=(None if target not in before.source.pc_activation_order or near_miss else
        PcFateDecline(target,before.pending_wound.request_id,'wound',before.source.participant(target).fate_policy))
    return commit(before,PcWoundCompletionProof(completion,decline))


class PcLastRitesTests(TestCase):
    def test_minion_actual_direct_cause_precedes_once_only_equipment_cleanup(self):
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        before=prepare_pc_melee_state(scene())
        pending,proof=pray(before)
        old=before.enemy('minion1').state
        body=pending.enemy('minion1').state
        self.assertTrue(body.injury.defeated)
        self.assertEqual(body.injury.wounds,old.injury.wounds)
        self.assertEqual(body.injury.conditions,old.injury.conditions)
        self.assertIs(type(body.injury.defeat_cause),LastRitesMinionDestructionCause)
        self.assertEqual(body.available_attack_ids,old.available_attack_ids)
        self.assertEqual(pending.pending,(body.injury.defeat_cause,))
        self.assertIsNone(pending.pending_wound)
        self.assertEqual(pending.participant('pc').fate,before.participant('pc').fate)
        ack=expected_pc_last_rites_ack(pending)
        after=PcMeleeStep(pending,ack).state
        self.assertEqual(body.weapon_inventory,old.weapon_inventory)
        held = body.weapon_inventory.active
        self.assertIs(held.location, WeaponItemLocation.HELD)
        dropped = after.enemy('minion1').state.weapon_inventory.item(held.id)
        self.assertEqual(dropped, replace(held, location=WeaponItemLocation.DROPPED, grip=None))
        self.assertEqual(after.enemy('minion1').state.available_attack_ids,())
        self.assertFalse(after.enemy('minion1').state.wields_weapon)
        self.assertEqual(after.enemy('minion1').state.injury,body.injury)
        self.assertEqual(after.pending,())
        self.assertIn('minion1',after.round_state.excluded_turn_entity_ids)
        self.assertEqual(after.round_state.active_turn,pending.round_state.active_turn)
        self.assertTrue(after.round_state.active_turn.action_slots[-1].executed)
        self.assertEqual(after.history,(proof,ack))
        self.assertEqual(replace(deepcopy(after)),after)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(after,ack)
        with self.assertRaises((TypeError,ValueError)):replace(ack,effect_id=ack.effect_id+':foreign')
        with self.assertRaises((TypeError,ValueError)):replace(after,history=(proof,))
        with self.assertRaises((TypeError,ValueError)):replace(after,pending=(body.injury.defeat_cause,),pending_actor_id='minion1')

    def test_actual_external_corpse_is_consecrated_by_pc_allied_and_enemy_priests(self):
        from tests.integration.test_pc_world_prayers import initial
        for role in ('pc','ally','enemy'):
            with self.subTest(role=role):
                original,actor=initial(PrayerId.LAST_RITES,role=role)
                base=original.source
                world=base.battlefield.faith_context.world
                corpse=FaithCorpseFact('actual:corpse',original.battlefield.spatial.placement_for(actor).zone_id,
                    'gm:corpse','gm:confirmed-death',(actor,))
                context=replace(base.battlefield.faith_context,world=replace(world,corpses=(corpse,)))
                before=prepare_pc_melee_state(replace(base,battlefield=replace(base.battlefield,faith_context=context)))
                if role=='enemy':
                    from tests.integration.test_pc_world_prayers import miss_turn
                    before=miss_turn(before)
                self.assertTrue(pc_last_rites_necromancy_permitted(before,corpse))
                after,proof=pray(before,actor,corpse.corpse_id)
                self.assertFalse(pc_last_rites_necromancy_permitted(after,corpse))
                self.assertEqual(pc_last_rites_consecrations(after,corpse)[0].corpse,corpse)
                self.assertEqual(after.party,before.party)
                self.assertEqual(after.enemies,before.enemies)
                self.assertEqual(after.battlefield,before.battlefield)
                self.assertNotIn(corpse.corpse_id,tuple(row.entity_id for row in after.round_state.participants))
                self.assertTrue(after.round_state.active_turn.action_slots[-1].executed)
                self.assertEqual(after.pending,())
                with self.assertRaises(ValueError):PcMeleeStep(after,proof)

    def test_other_undead_receive_one_actual_wound_under_their_own_injury_policy(self):
        for policy in (TargetInjuryPolicy.BRUTE,TargetInjuryPolicy.MONSTROSITY,TargetInjuryPolicy.CHAMPION):
            with self.subTest(policy=policy):
                before=prepare_pc_melee_state(scene(policy=policy))
                pending,_=pray(before,dice=(3,))
                if policy is TargetInjuryPolicy.CHAMPION:
                    self.assertIsNotNone(pending.pending_wound)
                    self.assertFalse(pending.pending_wound.near_miss_eligible)
                    after=complete_character(pending)
                    self.assertEqual(tuple(row.table_total for row in after.enemy('minion1').state.injury.wounds),(3,))
                    self.assertFalse(after.enemy('minion1').state.injury.dead)
                else:
                    self.assertIsNone(pending.pending_wound)
                    after=PcMeleeStep(pending,expected_pc_last_rites_ack(pending)).state
                    self.assertEqual(after.enemy('minion1').state.injury.wounds,1)
                    self.assertFalse(after.enemy('minion1').state.injury.defeated)
                self.assertEqual(after.pending,())
                self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)
                self.assertFalse(hasattr(after.enemy('minion1').state,'fate'))

    def test_enemy_prayer_retains_the_real_pc_near_miss_window_without_npc_fate(self):
        from tests.integration.test_pc_world_prayers import initial
        from towr.domain.faith_scene_models import FaithCreatureFact
        from towr.domain.pc_melee_models import PcFatePolicy,PcNearMissPolicy
        from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
        original,actor=initial(PrayerId.LAST_RITES,role='enemy')
        base=original.source;member=base.party[0]
        member=replace(member,fate_policy=PcFatePolicy.CONFIGURED,near_miss_policy=PcNearMissPolicy(1,0))
        context=replace(base.battlefield.faith_context,creatures=(FaithCreatureFact('pc',True),))
        base=replace(base,party=(member,),battlefield=replace(base.battlefield,faith_context=context))
        from tests.integration.test_pc_world_prayers import miss_turn
        before=miss_turn(prepare_pc_melee_state(base))
        pending,proof=pray(before,actor,'pc',(3,))
        self.assertTrue(pending.pending_wound.near_miss_eligible)
        self.assertEqual(pending.pending_actor_id,'pc')
        after=complete_character(pending,near_miss=True)
        actual=after.history[-1].completion
        self.assertIs(actual.outcome,CharacterWoundLifecycleOutcome.NEAR_MISS)
        self.assertEqual(after.participant('pc').injury.wounds,())
        self.assertEqual(after.participant('pc').daily_wounds,before.participant('pc').daily_wounds)
        self.assertEqual(after.participant('pc').fate.rating,before.participant('pc').fate.rating-1)
        self.assertFalse(hasattr(after.enemy(actor).state,'fate'))
        self.assertEqual(after.round_state.active_turn.action_slots,proof.action.prayer.round_state.active_turn.action_slots)

    def test_stay_morr_defers_direct_destruction_until_actual_contact_release(self):
        from tests.integration.test_pc_morr_combat import finish_turn
        from tests.integration.test_pc_world_prayers import next_pc_round
        from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
        from towr.domain.pc_faith_observation_models import PcMorrReleaseProof
        from towr.domain.pc_prayer_rally_models import _confirmed_dead
        base=scene();member=base.party[0]
        # A real hands-free Athletics defence preserves the previously paid touch.
        member=replace(member,pc=replace(member.pc,athletics=6,defence=1))
        before=prepare_pc_melee_state(replace(base,party=(member,),max_rounds=3))
        contact=execute_pc_morr_prayer(build_pc_morr_prayer(before,'pc','minion1'))
        active=PcMeleeStep(before,contact).state
        before=next_pc_round(active)
        pending,proof=pray(before)
        after=PcMeleeStep(pending,expected_pc_last_rites_ack(pending)).state
        ledger=after.morr_protections[0]
        self.assertEqual(after.enemy('minion1').state.injury.wounds,0)
        self.assertFalse(ledger.dead)
        self.assertFalse(ledger.body_destroyed)
        self.assertEqual(len(ledger.pending_causes),1)
        self.assertTrue(ledger.current_contact.active)
        self.assertFalse(_confirmed_dead(after,'minion1',after.enemy('minion1').state.injury))
        released=PcMeleeStep(after,PcMorrReleaseProof('actual:release-last-rites','pc',
            contact.contact.activation.instance_id,len(after.history))).state
        self.assertTrue(released.morr_protections[0].dead)
        self.assertFalse(released.morr_protections[0].body_destroyed)
        self.assertEqual(released.enemy('minion1').state.injury.wounds,0)
        self.assertTrue(_confirmed_dead(released,'minion1',released.enemy('minion1').state.injury))

    def test_only_the_actual_detached_skeletal_steed_is_destroyed_without_new_wounds(self):
        from tests.support.talent_sources import paid_talent
        from tests.integration.test_pc_morr_combat import finish_turn,start_attack,strike,commit
        from towr.domain.pc_mount_models import CombatMount,expected_pc_dismount
        from towr.domain.pc_mount_retention_models import expected_pc_mount_retention
        from towr.domain.pc_melee_result_models import pc_melee_round_participants
        from towr.domain.talent_catalog import TalentId
        from towr.domain.turn_models import CombatRoundAdvanceRequest
        from towr.rules.turn_resolution import advance_combat_round
        from towr.domain.pc_back_in_saddle_models import available_remount
        base=scene(corpse=True);member=base.party[0]
        member=replace(member,mount=CombatMount.SKELETAL_STEED,
            pc=replace(member.pc,agility=4),talents=(*member.talents,paid_talent(TalentId.BACK_IN_THE_SADDLE)))
        initial=prepare_pc_melee_state(replace(base,party=(member,),facts=replace(base.facts,unmounted=False),max_rounds=3))
        paid,_=pray(initial,target='corpse')
        wounded=strike(start_attack(finish_turn(paid)),(9,))
        accepted=complete_character(wounded)
        dismount=expected_pc_dismount(accepted)
        self.assertIsNotNone(dismount)
        detached=commit(accepted,dismount)
        retention=expected_pc_mount_retention(detached)
        self.assertIsNotNone(retention)
        retained=commit(detached,retention)
        self.assertEqual(retained.battlefield.spatial.placement_for('pc:mount').zone_id,
            retained.battlefield.spatial.placement_for('pc').zone_id)
        ended=finish_turn(retained)
        before=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(ended.source.id+':r1:advance',
            ended.round_state,pc_melee_round_participants(ended))))
        pending,proof=pray(before,target='pc:mount')
        self.assertIsNotNone(proof.effect.effect.creature.canonical_undead_source)
        after=PcMeleeStep(pending,expected_pc_last_rites_ack(pending)).state
        body=next(row for row in after.companions if row.rider_id=='pc').snapshot.state
        self.assertTrue(body.injury.defeated)
        self.assertEqual(body.injury.wounds,0)
        self.assertEqual(body.available_attack_ids,())
        self.assertFalse(after.mounts[0].mounted)
        self.assertIsNone(available_remount(after,'pc'))
        self.assertEqual(after.participant('pc').injury,before.participant('pc').injury)
        self.assertEqual(after.participant('pc').fate,before.participant('pc').fate)

    def test_destroyed_body_needs_an_actual_corpse_observation_and_a_new_paid_consecration(self):
        from tests.unit.test_talent_actor_source import npc
        from tests.integration.test_pc_morr_combat import finish_turn,commit
        from tests.integration.test_pc_world_prayers import miss_turn
        from towr.domain.pc_last_rites_models import PcCorpseObservationProof,pc_last_rites_corpse_facts
        from towr.domain.faith_scene_models import FaithCreatureFact
        from towr.domain.pc_melee_result_models import pc_melee_round_participants
        from towr.domain.turn_models import CombatRoundAdvanceRequest
        from towr.rules.turn_resolution import advance_combat_round
        base=scene();member=base.party[0]
        member=replace(member,target_priority=('minion1','spare'),defeat_decisions=(
            *member.defeat_decisions,replace(member.defeat_decisions[0],target_id='spare')))
        context=replace(base.battlefield.faith_context,
            creatures=(*base.battlefield.faith_context.creatures,FaithCreatureFact('spare',False)))
        initial=prepare_pc_melee_state(replace(base,party=(member,),max_rounds=3,
            battlefield=replace(base.battlefield,faith_context=context),
            enemies=(*base.enemies,npc().participant('spare')),enemy_activation_order=('minion1','spare')))
        pending,_=pray(initial)
        destroyed=PcMeleeStep(pending,expected_pc_last_rites_ack(pending)).state
        self.assertEqual(pc_last_rites_corpse_facts(destroyed),())
        corpse=FaithCorpseFact('minion1',destroyed.battlefield.spatial.placement_for('minion1').zone_id,
            'gm:actual-destroyed-body','gm:actual-confirmed-death',('pc',))
        observation=PcCorpseObservationProof('actual:body-observed',destroyed,corpse)
        observed=PcMeleeStep(destroyed,observation).state
        self.assertEqual(observed.party,destroyed.party)
        self.assertEqual(observed.enemies,destroyed.enemies)
        self.assertEqual(observed.round_state,destroyed.round_state)
        self.assertTrue(pc_last_rites_necromancy_permitted(observed,corpse))
        with self.assertRaises(ValueError):PcMeleeStep(observed,observation)
        ended=miss_turn(finish_turn(observed))
        before=commit(ended,advance_combat_round(CombatRoundAdvanceRequest(ended.source.id+':r1:advance',
            ended.round_state,pc_melee_round_participants(ended))))
        consecrated,proof=pray(before,target='minion1')
        self.assertEqual(proof.effect.effect.corpse,corpse)
        self.assertFalse(pc_last_rites_necromancy_permitted(consecrated,corpse))
        self.assertEqual(consecrated.enemy('minion1').state.injury.wounds,0)

    def test_profile_knockout_keeps_its_actual_causer_decision_and_cannot_become_death(self):
        from towr.domain.injury_models import ProfileInjuryState
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_morr_observation_models import pc_npc_knockout_source
        from towr.domain.pc_faith_journal_models import _actual_profile_disposition
        from towr.domain.pc_npc_distraction_models import _confirmed_death_source
        base=scene(policy=TargetInjuryPolicy.BRUTE);enemy=base.enemies[0];member=base.party[0]
        member=replace(member,defeat_decisions=(replace(member.defeat_decisions[0],
            disposition=NpcDefeatDisposition.KNOCKED_OUT),))
        enemy=replace(enemy,definition=replace(enemy.definition,wound_limit=1),
            state=replace(enemy.state,injury=ProfileInjuryState(0,1)))
        before=prepare_pc_melee_state(replace(base,party=(member,),enemies=(enemy,)))
        pending,_=pray(before)
        ack=expected_pc_last_rites_ack(pending)
        after=PcMeleeStep(pending,ack).state
        self.assertEqual(after.enemy('minion1').state.injury.wounds,1)
        self.assertEqual(ack.decision.attacker_id,'pc')
        self.assertIs(ack.decision.disposition,NpcDefeatDisposition.KNOCKED_OUT)
        self.assertEqual(pc_npc_knockout_source(after.history,'minion1'),(1,ack.id))
        self.assertEqual(_actual_profile_disposition(after,'minion1'),ack.decision)
        self.assertIsNone(_confirmed_death_source(after.history,'minion1'))
        with self.assertRaises((TypeError,ValueError)):
            replace(ack,decision=replace(ack.decision,disposition=NpcDefeatDisposition.KILLED))
        with self.assertRaises(ValueError):pc_npc_knockout_source((ack,),'minion1')

