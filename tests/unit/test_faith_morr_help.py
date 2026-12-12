"""One actual post-Test Allies in Arms removal keeps the protected body."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.unit.test_talent_allies_in_arms_sources import execution,application,STAGGERED
from tests.unit.test_faith_morr_death import protection
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState
from towr.domain.faith_morr_help_models import MorrAlliesInArms
from towr.domain.faith_morr_death_models import append_morr_mortality


class MorrHelpTests(TestCase):
    def test_completed_help_removes_only_actual_stagger_from_both_helper_and_recipient_bodies_once(self):
        for target in ('helper','ally'):
            for kind in (CharacterInjuryState,ProfileInjuryState):
                previous=STAGGERED.with_condition(Condition.DRAINED)
                result=execution(conditions=previous)
                applied=application(result,target=target,previous=previous)
                body=kind(conditions=previous) if kind is CharacterInjuryState else kind(0,2,conditions=previous)
                initial=protection(body,target_id=target)
                receipt=MorrAlliesInArms(applied,body)
                after=append_morr_mortality(initial,receipt)
                self.assertEqual(after.state,replace(body,conditions=ConditionState(frozenset((Condition.DRAINED,)))))
                self.assertEqual(after.pending_causes,initial.pending_causes)
                self.assertEqual(after.daily_wounds,initial.daily_wounds)
                self.assertTrue(after.current_contact.active)
                with self.assertRaises(ValueError):append_morr_mortality(after,receipt)

    def test_post_test_critical_is_preserved_and_stale_or_other_body_conditions_are_rejected(self):
        applied=application(execution())
        before=CharacterInjuryState(conditions=STAGGERED.with_condition(Condition.CRITICALLY_INJURED))
        receipt=MorrAlliesInArms(applied,before)
        self.assertTrue(receipt.state.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertFalse(receipt.state.conditions.has(Condition.STAGGERED))
        for conditions in (ConditionState(),STAGGERED.with_condition(Condition.BROKEN)):
            with self.assertRaises(ValueError):MorrAlliesInArms(applied,replace(before,conditions=conditions))
        bad=deepcopy(applied)
        object.__setattr__(bad.execution.help_test_result.trace,'successes',True)
        with self.assertRaises((ValueError,TypeError)):MorrAlliesInArms(bad,before)
        initial=protection(before,target_id='other')
        with self.assertRaises(ValueError):append_morr_mortality(initial,receipt)

    def test_help_preparation_requires_actual_consciousness_and_its_connected_skill_before_rng(self):
        from tests.integration.test_pc_initial_morr_prayer import source
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_morr_combat_models import validate_morr_help_preparation
        from towr.domain.test_models import Skill
        awake=prepare_pc_melee_state(source())
        validate_morr_help_preparation(awake,'pc',Skill.MELEE)
        with self.assertRaisesRegex(ValueError,'connected committed Melee'):
            validate_morr_help_preparation(awake,'pc',Skill.LEADERSHIP)
        with self.assertRaisesRegex(ValueError,'current consciousness'):
            validate_morr_help_preparation(prepare_pc_melee_state(source(conscious=False)),'pc',Skill.MELEE)

    def test_prepared_npc_character_help_pays_actual_nonrecover_injury_after_its_rolled_test(self):
        """An isolated reducer boundary, not a fabricated complete journal."""
        from tests.unit.test_allies_in_arms_npc_execution import npc_source
        from tests.unit.test_faith_morr_recover_prices import wounded
        from tests.helpers import SequenceRandom
        from towr.domain.pc_melee_result_models import initial_pc_melee_state,PcHelpProof
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        from towr.domain.pc_npc_normal_help_models import build_npc_normal_help_action,npc_help_weapon_use
        from towr.domain.pc_allies_in_arms_models import build_allies_in_arms_application
        from towr.domain._pc_help_projection import project_pc_help_step
        from towr.domain.resolution_models import TargetInjuryPolicy
        from towr.domain.turn_models import CombatTurnStartRequest,CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant
        from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot
        from towr.rules.help_resolution import execute_help_action
        described=npc_source()
        helper=replace(described.enemies[0].definition.generated_components,
            injury_policy=TargetInjuryPolicy.CHAMPION,endurance=4)
        described=replace(described,enemies=(helper.participant('minion1'),described.enemies[1]))
        initial=initial_pc_melee_state(described)
        # A prepared upcoming NPC turn with the real resolved W14 body. The
        # isolation deliberately makes no claim to a complete native history.
        injury=wounded(14).state
        injury=replace(injury,conditions=injury.conditions.with_condition(Condition.STAGGERED))
        changed=replace(initial.enemy('minion1'),state=replace(initial.enemy('minion1').state,injury=injury))
        clock=replace(initial.round_state,completed_turn_entity_ids=('pc',))
        clock=start_combat_turn(CombatTurnStartRequest('prepared:helper-turn',clock,'minion1')).state
        clock=reserve_combat_action_slot(CombatActionSlotRequest('prepared:help-reserve',clock,'minion1',
            CombatActionDeclaration(CombatActionKind.HELP),ActionSlotGrant.STANDARD)).state
        query=MorrPhysicalView(initial,dict(enemies=(changed,initial.enemies[1]),round_state=clock))
        request=build_npc_normal_help_action(query)
        result=execute_help_action(request,SequenceRandom([10]*20))
        use=npc_help_weapon_use(query,'minion1',request.help_skill)
        proof=PcHelpProof(request,result,None,weapon_use=use,
            beneficiary_weapon_item_id=initial.enemies[1].state.weapon_inventory.active_item_id,
            allies_in_arms=build_allies_in_arms_application(query,result))
        changes=project_pc_help_step(query,proof,lambda **updates:updates)
        after=next(row.state.injury for row in changes['enemies'] if row.state.actor_id=='minion1')
        self.assertTrue(after.conditions.has(Condition.CRITICALLY_INJURED))
        self.assertFalse(after.conditions.has(Condition.STAGGERED))
        self.assertEqual(after.wounds,injury.wounds)
        self.assertTrue(changes['round_state'].active_turn.action_slots[0].executed)
        self.assertIsNone(proof.glorious)
