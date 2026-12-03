"""Actual K1 musical receipts over explicit protected-body component views.

These are physical/mortality projection boundaries, not invented native
journal frames. Whole Faith/Music histories are tested separately.
"""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.integration.test_musician_native import music_scenario
from tests.unit.test_faith_morr_death import protection
from towr.domain.condition_models import Condition
from towr.domain.injury_models import (
    WoundRecord,WoundEntryId,WoundRestrictionEffect,WoundRestriction,WoundEffectDuration,
)
from towr.domain.pc_battlefield_musician_models import build_pc_musician_action,build_pc_musician_signal,project_pc_musician_action
from towr.domain.pc_faith_music_models import project_faith_music_mortality
from towr.domain.pc_heavy_wound_models import PcBodyFact,PcBodyFactKind
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcFateDecline
from towr.domain.pc_morr_body_models import MorrPhysicalView
from towr.domain.pc_musician_effect_models import PcMusicianActionProof,PcMusicianSignalProof
from towr.domain.pc_musician_equipment_models import plan_musician_equipment
from towr.domain.talent_battlefield_musician_models import BATTLEFIELD_MUSICIAN_RULE_ID,BattlefieldMusicianSignalKind
from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant,ImproviseKind
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation
from towr.rules.battlefield_musician_resolution import execute_battlefield_musician_action,issue_battlefield_musician_signal
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


def prepared(*,held=True,entry=WoundEntryId.INTERNAL_INJURY,total=14,restriction=WoundRestriction.NON_RECOVER_ACTION_CAUSES_CRITICAL,
        duration=WoundEffectDuration.UNTIL_TREATED,reserve=False,broken=False,hand=None):
    source=music_scenario()
    member=source.party[0]
    tool=member.pc.tools[0]
    if held:tool=replace(tool,initial_location=WeaponItemLocation.HELD,initial_grip=WeaponGrip.RIGHT)
    source=replace(source,party=(replace(member,pc=replace(member.pc,tools=(tool,)),
        combat_equipment=None,initial_weapon_hand=PcWeaponHand.LEFT),*source.party[1:]))
    initial=prepare_pc_melee_state(source);actor=source.pc_activation_order[0]
    member=initial.participant(actor)
    effect=WoundRestrictionEffect(1,restriction,duration)
    injury=replace(member.injury,wounds=(WoundRecord(1,entry,total,(total//2,total-total//2),effect_resolved=True),),
        active_wound_effects=(effect,))
    if broken:injury=replace(injury,conditions=injury.conditions.with_condition(Condition.BROKEN))
    facts=() if hand is None else (PcBodyFact(PcBodyFactKind.INJURED_HAND,1,hand),)
    member=replace(member,injury=injury,body_facts=facts)
    start=start_combat_turn(CombatTurnStartRequest('prepared:music:start',initial.round_state,actor))
    clock=start.state
    if reserve:
        declaration=CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=ImproviseKind.ABILITY,
            improvise_approach_id=BATTLEFIELD_MUSICIAN_RULE_ID)
        clock=reserve_combat_action_slot(CombatActionSlotRequest('prepared:music:reserve',clock,actor,declaration,
            ActionSlotGrant.STANDARD)).state
    view=MorrPhysicalView(initial,{'party':(member,*initial.party[1:]),'round_state':clock})
    ledger=protection(injury,battle_id=source.id,target_id=actor)
    return view,ledger,actor


class FaithMusicMortalityTests(TestCase):
    def test_leadership_action_pays_non_recover_price_without_healing_or_another_action(self):
        state,ledger,actor=prepared(reserve=True)
        request=build_pc_musician_action(state)
        result=execute_battlefield_musician_action(request,SequenceRandom((1,)*10))
        proof=PcMusicianActionProof(result,PcFateDecline(actor,request.leadership_test.id,'test',
            state.source.participant(actor).fate_policy))
        updates=project_pc_musician_action(state,proof)
        after=project_faith_music_mortality(state,proof,updates,ledger)
        self.assertEqual(after.state,updates['party'][0].injury)
        self.assertTrue(after.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(after.state.wounds,ledger.state.wounds)
        self.assertEqual(after.pending_causes,ledger.pending_causes)
        self.assertEqual(len(result.round_state.active_turn.action_slots),1)
        self.assertTrue(result.slot.executed)
        self.assertTrue(after.current_contact.active)
        self.assertEqual(after.entries[-1].used_hands,request.source.tool_use.used_hands)
        with self.assertRaises(ValueError):project_faith_music_mortality(state,proof,updates,after)

    def test_actual_leadership_test_consumes_only_its_next_test_grim(self):
        from towr.engine.pc_melee_runner import _Decisions
        state,ledger,actor=prepared(reserve=True,entry=WoundEntryId.CRUSHED_RIB,total=10,
            restriction=WoundRestriction.NEXT_TEST_IS_GRIM,duration=WoundEffectDuration.NEXT_TEST)
        request=build_pc_musician_action(state)
        result=execute_battlefield_musician_action(request,SequenceRandom((1,)*20),decisions=_Decisions())
        proof=PcMusicianActionProof(result,PcFateDecline(actor,request.leadership_test.id,'test',
            state.source.participant(actor).fate_policy))
        updates=project_pc_musician_action(state,proof)
        after=project_faith_music_mortality(state,proof,updates,ledger)
        self.assertEqual(after.state,updates['party'][0].injury)
        self.assertEqual(after.state.active_wound_effects,())
        self.assertEqual(after.state.wounds,ledger.state.wounds)
        self.assertEqual(len(after.entries),2)

    def test_incidental_equipment_pays_actual_touched_hands_without_spending_an_action(self):
        state,ledger,actor=prepared(held=False)
        item=state.participant(actor).tool_inventory.items[0].id
        proof=plan_musician_equipment(state,actor,item)
        self.assertIsNotNone(proof)
        self.assertTrue(proof.state.injury.conditions.has(Condition.CRITICALLY_INJURED))
        after=project_faith_music_mortality(state,proof,{},ledger)
        self.assertEqual(after.state,proof.state.injury)
        self.assertTrue(after.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(after.state.wounds,ledger.state.wounds)
        self.assertEqual(state.round_state.active_turn.action_slots,())
        with self.assertRaises(ValueError):project_faith_music_mortality(state,proof,{},after)

    def test_free_signal_uses_instrument_hands_without_a_slot_or_test(self):
        state,ledger,actor=prepared(entry=WoundEntryId.SMASHED_HAND,total=12,
            restriction=WoundRestriction.USING_INJURED_HAND_CAUSES_CRITICAL,broken=True,hand=PcWeaponHand.RIGHT)
        request=build_pc_musician_signal(state,BattlefieldMusicianSignalKind.RETREAT)
        self.assertIsNotNone(request)
        proof=PcMusicianSignalProof(issue_battlefield_musician_signal(request))
        after=project_faith_music_mortality(state,proof,{},ledger)
        self.assertTrue(after.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertEqual(after.state.wounds,ledger.state.wounds)
        self.assertEqual(state.round_state.active_turn.action_slots,())
        self.assertEqual(after.entries[-1].used_hands,request.source.tool_use.used_hands)
