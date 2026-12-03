"""Actual musical actions inside the closed Faith journal, without new rules."""
from copy import copy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_morr_combat import patient_scene,paid_patient,finish_turn,commit,Constant
from tests.support.talent_sources import free_talent
from towr.domain.battlefield_music_models import BattlefieldMusicAcoustics
from towr.domain.pc_battlefield_musician_models import build_pc_musician_action,build_pc_musician_signal
from towr.domain.pc_melee_result_models import PcMeleeStep,pc_melee_action_id,pc_melee_action_declaration
from towr.domain.pc_musician_effect_models import PcMusicianActionProof,PcMusicianSignalProof,active_music_sources
from towr.domain.pc_musician_equipment_models import plan_musician_equipment
from towr.domain.pc_musician_tactics import expected_musician_intent
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import TalentOwnerFacts,TalentLoreFact
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant
from towr.domain.weapon_inventory_models import WeaponItemLocation,WeaponGrip
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
from towr.rules.battlefield_musician_resolution import issue_battlefield_musician_signal,complete_battlefield_musician_action
from towr.engine.pc_test_execution import resolve_pc_test
from towr.engine.pc_melee_runner import _Decisions
from towr.domain.test_models import Skill


def protected_music_source(*,held=True):
    source=patient_scene(enemy_count=3)
    patient=source.party[1]
    guard=replace(patient,actor_id='guard',pc=replace(patient.pc,id='guard-profile'),
        fate=replace(patient.fate,actor_id='guard'),defeat_decisions=tuple(
            replace(row,attacker_id='guard') for row in patient.defeat_decisions))
    tool=ToolItemSource('instrument',ToolKind.MUSICIANS_GEAR,1,
        WeaponItemLocation.HELD if held else WeaponItemLocation.CARRIED,
        WeaponGrip.RIGHT if held else None,'Marching flute')
    patient=replace(patient,pc=replace(patient.pc,weapon_skill=1,strength=1,brawn=1,melee=1,
        fellowship=5,leadership=6,tools=(tool,)),talents=(free_talent(TalentId.BATTLEFIELD_MUSICIAN),),
        talent_facts=TalentOwnerFacts(fellowship=5,lores=(TalentLoreFact('music',False),)))
    return replace(source,party=(source.party[0],patient,guard),pc_activation_order=('pc','patient','guard'),
        enemy_target_priority=('patient','pc','guard'),music_acoustics=BattlefieldMusicAcoustics(True))


def own_music_turn(before,actor):
    start=start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(before,actor)+':start',before.round_state,actor))
    state=commit(before,start)
    intent=expected_musician_intent(state)
    if intent is None:raise AssertionError('the declared weak fighter should choose real music support')
    state=commit(state,intent)
    equipment=plan_musician_equipment(state,actor,intent.choice.music_item_id)
    if equipment is not None:state=commit(state,equipment)
    signal=build_pc_musician_signal(state)
    if signal is not None:state=commit(state,PcMusicianSignalProof(issue_battlefield_musician_signal(signal)))
    state=commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
        pc_melee_action_id(state,actor)+':reserve',state.round_state,actor,
        pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
    request=build_pc_musician_action(state)
    if actor in state.source.pc_activation_order:
        test,decline,glorious,effective=resolve_pc_test(state,actor,Skill.LEADERSHIP,
            request.leadership_test,Constant(1),_Decisions())
        request=replace(request,leadership_test=effective)
    else:
        from towr.rules.test_resolution import resolve_test
        test=resolve_test(request.leadership_test,Constant(1),decisions=_Decisions())
        decline=glorious=None
    result=complete_battlefield_musician_action(request,test)
    proof=PcMusicianActionProof(result,decline,glorious)
    return commit(state,proof),proof


def npc_faith_music_source(*,ally=False,champion=False):
    from tests.integration.test_musician_native import npc_music_scenario
    from tests.unit.test_faith_sources import faith_talents
    from towr.domain.faith_battle_source_models import FaithBattleSource
    from towr.domain.faith_scene_models import FaithSceneContext,FaithConsciousnessFact
    from towr.domain.pc_battlefield_models import PcBattlefieldSpec
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.talent_models import DeityId
    from towr.domain.talent_catalog import TalentOrigin
    from towr.domain.resolution_models import TargetInjuryPolicy
    from towr.domain.turn_models import CombatSide
    from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
    source=npc_music_scenario()
    actor='ally' if ally else 'minion1'
    creature=source.enemies[0].definition.generated_components
    creature=replace(creature,talents=(*creature.talents,*faith_talents(2,deity=DeityId.TAAL)),
        faith=FaithBattleSource('gm:musical-priest',True,0),
        talent_facts=replace(creature.talent_facts,origin=TalentOrigin.EMPIRE_HUMAN),
        injury_policy=TargetInjuryPolicy.CHAMPION if champion else TargetInjuryPolicy.MINION,endurance=4)
    context=FaithSceneContext('gm:music-scene',(FaithConsciousnessFact('gm:musician-awake',actor,True),),())
    if ally:
        ids=tuple(row.state.actor_id for row in source.enemies[1:])
        party=tuple(replace(member,target_priority=ids,defeat_decisions=tuple(
            row for row in member.defeat_decisions if row.target_id in ids)) for member in source.party)
        decisions=tuple(MinionDefeatDecision(actor,target,NpcDefeatDisposition.KILLED,True) for target in ids)
        source=replace(source,party=party,enemies=source.enemies[1:],enemy_activation_order=ids,
            npc_allies=(creature.participant(actor,side=CombatSide.PLAYERS_AND_ALLIES),),
            player_side_activation_order=(actor,*source.pc_activation_order),
            enemy_target_priority=(*source.pc_activation_order,actor),npc_defeat_decisions=decisions)
    else:source=replace(source,enemies=(creature.participant(actor),*source.enemies[1:]))
    return replace(source,facts=replace(source.facts,can_leave_zone=True),
        battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,faith_context=context)),actor


class FaithMusicNativeTests(TestCase):
    def test_allied_champion_and_opposing_profile_priests_support_only_their_own_side_without_fate(self):
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from tests.integration.test_pc_morr_combat import start_attack,strike
        from tests.integration.test_pc_miracle_revival import settle
        from towr.domain.pc_actor_models import pc_actor_side
        from towr.domain.turn_models import CombatSide
        for ally,champion in ((True,True),(False,False)):
            with self.subTest(ally=ally,champion=champion):
                source,actor=npc_faith_music_source(ally=ally,champion=champion)
                before=prepare_pc_melee_state(source)
                if not ally:
                    for _ in source.pc_activation_order:
                        before=finish_turn(settle(strike(start_attack(before),attacker_value=10,test_decisions=_Decisions())))
                state,proof=own_music_turn(before,actor)
                side=CombatSide.PLAYERS_AND_ALLIES if ally else CombatSide.OPPOSITION
                self.assertEqual(pc_actor_side(state,actor),side)
                self.assertTrue(proof.result.beneficiary_ids)
                self.assertTrue(all(pc_actor_side(state,target) is side for target in proof.result.beneficiary_ids))
                self.assertIsNone(proof.decline)
                self.assertIsNone(proof.glorious)
                self.assertFalse(hasattr(state.enemy(actor).state,'fate'))
                self.assertEqual(tuple(member.fate for member in state.party),tuple(member.fate for member in before.party))
                self.assertEqual(replace(state),state)

    def test_carried_instrument_is_physically_arranged_and_charged_once_inside_protection(self):
        from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof
        before=finish_turn(paid_patient(protected_music_source(held=False)))
        state,proof=own_music_turn(before,'patient')
        record=next(row for row in state.faith_combat_steps if type(row.proof) is PcMusicianEquipmentProof)
        self.assertIs(state.participant('patient').tool_inventory.items[0].location,WeaponItemLocation.HELD)
        self.assertTrue(state.morr_protections[0].current_contact.active)
        self.assertEqual(state.morr_protections[0].state,state.participant('patient').injury)
        self.assertEqual(len(state.morr_protections[0].entries),3)
        with self.assertRaises((ValueError,TypeError)):commit(state,record.proof)
        self.assertEqual(replace(state),state)

    def test_actual_dropped_instrument_is_recovered_by_a_paid_action_bound_to_the_same_protection(self):
        from towr.domain.pc_battlefield_musician_models import PcMusicianRecoverProof
        from towr.domain.pc_morr_prayer_models import build_pc_morr_prayer,execute_pc_morr_prayer
        from towr.domain.pc_melee_result_models import pc_melee_round_participants
        from towr.domain.turn_models import CombatRoundAdvanceRequest
        from towr.rules.turn_resolution import advance_combat_round
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from tests.integration.test_pc_morr_combat import start_attack,strike
        from tests.integration.test_pc_miracle_revival import settle
        from towr.domain.faith_morr_tool_recover_models import MorrToolRecover
        from towr.domain.faith_morr_death_models import append_morr_mortality
        from towr.domain.faith_morr_body_use_models import MorrBodyUse,MorrBodyUseKind
        source=replace(protected_music_source(),max_rounds=3)
        state,_=own_music_turn(finish_turn(paid_patient(source)),'patient')
        state=finish_turn(settle(strike(start_attack(finish_turn(state)),attacker_value=10,test_decisions=_Decisions())))
        state=strike(start_attack(state),values=(8,))
        from towr.domain.pc_tool_models import complete_pc_tool_equipment_proof
        while state.pending or state.pending_wound is not None:
            pending=resolve_pending_pc_step(state,Constant(10),_Decisions())
            state=commit(state,complete_pc_tool_equipment_proof(state,pending))
        self.assertEqual(tuple(w.table_total for w in state.participant('patient').injury.wounds),(8,))
        self.assertIs(state.participant('patient').tool_inventory.items[0].location,WeaponItemLocation.DROPPED)
        for _ in range(2):
            state=settle(strike(start_attack(finish_turn(state)),attacker_value=10,test_decisions=_Decisions()))
        state=finish_turn(state)
        state=commit(state,advance_combat_round(CombatRoundAdvanceRequest(source.id+':r1:advance',
            state.round_state,pc_melee_round_participants(state))))
        # A genuine renewed Prayer keeps the same patient's actual body under
        # continuous protection without inventing a second musician action.
        prayer=execute_pc_morr_prayer(build_pc_morr_prayer(state,'pc','patient'))
        state=PcMeleeStep(state,prayer).state
        state=finish_turn(state)
        state=commit(state,start_combat_turn(CombatTurnStartRequest(pc_melee_action_id(state,'patient')+':start',
            state.round_state,'patient')))
        intent=expected_musician_intent(state)
        self.assertIsNotNone(intent)
        self.assertTrue(intent.choice.music_pickup)
        state=commit(state,intent)
        state=commit(state,reserve_combat_action_slot(CombatActionSlotRequest(
            pc_melee_action_id(state,'patient')+':reserve',state.round_state,'patient',
            pc_melee_action_declaration(state),ActionSlotGrant.STANDARD)))
        before=state
        proof=resolve_reserved_pc_step(state,Constant(1),_Decisions())
        self.assertIs(type(proof),PcMusicianRecoverProof)
        state=commit(state,proof)
        self.assertTrue(proof.result.slot.executed)
        self.assertIs(state.participant('patient').tool_inventory.items[0].location,WeaponItemLocation.HELD)
        self.assertEqual(state.participant('patient').injury.wounds,before.participant('patient').injury.wounds)
        ledger=next(row for row in before.morr_protections if row.target_id=='patient')
        receipt=MorrToolRecover(before,proof)
        after=append_morr_mortality(ledger,receipt)
        self.assertEqual(after.state,state.participant('patient').injury)
        self.assertTrue(after.current_contact.active)
        self.assertEqual(after,state.morr_protections[0])
        foreign=append_morr_mortality(ledger,MorrBodyUse('actual:other-mortality-prefix','patient',
            ledger.state,MorrBodyUseKind.EQUIPMENT,()))
        self.assertEqual(foreign.state,ledger.state)
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(foreign,receipt)
        with self.assertRaises((ValueError,TypeError)):append_morr_mortality(after,receipt)
        with self.assertRaises((ValueError,TypeError)):commit(state,proof)
        self.assertEqual(replace(state),state)

    def test_protected_player_plays_a_real_signal_and_leadership_action_without_breaking_another_priests_contact(self):
        protected=paid_patient(protected_music_source())
        before=finish_turn(protected)
        state,proof=own_music_turn(before,'patient')
        self.assertEqual(set(proof.result.beneficiary_ids),{'pc','guard'})
        self.assertTrue(proof.result.slot.executed)
        self.assertEqual(len(state.round_state.active_turn.action_slots),1)
        self.assertTrue(any(type(row) is PcMusicianSignalProof for row in state.history))
        ledger=next(row for row in state.morr_protections if row.target_id=='patient')
        self.assertTrue(ledger.current_contact.active)
        self.assertEqual(ledger.state,state.participant('patient').injury)
        self.assertEqual(len(ledger.entries),2)
        self.assertEqual(active_music_sources(state),(proof.result,))
        self.assertEqual(replace(state),state)
        with self.assertRaises((ValueError,TypeError)):commit(state,proof)
        forged=copy(state);object.__setattr__(forged,'morr_protections',protected.morr_protections)
        with self.assertRaises((ValueError,TypeError)):replace(forged)
