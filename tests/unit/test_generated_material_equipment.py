"""Physical spell targets constrain the generated source and its mutations."""
from copy import deepcopy
import json
from pathlib import Path
from random import Random
from unittest import TestCase

from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError, parse_dynamic_encounter_request
from towr.application.dynamic_encounter import NpcSearchSpace
from towr.application.generated_initial_spell_equipment import generated_npc_matches_spell_items
from towr.domain.armour_models import BodyArmour, HelmetKind, ShieldKind
from towr.domain.generated_npc_models import GeneratedWeapon
from towr.domain.pc_mount_models import CombatMount
from towr.domain.pc_rust_models import RustObjectKind
from towr.domain.weapon_catalog import MAGIC_WEAPON_KINDS, WeaponKind


def material_document():
    document = json.loads(Path('docs/examples/dynamic/npc-magic.request.json').read_text(encoding='utf-8'))
    document['npc_count'] = dict(minimum=2, maximum=3)
    document['search_space'].update(weapon=['sword', 'dragon_bow', 'crossbow'], weapon_count=[0, 1, 2],
        armour=[None, 'light_armour'], helmet=[None, 'helmet', 'helm_of_the_hunt'],
        shield=[None, 'shield', 'briarroot_shield'], mount=[None, 'horse'], barding=[False, True])
    target = 'generated-npc:2'
    document['scene']['rust_objects'] = [dict(id=kind, kind=kind, owner_id=target,
        gm_confirmation_id=f'gm:{kind}') for kind in ('body_armour', 'helmet', 'shield', 'barding')]
    document['scene']['rust_objects'].append(dict(id='blade', kind='weapon', owner_id=target,
        weapon_source_id='item:2', gm_confirmation_id='gm:blade'))
    document['scene']['smash_objects'] = [dict(id='weapon', caster_id='pc', owner_id='generated-npc:1',
        weapon_source_id='item:1', touch_confirmed=True, mundane_confirmed=True, size_or_part_confirmed=True,
        gm_confirmation_id='gm:weapon', thresholds=[dict(minimum_potency=1, damage='disabled')])]
    return document


class GeneratedMaterialEquipmentTests(TestCase):
    def test_exact_source_targets_survive_sampling_and_mutation(self):
        command = parse_dynamic_encounter_request(json.dumps(material_document()))
        request = command.request
        self.assertEqual(request._initial_spell_fixed_prefix(), 2)
        rng = Random(23)
        for index in range(2):
            required = request._required_spell_items(index)
            armour = request._required_rust_armour(index)
            for _ in range(5):
                npc = request.sample_npc(rng, index=index)
                for _ in range(2):
                    self.assertTrue(request.space.contains(npc))
                    self.assertTrue(generated_npc_matches_spell_items(npc, required, required_rust_armour=armour))
                    target = npc.weapons[index]
                    self.assertEqual((target.id, target.quantity), (f'item:{index+1}', 1))
                    self.assertNotIn(target.kind, MAGIC_WEAPON_KINDS)
                    if index == 1:
                        self.assertEqual(npc.armour.body, (BodyArmour.LIGHT,))
                        self.assertIs(npc.armour.helmet, HelmetKind.HELMET)
                        self.assertIs(npc.armour.shield, ShieldKind.SHIELD)
                        self.assertTrue(npc.armour.barding)
                        self.assertIs(npc.mount, CombatMount.HORSE)
                    npc = request.space.mutate(npc, rng, required_spell_items=required, required_rust_armour=armour)
        first = request.sample_npc(rng, index=0)
        second = request.sample_npc(rng, index=1)
        request.scenario((first, second), 'material:minimum')
        request.scenario((first, second, request.sample_npc(rng, index=2)), 'material:maximum')

    def test_invalid_scene_or_incompatible_search_space_is_rejected_before_trials(self):
        document = material_document()
        for changes in (dict(weapon=['dragon_bow']), dict(weapon_count=[1]), dict(helmet=[None]),
                dict(armour=[None]), dict(shield=[None]), dict(barding=[False])):
            with self.subTest(changes=changes):
                bad = deepcopy(document)
                bad['search_space'].update(changes)
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(bad))
        for changes in (dict(owner_id='generated-npc:3'), dict(unit_index=1), dict(weapon_source_id='missing')):
            with self.subTest(changes=changes):
                bad = deepcopy(document)
                bad['scene']['rust_objects'][-1].update(changes)
                with self.assertRaises(DynamicEncounterInputError):
                    parse_dynamic_encounter_request(json.dumps(bad))

    def test_overlapping_named_and_ammunition_requirements_share_the_actual_unit(self):
        space = NpcSearchSpace(weapon=(GeneratedWeapon.SWORD, GeneratedWeapon.CROSSBOW, GeneratedWeapon.DRAGON_BOW),
            weapon_count=(1,), shield=(None,), allowed_talents=())
        named = ('item:1', frozenset((WeaponKind.SWORD, WeaponKind.CROSSBOW)))
        another = ('item:1', frozenset((WeaponKind.SWORD, WeaponKind.DRAGON_BOW)))
        rng = Random(5)
        npc = space.sample(rng, required_spell_items=(named, another))
        self.assertIs(npc.weapons[0].kind, WeaponKind.SWORD)
        with self.assertRaises(ValueError):
            space.sample(rng, required_spell_items=(named, another, (None, frozenset((WeaponKind.CROSSBOW,)))))
        npc = space.sample(rng, required_spell_items=(named, (None, frozenset((WeaponKind.CROSSBOW,)))))
        self.assertIs(npc.weapons[0].kind, WeaponKind.CROSSBOW)
