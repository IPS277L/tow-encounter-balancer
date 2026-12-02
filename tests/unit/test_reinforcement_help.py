"""Real paid bodies and explicit ordinary Help/clock component owners.

Only the paid birth is a native frame. Prepared own turns do not assert a
complete later battle history, and do not insert future actors in a roster.
"""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.integration.test_pc_morr_combat import Constant
from tests.unit.test_companion_attack_wrappers import PreparedAttackView
from tests.unit.test_faith_miracle_reinforcements import authored
from tests.unit.test_talent_actor_source import npc
from towr.domain.attack_models import DamageProfile,ConditionImpactSpec
from towr.domain.condition_models import Condition
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.faith_miracle_reinforcement_models import MiracleArrival
from towr.domain.faith_scene_models import FaithCreatureFact
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_help_models import (
    help_side_order,help_recipient_attack,help_recipient_protection,build_pc_test_help,
    eligible_pc_help_beneficiary,_help_opponent_order,
)
from towr.domain.pc_melee_models import PcHelpPolicy,PcHelpTarget
from towr.domain.pc_melee_result_models import (
    PcHelpProof,PcMeleeStep,prepare_pc_melee_state,pc_melee_round_participants,
)
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_npc_help_models import pc_npc_help_beneficiary,build_pc_npc_attack_help
from towr.domain.pc_npc_normal_help_models import (
    npc_help_test,npc_help_weapon_use,npc_normal_help_choice,build_npc_normal_help_action,_available,
)
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import InlineProfile,Skill
from towr.domain.weapon_impact_preparation import UNARMED_IMPACT_RULE_ID
from towr.domain.turn_models import (
    ActionSlotGrant,CombatActionDeclaration,CombatActionKind,CombatActionSlotRequest,
    CombatRoundState,CombatTurnStartRequest,CombatSide,
)
from towr.rules.help_resolution import execute_help_action
from towr.rules.turn_resolution import reserve_combat_action_slot,start_combat_turn


def help_description():
    source=reinforcement_source()
    weak=replace(npc(),weapon_skill=1,strength=1,melee=6)
    helper=weak.participant('initial-helper',side=CombatSide.PLAYERS_AND_ALLIES)
    enemy=replace(npc(),toughness=6,strength=3).participant('minion1')
    context=source.battlefield.faith_context
    source=replace(source,party=(replace(source.party[0],pc=replace(source.party[0].pc,toughness=20)),),
        enemies=(enemy,),npc_allies=(helper,),enemy_target_priority=('pc','initial-helper'),
        npc_defeat_decisions=(MinionDefeatDecision('initial-helper','minion1',NpcDefeatDisposition.KNOCKED_OUT,True),
            MinionDefeatDecision('minion1','initial-helper',NpcDefeatDisposition.KNOCKED_OUT,True)),
        player_side_activation_order=('pc','initial-helper'),facts=replace(source.facts,all_opponents_close=False),
        battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.MEDIUM,
            faith_context=replace(context,creatures=(*context.creatures,FaithCreatureFact('initial-helper',False)))))
    initial=prepare_pc_melee_state(source)
    first=initial.battlefield.spatial.placement_for('pc').zone_id
    hostile=initial.battlefield.spatial.placement_for('minion1').zone_id
    context=source.battlefield.faith_context;offer=context.miracle_offers[0];template=offer.reinforcements[0]
    full=authored()
    push=NpcAttackProfile('push','full:weak:push',Skill.BRAWN,InlineProfile(1,1),None,
        RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,None,
        condition_impact=ConditionImpactSpec(Condition.STAGGERED,UNARMED_IMPACT_RULE_ID))
    full=replace(full,gm_confirmation_id=context.gm_confirmation_id,
        characteristics=replace(full.characteristics,weapon_skill=1,strength=1),skills=replace(full.skills,melee=8,brawn=1),
        definition=replace(full.definition,id='full:weak',source_rule_id='full:weak',
            attacks=(push,replace(full.definition.attacks[0],test_profile=InlineProfile(1,8),damage=DamageProfile(1)))))
    strong=authored()
    strong=replace(strong,gm_confirmation_id=context.gm_confirmation_id,
        definition=replace(strong.definition,id='full:strong',source_rule_id='full:strong',
            attacks=(replace(strong.definition.attacks[0],damage=DamageProfile(7)),)))
    specs=(replace(template,id='wolf',arrival=MiracleArrival(hostile,('minion1',),())),
        replace(template,id='full-helper',npc=full,arrival=MiracleArrival(first,('pc',),())),
        replace(template,id='generated-helper',npc=weak,arrival=MiracleArrival(first,('pc',),())),
        replace(template,id='full-recipient',npc=strong,arrival=MiracleArrival(first,('pc',),())))
    return replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,
        miracle_offers=(replace(offer,reinforcements=specs),))))


def own_turn(state,actor,round_number=2):
    rows=state.round_state.participants if round_number==1 else pc_melee_round_participants(state)
    own=tuple(row.entity_id for row in rows if row.side is CombatSide.PLAYERS_AND_ALLIES)
    clock=CombatRoundState(round_number,rows,completed_turn_entity_ids=own[:own.index(actor)])
    clock=start_combat_turn(CombatTurnStartRequest('component:help:start:'+actor,clock,actor)).state
    clock=reserve_combat_action_slot(CombatActionSlotRequest('component:help:reserve:'+actor,clock,actor,
        CombatActionDeclaration(CombatActionKind.HELP),ActionSlotGrant.STANDARD)).state
    values={name:getattr(state,name) for name in state.__dataclass_fields__}
    values.update(round_state=clock,battlefield=replace(state.battlefield,
        spatial=replace(state.battlefield.spatial,round_number=round_number)))
    return PreparedAttackView(_base=state,**values)


class ReinforcementHelpTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before=prepare_pc_melee_state(help_description())
        cls.birth=build_pc_miracle(cls.before,'pc','gm:reinforcements')
        cls.state=PcMeleeStep(cls.before,cls.birth).state
        cls.wolf,cls.full,cls.generated,cls.recipient=(row.source.actor_id for row in cls.state.reinforcements)

    def test_actual_side_order_keeps_invocation_order_and_does_not_grant_an_early_turn(self):
        self.assertEqual(help_side_order(self.state,self.full),
            ('pc',self.wolf,self.full,self.generated,self.recipient,'initial-helper'))
        for actor in (self.full,self.generated):
            self.assertTrue(_available(self.state,actor))
            self.assertIsNone(npc_normal_help_choice(self.state,actor))
            self.assertIsNone(help_recipient_attack(self.state,actor))
        self.assertFalse(_available(self.state,'unknown'))
        self.assertEqual(_help_opponent_order(self.state,self.wolf),('minion1',))
        self.assertEqual(self.state.round_state.participants,self.before.round_state.participants)

    def test_full_and_generated_tests_keep_own_characteristics_skills_and_natural_source(self):
        view=own_turn(self.state,self.full)
        test=npc_help_test(view,self.full,'component:full-help',Skill.MELEE)
        self.assertEqual((test.profile.base_dice,test.profile.threshold),(1,8))
        self.assertIsNone(npc_help_weapon_use(view,self.full,Skill.MELEE))
        self.assertIsNone(view.enemy(self.full).definition.generated_components)
        test=npc_help_test(view,self.generated,'component:generated-help',Skill.ATHLETICS)
        self.assertEqual((test.profile.base_dice,test.profile.threshold),(3,4))
        policy=PcHelpPolicy(self.recipient,PcHelpTarget.ATTACK,Skill.MELEE)
        self.assertEqual(eligible_pc_help_beneficiary(view,policy,'pc'),self.recipient)
        with self.assertRaises((TypeError,ValueError)):npc_help_test(view,'unknown','component:unknown',Skill.MELEE)

    def test_each_arrived_helper_rolls_real_help_and_binds_the_actual_intended_test(self):
        for actor in (self.full,self.generated):
            with self.subTest(actor=actor):
                view=own_turn(self.state,actor)
                choice=npc_normal_help_choice(view)
                self.assertIsNotNone(choice)
                request=build_npc_normal_help_action(view)
                result=execute_help_action(request,Constant(1))
                proof=PcHelpProof(request,result,None,weapon_use=npc_help_weapon_use(view,actor,request.help_skill),
                    beneficiary_weapon_item_id=choice.beneficiary_weapon_item_id)
                self.assertEqual(request.actor_id,actor)
                self.assertGreater(result.bonus.bonus_dice,0)
                self.assertIsNone(proof.fate_decline)
                self.assertIsNone(proof.glorious)
                view.history=(*view.history,proof)
                if choice.policy.target is PcHelpTarget.ATTACK:
                    test=npc_help_test(view,request.beneficiary_id,request.beneficiary_test_id,request.beneficiary_skill)
                else:
                    _,test=help_recipient_protection(view,request.beneficiary_id,'minion1',request.beneficiary_test_id)
                updated,applications=build_pc_test_help(view,request.beneficiary_id,request.beneficiary_skill,test)
                self.assertEqual(len(applications),1)
                self.assertEqual(applications[0].source_request.help,result)
                self.assertNotEqual(updated,test)
                unrelated=replace(test,id=test.id+':unrelated')
                self.assertEqual(build_pc_test_help(view,request.beneficiary_id,request.beneficiary_skill,unrelated),(unrelated,()))

    def test_existing_helper_can_protect_an_offclock_new_body_without_giving_it_a_turn(self):
        view=own_turn(self.state,'initial-helper',1)
        choice=npc_normal_help_choice(view)
        self.assertIsNotNone(choice)
        self.assertIs(choice.policy.target,PcHelpTarget.FIRST_INCOMING_PROTECTION)
        self.assertEqual(choice.policy.beneficiary_id,self.wolf)
        request=build_npc_normal_help_action(view)
        self.assertEqual(request.beneficiary_snapshot,view.enemy(self.wolf))
        participants=view.round_state.participants
        self.assertNotIn(self.wolf,tuple(row.entity_id for row in participants))
        result=execute_help_action(request,Constant(1))
        self.assertEqual(result.round_state.participants,participants)
        self.assertIsNone(help_recipient_attack(view,self.wolf))
        with self.assertRaises((TypeError,ValueError)):
            replace(request,beneficiary_snapshot=view.enemy(self.full))

    def test_no_named_free_help_or_new_wolf_tactic_is_inferred_from_an_arrival(self):
        view=own_turn(self.state,self.full)
        test=npc_help_test(view,self.full,'component:ordinary',Skill.MELEE)
        self.assertIsNone(pc_npc_help_beneficiary(view))
        self.assertEqual(build_pc_npc_attack_help(view,self.full,test),(test,()))
        self.assertIsNone(npc_normal_help_choice(own_turn(self.state,self.wolf)))

