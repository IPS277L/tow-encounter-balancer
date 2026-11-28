"""Exceptional Hearing uses actual initial Initiative, not a generated waiver."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.talent_sources import paid_talent,free_talent
from tests.unit.test_talent_actor_source import player,npc
from tests.unit.test_generated_npc_talent_generation import space,FixedChoices
from tests.unit.test_c26_magic_sources import oath_source
from towr.application.generated_oath_sources import GeneratedOathSource
from towr.domain.generated_npc_models import GeneratedWeapon,generated_talent_requirements_met
from towr.domain.ranged_weapon_profiles import RangedWeaponHands
from towr.domain.talent_actor_models import (
    PC_EXECUTABLE_TALENTS,NPC_EXECUTABLE_TALENTS,GENERATED_TALENT_POOL,
)
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import TalentOwnerFacts,has_talent


HEARING=TalentId.EXCEPTIONAL_HEARING


def hearing_space(**changes):
    values=dict(allowed_talents=(HEARING,),initiative=(3,4,5))
    values.update(changes)
    return space(**values)


class LargestNumeric:
    def choice(self,values):return values[-1]
    def randrange(self,stop):return stop-1


class PickHearing:
    def choice(self,values):
        return next(value for value in values if has_talent(value.talents,HEARING))


class PickHigherHearing:
    def choice(self,values):
        return next(value for value in values if value.initiative==5 and has_talent(value.talents,HEARING))


class DeclaredOathChoices(FixedChoices):
    def choice(self,values):
        sources=[value for value in values if type(value) is GeneratedOathSource]
        return sources[0] if sources else super().choice(values)


class ExceptionalHearingSourceTests(TestCase):
    def test_actual_pc_and_npc_initiative_paid_threshold_and_creation_free_waiver(self):
        self.assertIn(HEARING,PC_EXECUTABLE_TALENTS)
        self.assertIn(HEARING,NPC_EXECUTABLE_TALENTS)
        self.assertIn(HEARING,GENERATED_TALENT_POOL)
        for value in (None,3,4):
            member=player()
            member=replace(member,pc=replace(member.pc,initiative=value))
            creature=replace(npc(),initiative=value)
            for role,owner in (('pc',member),('npc',creature)):
                with self.subTest(role=role,initiative=value):
                    if value==4:
                        admitted=replace(owner,talents=(paid_talent(HEARING),))
                        self.assertEqual(admitted.talents,(paid_talent(HEARING),))
                    else:
                        with self.assertRaisesRegex(ValueError,'Requirements'):
                            replace(owner,talents=(paid_talent(HEARING),))
                    free=replace(owner,talents=(free_talent(HEARING),))
                    actual=free.pc.initiative if role=='pc' else free.initiative
                    self.assertEqual(actual,value)
                    with self.assertRaisesRegex(ValueError,'initial initiative'):
                        replace(free,talent_facts=TalentOwnerFacts(initiative=5),
                            **({'pc':replace(free.pc,initiative=3)} if role=='pc' else {'initiative':3}))

    def test_prerequisite_helper_checks_actual_initiative_and_cached_fact_identity(self):
        numeric=dict(weapon_skill=3,strength=4,agility=3)
        for value,expected in ((None,False),(3,False),(4,True),(5,True)):
            with self.subTest(value=value):
                self.assertEqual(generated_talent_requirements_met(HEARING,initiative=value,**numeric),expected)
        self.assertFalse(generated_talent_requirements_met(HEARING,initiative=3,
            talent_facts=TalentOwnerFacts(initiative=4),**numeric))
        self.assertTrue(generated_talent_requirements_met(HEARING,initiative=4,
            talent_facts=TalentOwnerFacts(initiative=4),**numeric))

    def test_sample_uses_the_drawn_initiative_and_does_not_leak_unused_facts(self):
        for initiative in (3,4):
            search=hearing_space(initiative=(initiative,))
            selected=search.sample(FixedChoices(1))
            with self.subTest(initiative=initiative):
                self.assertEqual(selected.talents,(paid_talent(HEARING),) if initiative==4 else ())
                self.assertEqual(selected.initiative,4 if initiative==4 else None)
                self.assertIsNone(selected.talent_facts)
                self.assertTrue(search.contains(selected))
            omitted=search.sample(FixedChoices())
            self.assertIsNone(omitted.initiative)
            self.assertIsNone(omitted.talent_facts)
            self.assertFalse(omitted.talents)

    def test_required_ranged_initiative_and_declared_oath_rating_are_preserved(self):
        search=hearing_space(initiative=(3,),weapon=(GeneratedWeapon.PISTOL,),
            weapon_grip=(RangedWeaponHands.ONE_HANDED,))
        ranged=search.sample(FixedChoices(1))
        self.assertFalse(ranged.talents)
        self.assertEqual(ranged.initiative,3)
        self.assertIsNotNone(ranged.ranged)
        oath=oath_source()
        oath=replace(oath,talent_facts=replace(oath.talent_facts,initiative=4))
        search=hearing_space(allowed_oath_sources=(oath,))
        selected=search.sample(DeclaredOathChoices(1))
        self.assertEqual(selected.initiative,4)
        self.assertEqual(selected.talent_facts.initiative,4)
        self.assertIn(paid_talent(HEARING),selected.talents)
        self.assertTrue(search.contains(selected))
        fixed=search.resample_numeric((selected,),LargestNumeric()).composition[0]
        self.assertEqual(fixed.initiative,4)
        self.assertEqual(fixed.talent_facts.initiative,4)

    def test_mutation_can_add_hearing_with_real_pool_rating_without_repairing_source(self):
        search=hearing_space()
        original=search.sample(FixedChoices())
        self.assertIsNone(original.initiative)
        proposed=search.mutate(original,PickHearing())
        self.assertIn(proposed.initiative,(4,5))
        self.assertEqual(proposed.talents,(paid_talent(HEARING),))
        self.assertTrue(search.contains(proposed))
        self.assertIsNone(original.initiative)
        self.assertFalse(original.talents)
        forged=deepcopy(proposed)
        object.__setattr__(forged,'initiative',3)
        with self.assertRaises(ValueError):search.mutate(forged,PickHearing())
        with self.assertRaises(ValueError):search.resample_numeric((forged,),LargestNumeric())

    def test_numeric_resampling_keeps_paid_requirement_and_matching_cached_fact(self):
        selected=hearing_space(initiative=(4,5)).sample(FixedChoices(1))
        search=hearing_space()
        selected=replace(selected,talent_facts=TalentOwnerFacts(initiative=4))
        proposed=search.mutate(selected,PickHigherHearing())
        self.assertEqual(proposed.initiative,5)
        self.assertEqual(proposed.talent_facts.initiative,5)
        self.assertEqual(proposed.talents,(paid_talent(HEARING),))
        sampled=search.resample_numeric((selected,),LargestNumeric()).composition[0]
        self.assertEqual(sampled.initiative,5)
        self.assertEqual(sampled.talent_facts.initiative,5)
        self.assertEqual(sampled.talents,(paid_talent(HEARING),))
        self.assertEqual(sampled.weapons,selected.weapons)
        self.assertTrue(search.contains(sampled))
        self.assertEqual(selected.initiative,4)
        self.assertEqual(selected.talent_facts.initiative,4)
