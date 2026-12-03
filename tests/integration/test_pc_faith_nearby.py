"""A genuine NPC friendly-fire wave retains its own C61 outcome under Morr."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_battlefield_blunderbuss import scene
from tests.integration.test_pc_morr_combat import finish_turn
from tests.unit.test_faith_sources import faith_talents
from towr.domain.condition_models import Condition
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_scene_models import FaithSceneContext,FaithConsciousnessFact,FaithCreatureFact
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_blunderbuss_models import PcBlunderbussProfileProof,PcBlunderbussTargetProof
from towr.domain.pc_combat_equipment_models import PcWeaponItem,PcItemLocation
from towr.domain.pc_faith_observation_models import PcFaithGmConsciousnessProof
from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_melee_models import PcMeleeWeapon
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts,DeityId
from towr.engine.pc_melee_runner import complete_pc_melee_step,_run_pc_melee_loop


def description(disposition):
    source=scene(npc_weapons=(GeneratedWeapon.FLAIL,GeneratedWeapon.BLUNDERBUSS))
    priest=source.party[0]
    priest=replace(priest,pc=replace(priest.pc,weapon=PcMeleeWeapon.UNARMED,brawn=4),initial_weapon_hand=None,
        talents=faith_talents(2,deity=DeityId.MORR),
        faith=FaithBattleSource('gm:nearby-priest',True,0),
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),
        combat_equipment=(PcWeaponItem('priest:carried',priest.pc.weapon,PcItemLocation.CARRIED,None),))
    context=FaithSceneContext('gm:nearby-scene',(
        FaithConsciousnessFact('gm:nearby-awake',priest.actor_id,True),),(),
        creatures=tuple(FaithCreatureFact(actor,False) for actor in source.enemy_activation_order),
        nearby_profile_defeat_disposition=disposition)
    return replace(source,party=(priest,*source.party[1:]),
        facts=replace(source.facts,all_opponents_close=True),
        battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.CLOSE,faith_context=context))


class LiteralDice:
    value=10
    def randint(self,low,high):
        if not low<=self.value<=high:raise AssertionError('literal d10 source')
        return self.value


class AcceptedNearby(Exception):
    def __init__(self,state,proof):self.state=state;self.proof=proof


class FaithNearbyNativeTests(TestCase):
    def test_real_wave_defeat_is_deferred_until_contact_loss_without_an_attack_pair(self):
        source=description(NpcDefeatDisposition.KILLED);unchanged=deepcopy(source)
        state=prepare_pc_melee_state(source)
        paid=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(state,'pc1','minion1'))
        state=finish_turn(complete_pc_melee_step(state,paid).state)
        dice=LiteralDice();events=[]
        def consume(before,proof):
            after=complete_pc_melee_step(before,proof).state
            events.append((before,after.history[-1],after))
            turn=after.round_state.active_turn
            dice.value=1 if turn is not None and turn.actor_id=='minion2' else 10
            if type(proof) is PcBlunderbussProfileProof:raise AcceptedNearby(after,proof)
            return after
        with self.assertRaises(AcceptedNearby) as caught:
            _run_pc_melee_loop(state,dice,consume,lambda *_:self.fail('expected real nearby Wound ACK'))
        final=caught.exception.state;proof=caught.exception.proof
        self.assertIsNone(proof.decision)
        self.assertIs(proof.defeat_source.disposition,NpcDefeatDisposition.KILLED)
        self.assertEqual((proof.defeat_source.source_actor_id,proof.target_id),('minion2','minion1'))
        ward,=final.morr_protections
        self.assertTrue(ward.state.defeated);self.assertFalse(ward.dead)
        self.assertEqual(ward.state.wounds,1)
        self.assertEqual(len(ward.pending_causes),1)
        self.assertTrue(any(type(row[1]) is PcBlunderbussTargetProof for row in events))
        self.assertEqual(replace(final),final)
        with self.assertRaises(ValueError):complete_pc_melee_step(final,proof)
        from towr.engine.pc_wave_execution import resolve_pc_wave_step
        end=resolve_pc_wave_step(final,dice,None)
        final=complete_pc_melee_step(final,end).state
        loss=PcFaithGmConsciousnessProof(FaithConsciousnessFact('gm:nearby-loss','pc1',False),
            source.battlefield.faith_context.gm_confirmation_id,len(final.history))
        released=complete_pc_melee_step(final,loss).state
        self.assertTrue(released.morr_protections[0].dead)
        self.assertEqual(released.enemy('minion1').state.injury.wounds,1)
        self.assertEqual(source,unchanged)
