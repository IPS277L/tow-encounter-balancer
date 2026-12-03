"""Actual source-bound physical life, no stand-in frame or combat turn."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_magic_scenarios import magic_scenario
from tests.integration.test_familiar_magic_native import add_familiar
from tests.unit.test_pc_grimoire import source as book_scene
from towr.domain.familiar_battle_source_models import FamiliarBattleSource,FamiliarLocation,FamiliarLocationKind,FamiliarSensoryFact
from towr.domain.familiar_lifecycle_models import FamiliarDestructionRequest,FamiliarDestructionResult,FamiliarGmDestruction
from towr.domain.familiar_observation_models import FamiliarObservationRequest,FamiliarObservationResult
from towr.domain.familiar_models import FamiliarPresence
from towr.domain.pc_familiar_lifecycle_models import (
    PcFamiliarObservationProof,PcFamiliarDestructionProof,current_familiar_scene,expected_familiar_return,
    familiar_observes,familiar_speech_understood,
)
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
from towr.domain.talent_catalog import FamiliarEffect as E
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_melee_runner import complete_pc_melee_step


def observe(state,scene,identifier='gm:observation',flight=False):
    current=state.familiars[0]
    return PcFamiliarObservationProof(state,FamiliarObservationResult(FamiliarObservationRequest(identifier,
        current.owner_id,'gm:physical-source',current.access,current_familiar_scene(current),scene,flight)))


class FamiliarLifecycleNativeTests(TestCase):
    def test_linked_actual_focus_senses_speech_and_skulk_do_not_create_actions_or_spell_range(self):
        state=prepare_pc_melee_state(add_familiar(magic_scenario(), 'pc1', (E.LINKED,E.POISON_TONGUE,E.SKULKER,E.FLIGHT)))
        current=state.familiars[0]
        scene=FamiliarBattleSource(replace(current.facts,presence=FamiliarPresence.LINKED_AWAY),
            FamiliarLocation(FamiliarLocationKind.EXTERNAL,reference_id='gm:watchtower',within_long_confirmed=False,several_miles_confirmed=True),
            speech_confirmed=True,focus_confirmed=True,sensory_facts=(FamiliarSensoryFact('gm:saw','actual:subject',True,False),))
        step=complete_pc_melee_step(state,observe(state,scene,flight=True));after=step.state
        self.assertTrue(familiar_observes(after,'pc1','actual:subject'))
        self.assertFalse(familiar_observes(after,'pc1','actual:subject',hearing=True))
        self.assertTrue(familiar_speech_understood(after,'pc1','minion1'))
        self.assertEqual(after.round_state,state.round_state)
        self.assertEqual(after.battlefield,state.battlefield)
        self.assertIsNone(expected_familiar_return(after))
        self.assertEqual(PcMeleeStep(deepcopy(state),deepcopy(step.proof)).state,after)
        with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(after,step.proof)
        with self.assertRaisesRegex(ValueError,'bank cannot drop'):
            replace(after,familiars=())

    def test_actual_beyond_long_returns_beside_owner_without_free_action_or_movement(self):
        state=prepare_pc_melee_state(add_familiar(magic_scenario(),'pc1',(E.FLIGHT,)))
        current=state.familiars[0]
        scene=replace(current_familiar_scene(current),location=FamiliarLocation(FamiliarLocationKind.EXTERNAL,
            reference_id='gm:beyond-long',within_long_confirmed=False))
        after=complete_pc_melee_step(state,observe(state,scene)).state
        proof=expected_familiar_return(after)
        self.assertIsNotNone(proof)
        returned=complete_pc_melee_step(after,proof).state
        self.assertEqual(returned.familiars[0].location.zone_id,state.familiars[0].location.zone_id)
        self.assertEqual(returned.round_state,state.round_state)
        self.assertIsNone(expected_familiar_return(returned))
        with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(returned,proof)

    def test_destruction_drops_actual_book_and_does_not_restore_body_items_or_fate(self):
        state=prepare_pc_melee_state(book_scene(location=WeaponItemLocation.FAMILIAR_HELD,familiar=True))
        current=state.familiars[0]
        death=FamiliarDestructionResult(FamiliarDestructionRequest('actual:death','pc1',current.access,current.facts,
            gm_event=FamiliarGmDestruction('gm:death','gm:familiar','actual:source')))
        step=complete_pc_melee_step(state,PcFamiliarDestructionProof(state,death));after=step.state
        self.assertFalse(after.familiars[0].facts.alive)
        item=after.participant('pc1').tool_inventory.items[0]
        self.assertIs(item.location,WeaponItemLocation.DROPPED)
        self.assertIsNone(item.familiar_holder_id)
        self.assertEqual(item.dropped_zone_id,current.location.zone_id)
        self.assertEqual(after.participant('pc1').fate,state.participant('pc1').fate)
        self.assertEqual(PcMeleeStep(deepcopy(state),deepcopy(step.proof)).state,after)
        with self.assertRaises((ValueError,TypeError)):complete_pc_melee_step(after,step.proof)

    def test_observation_cannot_resurrect_or_fly_without_choice(self):
        state=prepare_pc_melee_state(add_familiar(magic_scenario(),'pc1',(E.ARMOURED,)))
        current=state.familiars[0]
        with self.assertRaisesRegex(ValueError,'Flight'):
            observe(state,current_familiar_scene(current),flight=True)
        with self.assertRaisesRegex(ValueError,'destruction'):
            observe(state,replace(current_familiar_scene(current),facts=replace(current.facts,alive=False)))

    def test_paid_last_rites_wound_destroys_champions_familiar_without_a_table(self):
        from tests.unit.test_pc_last_rites_sources import scene
        from tests.integration.test_familiar_combatant_native import combatant_source
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.faith_catalog import PrayerId
        from towr.domain.pc_prayer_action_models import build_pc_prayer_action,execute_pc_prayer_action
        from towr.domain.pc_last_rites_models import execute_pc_last_rites_effect
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.domain.pc_martyr_models import pc_martyr_decisions
        from tests.integration.test_pc_last_rites import NoDice
        before=prepare_pc_melee_state(combatant_source(scene(policy=TargetInjuryPolicy.CHAMPION),'minion1'))
        action=execute_pc_prayer_action(build_pc_prayer_action(before,'pc',PrayerId.LAST_RITES,('minion1',)))
        effect=execute_pc_last_rites_effect(before,action,NoDice(),decisions=pc_martyr_decisions(before,None))
        step=complete_pc_melee_step(before,PcPrayerEffectProof(action,effect));after=step.state
        self.assertFalse(after.familiars[0].facts.alive)
        self.assertEqual(after.npc_champions,before.npc_champions)
        self.assertIsNone(after.pending_wound)
        self.assertFalse(after.pending)
        self.assertEqual(len(after.familiar_destructions),1)
        self.assertEqual(PcMeleeStep(deepcopy(before),deepcopy(step.proof)).state,after)

    def test_combatant_wound_also_drops_the_actual_book_in_the_same_native_transition(self):
        from tests.unit.test_familiar_models import familiar_talent
        from tests.integration.test_familiar_magic_native import prefix
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.talent_catalog import TalentId
        scene=book_scene(location=WeaponItemLocation.FAMILIAR_HELD,familiar=True)
        member=scene.party[0]
        member=replace(member,pc=replace(member.pc,reason=4),
            talents=tuple(row for row in member.talents if row.id is not TalentId.FAMILIAR)
                +(familiar_talent(E.BOOKREST,E.COMBATANT),),
            familiar=replace(member.familiar,facts=replace(member.familiar.facts,participation_confirmed=True)))
        scene=replace(scene,party=(member,))
        rows,rng=prefix(scene,(9,9,9,9,10,10,10,5),PcMagicEffectProof)
        step=rows[-1];after=step.state
        self.assertFalse(after.familiars[0].facts.alive)
        self.assertIs(after.participant('pc1').tool_inventory.items[0].location,WeaponItemLocation.DROPPED)
        self.assertEqual(len(after.familiar_destructions),1)
        self.assertIsNone(after.pending_wound)
        self.assertEqual(PcMeleeStep(deepcopy(step.source),deepcopy(step.proof)).state,after)
        with self.assertRaises((ValueError,TypeError)):replace(after,familiar_destructions=())
