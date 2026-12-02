"""Wave interception boundaries over real paid banks and explicit rule inputs.

The repeated-Stagger inputs are component preparations. Mocked wave selectors
exercise dispatch only; these tests never admit a fabricated native wave.
"""
from contextlib import ExitStack
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tests.helpers import SequenceRandom
from tests.unit.test_pc_martyr_prayer import preparation
from tests.unit.test_wound_interception import NoRandom
from towr.domain.condition_models import Condition,ConditionState,StaggerChoice
from towr.domain.injury_models import CharacterInjuryState,FixedWoundSelection,WoundEntryId,WoundNegationOption
from towr.domain.pc_martyr_models import pc_martyr_decisions
from towr.domain.pc_martyr_prayer_models import prepare_pc_martyr
from towr.domain.pc_melee_result_models import PcMeleeStep
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.pc_warped_form_models import WarpedFormDecisions,canonical_warped_form_impact
from towr.domain.resolution_models import StaggerImpactRequest,TargetInjuryPolicy
from towr.domain.talent_lady_negation_models import LADY_NEGATION_RULE_ID
from towr.domain.wound_interception_models import DeferredCharacterWound
from towr.rules.stagger_impact_resolution import resolve_stagger_impact


def repeated():
    body=CharacterInjuryState(conditions=ConditionState(frozenset((Condition.STAGGERED,))))
    return StaggerImpactRequest('component:wave:pc','pc',TargetInjuryPolicy.PLAYER,body,True,False)


class MartyrWaveTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before,action=preparation(target='pc')
        cls.paid=PcMeleeStep(cls.before,PcPrayerEffectProof(action,prepare_pc_martyr(cls.before,action))).state

    def deferred(self,request):
        return resolve_stagger_impact(request,NoRandom(),
            decisions=pc_martyr_decisions(self.paid,WarpedFormDecisions()))

    def test_wave_replays_one_unrolled_obligation_and_preserves_original_body(self):
        request=repeated();result=self.deferred(request)
        canonical=canonical_warped_form_impact(request,result,state=self.paid)
        self.assertEqual(canonical,result)
        self.assertIs(type(canonical.deferred_character_wound),DeferredCharacterWound)
        self.assertEqual(canonical.follow_ups,(canonical.deferred_character_wound,))
        self.assertEqual(canonical.state,request.target_state)
        self.assertIsNone(canonical.character_wound)
        self.assertIsNone(canonical.pending_character_wound)
        self.assertEqual(canonical.stagger.selected_choice,StaggerChoice.SUFFER_WOUND)
        self.assertEqual(canonical_warped_form_impact(request,result),result)

    def test_native_paid_bank_requires_deferral_and_rejects_an_injected_marker(self):
        request=repeated();deferred=self.deferred(request)
        eager=resolve_stagger_impact(request,SequenceRandom((1,)),decisions=WarpedFormDecisions())
        with self.assertRaisesRegex(ValueError,'active paid Martyr'):
            canonical_warped_form_impact(request,eager,state=self.paid)
        with self.assertRaisesRegex(ValueError,'active paid Martyr'):
            canonical_warped_form_impact(request,deferred,state=self.before)
        self.assertEqual(canonical_warped_form_impact(request,eager,state=self.before),eager)
        marker=deferred.deferred_character_wound
        changed=replace(marker,source_request=replace(marker.source_request,target_id='other'))
        with self.assertRaises(ValueError):
            canonical_warped_form_impact(request,replace(deferred,deferred_character_wound=changed,follow_ups=(changed,)))

    def test_wave_tactic_and_own_lady_negation_are_preserved(self):
        request=replace(repeated(),wound_negation_options=(WoundNegationOption(LADY_NEGATION_RULE_ID+':2:pc'),))
        result=resolve_stagger_impact(request,SequenceRandom((1,)),decisions=WarpedFormDecisions())
        self.assertEqual(canonical_warped_form_impact(request,result,state=self.before),result)
        self.assertEqual(result.character_wound.negated_by_rule_id,LADY_NEGATION_RULE_ID+':2:pc')
        class GiveGround:
            def choose_repeated_stagger(self,**_):return StaggerChoice.GIVE_GROUND
        retreat=resolve_stagger_impact(repeated(),NoRandom(),decisions=GiveGround())
        with self.assertRaises(ValueError):
            canonical_warped_form_impact(repeated(),retreat)

    def test_fixed_wound_and_first_stagger_do_not_create_a_transfer(self):
        request=repeated()
        fixed=replace(request,target_state=replace(request.target_state,
            conditions=request.target_state.conditions.with_condition(Condition.PRONE)),
            fixed_character_wound=FixedWoundSelection(WoundEntryId.DECAPITATION,27,
                'RULE-MAGIC-ITEM-003:headsman-prone-execution'))
        result=resolve_stagger_impact(fixed,NoRandom(),decisions=pc_martyr_decisions(self.paid,WarpedFormDecisions()))
        self.assertIsNone(result.deferred_character_wound)
        self.assertEqual(canonical_warped_form_impact(fixed,result,state=self.paid),result)
        first=replace(repeated(),target_state=CharacterInjuryState())
        result=self.deferred(first)
        self.assertIsNone(result.deferred_character_wound)
        self.assertEqual(canonical_warped_form_impact(first,result,state=self.paid),result)

    def test_all_three_engine_wave_producers_wrap_the_actual_bank_before_rng(self):
        from towr.engine.pc_wave_execution import resolve_pc_wave_step
        import towr.engine.pc_wave_execution as wave
        import towr.domain.pc_cleaving_blow_models as cleaving
        from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof
        from towr.domain.pc_blunderbuss_models import PcBlunderbussTargetProof
        from towr.domain.pc_cleaving_blow_models import PcCleavingTargetProof
        source=SimpleNamespace(request=SimpleNamespace(kernel_request=SimpleNamespace(id='component:shot')),
            wave_id='component:cleave',activation_id='component:warp')
        for selected,kind in (('blunderbuss',PcBlunderbussTargetProof),('cleaving',PcCleavingTargetProof),
                ('warped',PcWarpedFormTargetProof)):
            with self.subTest(selected=selected),ExitStack() as patches:
                patches.enter_context(patch.object(wave,'current_pc_blunderbuss_wave',return_value=source if selected=='blunderbuss' else None))
                patches.enter_context(patch.object(wave,'next_pc_blunderbuss_target',return_value=repeated()))
                patches.enter_context(patch.object(cleaving,'expected_cleaving_start',return_value=None))
                patches.enter_context(patch.object(cleaving,'current_cleaving_wave',return_value=source if selected=='cleaving' else None))
                patches.enter_context(patch.object(cleaving,'next_cleaving_target',return_value=repeated()))
                patches.enter_context(patch.object(wave,'expected_pc_npc_distraction_expiry',return_value=None))
                patches.enter_context(patch.object(wave,'expected_pc_warped_form_activation',return_value=None))
                patches.enter_context(patch.object(wave,'current_warped_form',return_value=source if selected=='warped' else None))
                patches.enter_context(patch.object(wave,'next_warped_form_target',return_value=repeated()))
                proof=resolve_pc_wave_step(self.paid,NoRandom(),object())
                self.assertIs(type(proof),kind)
                self.assertIs(type(proof.result.deferred_character_wound),DeferredCharacterWound)
