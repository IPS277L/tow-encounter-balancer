"""Shallya's Favour reaches actual shared treatment/surgery Test preparation."""
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_pc_prayer_action import description,profile_priest_scene
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_ailment_prayer_models import FaithAilment,FaithAilmentState,FaithAilmentKind
from towr.domain.medical_preparation_models import MedicalPreparationFacts
from towr.domain.pc_medical_models import medical_test
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.test_models import Skill,TestQuality
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.domain.turn_models import CombatSide


def doctor(role,*,drained=False,observed=True):
    scene=profile_priest_scene() if role=='ally' else description(PrayerId.BITTER_CARTHASIS)
    actor={'pc':'pc','ally':'ally','enemy':'minion1'}[role]
    facts=MedicalPreparationFacts(True,True,True)
    kit=(ToolItemSource('kit',ToolKind.PHYSICKERS_KIT,1,WeaponItemLocation.CARRIED,None),)
    if role=='pc':
        member=scene.party[0]
        scene=replace(scene,party=(replace(member,faith=replace(member.faith,strictures_observed=observed),
            pc=replace(member.pc,reason=3,recall=5,initiative=3,dexterity=5,medical=facts,tools=kit)),))
    else:
        creature=scene.npc_allies[0].definition.generated_components if role=='ally' else npc()
        creature=replace(creature,reason=3,recall=5,initiative=3,dexterity=5,medical=facts,tools=kit,
            talents=faith_talents(3,deity=DeityId.SHALLYA),faith=FaithBattleSource('gm:doctor',observed,0),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
        scene=replace(scene,**({'npc_allies':(creature.participant(actor,side=CombatSide.PLAYERS_AND_ALLIES),)}
            if role=='ally' else {'enemies':(creature.participant(actor),)}))
    if drained:
        illness=FaithAilment('draining-poison','gm:poison',FaithAilmentKind.POISON,frozenset((Condition.DRAINED,)))
        scene=replace(scene,battlefield=replace(scene.battlefield,faith_context=replace(scene.battlefield.faith_context,
            ailments=(FaithAilmentState(actor,(illness,)),))))
    return prepare_pc_melee_state(scene),actor


class ShallyaMedicalFavourTests(TestCase):
    def test_actual_recall_and_dexterity_treatment_tests_gain_favour_for_all_sides(self):
        for role in ('pc','ally','enemy'):
            for skill in (Skill.RECALL,Skill.DEXTERITY):
                with self.subTest(role=role,skill=skill):
                    before,actor=doctor(role)
                    test=medical_test(before,actor,'actual:medical',skill)
                    favour=tuple(row for row in test.quality_modifiers if row.rule_id=='RULE-FAITH-003:shallya-test')
                    self.assertEqual(len(favour),1)
                    self.assertIs(favour[0].quality,TestQuality.GLORIOUS)
                    self.assertEqual(before.history,())
                    with self.assertRaises(ValueError):medical_test(before,actor,'not:medical',Skill.SHOOTING)

    def test_drained_or_suspended_faith_keeps_real_medicine_without_free_glorious(self):
        for role in ('pc','ally','enemy'):
            for kwargs in (dict(drained=True),dict(observed=False)):
                with self.subTest(role=role,kwargs=kwargs):
                    before,actor=doctor(role,**kwargs)
                    test=medical_test(before,actor,'actual:medical',Skill.RECALL)
                    self.assertFalse(any(row.rule_id=='RULE-FAITH-003:shallya-test' for row in test.quality_modifiers))
