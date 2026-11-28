"""C26 shared magic sources use the actual NPC runtime admission."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.unit.test_c24_common_actor_sources import document, space
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request, DynamicEncounterInputError
from towr.adapters._pc_melee_scenario_json import (
    generated_components_document,parse_generated_components,generated_magic_sources_document,
    parse_generated_magic_sources,
)
from towr.application.generated_magic_sources import GeneratedMagicSource
from towr.application.generated_oath_sources import GeneratedOathSource
from towr.application.generated_medical_sources import GeneratedMedicalSource
from towr.domain.medical_preparation_models import MedicalPreparationFacts
from towr.domain.oath_context_models import OathBattleContext
from towr.domain.pc_magic_source_models import PcWizardProfile, MAGIC_LORE_IDS, PcSpellId
from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import (
    TalentOwnerFacts,AcquiredTalent,TalentAcquisition,TalentAcquisitionPhase,TalentFunding,TalentLoreFact,OathChoice,
)


def magic_source(*,level=1,origin='human',free=False,lores=('elementalism',),spells=()):
    first=TalentAcquisition(TalentAcquisitionPhase.CREATION if free else TalentAcquisitionPhase.ADVANCEMENT,
        TalentFunding.FREE if free else TalentFunding.XP)
    paid=TalentAcquisition(TalentAcquisitionPhase.ADVANCEMENT,TalentFunding.XP)
    return GeneratedMagicSource(PcWizardProfile(origin,level,lores,spells,True),
        AcquiredTalent(TalentId.WIZARD,(first,)+(paid,)*(level-1)),TalentOwnerFacts())


def oath_source(*,origin=TalentOrigin.HUMAN,lores=()):
    return GeneratedOathSource((AcquiredTalent(TalentId.HONOUR_BOUND,(
        TalentAcquisition(TalentAcquisitionPhase.CREATION,TalentFunding.FREE,choice=OathChoice('declared:oath')),)),),
        OathBattleContext('declared:gm',True,oath_id='declared:oath'),TalentOwnerFacts(origin=origin,lores=lores))


class CommonMagicSourceTests(TestCase):
    def test_willpower_is_common_without_wizard_and_requires_actual_reason(self):
        raw=document();raw['party'][0]['characteristics']['reason']=4
        raw['party'][0]['skills']['willpower']=5
        member=parse_dynamic_encounter_request(json.dumps(raw)).request.party[0]
        self.assertIsNone(member.wizard)
        self.assertEqual(member.willpower_profile.characteristic,4)
        self.assertEqual(member.willpower_profile.skill,5)
        for invalid in (True,0,11,2.5,None):
            with self.subTest(invalid=invalid):
                broken=json.loads(json.dumps(raw));broken['party'][0]['skills']['willpower']=invalid
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(broken))
        del raw['party'][0]['characteristics']['reason']
        with self.assertRaises(DynamicEncounterInputError):parse_dynamic_encounter_request(json.dumps(raw))

    def test_canonical_lore_knowledge_does_not_invent_spells(self):
        for lore in MAGIC_LORE_IDS:
            self.assertEqual(magic_source(lores=(lore,)).wizard.memorised_spells,())
        with self.assertRaises(ValueError):magic_source(lores=('necromancy',),spells=(PcSpellId.FIRE_BREATH,))
        with self.assertRaises(TypeError):PcWizardProfile('human',1,('elementalism',),('invented',),True)

    def test_provenance_and_requirements_remain_real_and_ratings_are_separate(self):
        source=magic_source(level=4)
        self.assertEqual(len(source.talent.acquisitions),4)
        with self.assertRaises(ValueError):replace(source,wizard=replace(source.wizard,wizard_level=3))
        with self.assertRaises(ValueError):magic_source(origin='dwarf')
        self.assertEqual(magic_source(origin='dwarf',free=True).wizard.origin,'dwarf')
        with self.assertRaises(ValueError):replace(source,talent_facts=TalentOwnerFacts(reason=5))
        with self.assertRaises(ValueError):replace(source,talent_facts=TalentOwnerFacts(origin=TalentOrigin.OGRE))
        with self.assertRaises(ValueError):replace(source,talent_facts=TalentOwnerFacts(lores=(TalentLoreFact('elementalism'),)))
        with self.assertRaisesRegex(ValueError,'allowed_magic_sources'):
            replace(space(),allowed_talents=(TalentId.WIZARD,))

    def test_allowed_source_current_codec_is_closed_and_has_no_ratings(self):
        sources=(magic_source(),magic_source(level=2,lores=('illusion',)))
        raw=generated_magic_sources_document(sources)
        self.assertEqual(parse_generated_magic_sources(raw,path='/sources',error_type=DynamicEncounterInputError),sources)
        raw[0]['magic']['willpower']=5
        with self.assertRaises(DynamicEncounterInputError):parse_generated_magic_sources(raw,path='/sources',error_type=DynamicEncounterInputError)

    def test_source_generation_mutation_and_numeric_sampling(self):
        allowed=space(allowed_magic_sources=(magic_source(),magic_source(level=2)),willpower=(2,7),reason=(3,5))
        members=[allowed.sample(Random(seed)) for seed in range(12)]
        wizards=[npc for npc in members if npc.wizard is not None]
        self.assertTrue(wizards)
        self.assertTrue(any(npc.wizard is None for npc in members))
        for npc in wizards:
            self.assertTrue(allowed.contains(npc))
            self.assertIn(npc.willpower,(2,7))
            raw=generated_components_document(npc)
            self.assertNotIn('wizard',raw)
            self.assertNotIn('willpower',raw['magic'])
            self.assertEqual(parse_generated_components(raw,path_prefix='/npc',error_type=DynamicEncounterInputError),npc)
            self.assertTrue(allowed.contains(allowed.mutate(npc,Random(71))))
            sampled=allowed.resample_numeric((npc,),Random(91)).composition[0]
            self.assertEqual(sampled.wizard,npc.wizard)
            self.assertEqual(sampled.talents,npc.talents)
            self.assertTrue(allowed.contains(sampled))
            self.assertFalse(space().contains(npc))

    def test_current_request_uses_same_magic_source_and_independent_rating_range(self):
        raw=document();raw['search_space']['allowed_magic_sources']=generated_magic_sources_document((magic_source(),))
        raw['search_space']['willpower']=[3,8]
        command=parse_dynamic_encounter_request(json.dumps(raw))
        self.assertEqual(command.request.space.allowed_magic_sources,(magic_source(),))
        self.assertEqual(command.request.space.willpower,(3,8))

    def test_alternative_magic_and_oath_origins_sample_only_compatible_actual_facts(self):
        dwarf=replace(magic_source(origin='dwarf',free=True),talent_facts=TalentOwnerFacts(origin=TalentOrigin.DWARF))
        human=magic_source()
        oath=oath_source()
        allowed=space(allowed_magic_sources=(dwarf,human),allowed_oath_sources=(oath,))
        members=tuple(allowed.sample(Random(seed)) for seed in range(32))
        self.assertTrue(any(n.wizard==dwarf.wizard for n in members))
        self.assertTrue(any(n.wizard==human.wizard and n.oath_context==oath.context for n in members))
        self.assertTrue(any(n.wizard is None and n.oath_context==oath.context for n in members))
        for npc in members:
            self.assertTrue(allowed.contains(npc))
            if npc.wizard==dwarf.wizard:
                self.assertIsNone(npc.oath_context)
                self.assertEqual(npc.talent_facts.origin,TalentOrigin.DWARF)
                self.assertEqual(next(t for t in npc.talents if t.id is TalentId.WIZARD),dwarf.talent)
            changed=allowed.mutate(npc,Random(2))
            self.assertTrue(allowed.contains(changed))
            sampled=allowed.resample_numeric((npc,),Random(3)).composition[0]
            self.assertTrue(allowed.contains(sampled))
            self.assertEqual((sampled.wizard,sampled.talents,sampled.oath_context),
                (npc.wizard,npc.talents,npc.oath_context))

    def test_medical_anatomy_and_selected_magic_oath_knowledge_are_compatible(self):
        anatomy=TalentLoreFact('anatomy',False)
        magic=replace(magic_source(),talent_facts=TalentOwnerFacts(lores=(anatomy,)))
        known=GeneratedMedicalSource(MedicalPreparationFacts(True,False,False),())
        unknown=GeneratedMedicalSource(MedicalPreparationFacts(False,False,False),())
        oath=oath_source(lores=(anatomy,))
        allowed=space(allowed_magic_sources=(magic,),allowed_oath_sources=(oath,),
            allowed_medical_sources=(known,unknown))
        members=tuple(allowed.sample(Random(seed)) for seed in range(48))
        self.assertTrue(any(n.wizard is not None and n.oath_context is not None and n.medical==known.medical
            for n in members))
        self.assertTrue(any(n.medical==unknown.medical for n in members))
        for npc in members:
            self.assertTrue(allowed.contains(npc))
            if npc.medical==unknown.medical:
                self.assertIsNone(npc.wizard)
                self.assertIsNone(npc.oath_context)
            if npc.wizard is not None:
                self.assertEqual(npc.wizard,magic.wizard)
                self.assertIn(anatomy,npc.talent_facts.lores)
            self.assertTrue(allowed.contains(allowed.mutate(npc,Random(4))))
            sampled=allowed.resample_numeric((npc,),Random(5)).composition[0]
            self.assertEqual((sampled.wizard,sampled.talents,sampled.medical,sampled.tools),
                (npc.wizard,npc.talents,npc.medical,npc.tools))

    def test_unrelated_talent_mutation_keeps_actual_wizard_acquisitions(self):
        magic=magic_source(level=2)
        allowed=space(allowed_magic_sources=(magic,),weapon_skill=(3,))
        npc=next(npc for seed in range(8) if (npc:=allowed.sample(Random(seed))).wizard is not None)
        allowed=replace(allowed,allowed_talents=(TalentId.DEFENSIVE_STANCE,))
        class ChooseDefensiveStance:
            def choice(self,candidates):
                return next(candidate for candidate in candidates
                    if any(t.id is TalentId.DEFENSIVE_STANCE for t in candidate.talents))
        changed=allowed.mutate(npc,ChooseDefensiveStance())
        self.assertTrue(allowed.contains(changed))
        self.assertEqual(changed.wizard,npc.wizard)
        self.assertEqual(next(t for t in changed.talents if t.id is TalentId.WIZARD),magic.talent)

    def test_empty_source_pools_preserve_existing_numeric_sample_and_rng_position(self):
        # Captured before this change: adding compatibility admission must not
        # draw a source choice when none of the source pools is supplied.
        rng=Random(0)
        npc=space().sample(rng)
        self.assertEqual((npc.weapon_skill,npc.strength,npc.toughness,npc.agility,npc.melee,npc.defence,npc.athletics),
            (3,3,2,3,5,4,4))
        self.assertEqual(tuple(rng.getrandbits(64) for _ in range(3)),
            (1360307757430227195,15688473010146788380,6091063652223914538))
