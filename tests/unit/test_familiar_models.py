"""Nine acquired choices and C3 physical facts without an invented creature."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from towr.domain.familiar_models import (FamiliarAccess,FamiliarFacts,FamiliarPresence,validate_familiar_facts,
    familiar_resilience_bonus,familiar_outnumbering_weight)
from towr.domain.talent_catalog import FamiliarEffect,TalentId
from towr.domain.talent_models import (
    AcquiredTalent,FamiliarEffectChoice,TalentAcquisition,TalentAcquisitionPhase,TalentFunding,
    TalentOwnerFacts,validate_acquired_talents,
)


def familiar_talent(*effects):
    return AcquiredTalent(TalentId.FAMILIAR,tuple(TalentAcquisition(
        TalentAcquisitionPhase.CREATION if index==0 else TalentAcquisitionPhase.ADVANCEMENT,
        TalentFunding.FREE if index==0 else TalentFunding.XP,FamiliarEffectChoice(effect))
        for index,effect in enumerate(effects)))


class FamiliarSourceTests(TestCase):
    def test_armour_and_count_use_their_own_real_physical_facts_and_stop_on_death(self):
        access=FamiliarAccess((familiar_talent(FamiliarEffect.ARMOURED,FamiliarEffect.COMBATANT),))
        facts=FamiliarFacts('familiar','gm:present',True,FamiliarPresence.MANIFESTED,True,True)
        self.assertEqual(familiar_resilience_bonus(access,facts),1)
        self.assertEqual(familiar_outnumbering_weight(access,facts),2)
        far=replace(facts,nearby_confirmed=False)
        self.assertEqual(familiar_resilience_bonus(access,far),0)
        self.assertEqual(familiar_outnumbering_weight(access,far),2)
        absent=replace(facts,nearby_confirmed=False,participation_confirmed=False)
        self.assertEqual(familiar_outnumbering_weight(access,absent),1)
        dead=replace(absent,alive=False)
        self.assertEqual(familiar_resilience_bonus(access,dead),0)
        self.assertEqual(familiar_outnumbering_weight(access,dead),1)

    def test_nine_choices_are_actual_distinct_acquisitions_not_a_level_or_statblock(self):
        access=FamiliarAccess((familiar_talent(*FamiliarEffect),))
        self.assertEqual(access.effects,tuple(FamiliarEffect))
        self.assertEqual(replace(access),access)
        self.assertFalse(hasattr(access,'wounds'))
        self.assertFalse(hasattr(access,'speed'))
        self.assertFalse(hasattr(access,'fate'))
        with self.assertRaisesRegex(ValueError,'distinct'):
            familiar_talent(FamiliarEffect.ARMOURED,FamiliarEffect.ARMOURED)

    def test_free_acquisition_does_not_invent_or_require_an_actual_wizard(self):
        acquired=(familiar_talent(FamiliarEffect.COMBATANT),)
        validate_acquired_talents(acquired,TalentOwnerFacts())
        access=FamiliarAccess(acquired)
        facts=FamiliarFacts('familiar','gm:present',True,FamiliarPresence.MANIFESTED,True,True)
        validate_familiar_facts(access,facts)
        self.assertNotIn(TalentId.WIZARD,tuple(row.id for row in access.talents))
        self.assertEqual(FamiliarAccess(()).effects,())
        with self.assertRaisesRegex(ValueError,'actual Familiar acquisition'):
            validate_familiar_facts(FamiliarAccess(()),facts)

    def test_physical_facts_cannot_substitute_for_missing_effect_or_cached_types(self):
        access=FamiliarAccess((familiar_talent(FamiliarEffect.ARMOURED),))
        facts=FamiliarFacts('familiar','gm:present',True,FamiliarPresence.MANIFESTED,True,False)
        for changes,pattern in ((dict(presence=FamiliarPresence.LINKED_AWAY,nearby_confirmed=False),'Linked'),
                (dict(presence=FamiliarPresence.HIDDEN,nearby_confirmed=False),'Skulker'),
                (dict(holding_grimoire_id='actual-book'),'Bookrest')):
            with self.subTest(changes=changes),self.assertRaisesRegex(ValueError,pattern):
                validate_familiar_facts(access,replace(facts,**changes))
        with self.assertRaisesRegex(ValueError,'destroyed'):
            replace(facts,alive=False)
        forged=deepcopy(facts)
        object.__setattr__(forged,'alive',1)
        with self.assertRaises(TypeError):validate_familiar_facts(access,forged)

