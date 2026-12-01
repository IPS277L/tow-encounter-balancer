"""Paid combat prefixes around Sigmar's free once-per-battle recovery."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_world_prayers import initial
from tests.integration.test_pc_morr_combat import start_attack,strike,commit
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_melee_result_models import PcAttackerStaggerProof,PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_sigmar_favour_models import expected_pc_sigmar_recovery
from towr.domain.resolution_models import AttackerStaggerRequest


class PcSigmarRecoveryTests(TestCase):
    def test_free_recovery_extends_actual_morr_body_without_reusing_an_unrelated_prefix(self):
        from tests.integration.test_pc_morr_combat import patient_scene,paid_patient,finish_turn
        from tests.unit.test_faith_sources import faith_talents
        from towr.domain.faith_battle_source_models import FaithBattleSource
        from towr.domain.faith_scene_models import FaithConsciousnessFact
        from towr.domain.faith_morr_sigmar_models import MorrSigmarRecovery
        from towr.domain.talent_catalog import TalentOrigin
        from towr.domain.talent_models import DeityId,TalentOwnerFacts
        scene=patient_scene(enemy_count=1)
        patient=replace(scene.party[1],talents=faith_talents(1,deity=DeityId.SIGMAR),
            faith=FaithBattleSource('gm:patient-sigmar',True,0),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
        context=scene.battlefield.faith_context
        context=replace(context,consciousness=(*context.consciousness,
            FaithConsciousnessFact('gm:patient-awake','patient',True)))
        scene=replace(scene,party=(scene.party[0],patient),
            battlefield=replace(scene.battlefield,faith_context=context))
        protected=paid_patient(scene)
        missed=strike(start_attack(finish_turn(protected)),attacker_value=10)
        for request in missed.pending:
            self.assertIs(type(request),AttackerStaggerRequest)
            missed=commit(missed,PcAttackerStaggerProof(request))
        self.assertTrue(missed.participant('patient').injury.conditions.has(Condition.STAGGERED))
        proof=expected_pc_sigmar_recovery(missed,'patient')
        after=PcMeleeStep(missed,proof).state
        ledger=next(row for row in after.morr_protections if row.target_id=='patient')
        self.assertTrue(any(type(row) is MorrSigmarRecovery for row in ledger.entries))
        self.assertEqual(ledger.state,after.participant('patient').injury)
        self.assertFalse(ledger.state.conditions.has(Condition.STAGGERED))
        self.assertTrue(ledger.current_contact.active)
        self.assertEqual(after.round_state,missed.round_state)
        self.assertEqual(after.participant('patient').fate,missed.participant('patient').fate)
        with self.assertRaises(ValueError):PcMeleeStep(after,proof)

    def test_actual_miss_recovery_is_free_once_and_shared_for_pc_and_npc(self):
        for role in ('pc','ally','enemy'):
            with self.subTest(role=role):
                before,actor=initial(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE,role=role)
                if role=='ally':
                    from towr.domain.weapon_inventory_models import WeaponItemLocation,WeaponGrip
                    from towr.domain.turn_models import CombatSide
                    creature=before.source.npc_allies[0].definition.generated_components
                    creature=replace(creature,weapons=tuple(replace(item,initial_location=WeaponItemLocation.HELD,
                        initial_grip=WeaponGrip.LEFT) for item in creature.weapons))
                    before=prepare_pc_melee_state(replace(before.source,npc_allies=(creature.participant(
                        actor,side=CombatSide.PLAYERS_AND_ALLIES),)))
                missed=strike(start_attack(before),attacker_value=10)
                for request in missed.pending:
                    self.assertIs(type(request),AttackerStaggerRequest)
                    missed=commit(missed,PcAttackerStaggerProof(request))
                self.assertTrue(pc_actor_injury(missed,actor).conditions.has(Condition.STAGGERED))
                proof=expected_pc_sigmar_recovery(missed,actor)
                self.assertIsNotNone(proof)
                after=PcMeleeStep(missed,proof).state
                self.assertFalse(pc_actor_injury(after,actor).conditions.has(Condition.STAGGERED))
                self.assertEqual(after.round_state,missed.round_state)
                self.assertEqual(after.participant('pc').fate,missed.participant('pc').fate)
                self.assertEqual(after.participant('pc').daily_wounds,missed.participant('pc').daily_wounds)
                self.assertEqual(after.faith_actors,missed.faith_actors)
                self.assertIsNone(expected_pc_sigmar_recovery(after,actor))
                with self.assertRaises(ValueError):PcMeleeStep(after,proof)
                with self.assertRaises(ValueError):replace(after,history=after.history[:-1])

    def test_an_ongoing_symptom_cannot_be_removed_as_a_free_recovery(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentState,FaithAilmentKind
        from towr.domain.turn_models import CombatTurnStartRequest
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        from towr.rules.turn_resolution import start_combat_turn
        before,actor=initial(PrayerId.BEACON_OF_RIGHTEOUS_VIRTUE)
        context=before.source.battlefield.faith_context
        context=replace(context,ailments=(FaithAilmentState(actor,(FaithAilment(
            'ongoing-disease','gm:disease',FaithAilmentKind.DISEASE,frozenset((Condition.STAGGERED,))),)),))
        source=replace(before.source,battlefield=replace(before.source.battlefield,faith_context=context))
        before=prepare_pc_melee_state(source)
        started=commit(before,start_combat_turn(CombatTurnStartRequest(
            pc_melee_action_id(before,actor)+':start',before.round_state,actor)))
        self.assertIsNone(expected_pc_sigmar_recovery(started,actor))
        self.assertTrue(pc_actor_injury(started,actor).conditions.has(Condition.STAGGERED))
