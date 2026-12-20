"""Paid Martyr and actual incoming Attack, without original table dice."""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_pc_morr_combat import (
    patient_scene,commit,finish_turn,start_attack,strike,Constant,
)
from tests.unit.test_pc_prayer_action import description
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
from towr.domain.pc_martyr_models import execute_pc_martyr_wound,PcMartyrReturnProof,PcMartyrReturnRequest
from towr.domain.pc_melee_result_models import (
    prepare_pc_melee_state,PcMeleeStep,PcWoundCompletionProof,PcFateDecline,build_pc_wound_completion,
)
from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.wound_interception_models import DeferredCharacterWound
from towr.rules.wound_lifecycle_resolution import complete_character_wound_lifecycle
from towr.engine.pc_melee_runner import _Decisions
from towr.engine.pc_pending_resolution import resolve_pending_pc_step


def scene():
    base=patient_scene(enemy_count=1)
    context=replace(base.battlefield.faith_context,shallya_merciful_actor_ids=())
    base=replace(base,battlefield=replace(base.battlefield,faith_context=context))
    priest=description(PrayerId.MARTYR).party[0]
    return replace(base,party=(replace(priest,target_priority=base.party[0].target_priority,
        defeat_decisions=base.party[0].defeat_decisions),base.party[1]))


def incoming(source=None):
    state=prepare_pc_melee_state(scene() if source is None else source)
    action=execute_pc_prayer_action(build_pc_prayer_action(state,'pc',PrayerId.MARTYR,('patient',)))
    state=PcMeleeStep(state,PcPrayerEffectProof(action,prepare_pc_martyr(state,action))).state
    state=strike(start_attack(finish_turn(state)),attacker_value=10)
    while state.pending:
        state=commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
    # No Wound dice are supplied. A wrong eager table roll must fail here.
    return strike(start_attack(finish_turn(state)))


def profile_incoming(*,champion=False,disposition=None):
    from tests.integration.test_pc_initial_morr_prayer import allied_source
    from tests.unit.test_faith_sources import faith_talents
    from towr.domain.talent_models import DeityId
    from towr.domain.resolution_models import TargetInjuryPolicy
    base=allied_source(champion=champion)
    creature=replace(base.npc_allies[0].definition.generated_components,
        talents=faith_talents(2,deity=DeityId.SHALLYA))
    source=replace(base,party=(replace(base.party[0],combat_equipment=()),),
        npc_allies=(creature.participant('ally',side=base.npc_allies[0].state.side),),
        enemy_target_priority=('pc','ally'),battlefield=replace(base.battlefield,faith_context=replace(
            base.battlefield.faith_context,martyr_defeat_disposition=disposition,
            shallya_merciful_actor_ids=())))
    state=prepare_pc_melee_state(source)
    action=execute_pc_prayer_action(build_pc_prayer_action(state,'ally',PrayerId.MARTYR,('pc',)))
    state=PcMeleeStep(state,PcPrayerEffectProof(action,prepare_pc_martyr(state,action))).state
    state=strike(start_attack(finish_turn(state)),attacker_value=10)
    while state.pending:state=commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
    return strike(start_attack(finish_turn(state)))


class PcMartyrNativeTests(TestCase):
    def test_missing_scene_outcome_cannot_silently_kill_actual_profile_recipient(self):
        state=profile_incoming()
        with self.assertRaisesRegex(ValueError,'scene GM outcome before RNG'):
            execute_pc_martyr_wound(state,SequenceRandom(()),_Decisions())
        self.assertEqual(state.enemy('ally').state.injury.wounds,0)
        self.assertIs(type(state.pending[0]),DeferredCharacterWound)

    def test_cleaving_keeps_weapon_cause_but_anchors_actual_accepted_recipient(self):
        from tests.unit.test_cleaving_blow_execution import npc_source
        from towr.domain.pc_cleaving_blow_models import cleaving_wound_triggers,expected_cleaving_start
        source=scene()
        source=replace(source,enemies=npc_source().enemies)
        state=incoming(source)
        self.assertEqual(cleaving_wound_triggers(state),())
        transfer=execute_pc_martyr_wound(state,SequenceRandom((1,)),_Decisions())
        state=PcMeleeStep(state,transfer).state
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(state))
        decline=PcFateDecline('pc',state.pending_wound.request_id,'wound',state.source.participant('pc').fate_policy)
        state=commit(state,PcWoundCompletionProof(completion,decline))
        state=PcMeleeStep(state,PcMartyrReturnProof(state,transfer.id)).state
        triggers=cleaving_wound_triggers(state)
        self.assertEqual(len(triggers),1)
        self.assertEqual(triggers[0].actor_id,'minion1')
        self.assertEqual(triggers[0].wounded_target_id,'pc')
        self.assertEqual(triggers[0].wound_id,transfer.result.request_id)
        self.assertEqual(expected_cleaving_start(state).target_ids,('patient',))
        from towr.engine.pc_wave_execution import resolve_pc_wave_step
        from towr.domain.pc_cleaving_blow_models import PcCleavingEndProof
        state=commit(state,expected_cleaving_start(state))
        wave=resolve_pc_wave_step(state,SequenceRandom(()),_Decisions())
        self.assertIs(type(wave.result.deferred_character_wound),DeferredCharacterWound)
        original=state.participant('patient')
        state=commit(state,wave)
        transfer=execute_pc_martyr_wound(state,SequenceRandom((1,1)),_Decisions())
        state=PcMeleeStep(state,transfer).state
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(state))
        decline=PcFateDecline('pc',state.pending_wound.request_id,'wound',state.source.participant('pc').fate_policy)
        state=commit(state,PcWoundCompletionProof(completion,decline))
        state=PcMeleeStep(state,PcMartyrReturnProof(state,transfer.id)).state
        self.assertEqual(state.participant('patient'),original)
        self.assertEqual(len(state.participant('pc').injury.wounds),2)
        self.assertEqual(len(cleaving_wound_triggers(state)),1)
        end=resolve_pc_wave_step(state,SequenceRandom(()),_Decisions())
        self.assertIs(type(end),PcCleavingEndProof)
        state=commit(state,end)
        self.assertIsNone(expected_cleaving_start(state))

    def test_scarab_credits_only_actual_recipient_wound_and_keeps_original_hit_drained(self):
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.pc_magic_weapon_models import expected_scarab_charge,actor_inventory
        source=scene()
        scarab=magic_battle('scarab_knife',npc_magic=True).enemies[0].definition.generated_components
        source=replace(source,enemies=(scarab.participant('minion1'),))
        state=incoming(source)
        original=state.participant('patient')
        self.assertTrue(original.injury.conditions.has(Condition.DRAINED))
        self.assertIsNone(expected_scarab_charge(state))
        transfer=execute_pc_martyr_wound(state,SequenceRandom((1,)),_Decisions())
        state=PcMeleeStep(state,transfer).state
        self.assertIsNone(expected_scarab_charge(state))
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(state))
        decline=PcFateDecline('pc',state.pending_wound.request_id,'wound',state.source.participant('pc').fate_policy)
        state=commit(state,PcWoundCompletionProof(completion,decline))
        state=PcMeleeStep(state,PcMartyrReturnProof(state,transfer.id)).state
        charge=expected_scarab_charge(state)
        self.assertIsNotNone(charge)
        before=actor_inventory(state,'minion1').items[0].charges
        state=commit(state,charge)
        self.assertEqual(actor_inventory(state,'minion1').items[0].charges,before+1)
        self.assertEqual(state.participant('patient'),original)
        self.assertIsNone(expected_scarab_charge(state))
        with self.assertRaises((TypeError,ValueError)):commit(state,charge)

    def test_enemy_priest_can_protect_opposing_pc_without_fictitious_attack_pair(self):
        from tests.integration.test_pc_initial_morr_prayer import allied_source
        from tests.unit.test_faith_sources import faith_talents
        from towr.domain.talent_models import DeityId
        from towr.domain.turn_models import CombatSide
        from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithCreatureFact
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_martyr_models import PcMartyrProfileAck
        base=allied_source()
        priest=replace(base.npc_allies[0].definition.generated_components,
            talents=faith_talents(2,deity=DeityId.SHALLYA)).participant('minion1',side=CombatSide.OPPOSITION)
        attacker=base.enemies[0].definition.generated_components.participant('minion2')
        pc=replace(base.party[0],combat_equipment=(),target_priority=('minion1','minion2'),
            defeat_decisions=tuple(replace(base.party[0].defeat_decisions[0],target_id=actor)
                for actor in ('minion1','minion2')))
        context=replace(base.battlefield.faith_context,shallya_merciful_actor_ids=(),
            consciousness=(FaithConsciousnessFact('gm:priest-awake','minion1',True),),
            creatures=(FaithCreatureFact('minion1',False),FaithCreatureFact('minion2',False)),
            martyr_defeat_disposition=NpcDefeatDisposition.KNOCKED_OUT)
        source=replace(base,party=(pc,),npc_allies=(),enemies=(priest,attacker),
            player_side_activation_order=None,enemy_activation_order=('minion1','minion2'),
            enemy_target_priority=('pc',),npc_defeat_decisions=(),
            battlefield=replace(base.battlefield,faith_context=context))
        state=strike(start_attack(prepare_pc_melee_state(source)),attacker_value=10)
        while state.pending:state=commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
        state=finish_turn(state)
        action=execute_pc_prayer_action(build_pc_prayer_action(state,'minion1',PrayerId.MARTYR,('pc',)))
        state=PcMeleeStep(state,PcPrayerEffectProof(action,prepare_pc_martyr(state,action))).state
        state=strike(start_attack(finish_turn(state)))
        original=state.participant('pc')
        transfer=execute_pc_martyr_wound(state,SequenceRandom(()),_Decisions())
        self.assertEqual(transfer.target_id,'minion1')
        state=PcMeleeStep(state,transfer).state
        state=PcMeleeStep(state,PcMartyrProfileAck(state,transfer.id)).state
        state=PcMeleeStep(state,PcMartyrReturnProof(state,transfer.id)).state
        self.assertEqual(state.participant('pc'),original)
        self.assertEqual(state.enemy('minion1').state.injury.wounds,1)

    def test_champion_recipient_uses_own_table_without_pc_fate_or_profile_disposition(self):
        from towr.domain.injury_models import CharacterWoundType
        from towr.domain.pc_npc_champion_models import npc_champion_body
        state=profile_incoming(champion=True)
        original=state.participant('pc')
        proof=execute_pc_martyr_wound(state,SequenceRandom((1,)),_Decisions())
        self.assertIs(proof.result.wound_result.subject_type,CharacterWoundType.CHAMPION)
        self.assertFalse(proof.result.near_miss_eligible)
        state=PcMeleeStep(state,proof).state
        request=build_pc_wound_completion(state)
        self.assertIsNone(request.near_miss)
        state=commit(state,PcWoundCompletionProof(complete_character_wound_lifecycle(request),None))
        state=PcMeleeStep(state,PcMartyrReturnProof(state,proof.id)).state
        self.assertEqual(len(npc_champion_body(state,'ally').injury.wounds),1)
        self.assertEqual(state.participant('pc'),original)

    def test_only_final_pc_uses_real_near_miss_and_original_has_no_wound_or_fate_burn(self):
        from towr.domain.pc_melee_models import PcFatePolicy,PcNearMissPolicy
        from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
        source=scene();member=source.party[0]
        source=replace(source,party=(replace(member,fate_policy=PcFatePolicy.CONFIGURED,
            near_miss_policy=PcNearMissPolicy(1,0)),source.party[1]))
        state=incoming(source)
        original=state.participant('patient')
        rating=state.participant('pc').fate.rating
        proof=execute_pc_martyr_wound(state,SequenceRandom((1,)),_Decisions())
        state=PcMeleeStep(state,proof).state
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(state))
        self.assertIs(completion.outcome,CharacterWoundLifecycleOutcome.NEAR_MISS)
        state=commit(state,PcWoundCompletionProof(completion,None))
        state=PcMeleeStep(state,PcMartyrReturnProof(state,proof.id)).state
        self.assertEqual(state.participant('pc').injury.wounds,())
        self.assertEqual(state.participant('pc').fate.rating,rating-1)
        self.assertEqual(state.participant('patient'),original)

    def test_allied_profile_receives_one_wound_and_its_own_scene_outcome_without_table_or_fate(self):
        from tests.integration.test_pc_initial_morr_prayer import allied_source
        from tests.unit.test_faith_sources import faith_talents
        from towr.domain.talent_models import DeityId
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_martyr_models import PcMartyrProfileAck
        from towr.domain.pc_npc_distraction_models import _confirmed_death_source
        for disposition in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
            with self.subTest(disposition=disposition):
                base=allied_source()
                creature=replace(base.npc_allies[0].definition.generated_components,
                    talents=faith_talents(2,deity=DeityId.SHALLYA))
                source=replace(base,party=(replace(base.party[0],combat_equipment=()),),
                    npc_allies=(creature.participant('ally',side=base.npc_allies[0].state.side),),
                    enemy_target_priority=('pc','ally'),battlefield=replace(base.battlefield,faith_context=replace(
                        base.battlefield.faith_context,martyr_defeat_disposition=disposition,
            shallya_merciful_actor_ids=())))
                state=prepare_pc_melee_state(source)
                action=execute_pc_prayer_action(build_pc_prayer_action(state,'ally',PrayerId.MARTYR,('pc',)))
                state=PcMeleeStep(state,PcPrayerEffectProof(action,prepare_pc_martyr(state,action))).state
                state=strike(start_attack(finish_turn(state)),attacker_value=10)
                while state.pending:state=commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
                state=strike(start_attack(finish_turn(state)))
                victim=state.participant('pc')
                proof=execute_pc_martyr_wound(state,SequenceRandom(()),_Decisions())
                self.assertEqual(proof.target_id,'ally')
                self.assertEqual(proof.result.wounds_inflicted,1)
                state=PcMeleeStep(state,proof).state
                self.assertIsNone(state.pending_wound)
                self.assertEqual(state.participant('pc'),victim)
                state=PcMeleeStep(state,PcMartyrProfileAck(state,proof.id)).state
                self.assertEqual(state.enemy('ally').state.injury.wounds,1)
                self.assertTrue(state.enemy('ally').state.injury.defeated)
                self.assertEqual(_confirmed_death_source(state.history,'ally') is not None,
                    disposition is NpcDefeatDisposition.KILLED)
                state=PcMeleeStep(state,PcMartyrReturnProof(state,proof.id)).state
                self.assertEqual(state.pending,())
                self.assertEqual(state.participant('pc'),victim)

    def test_paid_prayer_defers_original_dice_and_completes_only_actual_pc_recipient(self):
        state=incoming()
        self.assertIsNone(state.pending_wound)
        self.assertIs(type(state.pending[0]),DeferredCharacterWound)
        victim=state.participant('patient')
        fate=state.participant('pc').fate
        self.assertEqual(len(victim.injury.wounds),0)
        self.assertTrue(victim.injury.conditions.has(Condition.STAGGERED))
        proof=execute_pc_martyr_wound(state,SequenceRandom((1,)),_Decisions())
        self.assertEqual(proof.route.target_id,'pc')
        state=PcMeleeStep(state,proof).state
        self.assertEqual(state.participant('patient'),victim)
        self.assertEqual(state.pending_actor_id,'pc')
        self.assertEqual(state.pending_wound.source_request.target_id,'pc')
        self.assertEqual(state.participant('pc').injury.wounds[0].table_total,1)
        self.assertEqual(state.participant('pc').fate,fate)
        completion=complete_character_wound_lifecycle(build_pc_wound_completion(state))
        decline=PcFateDecline('pc',state.pending_wound.request_id,'wound',state.source.participant('pc').fate_policy)
        state=commit(state,PcWoundCompletionProof(completion,decline))
        self.assertIs(type(state.pending[0]),PcMartyrReturnRequest)
        state=PcMeleeStep(state,PcMartyrReturnProof(state,proof.id)).state
        self.assertEqual(state.pending,())
        self.assertIsNone(state.pending_actor_id)
        self.assertEqual(state.participant('patient'),victim)
        self.assertTrue(state.participant('pc').injury.wounds[0].effect_resolved)
        with self.assertRaises((TypeError,ValueError)):PcMeleeStep(state,proof)
