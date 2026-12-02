"""Real paid births, actual table Wounds and component medical owners.

Later proposed views are ordinary component inputs, never native after-frames
or a claim that the birth's native journal already contains these Wounds.
"""
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.support.talent_sources import paid_talent
from tests.unit.test_talent_actor_source import npc
from tests.unit.test_c24_medical_native import kit
from towr.domain.armour_models import ArmourLoadout
from towr.domain.injury_models import CharacterWoundRequest,CharacterWoundType,WoundEntryId
from towr.domain.medical_preparation_models import MedicalPreparationFacts
from towr.domain.pc_medical_advice import MedicalAdviceView,_with_body,_treated_view
from towr.domain.pc_medical_models import (
    medical_description,medical_facts,medical_raw_body,medical_test,build_medical_treatment,
    complete_medical_treatment,PcMedicalTreatmentProof,PcMedicalTreatmentApplicationProof,
    expected_medical_treatment_application,expected_medical_suppression,complete_medical_suppression,
    PcMedicalSuppressionProof,
)
from towr.domain.pc_medical_tactics import medical_actions,MedicalActionKind,current_medical_choice
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
from towr.domain.pc_npc_champion_models import npc_champion_body,npc_champion_updates
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.domain.turn_models import (
    CombatRoundState,CombatTurnParticipant,CombatTurnStartRequest,CombatActionSlotRequest,
    CombatActionDeclaration,CombatActionKind,ActionSlotGrant,
)
from towr.domain.weapon_inventory_models import WeaponItemLocation,WeaponGrip
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest,CharacterWoundLifecycleCompletionRequest
from towr.rules.wound_lifecycle_resolution import roll_character_wound_lifecycle,complete_character_wound_lifecycle
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


class MedicalComponentView:
    """Ordinary current component facts; no native-frame or forecast flags."""
    def __init__(self,before,**changes):self.before=before;self.changes=changes
    def __getattr__(self,name):return self.changes[name] if name in self.changes else getattr(self.before,name)
    def enemy(self,actor):
        original=next((row for row in self.enemies if row.state.actor_id==actor),None)
        if original is not None:return original
        return next(row.snapshot for row in self.reinforcements if row.source.actor_id==actor)


def doctor():
    source=npc()
    return replace(source,weapons=tuple(replace(item,initial_location=WeaponItemLocation.CARRIED,
        initial_grip=None) for item in source.weapons),armour=ArmourLoadout(),brawn=4,
        reason=3,recall=5,initiative=3,dexterity=5,endurance=4,
        medical=MedicalPreparationFacts(True,True,True,(WoundEntryId.SEVERED_ARM,)),tools=(kit(),
            ToolItemSource('drum',ToolKind.MUSICIANS_GEAR,2,WeaponItemLocation.HELD,WeaponGrip.BOTH)),
        talents=(paid_talent(TalentId.COMBAT_SURGEON),))


def own_clock(state,actor,*,reserve=False):
    from towr.domain.pc_actor_models import pc_actor_side
    foe=state.source.enemy_activation_order[0]
    clock=CombatRoundState(2,(CombatTurnParticipant(actor,pc_actor_side(state,actor)),
        CombatTurnParticipant(foe,pc_actor_side(state,foe))))
    clock=start_combat_turn(CombatTurnStartRequest('component:medical:start',clock,actor)).state
    if reserve:
        clock=reserve_combat_action_slot(CombatActionSlotRequest('component:medical:reserve',clock,actor,
            CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD)).state
    return MedicalComponentView(state,round_state=clock)


def injured_component(state,actor):
    """Two real Champion table rolls/completions, including Spilling Guts."""
    body=npc_champion_body(state,actor)
    injury,daily=body.injury,body.daily_wounds
    consumed=()
    for number,values in enumerate(((10,),(10,8)),1):
        identifier='component:medical:wound:'+actor+':'+str(number)
        roll=roll_character_wound_lifecycle(CharacterWoundLifecycleRollRequest(identifier,actor,
            CharacterWoundRequest(identifier+':request',injury,CharacterWoundType.CHAMPION)),SequenceRandom(values))
        result=complete_character_wound_lifecycle(CharacterWoundLifecycleCompletionRequest(identifier+':complete',
            roll,roll.wound_result.state,daily,daily_registration_id=identifier+':daily',consumed_roll_ids=consumed))
        injury,daily=result.state,result.daily_wounds
        consumed=(*consumed,roll.request_id)
    return MedicalComponentView(state,**npc_champion_updates(state,actor,injury=injury,daily_wounds=daily))


class ReinforcementMedicalTests(TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from tests.integration.test_pc_initial_morr_prayer import source as priest_source
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.talent_models import DeityId
        source=reinforcement_source()
        handsfree=priest_source(held=False,rank=3,deity=DeityId.TAAL).party[0]
        pc=replace(source.party[0],pc=replace(handsfree.pc,medical=doctor().medical,
            reason=3,recall=5,initiative=3,dexterity=5,tools=(kit(),)),combat_equipment=handsfree.combat_equipment,
            initial_weapon_hand=None,talents=(*source.party[0].talents,paid_talent(TalentId.COMBAT_SURGEON)))
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        template=offer.reinforcements[0]
        medic=replace(doctor(),injury_policy=TargetInjuryPolicy.CHAMPION)
        patient=replace(npc(),injury_policy=TargetInjuryPolicy.CHAMPION,endurance=4)
        specs=(replace(template,id='doctor',npc=medic),replace(template,id='patient',npc=patient),
            replace(template,id='unprepared',npc=npc()))
        offer=replace(offer,reinforcements=specs)
        source=replace(source,party=(pc,),battlefield=replace(source.battlefield,
            faith_context=replace(context,miracle_offers=(offer,))))
        before=prepare_pc_melee_state(source)
        cls.birth=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        cls.medic=cls.birth.reinforcements[0].source.actor_id
        cls.patient=cls.birth.reinforcements[1].source.actor_id

    def test_arrived_doctor_retains_exact_preparation_tools_and_numeric_profiles(self):
        state=self.birth
        self.assertIs(medical_description(state,self.medic),state.reinforcements[0].source.npc)
        self.assertEqual(medical_facts(state,self.medic),doctor().medical)
        recall=medical_test(state,self.medic,'component:recall',Skill.RECALL)
        dexterity=medical_test(state,self.medic,'component:dexterity',Skill.DEXTERITY)
        self.assertEqual((recall.profile.base_dice,recall.profile.threshold),(3,5))
        self.assertEqual((dexterity.profile.base_dice,dexterity.profile.threshold),(3,5))
        self.assertIsNone(medical_facts(state,state.reinforcements[2].source.actor_id))

    def test_existing_pc_can_find_actual_arrived_champion_patient(self):
        state=injured_component(self.birth,self.patient)
        choices=medical_actions(state,'pc')
        self.assertTrue(any(choice.target_id==self.patient and choice.wound_sequence==2
            and choice.kind is MedicalActionKind.TREATMENT for choice in choices))
        self.assertNotIn(self.patient,state.source.npc_activation_order)
        self.assertFalse(any(choice.target_id==state.reinforcements[2].source.actor_id for choice in choices))

    def test_arrived_doctor_can_choose_its_own_real_urgent_treatment(self):
        state=own_clock(injured_component(self.birth,self.medic),self.medic)
        choice=current_medical_choice(state)
        self.assertIsNotNone(choice)
        self.assertEqual((choice.target_id,choice.kind),(self.medic,MedicalActionKind.TREATMENT))
        self.assertEqual(choice.wound_sequence,2)

    def test_arrival_forecast_changes_only_its_actual_bank_and_never_treats_the_real_body(self):
        state=injured_component(self.birth,self.patient)
        view=_treated_view(MedicalAdviceView(state),self.patient,2,suppress=True)
        self.assertTrue(npc_champion_body(view,self.patient).injury.wounds[1].treated)
        self.assertFalse(npc_champion_body(state,self.patient).injury.wounds[1].treated)
        self.assertEqual(view.enemies,state.enemies)
        self.assertEqual(view.reinforcements[0],state.reinforcements[0])
        self.assertEqual(view.reinforcements[2],state.reinforcements[2])
        self.assertIs(view.reinforcements[1].source,state.reinforcements[1].source)

    def test_actual_arrival_treatment_application_and_suppression_use_same_patient_once(self):
        from towr.domain._pc_medical_projection import project_medical_step
        from towr.domain.pc_medical_tactics import PcMedicalIntentProof
        from towr.domain.pc_medical_equipment_models import expected_medical_preparation,project_medical_equipment
        from towr.domain.pc_melee_result_models import pc_melee_action_id
        from towr.rules.recover_resolution import apply_recover_wound_treatment
        from towr.rules.test_resolution import resolve_test
        state=own_clock(injured_component(self.birth,self.medic),self.medic)
        choice=next(choice for choice in medical_actions(state,self.medic)
            if choice.kind is MedicalActionKind.TREATMENT and choice.wound_sequence==2)
        intent=PcMedicalIntentProof(self.medic,pc_melee_action_id(state,self.medic),choice)
        state=MedicalComponentView(state,history=(*state.history,intent))
        preparation=expected_medical_preparation(state)
        self.assertIsNotNone(preparation)
        updates=project_medical_equipment(state,preparation)
        self.assertNotIn('enemies',updates)
        self.assertEqual(updates['reinforcements'][1:],state.reinforcements[1:])
        state=MedicalComponentView(state,**updates,history=(*state.history,preparation))
        clock=reserve_combat_action_slot(CombatActionSlotRequest('component:medical:reserve',state.round_state,
            self.medic,CombatActionDeclaration(CombatActionKind.RECOVER),ActionSlotGrant.STANDARD)).state
        state=MedicalComponentView(state,round_state=clock)
        request=build_medical_treatment(state,self.medic,2)
        proof=PcMedicalTreatmentProof(request,complete_medical_treatment(request))
        updates=project_medical_step(state,proof)
        state=MedicalAdviceView(state,**updates,history=(*state.history,proof))
        pending=expected_medical_treatment_application(state)
        applied=PcMedicalTreatmentApplicationProof(apply_recover_wound_treatment(pending))
        updates=project_medical_step(state,applied)
        state=MedicalAdviceView(state,**updates,history=(*state.history,applied))
        self.assertTrue(medical_raw_body(state,self.medic).injury.wounds[1].treated)
        self.assertFalse(medical_raw_body(state,self.medic).injury.wounds[1].healed)
        suppression=expected_medical_suppression(state)
        self.assertIsNotNone(suppression)
        test=resolve_test(suppression.recall_test,SequenceRandom((1,)*6))
        receipt=PcMedicalSuppressionProof(suppression,complete_medical_suppression(suppression,test),None)
        updates=project_medical_step(state,receipt)
        after=MedicalAdviceView(state,**updates,history=(*state.history,receipt))
        self.assertIsNone(expected_medical_suppression(after))
        self.assertEqual(after.enemies,state.enemies)
        self.assertEqual(after.reinforcements[1:],state.reinforcements[1:])
        self.assertIsNone(receipt.decline)
        with self.assertRaises(ValueError):project_medical_step(after,receipt)

    def test_shared_tool_stow_preserves_source_inventory_and_writes_arrival_bank(self):
        from towr.domain.pc_musician_equipment_models import plan_musician_equipment,project_musician_equipment
        state=own_clock(self.birth,self.medic)
        proof=plan_musician_equipment(state,self.medic,None)
        self.assertIsNotNone(proof)
        updates=project_musician_equipment(state,proof,None)
        self.assertNotIn('enemies',updates)
        body=updates['reinforcements'][0].snapshot.state
        self.assertTrue(all(tool.location is WeaponItemLocation.CARRIED for tool in body.tool_inventory.items))
        self.assertEqual(body.weapon_inventory,state.enemy(self.medic).state.weapon_inventory)
        self.assertEqual(tuple(tool.source for tool in body.tool_inventory.items),
            tuple(tool.source for tool in state.enemy(self.medic).state.tool_inventory.items))
        self.assertEqual(updates['reinforcements'][1:],state.reinforcements[1:])
