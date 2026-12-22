"""Innate NPC Help gets its paid action and actual intended Attack Test."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.support.magic_weapon_battles import magic_battle, run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.automatic_help_models import AutomaticHelpEffectKind
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.npc_support_models import AutomaticHelpAbility, NobleServiceLink, NpcSupportSource
from towr.domain.pc_melee_result_models import PcAttackProof, PcHelpProof, PcNpcHelpProof, pc_melee_proof_event
from towr.domain.pc_npc_help_models import (
    PcNpcHelpPolicy, pc_npc_automatic_help_rule, pc_npc_help_beneficiary, pc_npc_help_supports_skill,
)
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionKind, CombatSide
from towr.engine.pc_melee_runner import complete_pc_melee_step


def support_battle(ability):
    # Against a strong defender the weaker NPC gains more by helping than
    # attacking. Leave the choice to the real controller.
    source = magic_battle('sword', count=2, pc_ws=7)
    a,b = source.enemies
    weak=replace(a.definition.generated_components,weapon_skill=1,melee=2,strength=1,
        support=NpcSupportSource('gm:mob',ability))
    strong=replace(b.definition.generated_components,weapon_skill=5,melee=5,strength=10)
    return replace(source,enemies=(weak.participant(a.state.actor_id),strong.participant(b.state.actor_id)))


def steps(result,kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


class AutomaticSupportNativeTests(PcPreparedAssertions, TestCase):
    def test_all_automatic_help_abilities_use_real_paid_help_and_modifier(self):
        for ability in AutomaticHelpAbility:
            with self.subTest(ability=ability):
                source=support_battle(ability)
                helper,beneficiary=source.enemy_activation_order
                result=run_native(self,source,Constant(10))
                step,=steps(result,PcNpcHelpProof)
                proof=pc_melee_proof_event(step.proof)
                self.assertEqual((proof.request.actor_id,proof.request.beneficiary_id),(helper,beneficiary))
                self.assertEqual(proof.request.source_rule_id,pc_npc_automatic_help_rule(source.enemy(helper).definition))
                self.assertEqual(proof.request.effect_kind,ability.effect)
                self.assertIs(proof.request.beneficiary_skill,Skill.MELEE)
                self.assertIs(step.state.round_state.active_turn.action_slots[0].declaration.kind,CombatActionKind.HELP)
                self.assertFalse(any(pc_melee_proof_event(row.proof).request.actor_id==helper for row in steps(result,PcAttackProof)))
                attack,=(pc_melee_proof_event(row.proof) for row in steps(result,PcAttackProof)
                    if pc_melee_proof_event(row.proof).request.actor_id==beneficiary)
                application,=attack.npc_help_applications
                self.assertEqual(application.source_request.help,proof.execution)
                trace=attack.execution.resolution.attack.attacker_test.trace
                if ability.effect is AutomaticHelpEffectKind.FREE_SUCCESS:
                    self.assertEqual(trace.success_delta,1)
                    self.assertEqual(trace.cap_bypassing_dice,0)
                else:
                    self.assertEqual(trace.success_delta,0)
                    self.assertEqual(trace.cap_bypassing_dice,1)
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(step.state,proof)
        self.assert_same(support_battle(AutomaticHelpAbility.HORDE),factory=lambda _:Constant(10))

    def test_skill_scope_keeps_attack_abilities_distinct(self):
        for ability in AutomaticHelpAbility:
            definition=support_battle(ability).enemies[0].definition
            self.assertTrue(pc_npc_help_supports_skill(definition,Skill.MELEE))
            broad=ability in (AutomaticHelpAbility.STRENGTH_IN_NUMBERS,AutomaticHelpAbility.HORDE)
            for skill in (Skill.SHOOTING,Skill.THROWING,Skill.BRAWN):
                self.assertEqual(pc_npc_help_supports_skill(definition,skill),broad)
            self.assertFalse(pc_npc_help_supports_skill(definition,Skill.DEFENCE))

    def test_actual_allied_helper_can_support_pc_attack(self):
        source=magic_battle('sword',npc_toughness=20,pc_strength=10,pc_ws=5)
        enemy=source.enemies[0]
        actor=enemy.state.actor_id
        ally=replace(enemy.definition.generated_components,weapon_skill=1,melee=2,strength=1,
            support=NpcSupportSource('gm:mob',AutomaticHelpAbility.POWER_OF_THE_WAAAGH))
        source=replace(source,npc_allies=(ally.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            enemy_target_priority=('pc','ally'),player_side_activation_order=('ally','pc'),
            npc_defeat_decisions=(MinionDefeatDecision('ally',actor,NpcDefeatDisposition.KNOCKED_OUT,True),
                MinionDefeatDecision(actor,'ally',NpcDefeatDisposition.KNOCKED_OUT,True)),
            npc_help_policies=(PcNpcHelpPolicy('ally','pc'),))
        result=run_native(self,source,Constant(10))
        step,=steps(result,PcNpcHelpProof)
        proof=pc_melee_proof_event(step.proof)
        self.assertEqual(proof.request.actor_id,'ally')
        attack,=(pc_melee_proof_event(row.proof) for row in steps(result,PcAttackProof)
            if pc_melee_proof_event(row.proof).request.actor_id=='pc')
        self.assertEqual(attack.npc_help_applications[0].source_request.help,proof.execution)
        self.assertEqual(attack.execution.resolution.attack.attacker_test.trace.success_delta,1)

    def test_militia_respects_actual_medium_range(self):
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_battlefield_models import with_actor_placement
        source=support_battle(AutomaticHelpAbility.STRENGTH_IN_NUMBERS)
        result=run_native(self,source,Constant(10))
        step,=steps(result,PcNpcHelpProof)
        actor=source.enemy_activation_order[0]
        declaration=pc_melee_proof_event(step.proof)
        self.assertEqual(declaration.request.actor_id,actor)
        for distance in (1,2):
            moved=with_actor_placement(step.source.battlefield,actor,f'{source.facts.zone_id}:zone:{distance}')
            field=MorrPhysicalView(step.source,{'battlefield':moved})
            self.assertEqual(pc_npc_help_beneficiary(field),declaration.request.beneficiary_id if distance==1 else None)


class NobleServiceNativeTests(PcPreparedAssertions, TestCase):
    def test_paid_ordinary_help_rolls_noble_service_dice_only_for_linked_knight(self):
        from towr.domain.pc_noble_service_models import NOBLE_SERVICE_RULE_ID
        from towr.domain.pc_npc_normal_help_models import npc_help_test
        from towr.domain.condition_models import Condition
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        source=support_battle(AutomaticHelpAbility.HORDE)
        a,b=source.enemies
        helper,knight=source.enemy_activation_order
        squire=replace(a.definition.generated_components,support=NpcSupportSource('gm:squire',noble_service=True))
        # Ordinary Help needs room below the knight's dice cap.
        master=replace(b.definition.generated_components,weapon_skill=3,melee=6)
        link=NobleServiceLink(helper,knight,'gm:service')
        source=replace(source,enemies=(squire.participant(helper),master.participant(knight)),
            battlefield=replace(source.battlefield,noble_service_links=(link,)))
        result=run_native(self,source,Constant(10))
        step,=steps(result,PcHelpProof)
        proof=pc_melee_proof_event(step.proof)
        self.assertEqual((proof.request.actor_id,proof.request.beneficiary_id),(helper,knight))
        self.assertEqual(tuple(mod.amount for mod in proof.request.help_test.dice_modifiers
            if mod.rule_id==NOBLE_SERVICE_RULE_ID),(2,))
        wrong=npc_help_test(step.source,helper,'help:unlinked',Skill.MELEE,focus_actor_id='pc')
        self.assertFalse(any(mod.rule_id==NOBLE_SERVICE_RULE_ID for mod in wrong.dice_modifiers))
        snapshot=step.source.enemy(helper)
        drained=replace(snapshot,state=replace(snapshot.state,injury=replace(snapshot.state.injury,
            conditions=snapshot.state.injury.conditions.with_condition(Condition.DRAINED))))
        view=MorrPhysicalView(step.source,{'enemies':tuple(drained if row.state.actor_id==helper else row
            for row in step.source.enemies)})
        suppressed=npc_help_test(view,helper,'help:drained',Skill.MELEE,focus_actor_id=knight)
        self.assertFalse(any(mod.rule_id==NOBLE_SERVICE_RULE_ID for mod in suppressed.dice_modifiers))
        self.assertFalse(steps(result,PcNpcHelpProof))
        self.assert_same(source,factory=lambda _:Constant(10))

    def test_noble_service_modifies_actual_special_music_help_test(self):
        from tests.integration.test_action_help_native import field,round_trip,first_step,help_for
        from tests.integration.test_musician_native import npc_music_scenario
        from tests.integration.test_pc_mounted_battlefield import Ones
        from tests.unit.test_talent_actor_source import npc
        from towr.domain.pc_action_help_models import AssistedAction,PcActionHelp
        from towr.domain.pc_musician_effect_models import PcMusicianActionProof
        from towr.domain.pc_noble_service_models import NOBLE_SERVICE_RULE_ID
        source=npc_music_scenario()
        musician,helper,*others=source.enemies
        helper_id=helper.state.actor_id
        actor=musician.state.actor_id
        helper=replace(npc(),reason=3,recall=5,support=NpcSupportSource('gm:squire',noble_service=True)).participant(helper_id)
        row=PcActionHelp(helper_id,actor,1,Skill.RECALL,AssistedAction.MUSIC,'gm:chorus')
        link=NobleServiceLink(helper_id,actor,'gm:service')
        source=round_trip(replace(source,enemies=(musician,helper,*others),
            enemy_activation_order=(helper_id,actor,*[other.state.actor_id for other in others]),
            battlefield=replace(field(),action_help=(row,),ambushing_side=CombatSide.OPPOSITION,
                noble_service_links=(link,)),facts=replace(source.facts,can_leave_zone=True,no_ambush=False)))
        step=first_step(source,PcMusicianActionProof,rng=Ones())
        proof=help_for(step,helper_id)
        self.assertIs(proof.request.help_skill,Skill.RECALL)
        self.assertEqual(proof.request.beneficiary_id,actor)
        self.assertEqual(proof.execution.bonus.bonus_dice,5)
        self.assertEqual(tuple(mod.amount for mod in proof.request.help_test.dice_modifiers
            if mod.rule_id==NOBLE_SERVICE_RULE_ID),(2,))
