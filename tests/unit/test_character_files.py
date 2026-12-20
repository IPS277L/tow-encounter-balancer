import json
from pathlib import Path
import unittest
from tests.support.talent_sources import paid_talent_document
from towr.domain.talent_catalog import TalentId

from tests.support.armour_fixtures import armour_document

from towr.adapters.character_files import parse_character_file
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError


class CharacterFileTests(unittest.TestCase):
    def player(self):
        return json.loads(Path('docs/examples/dynamic/search.request.json').read_text('utf-8'))['party'][0]

    def npc(self):
        return dict(weapon_skill=3, strength=4, toughness=3, agility=2, melee=4,
            athletics=3, defence=5, weapons=[dict(id='weapon',weapon='dagger',location='held',hand='left')],
            armour=armour_document(body=('light_armour',),benefit='light_armour',shield='shield'),
            abilities=['drained_on_hit'],talents=[], mount=None,
            rider_kind=None,agilulf_code_confirmed=None,throwing=None,brawn=None,ballistic_skill=None)

    def test_player_roundtrip_preserves_inventory_and_unimplemented_draft(self):
        player = self.player()
        player['equipment']['weapons'].append(dict(id='spare', weapon='glaive', location='carried'))
        player['equipment']['armour'].append(dict(id='heavy', kind='heavy_armour', location='carried'))
        player['consumables'] = [dict(id='potion', kind='enhancement_potion', quantity=3,
            characteristic='ballistic_skill')]
        player['talents'] = [paid_talent_document(TalentId.LUCKY),paid_talent_document(TalentId.MIGHTY_BLOW)]
        self.assertEqual(parse_character_file('\ufeff' + json.dumps(player), 'player'), player)
        self.assertEqual(parse_character_file(b'\xef\xbb\xbf' + json.dumps(player).encode(), 'player'), player)

    def test_npc_roundtrip_is_a_profile_without_report_or_derived_state(self):
        npc = self.npc()
        self.assertEqual(parse_character_file(json.dumps(npc), 'npc'), npc)
        for field in ('damage', 'resilience', 'win_rate', 'trials', 'schema_version'):
            with self.subTest(field=field), self.assertRaises(DynamicEncounterInputError):
                parse_character_file(json.dumps({**npc, field: 1}), 'npc')

    def test_all_six_weapons_and_independent_shield_survive_character_files(self):
        for weapon in ('staff','dagger','axe','sword','warhammer','morning_star'):
            for shield in (False,True):
                npc = dict(self.npc(),weapons=[dict(id='weapon',weapon=weapon,location='held',hand='left')],defence=6,
                    armour=armour_document(shield='shield' if shield else None))
                with self.subTest(weapon=weapon,shield=shield):
                    self.assertEqual(parse_character_file(json.dumps(npc),'npc'),npc)
        for changes in (dict(defence=True),dict(defence=1),dict(armour=armour_document(shield=1))):
            with self.subTest(changes=changes),self.assertRaises(DynamicEncounterInputError):
                parse_character_file(json.dumps(dict(self.npc(),**changes)),'npc')

    def test_enchanted_inventory_roundtrips_both_character_families(self):
        items=dict(tankard=True,whisper_uses=[dict(id='bottle',round_number=1)],
            flying_carpet=True,carpet_dismount_rounds=[2],gauntlet=True,
            gauntlet_challenges=[dict(id='duel',round_number=1,target_id='opponent')])
        supply=[dict(id='enhance',kind='enhancement_potion',quantity=2,characteristic='reason')]
        player=self.player()
        player['equipment']['enchanted_items']=items
        player['consumables']=supply
        npc=dict(self.npc(),enchanted_items=items,consumables=supply,reason=3)
        for kind,document in (('player',player),('npc',npc)):
            self.assertEqual(parse_character_file(json.dumps(document),kind),document)

    def test_ring_and_horn_character_drafts_roundtrip_with_explicit_music_lore(self):
        items={'ring_of_taal':{'strictures_observed':True,'casts':[{'id':'cast','round_number':1}]},
            'silver_horn':True,'silver_horn_uses':[{'id':'horn','round_number':2,'recipients':[
                {'actor_id':'ally','choice':'remove_broken'}]}]}
        player=self.player()
        player['equipment']['enchanted_items']=items
        player['characteristics']['fellowship']=3
        player['skills']['leadership']=4
        player['talent_facts']={'lores':[{'id':'music','magic':False}]}
        npc=dict(self.npc(),enchanted_items=items,fellowship=3,leadership=4,
            talent_facts={'lores':[{'id':'music','magic':False}]})
        for kind,document in (('player',player),('npc',npc)):
            self.assertEqual(parse_character_file(json.dumps(document),kind),document)
            document['talent_facts']['lores']=[]
            with self.assertRaises(DynamicEncounterInputError):
                parse_character_file(json.dumps(document),kind)

    def test_hail_character_draft_requires_its_real_sturdy_bow(self):
        player=self.player()
        player['equipment']['weapons'].append(dict(id='bow',weapon='warbow',location='carried'))
        player['equipment']['enchanted_items']={'hail_arrows':[
            {'id':'arrow','round_number':1,'weapon_source_id':'bow','target_id':'opponent'}]}
        self.assertEqual(parse_character_file(json.dumps(player),'player'),player)
        player['equipment']['weapons'][-1]['weapon']='shortbow'
        with self.assertRaises(DynamicEncounterInputError):
            parse_character_file(json.dumps(player),'player')
        player['equipment']['enchanted_items']['hail_arrows'][0]['sturdy_bow_confirmation_id']='gm:bow'
        self.assertEqual(parse_character_file(json.dumps(player),'player'),player)

    def test_wrong_family_and_invalid_source_values_are_rejected(self):
        cases = [('player', self.npc()), ('npc', self.player()), ('player', []),
            ('npc', {**self.npc(), 'melee': True}), ('npc', {**self.npc(), 'athletics': 7}),
            ('npc', {**self.npc(), 'strength': 0}), ('npc', {**self.npc(), 'abilities': ['unknown']}),
            ('npc', {**self.npc(), 'weapons': [dict(id='weapon',weapon='great_sword',location='held',hand='left')]})]
        for kind, document in cases:
            with self.subTest(kind=kind, document=document), self.assertRaises(DynamicEncounterInputError):
                parse_character_file(json.dumps(document), kind)

    def test_strict_json_rejects_duplicate_keys_float_tokens_and_nonfinite(self):
        raw = json.dumps(self.npc())
        for bad in ('{', raw.replace('"strength": 4', '"strength": 4, "strength": 5'),
                raw.replace('"strength": 4', '"strength": 4.0'),
                raw.replace('"strength": 4', '"strength": NaN')):
            with self.subTest(raw=bad), self.assertRaises(DynamicEncounterInputError):
                parse_character_file(bad, 'npc')
        with self.assertRaises(ValueError):
            parse_character_file(raw, 'unknown')

    def test_duplicate_item_ids_and_talent_names_are_rejected(self):
        player = self.player()
        player['consumables'] = [dict(id=player['equipment']['weapons'][0]['id'],
            kind='healing_potion', quantity=1, characteristic=None)]
        with self.assertRaises(DynamicEncounterInputError):
            parse_character_file(json.dumps(player), 'player')
        player['consumables'] = []
        player['talents'] = [paid_talent_document(TalentId.LUCKY),paid_talent_document(TalentId.LUCKY)]
        with self.assertRaises(DynamicEncounterInputError):
            parse_character_file(json.dumps(player), 'player')
