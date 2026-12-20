"""Silver Horn actual Leadership, hearing, response queue and cold admission."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import magic_battle
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.battlefield_music_models import BattlefieldMusicAcoustics
from towr.domain.enchanted_item_models import EnchantedItems
from towr.domain.pc_silver_horn_models import (SilverHornChoice,SilverHornRecipient,SilverHornUse,
    PcSilverHornActionProof,PcSilverHornEffectProof,PcSilverHornEndProof,PcSilverHornTerrainProof)
from towr.domain.pc_melee_result_models import PcMeleeStep,pc_melee_proof_event
from towr.domain.talent_models import TalentOwnerFacts,TalentLoreFact
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def events(result,kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


def horn_source(*,npc=False,rounds=1):
    source=magic_battle('staff',players=3,count=3,rounds=rounds,distance='long')
    actor=source.enemy_activation_order[0] if npc else source.pc_activation_order[0]
    allies=source.enemy_activation_order if npc else source.pc_activation_order
    enemy=source.pc_activation_order[0] if npc else source.enemy_activation_order[0]
    zone=source.facts.zone_id+':zone:1'
    recipients=tuple(SilverHornRecipient(ally,SilverHornChoice.ADVANCE,enemy,zone) for ally in allies[1:])
    items=EnchantedItems(silver_horn=True,silver_horn_uses=(SilverHornUse('horn',1,recipients),))
    facts=TalentOwnerFacts(fellowship=3,lores=(TalentLoreFact('music',False),))
    if npc:
        owner=replace(source.enemies[0].definition.generated_components,fellowship=3,leadership=4,
            talent_facts=facts,enchanted_items=items)
        source=replace(source,enemies=(owner.participant(actor),*source.enemies[1:]))
    else:
        owner=source.party[0]
        owner=replace(owner,pc=replace(owner.pc,fellowship=3,leadership=4),talent_facts=facts,enchanted_items=items)
        source=replace(source,party=(owner,*source.party[1:]))
    return replace(source,music_acoustics=BattlefieldMusicAcoustics(True))


class SilverHornNativeTests(PcPreparedAssertions, TestCase):
    def test_paid_leadership_moves_actual_allies_without_spending_their_free_movement(self):
        source=horn_source()
        result=run_pc_melee_scenario(source,Constant(1))
        action,=events(result,PcSilverHornActionProof)
        self.assertEqual(len(action.proof.selected),2)
        responses=events(result,PcSilverHornEffectProof)
        self.assertEqual(len(responses),2)
        for step in responses:
            proof=pc_melee_proof_event(step.proof)
            self.assertIsNotNone(proof.segment)
            self.assertEqual(step.source.battlefield.spatial.free_move_used_entity_ids,
                step.state.battlefield.spatial.free_move_used_entity_ids)
            self.assertEqual(step.state.round_state,step.source.round_state)
            self.assertEqual(step.state.battlefield.spatial.placement_for(proof.actor_id).zone_id,
                source.facts.zone_id+':zone:1')
            with self.assertRaises(ValueError):
                PcMeleeStep(step.source,replace(proof,index=proof.index+1))
        self.assertEqual(len(events(result,PcSilverHornEndProof)),1)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_npc_zero_success_has_paid_action_and_no_audience_effect(self):
        source=horn_source(npc=True)
        result=run_pc_melee_scenario(source,Constant(10))
        action,=events(result,PcSilverHornActionProof)
        self.assertEqual(action.proof.actor_id,source.enemy_activation_order[0])
        self.assertEqual(action.proof.result.successes,0)
        self.assertIsNone(action.proof.glorious)
        self.assertFalse(events(result,PcSilverHornEffectProof))
        self.assertTrue(action.state.round_state.active_turn.action_slots[0].executed)

    def test_removes_actual_broken(self):
        from tests.unit.test_ingestion_models import exposure
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.condition_models import Condition
        source=horn_source()
        actor,ally,_=source.pc_activation_order
        owner=source.party[0]
        horn=replace(owner.enchanted_items.silver_horn_uses[0],recipients=(
            SilverHornRecipient(ally,SilverHornChoice.REMOVE_BROKEN),))
        owner=replace(owner,enchanted_items=replace(owner.enchanted_items,silver_horn_uses=(horn,)))
        dose=exposure(target=ally,anchor_actor_id=actor,failure_conditions=(Condition.BROKEN,))
        source=replace(source,party=(owner,*source.party[1:]),
            battlefield=replace(source.battlefield,toxin_exposures=(dose,)))
        result=run_pc_melee_scenario(source,PrefixDice((10,)*20+(1,)*25))
        action,=events(result,PcSilverHornActionProof)
        self.assertTrue(action.state.participant(ally).injury.conditions.has(Condition.BROKEN))
        effect,=events(result,PcSilverHornEffectProof)
        self.assertTrue(effect.proof.before.conditions.has(Condition.BROKEN))
        self.assertFalse(effect.state.participant(ally).injury.conditions.has(Condition.BROKEN))

    def test_difficult_terrain_applies_real_off_turn_athletics(self):
        from towr.domain.pc_scene_feature_models import PcZoneFeatures
        source=horn_source()
        owner=source.party[0]
        horn=replace(owner.enchanted_items.silver_horn_uses[0],recipients=owner.enchanted_items.silver_horn_uses[0].recipients[:1])
        owner=replace(owner,enchanted_items=replace(owner.enchanted_items,silver_horn_uses=(horn,)))
        source=replace(source,party=(owner,*source.party[1:]),battlefield=replace(source.battlefield,
            zone_features=(PcZoneFeatures(1,True),)))
        result=run_pc_melee_scenario(source,Constant(1))
        terrain,=events(result,PcSilverHornTerrainProof)
        self.assertEqual(terrain.proof.actor_id,source.pc_activation_order[1])
        self.assertTrue(terrain.proof.result.succeeded)
        self.assertEqual(terrain.source.battlefield.spatial.difficult_terrain_tested_entity_ids,
            terrain.state.battlefield.spatial.difficult_terrain_tested_entity_ids)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_water_crossing_and_hazard_settle_before_next_recipient(self):
        from towr.domain.water_scene_models import (WaterScene,WaterZoneFact,WaterPassageFact,WaterSwimmingTest,
            WaterHazardFact,WaterHazardKind,WaterHazardScope,WaterHazardFrequency)
        from towr.domain.test_models import Skill
        from towr.domain.condition_models import Condition
        from towr.domain.pc_water_hazard_models import PcWaterHazardProof
        source=horn_source()
        origin=source.facts.zone_id+':zone:0'
        destination=source.facts.zone_id+':zone:1'
        water=WaterScene((WaterZoneFact('river','gm:river',destination,True),),(
            WaterPassageFact('enter','gm:enter',origin,destination,destination,True,WaterSwimmingTest(2,origin)),),(
            WaterHazardFact('current','gm:current',destination,WaterHazardKind.OTHER_WATER,
                WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.CROSSING,Skill.ENDURANCE,1,False,
                (Condition.DRAINED,)),))
        source=replace(source,battlefield=replace(source.battlefield,water=water))
        from tests.integration.test_distract_native import first_step
        from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof
        first=first_step(source,PcSilverHornEffectProof,rng=Constant(1))
        actual=pc_melee_proof_event(first.proof)
        self.assertTrue(actual.segment.water_tests[0].passed)
        hazard=first_step(source,PcWaterHazardProof,before=first.state,rng=Constant(1))
        self.assertEqual(pc_melee_proof_event(hazard.proof).request.actor_id,actual.actor_id)
        second=first_step(source,PcSilverHornEffectProof,before=hazard.state,rng=Constant(1))
        self.assertNotEqual(pc_melee_proof_event(second.proof).actor_id,actual.actor_id)
        self.assertEqual(second.source.battlefield.spatial.free_move_used_entity_ids,
            second.state.battlefield.spatial.free_move_used_entity_ids)

    def test_protected_recipient_broken_removal_updates_actual_morr_body(self):
        from tests.integration.test_faith_music_native import protected_music_source
        from tests.integration.test_pc_morr_combat import paid_patient,finish_turn,commit
        from tests.unit.test_ingestion_models import exposure
        from tests.integration.test_distract_native import first_step
        from towr.domain.condition_models import Condition
        from towr.domain.pc_melee_models import PcMeleePolicy
        source=protected_music_source()
        priest,patient,guard=source.party
        guard=replace(guard,pc=replace(guard.pc,fellowship=3,leadership=4),policy=PcMeleePolicy.AUTOMATIC_COMBAT,
            talent_facts=TalentOwnerFacts(fellowship=3,lores=(TalentLoreFact('music',False),)),
            enchanted_items=EnchantedItems(silver_horn=True,silver_horn_uses=(
                SilverHornUse('horn',1,(SilverHornRecipient(patient.actor_id,SilverHornChoice.REMOVE_BROKEN),)),)))
        dose=exposure(target=patient.actor_id,anchor_actor_id=guard.actor_id,rating=21,
            failure_conditions=(Condition.BROKEN,))
        source=replace(source,party=(priest,guard,patient),pc_activation_order=('pc','guard','patient'),
            music_acoustics=BattlefieldMusicAcoustics(True),battlefield=replace(source.battlefield,
            toxin_exposures=(dose,)))
        state=finish_turn(paid_patient(source))
        from towr.domain.pc_ingestion_models import PcIngestionProof
        hazard=first_step(source,PcIngestionProof,before=state,rng=Constant(10))
        self.assertTrue(hazard.state.participant(patient.actor_id).injury.conditions.has(Condition.BROKEN))
        effect=first_step(source,PcSilverHornEffectProof,before=hazard.state,rng=Constant(1))
        actual=pc_melee_proof_event(effect.proof)
        self.assertFalse(actual.injury.conditions.has(Condition.BROKEN))
        ledger=next(row for row in effect.state.morr_protections if row.target_id==patient.actor_id)
        self.assertEqual(ledger.state,effect.state.participant(patient.actor_id).injury)
        self.assertEqual(PcMeleeStep(effect.source,effect.proof).state.round_state,effect.state.round_state)

    def test_paid_arriving_creature_uses_actual_full_leadership_source(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.unit.test_faith_miracle_reinforcements import authored
        from tests.integration.test_pc_morr_combat import commit,finish_turn,strike
        from tests.integration.test_pc_miracle_revival import settle
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import (prepare_pc_melee_state,pc_melee_next_actor,
            pc_melee_round_participants,pc_melee_action_id,pc_melee_action_declaration)
        from towr.domain.turn_models import (CombatTurnStartRequest,CombatRoundAdvanceRequest,
            CombatActionSlotRequest,ActionSlotGrant)
        from towr.rules.turn_resolution import start_combat_turn,advance_combat_round,reserve_combat_action_slot
        from towr.domain.weapon_inventory_models import WeaponGrip
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        from towr.domain.pc_silver_horn_models import SILVER_HORN_ACTION
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        creature=authored()
        creature=replace(creature,usable_hands=(WeaponGrip.LEFT,),
            characteristics=replace(creature.characteristics,fellowship=3),
            skills=replace(creature.skills,leadership=4),
            definition=replace(creature.definition,talent_facts=TalentOwnerFacts(
                fellowship=3,lores=(TalentLoreFact('music',False),))),
            enchanted_items=EnchantedItems(silver_horn=True,silver_horn_uses=(
                SilverHornUse('horn',2,(SilverHornRecipient('pc',SilverHornChoice.REMOVE_BROKEN),)),)))
        spec=replace(offer.reinforcements[0],npc=creature,
            arrival=replace(offer.reinforcements[0].arrival,close_actor_ids=('pc','minion1')))
        source=replace(source,max_rounds=2,music_acoustics=BattlefieldMusicAcoustics(True),
            battlefield=replace(source.battlefield,faith_context=replace(context,
                miracle_offers=(replace(offer,reinforcements=(spec,)),))))
        state=prepare_pc_melee_state(source)
        state=PcMeleeStep(state,build_pc_miracle(state,'pc',offer.id)).state
        actor=state.reinforcements[0].source.actor_id
        for _ in range(8):
            if state.round_state.active_turn is None:
                if state.round_state.round_complete:
                    state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(
                        source.id+':r1:advance',state.round_state,pc_melee_round_participants(state))))
                current=pc_melee_next_actor(state)
                state=commit(state,start_combat_turn(CombatTurnStartRequest(
                    pc_melee_action_id(state,current)+':start',state.round_state,current)))
            current=state.round_state.active_turn.actor_id
            declaration=pc_melee_action_declaration(state)
            state=commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
                pc_melee_action_id(state,current)+':reserve',state.round_state,current,declaration,ActionSlotGrant.STANDARD)))
            if current==actor and state.round_state.round_number==2:
                self.assertEqual(declaration,SILVER_HORN_ACTION)
                proof=resolve_reserved_pc_step(state,Constant(1),_Decisions())
                self.assertIs(type(proof),PcSilverHornActionProof)
                self.assertEqual(proof.result.successes,3)
                self.assertIsNone(proof.glorious)
                after=commit(state,proof)
                self.assertTrue(after.round_state.active_turn.action_slots[0].executed)
                return
            state=finish_turn(settle(strike(state,attacker_value=10)))
        self.fail('paid arrival never reached its own horn action')

    def test_explicit_second_recipient_moves_only_its_physical_body(self):
        from tests.integration.test_initial_bilocation import seed,declaration
        from tests.integration.test_initial_battle_spells import with_spells
        from tests.integration.test_initial_spatial_spells import unmemorised
        from tests.integration.test_instant_formal_spells import scenario_for,command_for
        from tests.integration.test_distract_native import first_step
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_bilocation_models import BilocationBody
        from towr.domain.pc_bilocation_combat import bilocation_body_targets
        source=unmemorised(scenario_for(command_for(PcSpellId.BILOCATION,count=1,allies=1,
            initial_range='long',bilocations=[declaration()])))
        wizard,owner=source.party
        owner=replace(owner,pc=replace(owner.pc,fellowship=3,leadership=4),
            talent_facts=TalentOwnerFacts(fellowship=3,lores=(TalentLoreFact('music',False),)),
            enchanted_items=EnchantedItems(silver_horn=True,silver_horn_uses=(
                SilverHornUse('horn',1,(SilverHornRecipient(wizard.actor_id,SilverHornChoice.ADVANCE,
                    source.enemy_activation_order[0],source.facts.zone_id+':zone:1',BilocationBody.SECOND),)),)))
        source=with_spells(replace(source,party=(owner,wizard),pc_activation_order=(owner.actor_id,wizard.actor_id),
            player_side_activation_order=(owner.actor_id,wizard.actor_id),music_acoustics=BattlefieldMusicAcoustics(True)),
            seed(wizard.actor_id))
        effect=first_step(source,PcSilverHornEffectProof,rng=Constant(1))
        actual=pc_melee_proof_event(effect.proof)
        self.assertIsNotNone(actual.segment)
        positions={target.body_id:effect.state.battlefield.spatial.placement_for(placement).zone_id
            for placement,target in bilocation_body_targets(effect.state,wizard.actor_id).items()}
        self.assertEqual(positions[wizard.actor_id],source.facts.zone_id+':zone:0')
        self.assertEqual(next(zone for body,zone in positions.items() if body!=wizard.actor_id),
            source.facts.zone_id+':zone:1')
