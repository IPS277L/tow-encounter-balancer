"""PG75: hearing removes one sensory penalty, never arbitrary Grim sources."""
from dataclasses import replace
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_tactics_fixtures import automatic_source,tactical_snapshot
from tests.support.talent_sources import free_talent
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.exceptional_hearing_models import (
    exceptional_hearing_available,exceptional_hearing_ignores_blinded,
    prepare_exceptional_hearing_awareness,
)
from towr.domain.injury_models import (
    WoundRecord,WoundEntryId,WoundRestriction,WoundRestrictionEffect,WoundEffectDuration,
)
from towr.domain.pc_melee_result_models import _pc_test,prepare_pc_weapon_kernel
from towr.domain.pc_weapon_intent_models import build_pc_explicit_attack_weapon_intent
from towr.domain.weapon_use_models import build_weapon_use
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill,TestRequest,TestProfile,QualityModifier,TestQuality


TALENTS=(free_talent(TalentId.EXCEPTIONAL_HEARING),)
BLIND='RULE-HEALTH-008:blinded'


def prepared(*,talents=TALENTS,deafened=False,rib=False):
    source=automatic_source(pc_count=1,enemy_count=1,rounds=1)
    source=replace(source,party=(replace(source.party[0],
        pc=replace(source.party[0].pc,brawn=4),talents=talents),))
    state=tactical_snapshot(source)
    member=state.participant('pc1')
    conditions=member.injury.conditions.with_condition(Condition.BLINDED)
    if deafened:conditions=conditions.with_condition(Condition.DEAFENED)
    injury=replace(member.injury,conditions=conditions)
    if rib:
        injury=replace(injury,
            wounds=(WoundRecord(1,WoundEntryId.CRUSHED_RIB,10,(10,),effect_resolved=True),),
            active_wound_effects=(WoundRestrictionEffect(1,WoundRestriction.NEXT_TEST_IS_GRIM,
                WoundEffectDuration.NEXT_TEST),))
    return replace(state,party=(replace(member,injury=injury),))


class ExceptionalHearingTests(TestCase):
    def test_current_dynamic_json_admits_paid_hearing_with_real_initiative(self):
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from tests.support.talent_sources import paid_talent_document
        document=json.loads(Path('docs/examples/dynamic/talents.request.json').read_text(encoding='utf-8'))
        document['party'][0]['talents']=[paid_talent_document(TalentId.EXCEPTIONAL_HEARING)]
        document['party'][0]['characteristics']['initiative']=4
        document['search_space']['allowed_talents']=['exceptional_hearing']
        document['search_space']['initiative']=[3,4,5]
        command=parse_dynamic_encounter_request(json.dumps(document))
        self.assertEqual(command.request.space.allowed_talents,(TalentId.EXCEPTIONAL_HEARING,))
        self.assertEqual(command.request.space.initiative,(3,4,5))
        self.assertEqual(command.request.party[0].talents[0].id,TalentId.EXCEPTIONAL_HEARING)

    def test_only_melee_attacks_and_actual_attack_opposition_ignore_blind(self):
        conditions=ConditionState().with_condition(Condition.BLINDED)
        for skill in Skill:
            for attack,oppose in ((False,False),(True,False),(False,True)):
                with self.subTest(skill=skill,attack=attack,oppose=oppose):
                    self.assertEqual(exceptional_hearing_ignores_blinded(TALENTS,conditions,
                        skill=skill,attack=attack,oppose_attack=oppose),
                        oppose or attack and skill is Skill.MELEE)
        for talents,deaf in (((),False),(TALENTS,True)):
            body=conditions.with_condition(Condition.DEAFENED) if deaf else conditions
            self.assertFalse(exceptional_hearing_available(talents,body))
            self.assertFalse(exceptional_hearing_ignores_blinded(talents,body,
                skill=Skill.MELEE,attack=True))

    def test_faint_sound_permission_retains_actual_pool_without_bonus_or_rng(self):
        test=TestRequest('gm:whisper',TestProfile(4,5),quality_modifiers=(
            QualityModifier('gm:noise',TestQuality.GRIM),))
        self.assertIs(prepare_exceptional_hearing_awareness(TALENTS,ConditionState(),test),test)
        for talents,conditions in (((),ConditionState()),
                (TALENTS,ConditionState().with_condition(Condition.DEAFENED))):
            with self.assertRaises(ValueError):
                prepare_exceptional_hearing_awareness(talents,conditions,test)
        with self.assertRaises(TypeError):
            exceptional_hearing_ignores_blinded(TALENTS,ConditionState(),skill='melee',attack=True)
        with self.assertRaises(TypeError):
            exceptional_hearing_available(list(TALENTS),ConditionState())

    def test_pc_preparation_keeps_help_brawn_and_non_attack_penalties(self):
        state=prepared()
        contexts=((Skill.MELEE,dict(attack=True),False),
            (Skill.MELEE,{},True),(Skill.BRAWN,dict(attack=True),True),
            (Skill.ATHLETICS,{},True),(Skill.DEFENCE,dict(oppose_attack=True),False),
            (Skill.ATHLETICS,dict(oppose_attack=True),False),
            (Skill.MELEE,dict(oppose_attack=True,incoming_attack_skill=Skill.SHOOTING),False))
        for skill,flags,blind in contexts:
            with self.subTest(skill=skill,flags=flags):
                test=_pc_test(state,'pc1','actual:test',skill,**flags)
                self.assertEqual(BLIND in tuple(q.rule_id for q in test.quality_modifiers),blind)
        for source in (prepared(talents=()),prepared(deafened=True)):
            self.assertIn(BLIND,tuple(q.rule_id for q in _pc_test(source,'pc1','actual:attack',
                Skill.MELEE,attack=True).quality_modifiers))

    def test_actual_weapon_kernel_and_unrelated_rib_grim_are_preserved(self):
        state=prepared(rib=True)
        test=_pc_test(state,'pc1','actual:attack',Skill.MELEE,attack=True)
        self.assertNotIn(BLIND,tuple(q.rule_id for q in test.quality_modifiers))
        self.assertTrue(any(q.quality is TestQuality.GRIM for q in test.quality_modifiers))
        inventory=state.participant('pc1').weapon_inventory
        use=build_weapon_use('pc1',inventory,inventory.active_item_id)
        intent=build_pc_explicit_attack_weapon_intent(state,'pc1','minion1','actual:attack',weapon_use=use)
        kernel,_=prepare_pc_weapon_kernel(state,intent,'actual:attack')
        self.assertNotIn(BLIND,tuple(q.rule_id for q in kernel.attack.attacker_test.quality_modifiers))
        self.assertEqual(state.participant('pc1').injury.active_wound_effects,
            prepared(rib=True).participant('pc1').injury.active_wound_effects)

    def test_tactical_forecast_retains_an_ordinary_blinded_npcs_penalty(self):
        from towr.domain.pc_tactical_models import select_pc_tactic,_distribution
        state=prepared()
        member=state.participant('pc1')
        state=replace(state,party=(replace(member,injury=replace(member.injury,
            conditions=member.injury.conditions.with_condition(Condition.STAGGERED))),))
        enemy=state.enemies[0]
        state=replace(state,enemies=(replace(enemy,state=replace(enemy.state,
            injury=replace(enemy.state.injury,conditions=enemy.state.injury.conditions.with_condition(
                Condition.BLINDED)))),))
        seen=[]
        def distribution(test):
            if test.id=='tactics:incoming':seen.append(test)
            return _distribution(test)
        with patch('towr.domain.pc_tactical_models._distribution',side_effect=distribution):
            select_pc_tactic(state)
        self.assertTrue(seen)
        for test in seen:self.assertIn(BLIND,tuple(q.rule_id for q in test.quality_modifiers))
