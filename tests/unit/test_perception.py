"""Complete finite sight sources, actual Tests and truthful retained outcomes."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.perception_sources import perception_source
from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.talent_sources import free_talent
from towr.adapters._perception_json import (
    parse_perception,perception_document,parse_generated_perception_sources,generated_perception_sources_document,
)
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError
from towr.application.generated_perception_sources import GeneratedPerceptionSource
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_miracle_patient_models import MiraclePatientSource,MiraclePatientKind
from towr.domain.perception_models import (
    PerceptionKind,PerceptionCost,PerceptionRequest,PerceptionResult,KnownLanguage,
    validate_perception_source,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.test_models import TestRequest,TestProfile,OpposedSide
from towr.rules.test_resolution import resolve_test


KEEN=free_talent(TalentId.KEEN_EYED)


def request(*,kind=PerceptionKind.DISTANT_THREAT,test_required=True,opposed=True,conditions=None,target_conditions=None):
    source=perception_source('target',kind=kind,test_required=test_required,opposed=opposed,reveal=True)
    target_conditions=target_conditions or ConditionState()
    return PerceptionRequest('look','observer',KEEN,source.known_languages,source.opportunities[0],
        conditions or ConditionState(),target_conditions,
        TestRequest('look:actual-awareness',TestProfile(3,5)) if test_required else None,
        TestRequest('look:actual-stealth',TestProfile(2,4))
            if opposed and not target_conditions.has(Condition.DEFENCELESS) else None)


def complete(value,actor=(1,1,1),opponent=(8,8)):
    rng=ScriptedD10((*actor,*opponent))
    actual=resolve_test(value.actor_test,rng) if value.actor_test is not None else None
    opposed=resolve_test(value.opposition_test,rng) if value.opposition_test is not None else None
    result=PerceptionResult(value,actual,opposed)
    rng.assert_exhausted()
    return result


class PerceptionTests(TestCase):
    def test_all_three_visual_kinds_use_real_awareness_no_fabricated_bonus(self):
        for kind in (PerceptionKind.DISTANT_THREAT,PerceptionKind.TINY_DETAIL,PerceptionKind.FORGERY):
            value=request(kind=kind)
            result=complete(value)
            self.assertTrue(result.success)
            self.assertEqual(result.information,value.opportunity.information)
            self.assertTrue(result.revealed_target)
            self.assertEqual(result.actor_test.trace.base_dice,3)
            self.assertEqual(value.actor_test.dice_modifiers,())
            self.assertEqual(result.comparison.winner,OpposedSide.INITIATOR)

    def test_opposed_loss_tie_and_zero_zero_use_actual_final_tests(self):
        value=request()
        self.assertTrue(complete(value,(1,1,8),(1,1)).success)
        for actor,opponent in (((1,8,8),(1,1)),((8,8,8),(8,8))):
            result=complete(value,actor,opponent)
            self.assertFalse(result.success)
            self.assertIsNone(result.information)
            self.assertFalse(result.revealed_target)

    def test_test_free_lip_reading_needs_visible_lips_and_known_language_not_hearing(self):
        value=request(kind=PerceptionKind.LIP_READING,test_required=False,opposed=False,
            conditions=ConditionState(frozenset((Condition.DEAFENED,))))
        result=complete(value,(),())
        self.assertTrue(result.success)
        self.assertIsNone(result.actor_test)
        self.assertIsNone(result.consequence)
        self.assertEqual(result.information,value.opportunity.information)
        for changes in (dict(known_languages=()),dict(opportunity=replace(value.opportunity,
                visible_lips_confirmed=False)),dict(actor_conditions=ConditionState(frozenset((Condition.BLINDED,))))):
            with self.subTest(changes=changes),self.assertRaises((ValueError,TypeError)):
                replace(value,**changes)
        with self.assertRaises((ValueError,TypeError)):
            PerceptionResult(value,resolve_test(TestRequest('unasked',TestProfile(3,5)),ScriptedD10((1,1,1))))

    def test_gm_may_require_lip_reading_test_and_defenceless_target_cannot_oppose(self):
        value=request(kind=PerceptionKind.LIP_READING,target_conditions=ConditionState(frozenset((Condition.DEFENCELESS,))))
        self.assertTrue(value.opportunity.opposed)
        self.assertIsNone(value.opposition_test)
        result=complete(value,(1,8,8),())
        self.assertTrue(result.success)
        self.assertIsNone(result.comparison)

    def test_current_codec_keeps_typed_future_target_truth_language_and_windows(self):
        source=perception_source('target')
        opportunity=replace(source.opportunities[0],target_id=None,target_source=MiraclePatientSource(
            MiraclePatientKind.MIRACLE_REINFORCEMENT,True,owner_id='caster',offer_id='birth',reinforcement_id='beast'),
            round_number=2,target_wounds=1,observer_zone_id='zone:left',target_zone_id='zone:right')
        source=replace(source,opportunities=(opportunity,))
        wire=perception_document(source)
        self.assertEqual(parse_perception(wire,path='/perception',error_type=DynamicEncounterInputError),source)
        bundle=(GeneratedPerceptionSource((KEEN,),source),)
        self.assertEqual(parse_generated_perception_sources(generated_perception_sources_document(bundle),
            path='/allowed',error_type=DynamicEncounterInputError),bundle)
        self.assertIsNone(parse_perception(None,path='/perception',error_type=DynamicEncounterInputError))

    def test_no_fake_language_talent_or_numeric_source_and_malformed_wire_fails(self):
        source=perception_source('target')
        with self.assertRaises(ValueError):
            validate_perception_source((),None,source)
        with self.assertRaises(ValueError):
            GeneratedPerceptionSource((KEEN,),source,TalentOwnerFacts(initiative=4))
        with self.assertRaises(ValueError):
            replace(source,known_languages=(KnownLanguage('a','gm:a'),KnownLanguage('a','gm:b')))
        with self.assertRaises(ValueError):
            replace(source.opportunities[0],test_required=False)
        wire=perception_document(source)
        for change in (dict(information=1),dict(test_required=1),dict(round_number=True),
                dict(target_id=None),dict(opposed=1),dict(initially_hidden_from_observer_confirmed=1)):
            bad=deepcopy(wire)
            bad['opportunities'][0].update(change)
            with self.subTest(change=change),self.assertRaises(DynamicEncounterInputError):
                parse_perception(bad,path='/perception',error_type=DynamicEncounterInputError)

    def test_cold_result_rejects_replaced_dice_or_changed_retained_truth(self):
        value=request()
        result=complete(value)
        forged=deepcopy(result)
        object.__setattr__(forged.actor_test.trace,'successes',99)
        with self.assertRaises((ValueError,TypeError)):
            replace(forged)
        with self.assertRaises((ValueError,TypeError)):
            replace(result,actor_test=resolve_test(TestRequest('foreign',TestProfile(3,5)),ScriptedD10((1,1,1))))

    def test_native_source_rejects_fixed_and_future_generated_targets_without_real_stealth(self):
        from tests.support.pc_tactics_fixtures import automatic_source
        from tests.unit.test_talent_actor_source import npc
        from tests.integration.test_pc_reinforcements import reinforcement_source
        source=automatic_source(pc_count=1,enemy_count=1)
        observer=replace(source.party[0],pc=replace(source.party[0].pc,initiative=4,awareness=5),
            talents=(KEEN,),perception=perception_source('minion1'))
        with self.assertRaisesRegex(ValueError,'Stealth|stealth'):
            replace(source,party=(observer,))
        with self.assertRaisesRegex(ValueError,'Stealth|stealth'):
            replace(source,party=(observer,),enemies=(npc().participant('minion1'),))
        admitted=replace(source,party=(observer,),enemies=(replace(npc(),stealth=3).participant('minion1'),))
        self.assertEqual(admitted.enemies[0].definition.generated_components.stealth,3)
        source=reinforcement_source()
        reference=MiraclePatientSource(MiraclePatientKind.MIRACLE_REINFORCEMENT,True,
            owner_id='pc',offer_id='gm:reinforcements',reinforcement_id='ally')
        perception=perception_source('temporary')
        perception=replace(perception,opportunities=(replace(perception.opportunities[0],
            target_id=None,target_source=reference),))
        member=replace(source.party[0],pc=replace(source.party[0].pc,initiative=4,awareness=5),
            talents=(*source.party[0].talents,KEEN),perception=perception)
        with self.assertRaisesRegex(ValueError,'Stealth|stealth'):
            replace(source,party=(member,))
        context=source.battlefield.faith_context
        offer=context.miracle_offers[0]
        templates=tuple(replace(spec,npc=replace(spec.npc,stealth=3)) if spec.id=='ally' else spec
            for spec in offer.reinforcements)
        context=replace(context,miracle_offers=(replace(offer,reinforcements=templates),))
        admitted=replace(source,party=(member,),battlefield=replace(source.battlefield,faith_context=context))
        self.assertEqual(admitted.battlefield.faith_context.miracle_offers[0].reinforcements[1].npc.stealth,3)

    def test_origin_membership_requires_own_permitted_or_matching_context_source(self):
        from random import Random
        from tests.unit.test_generated_npc_talent_generation import space
        from towr.domain.talent_catalog import TalentOrigin
        ordinary=space(allowed_talents=())
        actor=ordinary.sample(Random(0))
        forged=replace(actor,talent_facts=TalentOwnerFacts(origin=TalentOrigin.HIGH_ELF))
        self.assertFalse(ordinary.contains(forged))
        explicit=replace(ordinary,allowed_origins=(TalentOrigin.HIGH_ELF,))
        self.assertTrue(explicit.contains(forged))
        source=GeneratedPerceptionSource((KEEN,),perception_source('target',opposed=False),
            TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
        contextual=space(allowed_talents=(),allowed_perception_sources=(source,))
        allowed=contextual.sample(Random(0),required_perception=source)
        self.assertTrue(contextual.contains(allowed))
        borrowed=replace(actor,talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
        self.assertFalse(contextual.contains(borrowed),'a merely permitted unused source grants no provenance')

    def test_existing_mount_source_prepares_its_own_canonical_stealth(self):
        from tests.support.pc_tactics_fixtures import automatic_source,tactical_snapshot
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.pc_companion_effect_models import companion_profile
        from towr.domain.pc_scrutiny_models import _social_test
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.test_models import Skill
        source=automatic_source(pc_count=1,enemy_count=1)
        member=replace(source.party[0],mount=CombatMount.HORSE)
        source=replace(source,party=(member,),facts=replace(source.facts,can_leave_zone=True,unmounted=False),
            battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG))
        state=tactical_snapshot(source)
        actor=state.companions[0].snapshot.state.actor_id
        source_profile=companion_profile(state,actor)
        prepared=_social_test(state,actor,'actual:mount:stealth',Skill.STEALTH,'pc1')
        self.assertEqual(prepared.profile,TestProfile(source_profile.characteristics.agility,source_profile.skills.stealth))
