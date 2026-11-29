"""Prepared execution matches real equipment, body and spell continuations.

Only complete initial sources and existing literal whole-battle fixtures are
used. Prepared late frames from isolated rule tests are not battle inputs.
"""
from dataclasses import replace
from itertools import chain, repeat
import unittest
from unittest.mock import patch

from tests.helpers import SequenceRandom
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.engine.pc_melee_runner import run_pc_melee_scenario


class PcPreparedEquipmentTests(PcPreparedAssertions, unittest.TestCase):
    def assert_path(self, source, factory, *proof_names, check=None):
        """Check that the reference actually visits the feature being compared."""
        def reference(*args, **kwargs):
            result=run_pc_melee_scenario(*args, **kwargs)
            self.assertIsNone(result.unsupported)
            kinds={type(step.proof).__name__ for step in result.steps}
            self.assertTrue(set(proof_names)<=kinds,(source.id,set(proof_names)-kinds))
            if check is not None:check(result)
            return result
        with patch('tests.support.pc_prepared_assertions.run_pc_melee_scenario',side_effect=reference):
            self.assert_same(source,factory)

    def test_blunderbuss_secondary_queue_matches_full_replay(self):
        from tests.support.pc_blunderbuss_scenarios import make_pc_blunderbuss_scenario
        from tests.integration.test_pc_battlefield_blunderbuss import FirstMissesThenOnes
        self.assert_path(make_pc_blunderbuss_scenario(enemy_count=3,max_rounds=1,ballistic_skill=5,shooting=6),
            lambda seed:FirstMissesThenOnes(), 'PcBlunderbussNearbyProof')

    def test_profile_wound_negation_queue_matches_full_replay(self):
        from tests.support.magic_weapon_battles import magic_battle
        from tests.support.oath_sources import lady
        from tests.integration.test_oath_native import lady_context, LiteralD10
        source=magic_battle('scarab_knife',pc_strength=6,npc_toughness=3,
            pc_toughness=20,rounds=1,initial_charges=0)
        enemy=source.enemies[0]
        npc=replace(enemy.definition.generated_components,talents=(lady(free=True),),
            oath_context=lady_context(prebattle=True))
        source=replace(source,enemies=(npc.participant(enemy.state.actor_id),))
        self.assert_path(source,lambda seed:LiteralD10(1),'PcOathNegationAckProof')

    def test_minion_stagger_defeat_queue_matches_full_replay(self):
        from tests.unit.test_m31_pc_goblin_execution import scene
        self.assert_path(scene(goblins=1),
            lambda seed:ScriptedD10(([1,1,10,10]+[10]*3)*2),'PcMinionStaggerDefeatProof')

    def test_champion_injured_arm_recovers_with_actual_critical_aftermath(self):
        from tests.unit.test_c24_champion_native import champion_scenario
        source=champion_scenario(party_size=2)
        values=[1]*4+[10]*2+[1]+[1]*4+[10]*2+[8,8,1]
        self.assert_path(source,lambda seed:SequenceRandom([*values,*([10]*800)]),
            'PcWoundCompletionProof','PcNpcChampionRecoverProof')

    def test_champion_defenceless_clock_ends_with_real_critical_death(self):
        from tests.unit.test_c24_champion_native import champion_scenario
        values=[1]*4+[10]*2+[1]+[1]*4+[10]*2+[10,10,1]
        self.assert_path(champion_scenario(party_size=2),
            lambda seed:SequenceRandom([*values,*([10]*800)]),
            'PcWoundCompletionProof','PcIncapacitatedTurnEndProof')

    def test_champion_treatment_uses_physical_kit_and_suppression_receipts(self):
        from tests.unit.test_c24_medical_native import treatment_source,treatment_rng
        self.assert_path(treatment_source(rounds=2),lambda seed:treatment_rng(),
            'PcMedicalEquipmentProof','PcMedicalTreatmentProof','PcMedicalSuppressionProof')

    def test_weighted_net_releases_and_returns_same_finite_item(self):
        from tests.integration.test_pc_weighted_net_native import pc_net_scene,Dice
        self.assert_path(pc_net_scene(),lambda seed:Dice(),
            'PcNetReleaseProof','PcNetPickupProof')

    def test_briarroot_wound_drop_and_paid_pickup_keep_actual_binding(self):
        from tests.unit.test_pc_briarroot import actual_attack
        setup,_=actual_attack(inventory=True,spatial=True)
        # Use only the complete initial source of the genuine fixture.
        npc=replace(setup.source.enemies[0].definition.generated_components,strength=3,brawn=None)
        source=replace(setup.source,max_rounds=2,enemies=(npc.participant('minion1'),))
        values=[10,10,10,1,1,1,1,10,10,10,8,1]
        self.assert_path(source,lambda seed:SequenceRandom(chain(values,repeat(1))),
            'PcBriarrootWeaponDropProof','PcRecoverProof','PcBriarrootProof')

    def test_oil_nearby_sources_extinguish_and_end_phase_fire_are_actual(self):
        from tests.integration.test_throwing_weapon_execution import battle,Threes
        self.assert_path(battle('oil_flask',count=3,rounds=1),lambda seed:Threes(),
            'PcWeaponAreaConditionProof','PcExtinguishProof','PcWeaponHazardProof')

    def test_blast_area_visits_all_frozen_targets_with_own_hazards(self):
        from tests.integration.test_throwing_weapon_execution import battle,Threes
        self.assert_path(battle('blasting_charge',count=3,rounds=1),lambda seed:Threes(),
            'PcWeaponHazardProof','PcWeaponAreaEndProof')

    def test_fracasse_disarms_actual_magic_item_before_recover(self):
        from tests.support.magic_weapon_battles import magic_battle,Threes
        source=magic_battle('trickster_blade',npc_magic=True,
            pc_weapon='morning_star_of_fracasse',pc_ws=6,npc_ws=1)
        def actual_drop(result):
            self.assertTrue(any(getattr(step.proof,'magic_weapon',None) is not None
                and step.proof.magic_weapon.drops for step in result.steps))
        self.assert_path(source,lambda seed:Threes(),'PcAttackProof',check=actual_drop)

    def test_scarab_healing_spends_three_charges_after_actual_crushed_rib(self):
        from tests.support.magic_weapon_battles import magic_battle
        source=magic_battle('scarab_knife',rounds=2,initial_charges=3,
            pc_ws=1,npc_ws=6,pc_toughness=1)
        values=[3]*14+[10]+[3]*8
        self.assert_path(source,lambda seed:ScriptedD10(values),'PcScarabHealingProof')

    def test_pc_detaches_retains_and_remounts_after_paid_recover(self):
        from tests.integration.test_back_in_saddle_ground_native import pc_ground_source
        values=[10]*3+[1]*3+[1]*3+[10]*3+[9]+[10]*3+[1]*3
        self.assert_path(pc_ground_source(),lambda seed:ScriptedD10(values),
            'PcDismountProof','PcMountRetentionProof','PcBackInSaddleRecoverProof')

    def test_npc_detaches_retains_and_remounts_after_actual_horse_charge(self):
        from tests.integration.test_back_in_saddle_ground_native import npc_ground_source
        self.assert_path(npc_ground_source(),lambda seed:ScriptedD10([1]*8),
            'PcMountRetentionProof','PcBattlefieldRecoverProof','PcBackInSaddleRecoverProof')

    def test_airborne_pegasus_retention_precedes_real_falling_hazard(self):
        from tests.integration.test_pc_falling_native import falling_source
        from tests.support.talent_sources import free_talent
        from towr.domain.talent_catalog import TalentId
        source=falling_source()
        member=replace(source.party[0],talents=(free_talent(TalentId.ACROBATIC),
            free_talent(TalentId.BACK_IN_THE_SADDLE)))
        source=replace(source,party=(member,),battlefield=replace(source.battlefield,
            airspace=replace(source.battlefield.airspace,fall_hazard_rating=1)))
        values=[10,10]+[1]*6+[10,9,10]
        self.assert_path(source,lambda seed:ScriptedD10(values),
            'PcMountRetentionProof','PcFallingProof')

    def test_ongoing_dispel_commit_precedes_both_real_miscasts(self):
        from tests.integration.test_ongoing_dispelling_native import scene
        from tests.integration.test_casting_window_native import PrefixDice
        values=(9,9,9,9,9,9,9,9,1,1,1,2,2,1,1,1)
        self.assert_path(scene(),lambda seed:PrefixDice(values),
            'PcOngoingDispelCommitProof','PcMiscastRollProof')

    def test_bound_spell_hand_preparation_destruction_and_cleanup(self):
        from tests.integration.test_bound_spell_native import bound_scene
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.bound_spell_object_models import BoundSpellObjectDestructionMethod
        source=bound_scene(hands=1,method=BoundSpellObjectDestructionMethod.BRAWN,target=1)
        self.assert_path(source,lambda seed:PrefixDice((1,)*200),
            'PcBoundWeaponPreparationProof','PcBoundWeaponDestructionProof','PcBoundSpellCompletionProof')
