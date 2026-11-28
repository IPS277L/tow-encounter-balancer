"""Generated paid Dispeller depends on the selected actual Wizard source."""
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.support.talent_sources import paid_talent
from tests.unit.test_c26_magic_sources import magic_source
from tests.unit.test_generated_npc_talent_generation import space
from towr.application.generated_magic_sources import GeneratedMagicSource
from towr.domain.generated_npc_models import generated_talent_requirements_met
from towr.domain.talent_actor_models import wizard_talent_facts
from towr.domain.talent_catalog import TalentId,TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts


class SourceChoices:
    """Explicit source/subset choices; ordinary numeric choices stay first."""
    def __init__(self,*,magic=True,talent=True):
        self.magic=magic
        self.talent=talent

    def choice(self,values):
        if any(type(value) is GeneratedMagicSource for value in values):
            return next(value for value in values if type(value) is GeneratedMagicSource) if self.magic else None
        return values[0]

    def randrange(self,stop):
        if stop!=2:raise AssertionError('only explicit binary talent selection is needed')
        return int(self.talent)


def search_space(**changes):
    values=dict(allowed_talents=(TalentId.DISPELLER,),allowed_magic_sources=(magic_source(),),
        reason=(3,5),willpower=(3,5))
    values.update(changes)
    return space(**values)


class DispellerGenerationTests(TestCase):
    def test_requirement_checker_uses_actual_acquisitions_and_full_wizard_facts(self):
        actual=magic_source()
        facts=wizard_talent_facts(actual.talent_facts,actual.wizard)
        numeric=dict(weapon_skill=3,strength=4,agility=3,reason=3)
        self.assertFalse(generated_talent_requirements_met(TalentId.DISPELLER,**numeric))
        self.assertFalse(generated_talent_requirements_met(TalentId.DISPELLER,**numeric,
            acquired_talents=(actual.talent,)))
        self.assertTrue(generated_talent_requirements_met(TalentId.DISPELLER,**numeric,
            acquired_talents=(actual.talent,),talent_facts=facts))
        self.assertFalse(generated_talent_requirements_met(TalentId.DISPELLER,**numeric,
            acquired_talents=[actual.talent],talent_facts=facts))
        self.assertFalse(generated_talent_requirements_met(TalentId.DISPELLER,**numeric,
            acquired_talents=(actual.talent,),talent_facts=replace(facts,origin=TalentOrigin.DWARF)))
        self.assertFalse(generated_talent_requirements_met(TalentId.DISPELLER,**numeric,
            acquired_talents=(actual.talent,),talent_facts=replace(facts,reason=5)))
        self.assertTrue(generated_talent_requirements_met(TalentId.WILD_ATTACK,**numeric))

    def test_sampling_adds_paid_dispeller_only_with_the_selected_wizard_source(self):
        search=search_space()
        selected=search.sample(SourceChoices())
        self.assertEqual(selected.talents,(paid_talent(TalentId.DISPELLER),search.allowed_magic_sources[0].talent))
        self.assertEqual(selected.wizard,search.allowed_magic_sources[0].wizard)
        self.assertEqual((selected.reason,selected.willpower),(3,3))
        self.assertTrue(search.contains(selected))
        omitted=search.sample(SourceChoices(talent=False))
        self.assertEqual(omitted.talents,(search.allowed_magic_sources[0].talent,))
        no_source=search.sample(SourceChoices(magic=False))
        self.assertEqual(no_source.talents,())
        self.assertIsNone(no_source.wizard)
        self.assertIsNone(no_source.willpower)
        self.assertIsNone(no_source.reason)
        self.assertTrue(search.contains(no_source))

    def test_no_permitted_magic_source_does_not_create_wizard_or_free_dispeller(self):
        search=search_space(allowed_magic_sources=())
        for seed in range(5):
            selected=search.sample(Random(seed))
            self.assertFalse(selected.talents)
            self.assertIsNone(selected.wizard)
            self.assertIsNone(selected.reason)
            self.assertIsNone(selected.willpower)

    def test_mutations_and_numeric_resampling_preserve_paid_prerequisites_and_provenance(self):
        search=search_space()
        selected=search.sample(SourceChoices())
        for seed in range(10):
            proposed=search.mutate(selected,Random(seed))
            self.assertTrue(search.contains(proposed))
            if any(entry.id is TalentId.DISPELLER for entry in proposed.talents):
                self.assertEqual(proposed.wizard,selected.wizard)
                self.assertIn(search.allowed_magic_sources[0].talent,proposed.talents)
                self.assertIn(paid_talent(TalentId.DISPELLER),proposed.talents)
            elif proposed.wizard is None:
                self.assertFalse(proposed.talents)
            resampled=search.resample_numeric((selected,),Random(seed)).composition[0]
            self.assertEqual(resampled.talents,selected.talents)
            self.assertEqual(resampled.wizard,selected.wizard)
            self.assertEqual(resampled.weapons,selected.weapons)
            self.assertIn(resampled.reason,search.reason)
            self.assertIn(resampled.willpower,search.willpower)
            self.assertTrue(search.contains(resampled))
