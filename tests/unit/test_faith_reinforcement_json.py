"""C55 complete creature/generated sources survive strict current JSON1."""
from copy import deepcopy
from dataclasses import fields,replace
from importlib.resources import files
import json
from unittest import TestCase

from jsonschema import Draft202012Validator,ValidationError
from referencing import Registry,Resource

from tests.unit.test_faith_miracle_reinforcements import components,authored,spec
from tests.support.talent_sources import free_talent
from towr.adapters._faith_reinforcement_json import parse_reinforcements,reinforcements_document
from towr.adapters.pc_melee_json_errors import PcMeleeSimulationInputError as InputError
from towr.domain.attack_models import (
    DamageProfile,ConditionImpactSpec,HazardImpactSpec,ProneBeforeGiveGroundSpec,NearbyTargetsStaggerSpec,
    ConditionAfterGiveGroundSpec,ConditionOnHitSpec,ConditionOnGiveGroundOrWoundSpec,
)
from towr.domain.condition_models import Condition,RepeatedConditionReplacement
from towr.domain.faith_creature_source_models import (
    CreatureCharacteristics,CreatureSkills,CreatureRangedFacts,white_wolf_creature_source,
)
from towr.domain.faith_miracle_reinforcement_models import MiraclePortalSide,CreatureNature,MiracleReinforcementDisposition
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_undead_prayer_models import PortalSide
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.ranged_weapon_profiles import RangedWeaponRange,RangedWeaponHands
from towr.domain.test_models import InlineProfile,Skill
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponItemLocation,WeaponItemSource


def parse(raw):
    return parse_reinforcements(raw,path='/faith/reinforcements',error_type=InputError)


def validator():
    names=('pc-melee-common.schema.json','talent-common.schema.json',
        'faith-world-common.schema.json','faith-reinforcement.schema.json')
    documents=[json.loads(files('towr.adapters.schemas').joinpath(name).read_text(encoding='utf-8')) for name in names]
    for document in documents:Draft202012Validator.check_schema(document)
    registry=Registry().with_resources((document['$id'],Resource.from_contents(document)) for document in documents)
    return Draft202012Validator(documents[-1],registry=registry)


def full_attacks():
    creature=authored()
    damage=replace(creature.definition.attacks[0],ignores_armour=True,
        secondary_effects=(ProneBeforeGiveGroundSpec('actual:prone',False),
            NearbyTargetsStaggerSpec('actual:nearby'),ConditionAfterGiveGroundSpec(Condition.BROKEN,'actual:after',broken_recovery_threshold=3),
            ConditionOnHitSpec(Condition.DRAINED,'actual:hit'),
            ConditionOnGiveGroundOrWoundSpec(Condition.BLINDED,'actual:wound',also_when_staggered=True)))
    condition=NpcAttackProfile('actual:condition','actual:condition-rule',Skill.BRAWN,InlineProfile(5,3,10),None,
        RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,None,
        condition_impact=ConditionImpactSpec(Condition.PRONE,'actual:condition-impact'))
    hazard=NpcAttackProfile('actual:hazard','actual:hazard-rule',Skill.MELEE,InlineProfile(3,4),None,
        RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,None,hazard_impact=HazardImpactSpec(2,Skill.ATHLETICS,
            'actual:hazard-impact',False,(Condition.BLINDED,),repeated_condition_replacements=(
                RepeatedConditionReplacement(Condition.BLINDED,Condition.PRONE,'actual:repeated'),)))
    return replace(creature,characteristics=replace(creature.characteristics,ballistic_skill=2),
        definition=replace(creature.definition,attacks=(damage,condition,hazard)))


def ranged_creature(*,firearm=True):
    creature=authored()
    hand=WeaponGrip.LEFT if firearm else WeaponGrip.BOTH
    weapon=WeaponItemSource('own:gun' if firearm else 'own:bow',
        WeaponKind.PISTOL if firearm else WeaponKind.SHORTBOW,WeaponItemLocation.HELD,hand,
        initially_loaded=False if firearm else None)
    weapons=(weapon,WeaponItemSource('own:spare-gun',WeaponKind.PISTOL,WeaponItemLocation.CARRIED,None,
        initially_loaded=True)) if firearm else (weapon,)
    attack=NpcAttackProfile('authored:shot','authored:shot-source',Skill.SHOOTING,InlineProfile(8,9),DamageProfile(5),
        RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT,
        RangedWeaponHands.ONE_HANDED if firearm else RangedWeaponHands.TWO_HANDED)
    return replace(creature,characteristics=replace(creature.characteristics,ballistic_skill=8),
        skills=replace(creature.skills,shooting=9),definition=replace(creature.definition,attacks=(attack,)),
        weapons=weapons,usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT),
        ranged=CreatureRangedFacts(True,True if firearm else None,True if firearm else None))


class FaithReinforcementJsonTests(TestCase):
    @classmethod
    def setUpClass(cls):cls.schema=validator()

    def assert_roundtrip(self,source):
        wire=reinforcements_document(source)
        self.schema.validate(wire)
        loaded=parse(json.loads(json.dumps(wire)))
        self.assertTrue(_same(loaded,source))
        self.assertEqual(reinforcements_document(loaded),wire)
        return wire,loaded

    def test_arrival_gm_body_facts_roundtrip_without_inferred_defaults(self):
        from towr.domain.faith_undead_prayer_models import UndeadMind
        first=replace(spec(npc=components()),conscious=False,undead=True,undead_mind=UndeadMind.SENTIENT)
        second=replace(spec(identifier='wolf'),conscious=True,undead=False)
        wire,loaded=self.assert_roundtrip((first,second))
        self.assertIs(loaded[0].conscious,False)
        self.assertIs(loaded[0].undead_mind,UndeadMind.SENTIENT)
        self.assertIsNone(loaded[1].undead_mind)
        for field,value in (('conscious',1),('undead','false'),('undead_mind','clever')):
            changed=deepcopy(wire);changed[0][field]=value
            with self.subTest(field=field),self.assertRaises((TypeError,ValueError)):parse(changed)
        with self.assertRaises((TypeError,ValueError)):replace(second,undead=True)
        with self.assertRaises((TypeError,ValueError)):replace(second,undead_mind=UndeadMind.MINDLESS)

    def test_complete_white_wolf_reference_keeps_all_eight_stats_sixteen_skills_and_book_source(self):
        source=(spec(npc=white_wolf_creature_source('gm:actual-body')),)
        wire,loaded=self.assert_roundtrip(source)
        card=wire[0]['npc']
        self.assertEqual(card['definition'],{'kind':'white_wolf'})
        self.assertEqual(card['white_wolf_abilities'],{'kind':'white_wolf'})
        self.assertEqual(card['usable_hands'],[])
        self.assertIsNone(card['ranged'])
        self.assertEqual(set(card['characteristics']),{field.name for field in fields(CreatureCharacteristics)})
        self.assertEqual(set(card['skills']),{field.name for field in fields(CreatureSkills)})
        self.assertEqual(loaded[0].npc.definition.source_rule_id,source[0].npc.definition.source_rule_id)
        self.assertEqual(loaded[0].npc.white_wolf_abilities,source[0].npc.white_wolf_abilities)

    def test_generated_sources_keep_independent_finite_charge_stock_tools_and_shield(self):
        for champion in (False,True):
            with self.subTest(champion=champion):
                source=(spec(npc=components(champion=champion)),)
                wire,loaded=self.assert_roundtrip(source)
                self.assertEqual(wire[0]['npc']['kind'],'generated')
                self.assertEqual(tuple(item.initial_charges for item in loaded[0].npc.weapons),(0,3,3))
                self.assertEqual(loaded[0].npc.tools,source[0].npc.tools)
                self.assertEqual(loaded[0].npc.armour,source[0].npc.armour)

    def test_authored_full_source_retains_natural_hands_all_impacts_and_secondary_traits(self):
        source=(spec(npc=full_attacks()),)
        wire,loaded=self.assert_roundtrip(source)
        self.assertEqual(wire[0]['npc']['definition']['kind'],'authored')
        attacks=loaded[0].npc.definition.attacks
        self.assertEqual(tuple(type(effect) for effect in attacks[0].secondary_effects),
            tuple(type(effect) for effect in source[0].npc.definition.attacks[0].secondary_effects))
        self.assertTrue(attacks[0].ignores_armour)
        self.assertIsNone(attacks[1].hands)
        self.assertEqual(attacks[1].test_profile.pool_cap,10)
        self.assertEqual(attacks[2].hazard_impact.repeated_condition_replacements,
            source[0].npc.definition.attacks[2].hazard_impact.repeated_condition_replacements)

    def test_arrival_side_nature_disposition_and_multiple_sources_remain_explicit(self):
        first=spec(identifier='corporeal',npc=components(),close=('priest',),portal=(MiraclePortalSide('line',PortalSide.FIRST),),
            disposition=MiracleReinforcementDisposition.REMAIN)
        second=spec(identifier='spectral',npc=authored(),nature=CreatureNature.SPECTRAL)
        wire,loaded=self.assert_roundtrip((first,second))
        self.assertEqual(loaded[0].arrival.portal_sides,(MiraclePortalSide('line',PortalSide.FIRST),))
        self.assertEqual(wire[0]['nature'],'corporeal')
        self.assertEqual(wire[1]['nature'],'spectral')
        self.assertEqual(wire[0]['disposition'],'remain')
        self.assertEqual(wire[1]['disposition'],'leave_at_battle_end')

    def test_acquisition_provenance_and_prerequisite_facts_survive_both_source_variants(self):
        talent=free_talent(TalentId.MAGIC_RESISTANCE)
        generated=replace(components(),talents=(talent,),talent_facts=TalentOwnerFacts(toughness=3))
        creature=authored()
        creature=replace(creature,definition=replace(creature.definition,talents=(talent,),
            talent_facts=TalentOwnerFacts(toughness=5)))
        _,loaded=self.assert_roundtrip((spec(identifier='generated',npc=generated),spec(identifier='authored',npc=creature)))
        self.assertEqual(loaded[0].npc.talents,(talent,))
        self.assertEqual(loaded[1].npc.definition.talents,(talent,))
        self.assertEqual(loaded[0].npc.talent_facts,generated.talent_facts)
        self.assertEqual(loaded[1].npc.definition.talent_facts,creature.definition.talent_facts)

    def test_authored_creature_without_attack_does_not_invent_a_numeric_or_book_attack(self):
        creature=authored()
        creature=replace(creature,definition=replace(creature.definition,attacks=()))
        wire,loaded=self.assert_roundtrip((spec(npc=creature),))
        self.assertEqual(wire[0]['npc']['definition']['attacks'],[])
        self.assertEqual(loaded[0].npc.definition.attacks,())

    def test_explicit_full_creature_anatomy_is_retained_and_not_inferred_from_gear(self):
        axe=WeaponItemSource('own:axe',WeaponKind.AXE,WeaponItemLocation.HELD,WeaponGrip.LEFT)
        creature=replace(authored(),usable_hands=(WeaponGrip.LEFT,),weapons=(axe,))
        wire,loaded=self.assert_roundtrip((spec(npc=creature),))
        self.assertEqual(wire[0]['npc']['usable_hands'],['left'])
        self.assertEqual(loaded[0].npc.usable_hands,(WeaponGrip.LEFT,))
        wire[0]['npc']['usable_hands']=[]
        with self.assertRaises(InputError):parse(wire)

    def test_full_ranged_source_retains_unbounded_card_ratings_and_only_supplemental_preparation(self):
        for firearm in (False,True):
            with self.subTest(firearm=firearm):
                source=ranged_creature(firearm=firearm)
                wire,loaded=self.assert_roundtrip((spec(npc=source),))
                raw=wire[0]['npc']
                self.assertEqual(raw['characteristics']['ballistic_skill'],8)
                self.assertEqual(raw['skills']['shooting'],9)
                self.assertEqual(set(raw['ranged']),{'ammunition_supply_confirmed','has_blackpowder_lore','has_blackpowder_kit'})
                self.assertEqual(loaded[0].npc.ranged,source.ranged)
                self.assertEqual(loaded[0].npc.weapons,source.weapons)
                self.assertEqual(raw['ranged']['has_blackpowder_lore'],True if firearm else None)
                if firearm:
                    self.assertFalse(loaded[0].npc.weapons[0].initially_loaded)
                    self.assertTrue(loaded[0].npc.weapons[1].initially_loaded)
                    self.assertEqual(len(loaded[0].npc.weapons),2)

    def test_full_ranged_closed_types_and_whole_inventory_trait_confirmation_are_required(self):
        valid=reinforcements_document((spec(npc=ranged_creature()),))
        invalid=[]
        for field,value in (('ammunition_supply_confirmed',False),('ammunition_supply_confirmed',1),
                ('has_blackpowder_lore',None),('has_blackpowder_lore',False),
                ('has_blackpowder_kit',1),('ballistic_skill',8)):
            raw=deepcopy(valid);raw[0]['npc']['ranged'][field]=value;invalid.append(raw)
        raw=deepcopy(valid);del raw[0]['npc']['ranged']['has_blackpowder_kit'];invalid.append(raw)
        raw=deepcopy(valid);raw[0]['npc']['ranged']=None;invalid.append(raw)
        for raw in invalid:
            with self.subTest(raw=raw),self.assertRaises(InputError):parse(raw)
        bow=reinforcements_document((spec(npc=ranged_creature(firearm=False)),))
        bow[0]['npc']['ranged']['has_blackpowder_lore']=True
        with self.assertRaises(InputError):parse(bow)
        with self.assertRaises(ValidationError):
            self.schema.validate([{**valid[0],'npc':{**valid[0]['npc'],'ranged':{'ballistic_skill':8}}}])

    def test_nonshooting_full_creatures_emit_required_null_preparation_without_inventing_ammunition(self):
        wire,_=self.assert_roundtrip((spec(npc=authored()),))
        self.assertIn('ranged',wire[0]['npc'])
        self.assertIsNone(wire[0]['npc']['ranged'])
        missing=deepcopy(wire);del missing[0]['npc']['ranged']
        with self.assertRaises(InputError):parse(missing)
        with self.assertRaises(ValidationError):self.schema.validate(missing)
        wire[0]['npc']['ranged']={'ammunition_supply_confirmed':True,
            'has_blackpowder_lore':None,'has_blackpowder_kit':None}
        with self.assertRaises(InputError):parse(wire)

    def test_bare_book_reference_missing_stats_skills_and_fabricated_wolf_abilities_are_rejected(self):
        valid=reinforcements_document((spec(),))
        invalid=[]
        raw=deepcopy(valid);raw[0]['npc']={'kind':'white_wolf'};invalid.append(raw)
        raw=deepcopy(valid);del raw[0]['npc']['skills']['charm'];invalid.append(raw)
        raw=deepcopy(valid);del raw[0]['npc']['characteristics']['ballistic_skill'];invalid.append(raw)
        raw=deepcopy(valid);del raw[0]['npc']['usable_hands'];invalid.append(raw)
        raw=deepcopy(valid);raw[0]['npc']['usable_hands']=['both'];invalid.append(raw)
        raw=deepcopy(valid);raw[0]['npc']['white_wolf_abilities']=None;invalid.append(raw)
        raw=deepcopy(valid);raw[0]['npc']['skills']['willpower']=3;invalid.append(raw)
        raw=reinforcements_document((spec(npc=authored()),));raw[0]['npc']['white_wolf_abilities']={'kind':'white_wolf'};invalid.append(raw)
        for raw in invalid:
            with self.subTest(raw=raw),self.assertRaises(InputError):parse(raw)

    def test_closed_variants_reject_unknown_fields_at_every_source_boundary(self):
        valid=reinforcements_document((spec(npc=authored()),))
        paths=((),('npc',),('arrival',),('npc','characteristics'),('npc','skills'),
            ('npc','definition'),('npc','definition','resilience'),('npc','definition','attacks',0),
            ('npc','definition','attacks',0,'test_profile'))
        for path in paths:
            raw=deepcopy(valid);value=raw[0]
            for key in path:value=value[key]
            value['unknown']=True
            with self.subTest(path=path),self.assertRaises(InputError):parse(raw)
            with self.subTest(schema_path=path),self.assertRaises(ValidationError):self.schema.validate(raw)
        raw=reinforcements_document((spec(npc=components()),));raw[0]['npc']['components']['wizard']={}
        with self.assertRaises(InputError):parse(raw)

    def test_exact_json_types_and_boolean_integer_aliases_are_rejected(self):
        for raw in (None,(),{},[True],[object()]):
            with self.subTest(raw=raw),self.assertRaises(InputError):parse(raw)
        valid=reinforcements_document((spec(npc=authored()),))
        for path,value in ((('npc','characteristics','strength'),True),(('npc','skills','melee'),True),
                (('npc','undead'),1),(('npc','can_fly'),0),(('arrival','close_actor_ids'),()),
                (('npc','definition','attacks',0,'test_profile','dice'),True),
                (('npc','definition','attacks',0,'ignores_armour'),1),
                (('npc','definition','attacks',0,'test_profile','dice'),3.0)):
            raw=deepcopy(valid);target=raw[0]
            for key in path[:-1]:target=target[key]
            target[path[-1]]=value
            with self.subTest(path=path),self.assertRaises(InputError):parse(raw)

    def test_enum_unknown_kind_mixed_source_and_duplicate_arrival_aliases_are_rejected(self):
        valid=reinforcements_document((spec(),))
        invalid=[]
        for name,value in (('nature','ghost'),('disposition','default')):
            raw=deepcopy(valid);raw[0][name]=value;invalid.append(raw)
        raw=deepcopy(valid);raw[0]['npc']['components']={};invalid.append(raw)
        raw=deepcopy(valid);raw[0]['arrival']['close_actor_ids']=['priest','priest'];invalid.append(raw)
        raw=deepcopy(valid);raw[0]['arrival']['portal_sides']=[{'boundary_id':'line','side':'first'},
            {'boundary_id':'line','side':'second'}];invalid.append(raw)
        raw=deepcopy(valid);raw.append(deepcopy(raw[0]));invalid.append(raw)
        for raw in invalid:
            with self.subTest(raw=raw),self.assertRaises(InputError):parse(raw)

    def test_writer_refuses_forged_source_cache_and_noncanonical_banks(self):
        value=spec(npc=authored())
        with self.assertRaises(TypeError):reinforcements_document([value])
        with self.assertRaises(ValueError):reinforcements_document((value,value))
        forged=deepcopy(value)
        object.__setattr__(forged.npc.characteristics,'strength',True)
        with self.assertRaises((TypeError,ValueError)):reinforcements_document((forged,))

    def test_errors_keep_current_input_error_type_and_actual_array_path(self):
        raw=reinforcements_document((spec(),))
        raw[0]['arrival']['portal_sides']=[{'boundary_id':'line','side':'unknown'}]
        with self.assertRaises(InputError) as caught:parse(raw)
        self.assertEqual(caught.exception.path,'/faith/reinforcements/0')
        self.assertEqual(caught.exception.schema_version,'1')
        self.assertEqual(caught.exception.code.value,'invalid_input')

    def test_offline_schema_refs_validate_all_source_variants_without_network(self):
        wire=reinforcements_document((spec(identifier='generated',npc=components()),
            spec(identifier='authored',npc=full_attacks()),spec(identifier='wolf')))
        self.schema.validate(wire)
        self.assertEqual(parse([]),())
        self.assertEqual(reinforcements_document(()),[])
