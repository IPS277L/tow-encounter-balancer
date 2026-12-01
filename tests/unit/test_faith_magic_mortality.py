"""Literal magical harm retains actual body, mortality prefix and source kind."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.helpers import SequenceRandom
from tests.unit.test_faith_morr_shared_protection import body_ledger
from tests.unit.test_faith_morr_death import released
from tests.unit.test_morr_profile_harm import defeated,later_request,Negate
from towr.domain.condition_models import Condition,ConditionApplicationRequest
from towr.domain.faith_morr_death_models import append_morr_mortality
from towr.domain.faith_morr_magic_models import (
    MorrMagicProfileWound,MorrMagicConditions,MorrMagicConditionPhase,
)
from towr.domain.injury_models import WoundNegationOption
from towr.domain.magic_models import MiscastTableEntryId
from towr.domain.minion_defeat_models import NpcDefeatDisposition as D
from towr.domain.pc_magic_miscast_plan import PcMagicTask,PcMagicTaskKind as K
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.resolution_models import StaggerImpactRequest,TargetInjuryPolicy
from towr.rules.condition_effect_resolution import resolve_condition_application
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.stagger_impact_resolution import resolve_stagger_impact


def profile_receipt(ledger,*,negated=False):
    task=PcMagicTask('magic:effect',K.RANDOM_WOUND,'hero')
    request=later_request(ledger,source=task.id+':wound',
        negations=(WoundNegationOption('RULE-TEST:ward'),) if negated else ())
    result=resolve_profile_wound(request,decisions=Negate() if negated else None)
    proof=PcMagicEffectProof(task,result,gm_disposition=None if negated else D.KILLED)
    return MorrMagicProfileWound(ledger.battle_id,proof,request,result)


class FaithMagicMortalityTests(TestCase):
    def test_environmental_wound_has_its_real_disposition_without_a_self_attacker(self):
        before=defeated();effect=profile_receipt(before)
        after=append_morr_mortality(before,effect)
        self.assertIsNone(effect.proof.decision)
        self.assertEqual(after.state,before.state)
        self.assertEqual(len(after.pending_causes),len(before.pending_causes)+1)
        self.assertFalse(after.dead)
        with self.assertRaises(ValueError):
            append_morr_mortality(before,replace(effect,battle_id='foreign'))

    def test_negated_further_harm_cannot_add_a_death_disposition(self):
        before=defeated();effect=profile_receipt(before,negated=True)
        after=append_morr_mortality(before,effect)
        self.assertEqual(effect.result.wounds_inflicted,0)
        self.assertEqual(after.state,before.state)
        self.assertEqual(after.pending_causes,before.pending_causes)
        with self.assertRaises(ValueError):
            replace(effect,proof=replace(effect.proof,gm_disposition=D.KILLED))

    def test_same_hp_does_not_authorise_a_stale_mortality_permission(self):
        before=defeated(disposition=D.DISARMED_AND_SURRENDERED)
        effect=profile_receipt(before)
        changed=append_morr_mortality(before,released(before.current_contact))
        self.assertEqual(changed.state,before.state)
        self.assertFalse(changed.dead)
        with self.assertRaisesRegex(ValueError,'complete mortality prefix'):
            append_morr_mortality(changed,effect)

    def test_actual_condition_application_preserves_health_and_rejects_replaced_result(self):
        before=body_ledger()
        task=PcMagicTask('actual:blindness',K.BLINDED,'hero',note=MiscastTableEntryId.SUNLIGHT_BLINDNESS)
        request=ConditionApplicationRequest(task.id,before.state.conditions,Condition.BLINDED,
            'RULE-MISCAST-TABLE:'+task.note.value)
        result=resolve_condition_application(request)
        effect=MorrMagicConditions('battle',task,before.state,request,result,
            MorrMagicConditionPhase.WITHOUT_WOUND)
        after=append_morr_mortality(before,effect)
        self.assertTrue(after.state.conditions.has(Condition.BLINDED))
        self.assertEqual(replace(after.state,conditions=before.state.conditions),before.state)
        self.assertEqual(after.pending_causes,before.pending_causes)
        forged=deepcopy(result)
        object.__setattr__(forged,'state',result.state.with_condition(Condition.PRONE))
        with self.assertRaises(ValueError):replace(effect,result=forged)

    def test_non_harmful_task_cannot_be_relabelled_as_a_profile_wound(self):
        effect=profile_receipt(defeated())
        task=PcMagicTask(effect.proof.task.id,K.NOTE,'hero',note=MiscastTableEntryId.SENSE_OF_LOSS)
        with self.assertRaises(ValueError):replace(effect,proof=replace(effect.proof,task=task))

    def test_death_task_cannot_borrow_a_condition_only_stagger_source(self):
        before=body_ledger();task=PcMagicTask('actual:death',K.DEATH,'hero')
        request=StaggerImpactRequest(task.id,'hero',TargetInjuryPolicy.PLAYER,before.state,False,False)
        result=resolve_stagger_impact(request,SequenceRandom(()))
        with self.assertRaises(ValueError):
            MorrMagicConditions('battle',task,before.state,request,result,MorrMagicConditionPhase.WITHOUT_WOUND)

    def test_forged_profile_health_cache_is_not_admitted_as_a_literal_result(self):
        effect=profile_receipt(defeated())
        forged=deepcopy(effect.result)
        object.__setattr__(forged.state,'wounds',0)
        with self.assertRaises(ValueError):replace(effect,result=forged,proof=replace(effect.proof,result=forged))

    def test_magic_stagger_retains_the_existing_feel_no_pain_choice(self):
        from tests.unit.test_m47_pc_flagellant_execution import scene
        from tests.unit.test_c26_magic_effects import Boundary
        from towr.domain.pc_magic_models import PcMagicPending,build_magic_effect
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        from towr.domain.pc_flagellant_policy_models import FEEL_NO_PAIN_RULE_ID
        for use_wound in (False,True):
            with self.subTest(use_wound=use_wound):
                original=initial_pc_melee_state(scene(feel=use_wound))
                target=original.enemies[0].state.actor_id
                task=PcMagicTask('actual:stagger',K.STAGGER,target)
                state=Boundary(original,original.party,original.enemies,original.round_state,
                    original.npc_magic,original.npc_champions,
                    magic_pending=PcMagicPending('pc1','prepared:casting',(task,)))
                proof=build_magic_effect(state,SequenceRandom(()))
                self.assertEqual(proof.result.state.wounds,int(use_wound))
                self.assertEqual(proof.result.state.conditions.has(Condition.STAGGERED),not use_wound)
                self.assertEqual(FEEL_NO_PAIN_RULE_ID in proof.result.applied_rule_ids,use_wound)
