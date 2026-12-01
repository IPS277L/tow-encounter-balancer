"""A real protected Profile defeat is not death or another available turn."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import patient_scene,finish_turn,start_attack,strike,commit
from tests.integration.test_pc_faith_journal import judgement
from towr.domain.faith_observance_models import FaithObservanceKind
from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep,PcProfileWoundProof,pc_melee_next_actor
from towr.domain.pc_magic_weapon_models import pc_profile_wound_decision
from towr.domain.pc_demigryph_models import latest_pc_kernel_attack


class MorrProfilePatientTests(TestCase):
    def test_actual_profile_wound_ack_preserves_defeat_exclusion_and_last_ward_death(self):
        description=patient_scene(enemy_count=2)
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
        from towr.domain.pc_combat_equipment_models import PcWeaponItem,PcItemLocation
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        description=replace(description,party=tuple(replace(row,pc=replace(row.pc,weapon=PcMeleeWeapon.SWORD),
            defeat_decisions=tuple(replace(decision,disposition=NpcDefeatDisposition.KILLED)
                for decision in row.defeat_decisions),
            initial_weapon_hand=PcWeaponHand.LEFT,combat_equipment=(PcWeaponItem(
                'sword',PcMeleeWeapon.SWORD,PcItemLocation.HELD,PcWeaponHand.LEFT),))
            if row.actor_id=='patient' else row for row in description.party))
        initial=prepare_pc_melee_state(description)
        prayer=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'pc','minion1'))
        state=PcMeleeStep(initial,prayer).state
        state=strike(start_attack(finish_turn(state)))
        ledger=state.morr_protections[0]
        self.assertEqual(ledger.target_id,'minion1')
        self.assertTrue(ledger.state.defeated)
        self.assertFalse(ledger.dead)
        self.assertEqual(len(ledger.pending_causes),1)
        attack=latest_pc_kernel_attack(state)
        ack=PcProfileWoundProof(state.pending[0],pc_profile_wound_decision(state,attack))
        state=commit(state,ack)
        self.assertIn('minion1',state.round_state.excluded_turn_entity_ids)
        self.assertFalse(state.morr_protections[0].dead)
        self.assertTrue(state.enemy('minion1').state.injury.defeated)
        ended=finish_turn(state)
        self.assertEqual(pc_melee_next_actor(ended),'minion2')
        broken=PcMeleeStep(ended,judgement(ended,FaithObservanceKind.BREACH)).state
        self.assertTrue(broken.morr_protections[0].dead)
        self.assertEqual(broken.enemy('minion1').state.injury,state.enemy('minion1').state.injury)
        self.assertEqual(replace(broken),broken)
