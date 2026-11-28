"""Real NPC preparation contexts; hearing never cancels unrelated Grim."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.support.talent_sources import paid_talent
from tests.unit.test_generated_npc_equipment import source_for,enemy_conditions
from tests.unit.test_c24_medical_equipment import view
from tests.unit.test_pc_companion_hazard_preparation import view as companion_view,replace_body
from towr.domain.armour_models import ArmourLoadout
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.crushed_rib_test_models import CRUSHED_RIB_TEST_RULE_ID
from towr.domain.exceptional_hearing_models import exceptional_hearing_ignores_blinded
from towr.domain.generated_npc_models import GeneratedNpc,GeneratedWeapon
from towr.domain.injury_models import (
    CharacterInjuryState,WoundRecord,WoundEntryId,WoundRestrictionEffect,
    WoundRestriction,WoundEffectDuration,
)
from towr.domain.pc_actor_models import pc_actor_npc_snapshot
from towr.domain.pc_companion_effect_models import companion_test_request
from towr.domain.pc_generated_equipment import npc_protection_test
from towr.domain.pc_melee_result_models import initial_pc_melee_state,build_pc_melee_attack
from towr.domain.pc_npc_champion_models import npc_champion_test_modifiers
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill,TestQuality
from towr.domain.turn_models import (
    CombatTurnStartRequest,CombatActionDeclaration,CombatActionSlotRequest,
    CombatActionKind,ActionSlotGrant,
)
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


BLIND_RULE='RULE-HEALTH-008:blinded'


def prepared(*,hearing=True,champion=False,deafened=False,actor='minion1'):
    npc=GeneratedNpc(4,4,8,3,5,4,initial_generated_weapons(GeneratedWeapon.SWORD),ArmourLoadout(),
        defence=5,initiative=4,dexterity=4,
        injury_policy=TargetInjuryPolicy.CHAMPION if champion else TargetInjuryPolicy.MINION,
        endurance=4 if champion else None,
        talents=(paid_talent(TalentId.EXCEPTIONAL_HEARING),) if hearing else ())
    state=initial_pc_melee_state(source_for(npc))
    state=enemy_conditions(state,Condition.BLINDED,*((Condition.DEAFENED,) if deafened else ()))
    clock=state.round_state
    if actor=='minion1':clock=replace(clock,completed_turn_entity_ids=state.source.pc_activation_order)
    clock=start_combat_turn(CombatTurnStartRequest('prepared:hearing-turn',clock,actor)).state
    clock=reserve_combat_action_slot(CombatActionSlotRequest('prepared:hearing-slot',clock,actor,
        CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.STANDARD)).state
    # Preparation-only boundary; no synthetic native turn journal is claimed.
    return replace(state,round_state=clock)


def blind_sources(test):
    return tuple(value for value in test.quality_modifiers if value.rule_id==BLIND_RULE)


class ExceptionalHearingNpcTests(TestCase):
    def test_actual_npc_melee_attack_kernel_retains_blind_without_hearing_or_when_deafened(self):
        for hearing,deafened,expected in ((False,False,1),(True,False,0),(True,True,1)):
            with self.subTest(hearing=hearing,deafened=deafened):
                state=prepared(hearing=hearing,deafened=deafened)
                request,_=build_pc_melee_attack(state)
                test=request.kernel_request.attack.attacker_test
                self.assertEqual(len(blind_sources(test)),expected)
                self.assertTrue(state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))
                self.assertEqual(test.profile.threshold,5)

    def test_concrete_npc_protection_removes_only_blind_in_real_attack_opposition(self):
        for deafened,expected in ((False,0),(True,1)):
            with self.subTest(deafened=deafened):
                state=prepared(deafened=deafened,actor='pc1')
                request,_=build_pc_melee_attack(state)
                test=request.kernel_request.attack.defender_test
                self.assertIsNotNone(test)
                self.assertEqual(len(blind_sources(test)),expected)
                self.assertTrue(state.enemy('minion1').state.injury.conditions.has(Condition.BLINDED))

    def test_npc_help_awareness_and_brawn_attack_keep_actual_blind_source(self):
        state=prepared()
        for skill,flags in ((Skill.MELEE,{}),(Skill.AWARENESS,{}),(Skill.BRAWN,{'attack':True}),
                (Skill.SHOOTING,{'attack':True})):
            with self.subTest(skill=skill,flags=flags):
                dice,quality=npc_champion_test_modifiers(state,'minion1',skill,**flags)
                self.assertEqual(dice,())
                self.assertEqual(tuple(value.rule_id for value in quality),(BLIND_RULE,))

    def test_champion_hearing_keeps_real_crushed_rib_grim(self):
        state=prepared(champion=True)
        enemy=state.enemy('minion1')
        injury=CharacterInjuryState((WoundRecord(1,WoundEntryId.CRUSHED_RIB,10,(10,),effect_resolved=True),),
            ConditionState(frozenset((Condition.BLINDED,))),(
                WoundRestrictionEffect(1,WoundRestriction.NEXT_TEST_IS_GRIM,WoundEffectDuration.NEXT_TEST),))
        ready=view(state,enemies=(replace(enemy,state=replace(enemy.state,injury=injury)),))
        _,quality=npc_champion_test_modifiers(ready,'minion1',Skill.MELEE,attack=True)
        self.assertEqual(tuple((value.rule_id,value.quality) for value in quality),
            ((CRUSHED_RIB_TEST_RULE_ID,TestQuality.GRIM),))
        _,help_quality=npc_champion_test_modifiers(ready,'minion1',Skill.MELEE)
        self.assertEqual({value.rule_id for value in help_quality},{BLIND_RULE,CRUSHED_RIB_TEST_RULE_ID})

    def test_companion_protection_has_explicit_context_and_its_own_talent_source(self):
        state=companion_view()
        actor='minion1:mount'
        replace_body(state,actor,conditions=ConditionState(frozenset((Condition.BLINDED,))))
        own=pc_actor_npc_snapshot(state,actor).definition.talents
        with patch('towr.domain.exceptional_hearing_models.exceptional_hearing_ignores_blinded',
                wraps=exceptional_hearing_ignores_blinded) as hearing:
            _,test=npc_protection_test(state,actor,'pc1','actual:companion-protection',attack_skill=Skill.MELEE)
        self.assertEqual(hearing.call_args.args[0],own)
        self.assertTrue(hearing.call_args.kwargs['oppose_attack'])
        self.assertFalse(hearing.call_args.kwargs['attack'])
        # Canonical mounts have no fabricated Talent acquisition from their rider.
        self.assertEqual(len(blind_sources(test)),1)
        with patch('towr.domain.exceptional_hearing_models.exceptional_hearing_ignores_blinded',
                wraps=exceptional_hearing_ignores_blinded) as hearing:
            ordinary=companion_test_request(state,actor,'actual:companion-brawn',Skill.BRAWN)
        self.assertFalse(hearing.call_args.kwargs['oppose_attack'])
        self.assertFalse(hearing.call_args.kwargs['attack'])
        self.assertEqual(len(blind_sources(ordinary)),1)
