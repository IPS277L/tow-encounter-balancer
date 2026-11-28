"""Both result families must retain NPC magic accounting, including allies."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import scene
from tests.support.pc_magic_scenarios import magic_scenario
from tests.support.pc_tactics_fixtures import automatic_source
from towr.adapters._pc_melee_scenario_json import scenario_document
from towr.adapters.dynamic_encounter_json import _validator


class MagicSummaryPresenceTests(TestCase):
    def test_free_dispeller_without_any_wizard_still_requires_own_magic_accounting(self):
        from tests.support.talent_sources import free_talent
        from tests.unit.test_talent_actor_source import npc
        from towr.domain.talent_catalog import TalentId
        base=automatic_source(pc_count=1,enemy_count=1,rounds=1)
        member=replace(base.party[0],talents=(free_talent(TalentId.DISPELLER),),
            pc=replace(base.party[0].pc,reason=3,willpower=5))
        player_source=replace(base,party=(member,))
        creature=replace(npc(),reason=3,willpower=5,talents=(free_talent(TalentId.DISPELLER),))
        npc_source=replace(base,enemies=(creature.participant('minion1'),))
        validator=_validator('result').evolve(schema={
            '$ref':'urn:towr:pc-melee:common:1#/$defs/magicSummaryPresence'})
        for source in (player_source,npc_source):
            with self.subTest(role=source.party[0].talents):
                document=dict(request=dict(scenario=scenario_document(source)),summary=dict(magic_counts=[]))
                self.assertTrue(validator.is_valid(document))
                document['summary']={}
                self.assertFalse(validator.is_valid(document))

    def test_presence_follows_actual_magic_sources_on_either_side(self):
        common = json.loads(Path('src/towr/adapters/schemas/dynamic-encounter-common.schema.json').read_bytes())
        dynamic = next(rule for rule in common['$defs']['candidate']['allOf']
                       if rule.get('then', {}).get('required') == ['magic_counts'])
        schemas = (
            (dynamic, lambda source, counts: dict(replay=dict(scenario=source), **counts)),
            ({'$ref': 'urn:towr:pc-melee:common:1#/$defs/magicSummaryPresence'},
             lambda source, counts: dict(request=dict(scenario=source), summary=counts)),
        )
        for source, has_magic in ((magic_scenario(), True), (scene(), True),
                                  (scene(ally=True, champion=True), True), (automatic_source(), False)):
            wire = scenario_document(source)
            for schema, document in schemas:
                validator = _validator('result').evolve(schema=schema)
                with self.subTest(source=source.id, schema=schema):
                    self.assertEqual(validator.is_valid(document(wire, {'magic_counts': []})), has_magic)
                    self.assertEqual(validator.is_valid(document(wire, {})), not has_magic)
                    # A null optional magic source is absence, not a phantom caster.
                    without = deepcopy(wire)
                    for pc in without['party']:
                        pc['wizard'] = None
                    for npc in without['enemies']:
                        components = npc['definition'].get('generated_components')
                        if components is not None:
                            components.pop('magic', None)
                    for ally in without.get('npc_allies', []):
                        ally['npc'].pop('magic', None)
                    self.assertTrue(validator.is_valid(document(without, {})))
