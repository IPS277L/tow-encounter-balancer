"""Current GM scene facts survive native/dynamic JSON without opening Faith."""
from dataclasses import replace
import json
from unittest import TestCase
from unittest.mock import patch

from tests.support.faith_terminal_facts import terminal_facts
from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.unit.test_faith_owner_binding import dynamic_document
from towr.adapters._faith_json import faith_scene_context_document
from towr.adapters._pc_melee_scenario_json import scenario_document
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.adapters.pc_melee_json_errors import PcMeleeInputError
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request,DynamicEncounterInputError
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithSceneContext
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.domain.ranged_weapon_profiles import RangedWeaponRange


def context(actor):
    return FaithSceneContext('gm:initial-scene',
        (FaithConsciousnessFact('gm:conscious',actor,True),),terminal_facts(actor))


def native_document():
    source=make_pc_melee_scenario(max_rounds=1)
    source=replace(source,party=tuple(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT) for member in source.party),
        facts=replace(source.facts,can_leave_zone=True),battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,
        RangedWeaponRange.LONG,faith_context=context('pc')))
    return dict(schema_version='1',kind='pc_melee_simulation',request_id='faith:scene',
        ruleset='towr-pg1.4-gmg1.1',scenario=scenario_document(source),
        simulation=dict(master_seed='42',trials=1),execution=dict(mode='sequential'))


class FaithSceneJsonTests(TestCase):
    def test_one_ordinary_scene_keeps_sequential_and_spawned_trials_identical(self):
        from towr.simulation.pc_melee_models import PcMeleeSimulationRequest
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        source=parse_pc_melee_simulation_request(json.dumps(native_document())).request.scenario
        request=PcMeleeSimulationRequest(source,42,2)
        sequential=run_pc_melee_simulation(request)
        parallel=run_pc_melee_simulation_parallel(request,workers=1,batch_size=1)
        self.assertEqual(parallel,sequential)
        self.assertEqual(len(parallel.records),2)

    def test_native_source_roundtrip_keeps_gm_facts_and_omits_unused_context(self):
        document=native_document()
        decoded=parse_pc_melee_simulation_request(json.dumps(document)).request.scenario
        self.assertEqual(decoded.battlefield.faith_context,context('pc'))
        self.assertEqual(scenario_document(decoded),document['scenario'])
        empty=replace(decoded,battlefield=replace(decoded.battlefield,faith_context=None))
        self.assertNotIn('faith_context',scenario_document(empty)['battlefield'])

    def test_dynamic_source_accepts_facts_without_executing_a_search(self):
        document=dynamic_document();actor=document['party'][0]['actor_id']
        document['scene']['faith_context']=faith_scene_context_document(context(actor))
        with patch('towr.adapters.dynamic_encounter_json.search_dynamic_encounter') as search:
            decoded=parse_dynamic_encounter_request(json.dumps(document))
        search.assert_not_called()
        self.assertEqual(decoded.request.battlefield.faith_context,context(actor))
        self.assertFalse(any(member.faith is not None for member in decoded.request.party))

    def test_missing_malformed_and_foreign_context_remain_explicit_errors(self):
        for family in ('native','dynamic'):
            for mutation in ('extra','missing','boolean','foreign'):
                with self.subTest(family=family,mutation=mutation):
                    document=native_document() if family=='native' else dynamic_document()
                    scene=document['scenario']['battlefield'] if family=='native' else document['scene']
                    actor='pc' if family=='native' else document['party'][0]['actor_id']
                    raw=faith_scene_context_document(context(actor))
                    if mutation=='extra':raw['automatic_conscious']=True
                    elif mutation=='missing':del raw['consciousness']
                    elif mutation=='boolean':raw['consciousness'][0]['conscious']=1
                    else:raw['consciousness'][0]['actor_id']='absent:participant'
                    scene['faith_context']=raw
                    error=PcMeleeInputError if family=='native' else DynamicEncounterInputError
                    parse=parse_pc_melee_simulation_request if family=='native' else parse_dynamic_encounter_request
                    with self.assertRaises(error):parse(json.dumps(document))

    def test_dynamic_initial_facts_bind_to_actual_possible_participants(self):
        command=parse_dynamic_encounter_request(json.dumps(dynamic_document()))
        request=command.request
        guaranteed='generated-npc:'+str(request.minimum_npcs)
        accepted=replace(request,battlefield=replace(request.battlefield,faith_context=context(guaranteed)))
        self.assertEqual(accepted.battlefield.faith_context,context(guaranteed))
        optional='generated-npc:'+str(request.minimum_npcs+1)
        conditional=replace(request,battlefield=replace(request.battlefield,faith_context=context(optional)))
        from random import Random
        rng=Random(42)
        composition=tuple(conditional.sample_npc(rng,index=index) for index in range(request.minimum_npcs))
        scenario=conditional.scenario(composition,'conditional:absent')
        self.assertFalse(scenario.battlefield.faith_context.consciousness)
        self.assertFalse(scenario.battlefield.faith_context.terminal_wounds)
        complete=conditional.scenario((*composition,conditional.sample_npc(rng,index=request.minimum_npcs)),
            'conditional:present')
        self.assertEqual(complete.battlefield.faith_context,context(optional))
        absent='generated-npc:'+str(request.maximum_npcs+1)
        with self.assertRaisesRegex(ValueError,'outside the possible composition'):
            replace(request,battlefield=replace(request.battlefield,faith_context=context(absent)))

    def test_semantically_invalid_terminal_anatomy_is_not_repaired_by_the_codec(self):
        document=native_document()
        row=document['scenario']['battlefield']['faith_context']['terminal_wounds'][0]
        row['usable_hands']=['left','right'] # the GM source also declares a crushed left arm
        with self.assertRaises(PcMeleeInputError) as caught:
            parse_pc_melee_simulation_request(json.dumps(document))
        self.assertIn('/scenario/battlefield/faith_context',caught.exception.path)
