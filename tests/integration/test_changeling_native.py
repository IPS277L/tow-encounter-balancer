"""A disclosed true nature retains one actual disguised combat profile."""
from dataclasses import replace
from unittest import TestCase

from tests.support.magic_weapon_battles import magic_battle,run_native
from tests.integration.test_distract_native import first_step
from tests.integration.test_native_monstrosity import Constant
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.pc_changeling_models import (ChangelingDisguise,ChangelingObservation,
    ChangelingObservationProof,changeling_recognized,CHANGELING_RULE_ID)
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from towr.domain.test_models import TestQuality


def battle(*,prepared=False):
    source=magic_battle('staff')
    observer=source.party[0]
    observer=replace(observer,pc=replace(observer.pc,initiative=4,awareness=4))
    actor=source.enemy_activation_order[0]
    disguise=ChangelingDisguise(actor,'gm:wildwood-spirit','human-footpad',(
        ChangelingObservation(observer.actor_id,1,prepared),))
    return replace(source,party=(observer,),battlefield=replace(source.battlefield,changelings=(disguise,)))


class ChangelingTests(TestCase):
    def test_return_restores_original_profile_without_equipment_or_condition_reset(self):
        from towr.domain.pc_changeling_models import ChangelingTransformationProof,changeling_transformation
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        from towr.domain.pc_melee_result_models import validate_pc_melee_state_source
        from towr.domain.pc_npc_champion_models import is_npc_champion
        from towr.domain.pc_npc_resilience_models import npc_current_resilience
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        source=battle(prepared=True)
        actor=source.enemy_activation_order[0]
        offer=replace(source.battlefield.changelings[0],murder_aspect_round=1,disguise_round=2)
        source=replace(source,max_rounds=3,battlefield=replace(source.battlefield,changelings=(offer,)))
        result=run_native(self,source,Constant(10))
        murder,returned=tuple(step for step in result.steps if type(step.proof) is ChangelingTransformationProof)
        self.assertIsNotNone(murder.proof.aspect)
        self.assertIsNone(returned.proof.aspect)
        self.assertIsNone(changeling_transformation(returned.state,actor))
        self.assertEqual(pc_npc_creature_source(returned.state,actor),source.enemies[0].definition.generated_components)
        self.assertFalse(is_npc_champion(returned.state,actor))
        self.assertEqual(returned.source.round_state,returned.state.round_state)
        self.assertEqual(returned.source.battlefield,returned.state.battlefield)
        self.assertEqual(returned.proof.before.state.injury.conditions,returned.proof.after.state.injury.conditions)
        self.assertEqual(returned.proof.before.state.weapon_inventory,returned.proof.after.state.weapon_inventory)
        self.assertTrue(all(unit.location is WeaponItemLocation.DROPPED for unit in returned.proof.after.state.weapon_inventory.items))
        self.assertEqual(npc_current_resilience(returned.state,actor).total,source.enemies[0].definition.resilience.toughness)
        from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponPickupProof
        pickup,=tuple(step.proof for step in result.steps if type(step.proof) is PcBriarrootWeaponPickupProof)
        self.assertEqual(pickup.pickup.weapon_id,murder.proof.weapon_drops[0].weapon_id)
        self.assertEqual(pickup.actor.state.available_attack_ids,murder.proof.before.state.available_attack_ids)
        validate_pc_melee_state_source(replace(returned.state))
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(10))

    def test_return_declaration_requires_later_round(self):
        source=battle();offer=source.battlefield.changelings[0]
        for before,after in ((None,2),(2,2),(3,2),(1,True)):
            with self.subTest(before=before,after=after),self.assertRaises(ValueError):
                replace(offer,murder_aspect_round=before,disguise_round=after)
        with self.assertRaises(ValueError):
            replace(source,battlefield=replace(source.battlefield,changelings=(replace(offer,murder_aspect_round=1,disguise_round=2),)))

    def test_return_to_unwounded_brute_restores_profile_limit(self):
        import json
        from random import Random
        from tests.integration.test_dynamic_npc_special_sources import document
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.domain.injury_models import ProfileInjuryState
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_npc_champion_models import is_npc_champion

        raw=document();actor='generated-npc:1'
        raw['max_rounds']=2
        raw['targets']['started_rounds']=dict(numerator=2,denominator=1)
        raw['search_space'].update(armour=[None],shield=[None],weapon=['staff'],weapon_count=[1],
            injury_policy=['brute'],wound_limit=[3],allowed_talents=[])
        raw['scene']['changelings']=[dict(actor_id=actor,gm_confirmation_id='gm:spirit',
            humanoid_identity_id='footpad',murder_aspect_round=1,disguise_round=2)]
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        source=request.scenario((request.sample_npc(Random(1),index=0),),'brute-changeling-return')
        result=run_native(self,source,Constant(10))
        murder,returned=tuple(step for step in result.steps if type(step.proof) is ChangelingTransformationProof)
        self.assertTrue(is_npc_champion(murder.state,actor))
        self.assertFalse(is_npc_champion(returned.state,actor))
        injury=returned.state.enemy(actor).state.injury
        self.assertIsInstance(injury,ProfileInjuryState)
        self.assertEqual((injury.wounds,injury.wound_limit),(0,3))
        self.assertFalse(any(row.actor_id==actor for row in returned.state.npc_champions))
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(10))

    def test_return_to_profile_with_actual_character_wound_is_deferred(self):
        from towr.domain.pc_changeling_models import expected_changeling_transformation
        from towr.domain.injury_models import CharacterInjuryState
        from towr.domain.pc_npc_champion_models import npc_champion_body
        from towr.engine.pc_prepared import prepare_pc_melee_scenario,run_prepared_pc_melee
        from tests.integration.test_dynamic_npc_special_sources import document
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from random import Random
        import json

        raw=document();raw['max_rounds']=3
        raw['targets']['started_rounds']=dict(numerator=3,denominator=1)
        raw['search_space'].update(armour=[None],shield=[None],weapon=['staff'],weapon_count=[1],
            injury_policy=['minion'],allowed_talents=[],toughness=[20])
        raw['party'][0]['characteristics'].update(weapon_skill=4,strength=9,toughness=20)
        raw['party'][0]['equipment']=dict(weapons=[dict(id='sword',weapon='sword',location='left_hand')],armour=[])
        raw['party'][0]['resources']['fate']=0
        actor='generated-npc:1'
        raw['scene']['changelings']=[dict(actor_id=actor,gm_confirmation_id='gm:spirit',
            humanoid_identity_id='footpad',murder_aspect_round=1,disguise_round=2)]
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        source=request.scenario((request.sample_npc(Random(1),index=0),),'profile-return')
        # First attack misses the disguise; after the aspect appears the next
        # player's successful attack wounds that actual Champion body.
        class Dice:
            def __init__(self):self.round=1;self.actor=None;self.calls=0
            def randint(self,low,high):
                self.calls+=1
                if self.round==2 and self.actor=='pc':
                    return 1 if self.calls<=4 or self.calls>=8 else 10
                return 10
        rng=Dice();seen=[]
        class ReturnTurn(Exception):pass
        def observe(prior,event,current):
            turn=current.round_state.active_turn
            who=None if turn is None else turn.actor_id
            number=current.round_state.round_number
            if (rng.round,rng.actor)!=(number,who):rng.round,rng.actor,rng.calls=number,who,0
            if number==2 and who==actor and not turn.action_slots:
                self.assertIsInstance(current.enemy(actor).state.injury,CharacterInjuryState)
                self.assertTrue(npc_champion_body(current,actor).injury.wounds)
                self.assertIsNone(expected_changeling_transformation(current))
                seen.append(actor)
                raise ReturnTurn
        with self.assertRaises(ReturnTurn):
            run_prepared_pc_melee(prepare_pc_melee_scenario(source),rng,on_transition=observe)
        self.assertEqual(seen,[actor])

    def test_grim_vs_prepared_observation_and_actual_knowledge_only(self):
        for prepared in (False,True):
            for value in (1,10):
                with self.subTest(prepared=prepared,value=value):
                    source=battle(prepared=prepared)
                    actor=source.enemy_activation_order[0]
                    observer=source.pc_activation_order[0]
                    step=first_step(source,ChangelingObservationProof,rng=Constant(value))
                    proof=pc_melee_proof_event(step.proof)
                    self.assertEqual(proof.result.trace.quality,TestQuality.NORMAL if prepared else TestQuality.GRIM)
                    self.assertEqual(proof.recognized,value==1)
                    self.assertEqual(changeling_recognized(step.state,observer,actor),value==1)
                    self.assertEqual(step.source.enemy(actor),step.state.enemy(actor))
                    self.assertEqual(step.source.round_state,step.state.round_state)

    def test_native_json_replay_and_prepared(self):
        source=battle(prepared=True)
        result=run_native(self,source,Constant(1))
        proof,=tuple(event for step in result.steps if type(event:=pc_melee_proof_event(step.proof)) is ChangelingObservationProof)
        self.assertIn(CHANGELING_RULE_ID,proof.applied_rule_ids)
        self.assertTrue(proof.recognized)
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(1))


    def test_transform_actual_profile_and_ground_weapon_native_prepared(self):
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        from towr.domain.pc_aim_source_models import actor_awareness_profile
        from towr.domain.pc_hand_use_models import pc_actor_usable_hands
        from towr.domain.pc_npc_resilience_models import npc_current_resilience
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        from towr.domain.injury_models import CharacterInjuryState
        from towr.domain.pc_melee_result_models import PcAttackProof
        source=battle(prepared=True)
        actor=source.enemy_activation_order[0]
        offer=replace(source.battlefield.changelings[0],murder_aspect_round=1)
        source=replace(source,battlefield=replace(source.battlefield,changelings=(offer,)))
        from tests.support.pc_melee_scripted import ScriptedD10
        # Awareness 4d success; PC attack misses, NPC protects, then true aspect attacks.
        dice=(1,1,1,1,10,10,10,10,1,1,1,1,1,1,10,10,10,10,10,10,10,10,10,10,10)
        result=run_native(self,source,ScriptedD10(dice))
        step,=tuple(step for step in result.steps if type(step.proof) is ChangelingTransformationProof)
        self.assertEqual(step.source.round_state,step.state.round_state)
        self.assertEqual(step.source.battlefield.spatial.placement_for(actor),step.state.battlefield.spatial.placement_for(actor))
        creature=pc_npc_creature_source(step.state,actor)
        self.assertEqual(creature.characteristics.weapon_skill,5)
        self.assertEqual(actor_awareness_profile(step.state,actor).base_dice,5)
        self.assertEqual(actor_awareness_profile(step.state,actor).threshold,3)
        self.assertEqual(pc_actor_usable_hands(step.state,actor),())
        self.assertEqual(npc_current_resilience(step.state,actor).total,5)
        self.assertIsInstance(step.state.enemy(actor).state.injury,CharacterInjuryState)
        unit,=step.state.enemy(actor).state.weapon_inventory.items
        self.assertIs(unit.location,WeaponItemLocation.DROPPED)
        self.assertEqual(step.state.briarroot_dropped_weapons[-1].weapon_id,unit.id)
        attacks=tuple(row for row in result.state.history if type(row) is PcAttackProof and row.request.actor_id==actor)
        self.assertTrue(attacks)
        self.assertEqual(attacks[0].request.kernel_request.attack.attacker_test.profile.base_dice,5)
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:ScriptedD10(dice))


    def test_champion_wound_and_daily_history_survive_transformation(self):
        import json
        from random import Random
        from tests.integration.test_dynamic_npc_special_sources import document
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_npc_champion_models import npc_champion_body
        raw=document()
        raw['search_space'].update(armour=[None],shield=[None],weapon=['staff'],weapon_count=[1],
            injury_policy=['champion'],allowed_talents=[],toughness=[1])
        raw['party'][0]['characteristics'].update(weapon_skill=4,strength=5,toughness=20)
        raw['party'][0]['equipment']=dict(weapons=[dict(id='sword',weapon='sword',location='left_hand')],armour=[])
        raw['party'][0]['resources']['fate']=0
        raw['max_rounds']=2
        raw['targets']['started_rounds']=dict(numerator=2,denominator=1)
        actor='generated-npc:1'
        raw['scene']['changelings']=[dict(actor_id=actor,gm_confirmation_id='gm:spirit',
            humanoid_identity_id='footpad',murder_aspect_round=1,disguise_round=2)]
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        npc=request.sample_npc(Random(1),index=0)
        source=request.scenario((npc,),'champion-changeling')
        dice=(1,1,1,1,10,10,10,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1)
        result=run_native(self,source,ScriptedD10((*dice,*([10]*40))))
        step,returned=tuple(step for step in result.steps if type(step.proof) is ChangelingTransformationProof)
        before=npc_champion_body(step.source,actor)
        after=npc_champion_body(step.state,actor)
        self.assertTrue(before.injury.wounds)
        self.assertEqual(after.injury.wounds,before.injury.wounds)
        self.assertEqual(after.daily_wounds,before.daily_wounds)
        self.assertEqual(after.injury.active_wound_effects,before.injury.active_wound_effects)
        self.assertEqual(npc_champion_body(returned.state,actor).injury,npc_champion_body(returned.source,actor).injury)
        self.assertEqual(npc_champion_body(returned.state,actor).daily_wounds,npc_champion_body(returned.source,actor).daily_wounds)
        self.assertEqual(returned.source.npc_champions,returned.state.npc_champions)


    def test_transform_leaves_actual_mundane_armour_shield(self):
        import json
        from random import Random
        from tests.integration.test_dynamic_npc_special_sources import document
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.domain.pc_changeling_models import ChangelingTransformationProof
        from towr.domain.pc_npc_shield_models import npc_shield_item,NpcShieldLocation
        from towr.domain.weapon_inventory_models import WeaponItemLocation
        from towr.domain.condition_models import Condition
        raw=document();actor='generated-npc:1'
        raw['search_space'].update(armour=['heavy_armour'],shield=['shield'],weapon=['sword'],weapon_count=[1],
            strength=[2],injury_policy=['minion'],allowed_talents=[])
        raw['max_rounds']=2
        raw['targets']['started_rounds']=dict(numerator=2,denominator=1)
        raw['scene']['changelings']=[dict(actor_id=actor,gm_confirmation_id='gm:spirit',humanoid_identity_id='footpad',murder_aspect_round=1,disguise_round=2)]
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        npc=request.sample_npc(Random(1),index=0)
        source=request.scenario((npc,),'equipped-changeling')
        result=run_native(self,source,Constant(10))
        step,returned=tuple(step for step in result.steps if type(step.proof) is ChangelingTransformationProof)
        self.assertTrue(step.source.enemy(actor).state.injury.conditions.has(Condition.BURDENED))
        self.assertFalse(step.state.enemy(actor).state.injury.conditions.has(Condition.BURDENED))
        self.assertEqual(step.state.enemy(actor).state.current_resilience.total,5)
        self.assertIs(npc_shield_item(step.state,actor).location,NpcShieldLocation.DROPPED)
        self.assertIs(npc_shield_item(returned.state,actor).location,NpcShieldLocation.DROPPED)
        self.assertEqual(returned.state.enemy(actor).state.current_resilience.total,npc.toughness)
        self.assertFalse(returned.state.enemy(actor).state.injury.conditions.has(Condition.BURDENED))
        from towr.domain.pc_armour_models import actor_armour
        self.assertIsNone(actor_armour(returned.state,actor))
        PcPreparedAssertions.assert_same(self,source,factory=lambda _:Constant(10))
