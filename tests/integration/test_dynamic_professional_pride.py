"""Generated buyer purchases require exact physical tools from complete allowed sources."""
from dataclasses import replace
import json
from pathlib import Path
from random import Random
from unittest import TestCase

from tests.unit.test_c26_magic_sources import magic_source
from tests.unit.test_generated_familiar_sources import book_source
from towr.adapters._generated_familiar_json import generated_familiar_sources_document
from towr.adapters._pc_melee_scenario_json import generated_magic_sources_document
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError,parse_dynamic_encounter_request
from towr.domain.tool_inventory_models import ToolItemSource,ToolKind,tool_item_id
from towr.domain.weapon_inventory_models import WeaponItemLocation


def document(*source_ids):
    raw=json.loads(Path('docs/examples/dynamic/combat-surgeon.request.json').read_text())
    raw['npc_count']={'minimum':2,'maximum':2}
    raw['search_space']['allowed_support_sources']=[dict(gm_confirmation_id='gm:artisan',professional_pride=True)]
    raw['scene']['professional_pride_purchases']=[dict(id=f'purchase:{number}',buyer_id='generated-npc:1',
        artisan_id='generated-npc:2',item_id=tool_item_id('generated-npc:1',identifier),
        gm_confirmation_id=f'gm:purchase:{number}') for number,identifier in enumerate(source_ids)]
    return raw


class DynamicProfessionalPrideTests(TestCase):
    def assert_source(self,raw,required,predicate):
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        for seed in range(3):
            composition=tuple(request.sample_npc(Random(seed),index=index) for index in range(2))
            buyer,artisan=composition
            self.assertTrue(artisan.support.professional_pride)
            self.assertTrue(predicate(buyer))
            self.assertTrue(required<= {item.id for item in buyer.tools})
            self.assertTrue(request.space.contains(buyer))
            request.scenario(composition,f'candidate:{seed}')
            mutated=request.space.mutate(buyer,Random(seed),required_pride_tools=required)
            self.assertTrue(required<= {item.id for item in mutated.tools})
            self.assertTrue(request.space.contains(mutated))

    def test_complete_medical_grooming_and_musician_sources(self):
        raw=document('kit','grooming','musicians-gear')
        raw['search_space']['allowed_grooming_kits']=[dict(id='grooming',kind='grooming_kit',hands_required=1,location='carried')]
        raw['search_space']['allowed_talents'].append('battlefield_musician')
        self.assert_source(raw,{'kit','grooming','musicians-gear'},lambda npc:npc.medical is not None)

    def test_complete_acquired_and_familiar_held_grimoires(self):
        fam=book_source()
        carried=replace(fam.wizard,tools=(ToolItemSource('book',ToolKind.GRIMOIRE,1,WeaponItemLocation.CARRIED,None),))
        raw=document('book')
        raw['search_space']['allowed_magic_sources']=generated_magic_sources_document((magic_source(),carried))
        self.assert_source(raw,{'book'},lambda npc:npc.wizard==carried.wizard)
        raw=document('book')
        raw['search_space']['allowed_familiar_sources']=generated_familiar_sources_document((fam,))
        self.assert_source(raw,{'book'},lambda npc:npc.familiar==fam.familiar and npc.wizard==fam.wizard.wizard)

    def test_intrinsic_book_requires_real_court_astronomer(self):
        raw=document('book')
        raw['search_space']['allowed_support_sources'].append(dict(gm_confirmation_id='gm:astronomer',
            spellcasting='court_astronomer',arcane_paraphernalia=True,grimoire=dict(tool_source_id='book',
                spells=['hammerhand','fireball','oaken_shield'],own=True,literacy_confirmed=True)))
        raw['scene']['mixing_winds']=[dict(actor_id='generated-npc:1',round_number=1,dice=1)]
        self.assert_source(raw,{'book'},lambda npc:npc.support is not None and npc.support.grimoire is not None)

    def test_missing_tool_source_is_not_synthesised(self):
        with self.assertRaises((ValueError,DynamicEncounterInputError)):
            parse_dynamic_encounter_request(json.dumps(document('missing')))
