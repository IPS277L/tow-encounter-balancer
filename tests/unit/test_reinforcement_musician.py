"""Actual first births plus prepared physical music owners, not late native frames."""
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tests.helpers import SequenceRandom
from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.unit.test_generated_npc_talent_generation import FixedChoices
from tests.unit.test_musician_generation import music_space
from towr.domain.battlefield_music_models import BattlefieldMusicAcoustics
from towr.domain.condition_models import Condition
from towr.domain.injury_models import WoundRecord,WoundEntryId,WoundRestrictionEffect,WoundRestriction,WoundEffectDuration
from towr.domain.pc_actor_models import pc_actor_npc_update,pc_actor_injury
from towr.domain.pc_battlefield_musician_models import (
    musician_description,musician_music_lore,musician_leadership_test,held_musician_source,
    build_pc_musician_action,project_pc_musician_action,build_pc_musician_signal,
    build_pc_musician_recover,project_pc_musician_recover,PcMusicianRecoverProof,
)
from towr.domain.pc_heavy_wound_models import PcBodyFact,PcBodyFactKind
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_melee_result_models import PcMeleeStep,prepare_pc_melee_state
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_musician_effect_models import PcMusicianActionProof,PcMusicianSignalProof,active_music_sources
from towr.domain.pc_musician_equipment_models import plan_musician_equipment
from towr.domain.pc_musician_tactics import (
    MusicEquipmentView,MusicOption,PcMusicianIntentProof,music_tactical_choice,
    best_music_option,current_music_choice,committed_musician_intent,
)
from towr.domain.pc_npc_champion_models import npc_champion_updates
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_battlefield_musician_models import BATTLEFIELD_MUSICIAN_RULE_ID,BattlefieldMusicianSignalKind
from towr.domain.test_models import TestQuality
from towr.domain.turn_models import (
    CombatTurnParticipant,CombatRoundState,CombatTurnStartRequest,CombatActionSlotRequest,
    CombatActionDeclaration,CombatActionKind,ActionSlotGrant,ImproviseKind,
)
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.rules.battlefield_musician_resolution import execute_battlefield_musician_action,issue_battlefield_musician_signal
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


def musician_source():
    source=reinforcement_source()
    scene=source.battlefield.faith_context
    offer=scene.miracle_offers[0]
    generated=music_space().sample(FixedChoices(1))
    champion=replace(generated,injury_policy=TargetInjuryPolicy.CHAMPION)
    template=offer.reinforcements[1]
    offer=replace(offer,reinforcements=(offer.reinforcements[0],
        replace(template,id='musician',npc=generated),replace(template,id='champion-musician',npc=champion)))
    return replace(source,music_acoustics=BattlefieldMusicAcoustics(True),
        battlefield=replace(source.battlefield,faith_context=replace(scene,miracle_offers=(offer,))))


def own_turn(state,actor,*,round_number=2,reserve=False):
    """An actual K1 start over an explicit owner clock, never a native journal claim."""
    side=state.enemy(actor).state.side
    participants=(CombatTurnParticipant(actor,side),CombatTurnParticipant('minion1',state.enemy('minion1').state.side))
    start=start_combat_turn(CombatTurnStartRequest('prepared:music:start:'+str(round_number)+':'+actor,
        CombatRoundState(round_number,participants),actor))
    clock=start.state
    if reserve:
        clock=reserve_combat_action_slot(CombatActionSlotRequest('prepared:music:reserve',clock,actor,
            CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=ImproviseKind.ABILITY,
                improvise_approach_id=BATTLEFIELD_MUSICIAN_RULE_ID),ActionSlotGrant.STANDARD)).state
    return MorrPhysicalView(state,{'round_state':clock}),start


def held_view(state,actor,*,reserve=False):
    view,start=own_turn(state,actor)
    item=state.enemy(actor).state.tool_inventory.items[0].id
    proposal=plan_musician_equipment(view,actor,item)
    held=MusicEquipmentView(view,proposal)
    if reserve:
        clock=reserve_combat_action_slot(CombatActionSlotRequest('prepared:music:reserve',held.round_state,actor,
            CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=ImproviseKind.ABILITY,
                improvise_approach_id=BATTLEFIELD_MUSICIAN_RULE_ID),ActionSlotGrant.STANDARD)).state
        held=MorrPhysicalView(held,{'round_state':clock})
    return held,proposal,start


class ReinforcementMusicianTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before=prepare_pc_melee_state(musician_source())
        cls.birth=build_pc_miracle(cls.before,'pc','gm:reinforcements')
        cls.state=PcMeleeStep(cls.before,cls.birth).state
        cls.wolf,cls.musician,cls.champion=tuple(row.source.actor_id for row in cls.state.reinforcements)

    def test_arrival_retains_its_generated_ratings_lore_and_physical_tool_source(self):
        for actor in (self.musician,self.champion):
            with self.subTest(actor=actor):
                description,facts=musician_description(self.state,actor)
                self.assertIs(description,self.state.enemy(actor).definition.generated_components)
                self.assertIn(musician_music_lore(self.state,actor),facts.lores)
                request=musician_leadership_test(self.state,actor,'actual:leadership')
                self.assertEqual((request.profile.base_dice,request.profile.threshold),(3,4))
                self.assertIsNone(held_musician_source(self.state,actor))
        self.assertEqual(musician_description(self.state,self.wolf)[0],None)
        self.assertIsNone(held_musician_source(self.state,self.wolf))

    def test_equipment_proposal_updates_actual_arrival_without_touching_original_or_other_bodies(self):
        view,proposal,_=held_view(self.state,self.musician)
        source=held_musician_source(view,self.musician)
        self.assertIsNotNone(source)
        self.assertEqual(view.enemy(self.musician),proposal.state)
        self.assertEqual(view.enemies,self.state.enemies)
        self.assertEqual(view.enemy(self.champion),self.state.enemy(self.champion))
        self.assertEqual(source.tool_use.item.source,self.state.enemy(self.musician).state.tool_inventory.items[0].source)
        self.assertIs(self.state.enemy(self.musician).state.tool_inventory.items[0].location,WeaponItemLocation.CARRIED)

    def test_automatic_option_and_current_choice_admit_the_actual_generated_arrival(self):
        view,_=own_turn(self.state,self.musician)
        option=best_music_option(view,self.musician)
        self.assertIsNotNone(option)
        self.assertGreater(option.utility,0)
        self.assertEqual(option.actor_id,self.musician)
        # Isolate this existing comparator's baseline; all music sources,
        # equipment, Leadership probability and audience risks stay actual.
        with patch('towr.domain.pc_npc_weapon_inventory._utility',return_value=0):
            choice=current_music_choice(view)
        self.assertEqual(choice.actor_id,self.musician)
        self.assertEqual(choice.music_item_id,option.item_id)

    def test_real_paid_action_binds_actual_source_test_audience_and_no_npc_fate(self):
        view,proposal,_=held_view(self.state,self.musician,reserve=True)
        request=build_pc_musician_action(view)
        result=execute_battlefield_musician_action(request,SequenceRandom((1,1,1)))
        proof=PcMusicianActionProof(result)
        updates=project_pc_musician_action(view,proof)
        self.assertEqual(result.source_request.source.actor_id,self.musician)
        self.assertEqual(result.source_request.source.tool_use.item_id,proposal.item_id)
        self.assertIn('pc',result.beneficiary_ids)
        self.assertEqual(updates['round_state'],result.round_state)
        self.assertEqual(len(result.round_state.active_turn.action_slots),1)
        self.assertIsNone(proof.decline)
        self.assertIsNone(proof.glorious)
        with self.assertRaises(ValueError):
            project_pc_musician_action(view,replace(proof,decline=object()))

    def test_signal_is_source_bound_and_cannot_repeat_within_its_actual_turn(self):
        view,_,_=held_view(self.state,self.musician)
        injury=pc_actor_injury(view,self.musician)
        view=MorrPhysicalView(view,pc_actor_npc_update(view,self.musician,
            injury=replace(injury,conditions=injury.conditions.with_condition(Condition.BROKEN))))
        request=build_pc_musician_signal(view,BattlefieldMusicianSignalKind.RETREAT)
        proof=PcMusicianSignalProof(issue_battlefield_musician_signal(request))
        self.assertEqual(proof.result.receipt.source.actor_id,self.musician)
        after=MorrPhysicalView(view,{'history':(*view.history,proof)})
        self.assertIsNone(build_pc_musician_signal(after,BattlefieldMusicianSignalKind.RETREAT))

    def test_effect_lifetime_uses_the_musicians_next_actual_turn_and_not_other_actors(self):
        view,_,_=held_view(self.state,self.musician,reserve=True)
        proof=PcMusicianActionProof(execute_battlefield_musician_action(build_pc_musician_action(view),
            SequenceRandom((1,1,1))))
        _,other=own_turn(self.state,self.champion,round_number=3)
        _,own=own_turn(self.state,self.musician,round_number=3)
        self.assertEqual(active_music_sources(SimpleNamespace(history=(self.birth,proof,other))),(proof.result,))
        self.assertEqual(active_music_sources(SimpleNamespace(history=(self.birth,proof,other,own))),())

    def test_champion_leadership_consumes_actual_next_test_grim_and_applies_action_price(self):
        view,_,_=held_view(self.state,self.champion,reserve=True)
        body=view.enemy(self.champion).state.injury
        injury=replace(body,wounds=(WoundRecord(1,WoundEntryId.CRUSHED_RIB,10,(10,),effect_resolved=True),
            WoundRecord(2,WoundEntryId.INTERNAL_INJURY,14,(4,10),effect_resolved=True)),
            active_wound_effects=(WoundRestrictionEffect(1,WoundRestriction.NEXT_TEST_IS_GRIM,
                WoundEffectDuration.NEXT_TEST),WoundRestrictionEffect(2,WoundRestriction.NON_RECOVER_ACTION_CAUSES_CRITICAL,
                WoundEffectDuration.UNTIL_HEALED)))
        view=MorrPhysicalView(view,npc_champion_updates(view,self.champion,injury=injury))
        request=build_pc_musician_action(view)
        self.assertTrue(any(mod.quality is TestQuality.GRIM for mod in request.leadership_test.quality_modifiers))
        proof=PcMusicianActionProof(execute_battlefield_musician_action(request,SequenceRandom((1,1,1,1,1,1))))
        after=MorrPhysicalView(view,project_pc_musician_action(view,proof))
        actual=pc_actor_injury(after,self.champion)
        self.assertTrue(actual.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertFalse(any(type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
            for effect in actual.active_wound_effects))

    def test_paid_pickup_keeps_the_arrivals_tool_and_updates_its_actual_injury_bank(self):
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        from towr.domain.pc_tool_models import actor_tool_zone
        from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
        view,_=own_turn(self.state,self.musician)
        snapshot=view.enemy(self.musician)
        item=snapshot.state.tool_inventory.items[0]
        tools=replace(snapshot.state.tool_inventory,items=(replace(item,location=WeaponItemLocation.DROPPED,
            grip=None,dropped_zone_id=actor_tool_zone(view,self.musician)),))
        snapshot=replace(snapshot,state=replace(snapshot.state,tool_inventory=tools,
            injury=replace(snapshot.state.injury,conditions=snapshot.state.injury.conditions.with_condition(Condition.PRONE))))
        view=MorrPhysicalView(view,pc_actor_npc_update(view,self.musician,snapshot=snapshot))
        intent=PcMusicianIntentProof(self.musician,pc_melee_action_id(view,self.musician),
            music_tactical_choice(MusicOption(self.musician,item.id,1,True)))
        clock=reserve_combat_action_slot(CombatActionSlotRequest('prepared:pickup:reserve',view.round_state,self.musician,
            CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD)).state
        view=MorrPhysicalView(view,{'history':(*view.history,intent),'round_state':clock})
        self.assertIs(committed_musician_intent(view),intent)
        request=build_pc_musician_recover(view)
        result=expected_pc_standard_recover(request)
        equipment=plan_musician_equipment(view,self.musician,item.id,pickup=True)
        updates=project_pc_musician_recover(view,PcMusicianRecoverProof(result,equipment))
        after=MorrPhysicalView(view,updates)
        self.assertEqual(after.enemies,self.state.enemies)
        self.assertIs(after.enemy(self.musician).state.tool_inventory.item(item.id).location,WeaponItemLocation.HELD)
        self.assertFalse(pc_actor_injury(after,self.musician).conditions.has(Condition.PRONE))

    def test_champion_retreat_signal_pays_actual_injured_instrument_hand_without_a_test(self):
        from towr.domain._pc_music_projection import project_pc_music_step
        view,_,_=held_view(self.state,self.champion)
        tool=view.enemy(self.champion).state.tool_inventory.items[0]
        hand=PcWeaponHand(tool.grip.value)
        injury=pc_actor_injury(view,self.champion)
        injury=replace(injury,wounds=(WoundRecord(1,WoundEntryId.SMASHED_HAND,12,(2,10),effect_resolved=True),),
            conditions=injury.conditions.with_condition(Condition.BROKEN),
            active_wound_effects=(WoundRestrictionEffect(1,WoundRestriction.USING_INJURED_HAND_CAUSES_CRITICAL,
                WoundEffectDuration.UNTIL_TREATED),))
        view=MorrPhysicalView(view,npc_champion_updates(view,self.champion,injury=injury,
            body_facts=(PcBodyFact(PcBodyFactKind.INJURED_HAND,1,hand),)))
        request=build_pc_musician_signal(view,BattlefieldMusicianSignalKind.RETREAT)
        proof=PcMusicianSignalProof(issue_battlefield_musician_signal(request))
        updates=project_pc_music_step(view,proof,lambda **values:values)
        after=MorrPhysicalView(view,updates)
        self.assertTrue(pc_actor_injury(after,self.champion).conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(pc_actor_injury(after,self.champion).wounds,injury.wounds)
        self.assertEqual(view.round_state,after.round_state)
