"""Current JSON1 samples and real search for confirmed NPC-specific sources."""
from copy import deepcopy
import json
from pathlib import Path
from random import Random
from unittest import TestCase

from towr.adapters.dynamic_encounter_json import (
    parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result,
)
from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
from towr.domain.pc_magic_source_models import PcSpellId


def document():
    raw=json.loads(Path('docs/examples/dynamic/brawn.request.json').read_text())
    raw['npc_count']={'minimum':1,'maximum':1}
    raw['max_rounds']=1
    raw['targets']['started_rounds']={'numerator':1,'denominator':1}
    raw['search_space']['mount']=[None]
    return raw


class DynamicNpcSpecialSourcesTests(TestCase):
    def assert_search(self, raw, predicate):
        command=parse_dynamic_encounter_request(json.dumps(raw))
        request=command.request
        for seed in range(3):
            npc=request.sample_npc(Random(seed),index=0)
            self.assertTrue(predicate(npc))
            request.scenario((npc,),f'test:{seed}')
        result=execute_dynamic_encounter(command)
        self.assertTrue(result.finalists)
        self.assertTrue(all(predicate(row.composition[0]) for row in (*result.explored,*result.validations)))
        encoded=json.loads(encode_dynamic_encounter_result(command,result))
        self.assertEqual(encoded['source_request'],raw)
        return result

    def test_environmental_declaration_requires_actual_swarm(self):
        raw=document()
        raw['search_space']['allowed_swarm_sources']=[dict(extermination_successes=5,gm_confirmation_id='gm:swarm')]
        raw['scene']['swarm_environmental_tests']=[dict(actor_id='pc',target_id='generated-npc:1',
            round_number=1,skill='athletics',gm_confirmation_id='gm:fire')]
        result=self.assert_search(raw,lambda npc:npc.swarm is not None)
        process=deepcopy(raw)
        process['execution']=dict(mode='process',workers=1)
        self.assertEqual(result,execute_dynamic_encounter(parse_dynamic_encounter_request(json.dumps(process))))

    def test_giant_declaration_requires_actual_table(self):
        raw=document()
        raw['search_space'].update(injury_policy=['monstrosity'],wound_limit=[6],
            allowed_monstrosity_sources=[dict(size=2,reaction='unsteady',gm_confirmation_id='gm:giant',giant_attacks=True)])
        raw['scene']['giant_throws']=[dict(actor_id='generated-npc:1',zone_id='arena:zone:0',
            round_number=1,gm_confirmation_id='gm:throw')]
        self.assert_search(raw,lambda npc:npc.monstrosity is not None and npc.monstrosity.giant_attacks)

    def test_declared_casting_choice_requires_actual_necromancer(self):
        raw=document()
        raw['search_space'].update(injury_policy=['champion'],allowed_support_sources=[
            dict(gm_confirmation_id='gm:necromancer',spellcasting='necromancer',arcane_paraphernalia=True)])
        raw['scene']['mixing_winds']=[dict(actor_id='generated-npc:1',round_number=1,dice=1)]
        self.assert_search(raw,lambda npc:npc.support is not None and npc.support.spellcasting is NpcSpellcastingKind.NECROMANCER)

    def test_vampire_weakness_needs_vampire_even_without_paraphernalia(self):
        raw=document()
        raw['search_space'].update(injury_policy=['champion'],allowed_support_sources=[
            dict(gm_confirmation_id='gm:vampire',spellcasting='vampire',arcane_paraphernalia=False)])
        raw['scene']['vampire_weaknesses']=[dict(caster_id='generated-npc:1',gm_confirmation_id='gm:garlic',
            kind='garlic',round_number=1,source_id='garlic:exposure')]
        self.assert_search(raw,lambda npc:npc.support is not None and npc.support.spellcasting is NpcSpellcastingKind.VAMPIRE)

    def test_greenskin_mount_components_respect_actual_rider_kind(self):
        for mount,rider,incompatible in (('giant_wolf','goblin','orc'),('giant_spider','goblin','orc'),
                ('giant_boar','orc','goblin')):
            with self.subTest(mount=mount):
                raw=document()
                raw['search_space'].update(mount=[mount],rider_kind=[rider],allowed_support_sources=[
                    dict(gm_confirmation_id='gm:wrong-kind',**{incompatible:True})])
                self.assert_search(raw,lambda npc:npc.mount.value==mount and npc.rider_kind.value==rider and npc.support is None)

    def test_tanglefoot_source_and_declared_vegetation(self):
        raw=document()
        raw['search_space']['allowed_support_sources']=[dict(gm_confirmation_id='gm:taal',taals_favour=True,tanglefoot=True)]
        raw['scene']['wilderness_zones']=[dict(index=0,gm_confirmation_id='gm:woods',wilderness=True,woodland=True,vegetation=True)]
        raw['scene']['innate_tanglefoot']=[dict(actor_id='generated-npc:1',round_number=1,zone=0,gm_confirmation_id='gm:tangle')]
        self.assert_search(raw,lambda npc:npc.support is not None and npc.support.tanglefoot)

    def test_swamp_breath_requires_actual_troll_hag(self):
        raw=document()
        raw['search_space'].update(injury_policy=['monstrosity'],wound_limit=[5],
            allowed_monstrosity_sources=[dict(size=1,reaction='monstrous_regeneration',gm_confirmation_id='gm:hag',unwounded_casting_bonus=True)],
            allowed_support_sources=[dict(gm_confirmation_id='gm:hag-spellcaster',spellcasting='troll_hag',arcane_paraphernalia=False)])
        raw['scene']['monster_breaths']=[dict(actor_id='generated-npc:1',round_number=1,zone=0,gm_confirmation_id='gm:breath')]
        self.assert_search(raw,lambda npc:npc.support is not None and npc.support.spellcasting is NpcSpellcastingKind.TROLL_HAG)

    def test_hermit_twin_requires_actual_hermit_source(self):
        raw=document()
        raw['party'][0]['characteristics']['reason']=4
        raw['party'][0]['skills']['willpower']=4
        raw['search_space'].update(injury_policy=['champion'],allowed_support_sources=[
            dict(gm_confirmation_id='gm:hermit',spellcasting='hermit_witch',arcane_paraphernalia=True)])
        raw['scene']['shimmering_twins']=[dict(caster_id='generated-npc:1',zone=0,gm_confirmation_id='gm:twin')]
        self.assert_search(raw,lambda npc:npc.support is not None and npc.support.spellcasting is NpcSpellcastingKind.HERMIT_WITCH)

    def test_court_astronomer_generated_actual_book(self):
        raw=document()
        raw['search_space'].update(injury_policy=['champion'],allowed_support_sources=[dict(
            gm_confirmation_id='gm:astronomer',spellcasting='court_astronomer',arcane_paraphernalia=True,
            grimoire=dict(tool_source_id='book',spells=['hammerhand','fireball','oaken_shield'],own=True,literacy_confirmed=True))])
        raw['scene']['mixing_winds']=[dict(actor_id='generated-npc:1',round_number=1,dice=1)]
        self.assert_search(raw,lambda npc:npc.support is not None and any(tool.id=='book' for tool in npc.tools))

    def test_natural_combat_generated_source(self):
        raw=document()
        raw['search_space'].update(weapon_count=[0],allowed_natural_combat_sources=[dict(
            gm_confirmation_id='gm:boar',attacks=[dict(id='tusks',skill='melee',damage_modifier=0,charge_bonus=True)],
            natural_armour=2,speed='fast')])
        request=parse_dynamic_encounter_request(json.dumps(raw)).request
        candidates=[request.sample_npc(Random(seed),index=0) for seed in range(10)]
        natural=next(row for row in candidates if row.natural_combat is not None)
        self.assertTrue(request.space.contains(natural))
        self.assertEqual(len(natural.participant('beast').definition.protection),1)
        request.scenario((natural,),'natural')
        execute_dynamic_encounter(parse_dynamic_encounter_request(json.dumps(raw)))

    def test_changeling_declaration_preserves_humanoid_profile(self):
        raw=document()
        raw['party'][0]['characteristics']['initiative']=4
        raw['party'][0]['skills']['awareness']=4
        raw['scene']['changelings']=[dict(actor_id='generated-npc:1',gm_confirmation_id='gm:disguise',
            humanoid_identity_id='merchant',observations=[dict(observer_id='pc',round_number=1,prepared=True)])]
        self.assert_search(raw,lambda npc:npc.natural_combat is None and npc.swarm is None and npc.monstrosity is None)

    def test_declared_ogre_requires_rough_shove(self):
        raw=document()
        raw['search_space'].update(injury_policy=['brute'],wound_limit=[3],allowed_natural_combat_sources=[dict(
            gm_confirmation_id='gm:ogre',usable_hands=True,speed='fast',attacks=[dict(id='rough-shove',skill='brawn',damage_modifier=0,rough_shove=True)])])
        raw['scene']['ogre_throws']=[dict(actor_id='generated-npc:1',round_number=1,zone_id='arena:zone:0',gm_confirmation_id='gm:throw')]
        self.assert_search(raw,lambda npc:npc.natural_combat is not None and npc.natural_combat.attacks[0].rough_shove)

    def test_declared_thief_requires_source_and_actual_test_skills(self):
        raw=document()
        raw['party'][0]['characteristics']['initiative']=4
        raw['party'][0]['skills']['awareness']=4
        raw['search_space']['allowed_support_sources']=[dict(gm_confirmation_id='gm:thief',now_you_see_me=True,thieving_blighter=True)]
        raw['scene']['thievable_items']=[dict(id='purse',owner_id='pc',kind='coin',gm_confirmation_id='gm:purse')]
        raw['scene']['thieving_blighter_attempts']=[dict(thief_id='generated-npc:1',owner_id='pc',round_number=1,item_id='purse',gm_confirmation_id='gm:theft')]
        self.assert_search(raw,lambda npc:npc.support is not None and npc.support.thieving_blighter and npc.stealth is not None and npc.dexterity is not None)

    def test_declared_grudge_requires_source(self):
        raw=document()
        raw['search_space']['allowed_support_sources']=[dict(gm_confirmation_id='gm:miner',grudges_to_settle=True,down_in_the_dark=True)]
        raw['scene']['npc_grudge_policies']=[dict(actor_id='generated-npc:1',focus_actor_id='pc')]
        self.assert_search(raw,lambda npc:npc.support is not None and npc.support.grudges_to_settle)

    def test_group_retreat_zero_actions_is_defeat_without_death(self):
        raw=document()
        raw['scene']['group_retreat']=dict(id='retreat',gm_confirmation_id='gm:retreat',round_number=1,
            initiator_id='pc',consenting_pc_ids=['pc'])
        command=parse_dynamic_encounter_request(json.dumps(raw))
        result=execute_dynamic_encounter(command)
        encoded=json.loads(encode_dynamic_encounter_result(command,result))
        self.assertTrue(result.finalists)
        self.assertIn('party_retreated_count',json.dumps(encoded))
