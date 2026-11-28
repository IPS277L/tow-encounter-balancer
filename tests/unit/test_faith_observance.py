"""PG139: real ordered observance changes gate finite Miracle expenditure."""
from copy import deepcopy
from dataclasses import replace
import pickle
from unittest import TestCase

from tests.unit.test_faith_sources import faith_talents
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_favour_models import (
    FaithFavourSource,FaithFavourTestPurpose,faith_favour_test,ranald_falling_hazard,
)
from towr.domain.condition_models import ConditionState
from towr.domain.test_models import TestRequest,TestProfile,QualityModifier,TestQuality
from towr.domain.faith_models import MiracleUse,use_faith_miracle
from towr.domain.faith_observance_models import (
    FaithObservanceEvent,FaithObservanceKind,FaithObservanceLedger,
    observe_faith_event,spend_faith_miracle,
)
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts


def source(*,observed=True,spent=1,purchases=5,actor='devout',battle='battle',deity=DeityId.RANALD):
    return FaithFavourSource(actor,battle,faith_talents(purchases,deity=deity),
        TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),FaithBattleSource('gm:initial',observed,spent))


def event(kind=FaithObservanceKind.BREACH,*,id='breach',actor='devout',battle='battle',
        source_id='actual:attack',confirmation=None):
    return FaithObservanceEvent(id,actor,battle,kind,source_id,confirmation)


def spend(ledger,*,id='miracle',action='actual:miracle',scope='gm:offer'):
    return spend_faith_miracle(ledger,use_id=id,action_id=action,scope_id=scope,gm_scope_confirmed=True)


class FaithObservanceTests(TestCase):
    def test_effective_view_reprepares_own_glorious_after_breach_and_amends(self):
        initial=FaithObservanceLedger(source(deity=DeityId.SHALLYA))
        original=TestRequest('actual:treatment',TestProfile(3,5),quality_modifiers=(
            QualityModifier('wound:rib',TestQuality.GRIM),))
        purpose=FaithFavourTestPurpose.TREAT_INJURY_OR_ILLNESS
        prepared=faith_favour_test(initial.effective_favour_source,original,purpose,ConditionState())
        self.assertTrue(any(mod.quality is TestQuality.GLORIOUS for mod in prepared.quality_modifiers))
        suspended=observe_faith_event(initial,event())
        self.assertEqual(faith_favour_test(suspended.effective_favour_source,
            prepared,purpose,ConditionState()),original)
        restored=observe_faith_event(suspended,event(FaithObservanceKind.AMENDS,id='trial',
            source_id='actual:trial',confirmation='gm:trial'))
        self.assertEqual(faith_favour_test(restored.effective_favour_source,
            original,purpose,ConditionState()),prepared)
        self.assertEqual(restored.source,initial.source)

    def test_initial_current_facts_gate_benefits_without_changing_ownership_or_spent(self):
        for observed in (False,True):
            with self.subTest(observed=observed):
                actual=source(observed=observed)
                ledger=FaithObservanceLedger(actual)
                self.assertEqual(ledger.benefits_active,observed)
                self.assertFalse(ledger.permanently_lost)
                self.assertEqual(ledger.miracles.initial_access,actual.access)
                self.assertEqual(ledger.miracles.access.miracles_spent,1)
                self.assertEqual(ledger.miracles.access.available_miracles,2)
                self.assertEqual(ledger.source.talents,actual.talents)
                self.assertEqual(ledger.effective_favour_source,actual)

    def test_breach_immediately_disables_all_faith_and_does_not_refill_miracles(self):
        before=FaithObservanceLedger(source())
        used=spend(before)
        after=observe_faith_event(used,event())
        self.assertFalse(after.benefits_active)
        self.assertEqual(after.miracles,used.miracles)
        self.assertEqual(after.source,before.source)
        self.assertEqual(after.miracles.access.miracles_spent,2)
        self.assertEqual(ranald_falling_hazard(after.effective_favour_source,5),5)
        with self.assertRaises(ValueError):spend(after,id='illegal',action='other')
        self.assertTrue(before.benefits_active)
        self.assertEqual(before.miracles.access.miracles_spent,1)

    def test_gm_confirmed_amends_restore_benefits_but_not_the_lifetime_resource(self):
        initial=FaithObservanceLedger(source(observed=False))
        restored=observe_faith_event(initial,event(FaithObservanceKind.AMENDS,id='amends',
            source_id='actual:trial',confirmation='gm:trial-complete'))
        self.assertTrue(restored.benefits_active)
        self.assertFalse(restored.source.active)
        self.assertTrue(restored.effective_favour_source.active)
        self.assertEqual(ranald_falling_hazard(restored.effective_favour_source,5),2)
        used=spend(restored)
        self.assertEqual(used.miracles.access.miracles_spent,2)
        self.assertEqual(used.effective_favour_source.access,used.miracles.access)
        suspended=observe_faith_event(used,event())
        again=observe_faith_event(suspended,event(FaithObservanceKind.AMENDS,id='amends2',
            source_id='actual:other-trial',confirmation='gm:other-trial'))
        self.assertEqual(again.miracles.access.miracles_spent,2)
        self.assertEqual(again.source,initial.source)

    def test_repeated_breaches_do_not_invent_a_permanent_loss_threshold(self):
        ledger=FaithObservanceLedger(source())
        for index in range(8):
            ledger=observe_faith_event(ledger,event(id=f'breach:{index}',source_id=f'actual:{index}'))
        self.assertFalse(ledger.benefits_active)
        self.assertFalse(ledger.permanently_lost)
        restored=observe_faith_event(ledger,event(FaithObservanceKind.AMENDS,id='trial',
            source_id='actual:trial',confirmation='gm:trial'))
        self.assertTrue(restored.benefits_active)

    def test_permanent_loss_requires_a_gm_verdict_and_cannot_be_restored(self):
        before=spend(FaithObservanceLedger(source()))
        after=observe_faith_event(before,event(FaithObservanceKind.PERMANENT_LOSS,id='verdict',
            source_id='gm:history-judgement',confirmation='gm:loss'))
        self.assertTrue(after.permanently_lost)
        self.assertFalse(after.benefits_active)
        self.assertEqual(after.miracles,before.miracles)
        self.assertEqual(after.source.talents,before.source.talents)
        with self.assertRaises(ValueError):
            observe_faith_event(after,event(FaithObservanceKind.AMENDS,id='trial',
                source_id='actual:trial',confirmation='gm:trial'))
        with self.assertRaises(ValueError):spend(after,id='other',action='other')
        for kind in (FaithObservanceKind.AMENDS,FaithObservanceKind.PERMANENT_LOSS):
            with self.subTest(kind=kind),self.assertRaises(ValueError):event(kind)

    def test_ordered_constructor_rejects_manual_miracle_spend_during_suspension(self):
        initial=FaithObservanceLedger(source())
        used=spend(initial)
        miracle=used.entries[0]
        with self.assertRaises(ValueError):
            FaithObservanceLedger(initial.source,(event(),miracle))
        before_breach=FaithObservanceLedger(initial.source,(miracle,event()))
        self.assertEqual(before_breach.miracles.access.miracles_spent,2)
        self.assertFalse(before_breach.benefits_active)
        inactive=FaithObservanceLedger(source(observed=False))
        with self.assertRaises(ValueError):FaithObservanceLedger(inactive.source,(miracle,))
        amends=event(FaithObservanceKind.AMENDS,id='trial',source_id='actual:trial',confirmation='gm:trial')
        self.assertTrue(FaithObservanceLedger(inactive.source,(amends,miracle)).benefits_active)

    def test_duplicate_and_aliased_events_cannot_replay_an_observation(self):
        before=FaithObservanceLedger(source())
        first=observe_faith_event(before,event())
        for repeated in (event(),event(id='alias'),event(id='breach',source_id='other')):
            with self.subTest(repeated=repeated),self.assertRaises(ValueError):
                observe_faith_event(first,repeated)
        miracle=spend(before,id='breach').entries[0]
        with self.assertRaises(ValueError):FaithObservanceLedger(before.source,(miracle,event()))
        for foreign in (event(actor='foreign'),event(battle='foreign')):
            with self.assertRaises(ValueError):observe_faith_event(before,foreign)

    def test_spending_reuses_existing_finite_ledger_and_never_adds_fate(self):
        initial=FaithObservanceLedger(source())
        first=spend(initial)
        final=spend(first,id='last',action='actual:last')
        self.assertEqual(final.miracles.access.available_miracles,0)
        self.assertEqual(final.miracles.access.miracles_spent,3)
        self.assertFalse(hasattr(final,'fate'))
        with self.assertRaises(ValueError):spend(final,id='extra',action='actual:extra')
        with self.assertRaises(ValueError):spend(first,id='alias')
        self.assertEqual(pickle.loads(pickle.dumps(final)),final)
        self.assertEqual(replace(final),final)

    def test_malformed_or_cached_sources_cannot_change_the_resource_or_observance(self):
        initial=FaithObservanceLedger(source())
        for bad in ([event()],('breach',)):
            with self.subTest(bad=bad),self.assertRaises(TypeError):FaithObservanceLedger(initial.source,bad)
        with self.assertRaises(TypeError):event('breach')
        with self.assertRaises(TypeError):event(confirmation='')
        for attr,value in (('benefits_active',False),('permanently_lost',True)):
            forged=deepcopy(initial)
            object.__setattr__(forged,attr,value)
            with self.subTest(attr=attr),self.assertRaises(ValueError):observe_faith_event(forged,event())
        forged=deepcopy(initial)
        object.__setattr__(forged.source.access,'miracles_spent',0)
        with self.assertRaises(ValueError):FaithObservanceLedger(forged.source)
        foreign=use_faith_miracle(initial.miracles,use_id='foreign',battle_id='another',
            action_id='actual',scope_id='offer',gm_scope_confirmed=True).uses[-1]
        with self.assertRaises(ValueError):FaithObservanceLedger(initial.source,(foreign,))
        wrong_source=replace(initial.source,faith=replace(initial.source.faith,miracles_spent=0))
        forged_use=MiracleUse('forged','devout','battle','actual','offer',True,wrong_source.access)
        with self.assertRaises(ValueError):FaithObservanceLedger(initial.source,(forged_use,))
