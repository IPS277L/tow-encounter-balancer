"""C32 paid physical destruction in the real owner, not a new spell catalogue."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.integration.test_ongoing_dispelling_native import scene
from tests.integration.test_casting_window_native import PrefixDice
from towr.domain import talent_actor_models as admission
from towr.domain.talent_catalog import TalentId
from towr.domain.pc_initial_spell_models import PcInitialSpellSeed
from towr.domain.pc_bound_object_source import PcBoundWeaponSeed
from towr.domain.bound_spell_object_models import BoundSpellObjectDestructionMethod as Method
from towr.domain.pc_bound_object_models import (
    PcBoundWeaponDestructionProof,PcBoundWeaponPreparationProof,PcBoundSpellCompletionProof,
)
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof,ongoing_armour_sources
from towr.domain.pc_melee_result_models import initial_pc_melee_state,PcMeleeStep
from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_melee_runner import run_pc_melee_scenario,apply_pc_melee_step


def bound_scene(*,hands=0,method=Method.OBVIOUS,target=None,rounds=3):
    source=scene()
    member=source.party[0]
    source=replace(source,party=(replace(member,pc=replace(member.pc,brawn=4)),),max_rounds=rounds)
    item=initial_pc_weapon_inventory(source.party[0]).items[0]
    physical=PcBoundWeaponSeed('pc1',item.source_item_id,item.unit_index,'gm:destruction',method,target,hands)
    seed=replace(PcInitialSpellSeed.from_initial(source.ongoing_spells[0]),bound_object=physical)
    return replace(source,ongoing_spells=(seed.bind(source),))


class BoundSpellNativeTests(TestCase):
    def setUp(self):
        for name in ('PC_EXECUTABLE_TALENTS','NPC_EXECUTABLE_TALENTS'):
            self.enterContext(patch.object(admission,name,getattr(admission,name)|{TalentId.DISPELLER}))

    def execute(self,source,dice=None):
        result=run_pc_melee_scenario(source,PrefixDice((1,)*200 if dice is None else dice))
        self.assertIsNone(result.unsupported)
        return result

    def test_obvious_destruction_is_a_separate_paid_action_then_bound_cleanup(self):
        result=self.execute(bound_scene())
        physical=[step for step in result.steps if type(step.proof) is PcBoundWeaponDestructionProof]
        self.assertEqual(len(physical),1)
        destruction=physical[0]
        self.assertTrue(destruction.proof.result.destroyed)
        self.assertIsNone(destruction.proof.result.test_result)
        self.assertEqual(destruction.proof.hands,())
        self.assertTrue(ongoing_armour_sources(destruction.state,'minion1'))
        cleanup,=[step for step in result.steps if type(step.proof) is PcBoundSpellCompletionProof]
        self.assertFalse(ongoing_armour_sources(cleanup.state,'minion1'))
        dispels=[step for step in result.steps if type(step.proof) is PcOngoingDispelCommitProof]
        self.assertTrue(dispels[-1].proof.result.awaiting_object_destruction)
        self.assertIsNone(dispels[-1].proof.result.end_request)
        self.assertLess(result.steps.index(dispels[-1]),result.steps.index(destruction))
        self.assertLess(result.steps.index(destruction),result.steps.index(cleanup))
        self.assertEqual(destruction.state.participant('pc1').weapon_inventory.items[0].location,WeaponItemLocation.SPENT)
        self.assertIsNone(destruction.state.participant('pc1').weapon_inventory.active_item_id)
        state=initial_pc_melee_state(result.source)
        for step in result.steps:state=apply_pc_melee_step(state,step)
        self.assertEqual(state,result.state)
        with self.assertRaises(ValueError):PcMeleeStep(destruction.state,destruction.proof)
        with self.assertRaises(ValueError):PcMeleeStep(cleanup.state,cleanup.proof)

    def test_hand_preparation_stows_real_weapon_and_brawn_spends_the_real_test(self):
        result=self.execute(bound_scene(hands=1,method=Method.BRAWN,target=1))
        physical,=[step for step in result.steps if type(step.proof) is PcBoundWeaponDestructionProof]
        prep=next(step for step in result.steps if type(step.proof) is PcBoundWeaponPreparationProof)
        self.assertEqual(len(prep.proof.hands),1)
        self.assertEqual(physical.proof.hands,prep.proof.hands)
        self.assertIsNotNone(physical.proof.result.test_result)
        self.assertTrue(physical.proof.result.destroyed)
        self.assertEqual(physical.proof.result.action.round_number,3)
        if prep.proof.equipment is not None:
            self.assertEqual(prep.state.participant('pc1').weapon_inventory.items[0].location,WeaponItemLocation.CARRIED)
        with self.assertRaises(ValueError):
            PcMeleeStep(physical.source,replace(physical.proof,hands=()))

    def test_two_hands_release_real_shield_and_preserve_its_ground_source(self):
        from tests.support.pc_shield_scenarios import shield_loadout
        from towr.domain.pc_melee_models import PcWeaponHand
        from towr.domain.pc_shield_models import PcShieldLocation
        source=bound_scene(hands=2)
        member=source.party[0]
        source=replace(source,party=(replace(member,initial_weapon_hand=PcWeaponHand.RIGHT,
            shield=shield_loadout()),))
        result=self.execute(source)
        preparation,=[step for step in result.steps if type(step.proof) is PcBoundWeaponPreparationProof]
        self.assertEqual(len(preparation.proof.hands),2)
        self.assertIsNotNone(preparation.proof.equipment)
        body=preparation.state.participant('pc1')
        self.assertEqual(body.weapon_inventory.items[0].location,WeaponItemLocation.CARRIED)
        self.assertEqual(body.shield.location,PcShieldLocation.DROPPED)
        self.assertIsNotNone(body.shield.ground)
        physical,=[step for step in result.steps if type(step.proof) is PcBoundWeaponDestructionProof]
        self.assertEqual(physical.state.participant('pc1').shield,body.shield)

    def test_exacting_destruction_accumulates_real_npc_brawn_actions(self):
        from tests.integration.test_bound_spell_roles import allied_owner_scene
        source=allied_owner_scene(owner_first=True)
        original=source.ongoing_spells[0]
        seed=replace(PcInitialSpellSeed.from_initial(original),bound_object=replace(original.bound_object,
            method=Method.EXACTING_BRAWN,required_successes=2))
        source=replace(source,max_rounds=2,ongoing_spells=(seed.bind(source),))
        result=self.execute(source)
        physical=[step for step in result.steps if type(step.proof) is PcBoundWeaponDestructionProof]
        self.assertEqual(len(physical),2)
        self.assertFalse(physical[0].proof.result.destroyed)
        self.assertTrue(physical[1].proof.result.destroyed)
        self.assertEqual(physical[1].proof.result.progress.accumulated_successes,2)
        self.assertEqual(physical[1].proof.result.exacting.previous_progress,physical[0].proof.result.progress)
        self.assertEqual(physical[0].proof.result.inventory,physical[0].proof.result.previous_inventory)
        self.assertEqual(len([s for s in result.steps if type(s.proof) is PcBoundSpellCompletionProof]),1)
