"""Present Faith facts never replace acquisition facts or lifetime expenditure."""
from copy import deepcopy
from dataclasses import FrozenInstanceError,replace
import json
import pickle
from unittest import TestCase

from tests.unit.test_faith_sources import faith_talents
from towr.adapters._faith_json import parse_faith_battle_source,faith_battle_source_document
from towr.domain.faith_battle_source_models import FaithBattleSource,validate_faith_battle_source
from towr.domain.talent_catalog import TalentId,TalentOrigin
from towr.domain.talent_models import (
    AcquiredTalent,DeityChoice,DeityId,TalentAcquisition,TalentAcquisitionPhase,
    TalentFunding,TalentOwnerFacts,
)


FACTS=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN)


def free_faith():
    return (AcquiredTalent(TalentId.FAITH,(TalentAcquisition(
        TalentAcquisitionPhase.CREATION,TalentFunding.FREE,DeityChoice(DeityId.MYRMIDIA)),)),)


class FaithBattleSourceTests(TestCase):
    def test_complete_paid_source_derives_deity_and_access_without_duplicate_rank(self):
        acquired=faith_talents(4,deity=DeityId.SIGMAR)
        source=FaithBattleSource('gm:observance:1',True,1)
        access=validate_faith_battle_source(acquired,source,owner_facts=FACTS)
        self.assertEqual(access.talents,acquired)
        self.assertIs(access.deity,DeityId.SIGMAR)
        self.assertTrue(access.has_favour)
        self.assertEqual((len(access.prayers),access.miracle_capacity,access.available_miracles),(3,2,1))
        self.assertFalse(hasattr(source,'deity'))
        self.assertFalse(hasattr(source,'rank'))
        self.assertFalse(hasattr(access,'fate'))

    def test_breach_does_not_erase_acquisition_or_refill_miracles(self):
        acquired=faith_talents(4)
        observed=FaithBattleSource('gm:observed',True,1)
        suspended=FaithBattleSource('gm:breach',False,1)
        first=validate_faith_battle_source(acquired,observed,owner_facts=FACTS)
        second=validate_faith_battle_source(acquired,suspended,owner_facts=FACTS)
        self.assertEqual(first,second)
        self.assertEqual(second.available_miracles,1)
        self.assertEqual(second.miracles_spent,1)
        self.assertFalse(suspended.strictures_observed)
        self.assertEqual(validate_faith_battle_source(acquired,pickle.loads(pickle.dumps(suspended)),
            owner_facts=FACTS),second)

    def test_source_presence_matches_actual_faith_and_never_manufactures_acquisitions(self):
        self.assertIsNone(validate_faith_battle_source((),None,owner_facts=TalentOwnerFacts()))
        with self.assertRaises(ValueError):
            validate_faith_battle_source((),FaithBattleSource('gm',True,0),owner_facts=FACTS)
        with self.assertRaises(TypeError):
            validate_faith_battle_source(faith_talents(1),None,owner_facts=FACTS)
        with self.assertRaises(TypeError):
            validate_faith_battle_source(faith_talents(1),dict(gm_confirmation_id='gm',
                strictures_observed=True,miracles_spent=0),owner_facts=FACTS)

    def test_paid_origin_and_devotion_remain_actual_common_acquisition_facts(self):
        source=FaithBattleSource('gm',True,0)
        for facts in (TalentOwnerFacts(),TalentOwnerFacts(origin=TalentOrigin.DWARF)):
            with self.subTest(facts=facts),self.assertRaisesRegex(ValueError,'Requirements'):
                validate_faith_battle_source(faith_talents(1),source,owner_facts=facts)
        malformed=deepcopy(faith_talents(1))
        object.__setattr__(malformed[0].acquisitions[0],'devotion_confirmed',False)
        with self.assertRaises(ValueError):
            validate_faith_battle_source(malformed,source,owner_facts=FACTS)

    def test_free_creation_waives_origin_but_never_allows_spellcasting(self):
        source=FaithBattleSource('gm',True,0)
        facts=TalentOwnerFacts(origin=TalentOrigin.DWARF)
        acquired=free_faith()
        access=validate_faith_battle_source(acquired,source,owner_facts=facts)
        self.assertIs(access.deity,DeityId.MYRMIDIA)
        self.assertEqual(access.miracle_capacity,0)
        for owner,capable in ((replace(facts,can_cast_spells=True),False),(facts,True)):
            with self.subTest(owner=owner,capable=capable),self.assertRaisesRegex(ValueError,'spellcasting'):
                validate_faith_battle_source(acquired,source,owner_facts=owner,caster_capable=capable)
        with self.assertRaises(TypeError):
            validate_faith_battle_source(acquired,source,owner_facts=facts,caster_capable=1)

    def test_initial_expenditure_is_bounded_by_the_actual_acquisitions(self):
        for count,spent in ((0,0),(1,1),(2,1),(3,2),(4,3)):
            with self.subTest(count=count,spent=spent),self.assertRaises(ValueError):
                validate_faith_battle_source(faith_talents(count),FaithBattleSource('gm',True,spent),owner_facts=FACTS)
        for bad in (-1,True,1.0,'1',None):
            with self.subTest(bad=bad),self.assertRaises(TypeError):FaithBattleSource('gm',True,bad)
        for bad in (None,'true',1,0):
            with self.subTest(bad=bad),self.assertRaises(TypeError):FaithBattleSource('gm',bad,0)
        for bad in (None,'',' ',True,1):
            with self.subTest(bad=bad),self.assertRaises(TypeError):FaithBattleSource(bad,True,0)

    def test_json_roundtrip_is_strict_and_preserves_absence_and_explicit_false(self):
        self.assertIsNone(parse_faith_battle_source(None))
        self.assertIsNone(faith_battle_source_document(None))
        source=FaithBattleSource('gm:scope',False,2)
        raw=json.loads(json.dumps(faith_battle_source_document(source)))
        self.assertEqual(raw,dict(gm_confirmation_id='gm:scope',strictures_observed=False,miracles_spent=2))
        self.assertEqual(parse_faith_battle_source(raw),source)
        for key in raw:
            broken=dict(raw);del broken[key]
            with self.subTest(missing=key),self.assertRaises(ValueError):parse_faith_battle_source(broken)
        for extra in ('deity','rank','fate','unexpected'):
            with self.subTest(extra=extra),self.assertRaises(ValueError):
                parse_faith_battle_source(dict(raw,**{extra:1}))
        for bad in ([],True,'faith',1):
            with self.subTest(bad=bad),self.assertRaises(TypeError):parse_faith_battle_source(bad)

    def test_forged_source_and_owner_facts_are_readmitted_not_trusted(self):
        source=FaithBattleSource('gm',True,0)
        forged=deepcopy(source);object.__setattr__(forged,'miracles_spent',True)
        with self.assertRaises(TypeError):
            validate_faith_battle_source(faith_talents(3),forged,owner_facts=FACTS)
        with self.assertRaises(TypeError):faith_battle_source_document(forged)
        facts=deepcopy(FACTS);object.__setattr__(facts,'can_cast_spells','no')
        with self.assertRaises(TypeError):
            validate_faith_battle_source(faith_talents(3),source,owner_facts=facts)
        with self.assertRaises(TypeError):
            validate_faith_battle_source(list(faith_talents(3)),source,owner_facts=FACTS)
        with self.assertRaises(FrozenInstanceError):source.miracles_spent=2
