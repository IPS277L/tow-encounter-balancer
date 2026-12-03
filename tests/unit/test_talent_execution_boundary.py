"""Legal descriptions cannot replace missing mandatory execution sources."""
from copy import deepcopy
from dataclasses import replace
import json
from unittest import TestCase
from unittest.mock import Mock,patch

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from tests.unit.test_faith_owner_binding import dynamic_document
from towr.adapters._faith_json import faith_battle_source_document
from towr.adapters._pc_melee_scenario_json import scenario_document,generated_components_document,parse_generated_components
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.adapters.pc_melee_json_errors import PcMeleeInputError
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.pc_melee_models import validate_pc_melee_scenario_source,validate_pc_melee_scenario_admission
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,initial_pc_melee_state,PcMeleeStep
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts,DeityId
from towr.domain.turn_models import CombatSide,CombatTurnStartRequest
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.engine.pc_melee_runner import run_pc_melee_scenario
from towr.rules.turn_resolution import start_combat_turn
from towr.simulation.pc_melee_models import PcMeleeSimulationRequest


FAITH=FaithBattleSource('gm:initial-faith',True,0)
FACTS=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN)


def priest_pc():
    source=make_pc_melee_scenario(max_rounds=1)
    priest=replace(source.party[0],talents=faith_talents(2),faith=FAITH,talent_facts=FACTS)
    return replace(source,party=(priest,))


def priest_npc(*,champion=False):
    source=npc()
    if champion:source=replace(source,injury_policy=TargetInjuryPolicy.CHAMPION,endurance=4)
    return replace(source,talents=faith_talents(2),faith=FAITH,talent_facts=FACTS)


class NoDraw:
    def randint(self,*args):raise AssertionError('incomplete execution sources cannot consume RNG')


class TalentExecutionBoundaryTests(TestCase):
    def test_cached_request_cannot_allocate_rng_or_processes_without_prayer_geometry(self):
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        request=PcMeleeSimulationRequest(make_pc_melee_scenario(max_rounds=1),42,1)
        object.__setattr__(request,'scenario',priest_pc())
        rng=Mock()
        with self.assertRaisesRegex(ValueError,'automatic Prayers require their actual explicit battlefield'):
            run_pc_melee_simulation(request,rng_factory=rng)
        rng.assert_not_called()
        with patch('towr.simulation.pc_melee_process.ProcessPoolExecutor') as pool:
            with self.assertRaisesRegex(ValueError,'automatic Prayers require their actual explicit battlefield'):
                run_pc_melee_simulation_parallel(request,workers=1,batch_size=1)
        pool.assert_not_called()

    def assert_closed(self,source):
        validate_pc_melee_scenario_source(source)
        prepared=prepare_pc_melee_state(source)
        self.assertEqual(prepared.source,source)
        self.assertEqual(prepared.history,())
        self.assertIsNone(prepared.round_state.active_turn)
        for run in (lambda:validate_pc_melee_scenario_admission(source),
                lambda:initial_pc_melee_state(source),
                lambda:PcMeleeSimulationRequest(source,42,1),
                lambda:run_pc_melee_scenario(source,NoDraw())):
            with self.assertRaisesRegex(ValueError,'automatic Prayers require their actual explicit battlefield'):run()
        turn=start_combat_turn(CombatTurnStartRequest('unpaid:turn',prepared.round_state,
            source.pc_activation_order[0]))
        with self.assertRaisesRegex(ValueError,'automatic Prayers require their actual explicit battlefield'):
            PcMeleeStep(prepared,turn)

    def test_real_pc_description_prepares_items_bodies_and_resources_but_cannot_act(self):
        source=priest_pc()
        self.assert_closed(source)
        prepared=prepare_pc_melee_state(source)
        self.assertEqual(prepared.participant('pc').fate,source.party[0].fate)
        self.assertFalse(prepared.participant('pc').injury.dead)
        self.assertEqual(source.party[0].faith,FAITH)

    def test_generated_profile_champion_and_allied_npc_keep_the_same_execution_gate(self):
        base=make_pc_melee_scenario(max_rounds=1)
        for champion in (False,True):
            creature=priest_npc(champion=champion)
            self.assertFalse(hasattr(creature,'fate'))
            with self.subTest(champion=champion,side='enemy'):
                self.assert_closed(replace(base,enemies=(creature.participant('minion1'),)))
            with self.subTest(champion=champion,side='ally'):
                decisions=(MinionDefeatDecision('priest:ally','minion1',NpcDefeatDisposition.KILLED,True),)
                if not champion:
                    decisions=(*decisions,MinionDefeatDecision('minion1','priest:ally',NpcDefeatDisposition.KILLED,True))
                self.assert_closed(replace(base,npc_allies=(creature.participant('priest:ally',
                    side=CombatSide.PLAYERS_AND_ALLIES),),enemy_target_priority=('pc','priest:ally'),
                    npc_defeat_decisions=decisions))

    def test_lossless_serialisation_does_not_replace_missing_execution_geometry(self):
        source=priest_pc()
        raw=scenario_document(source)
        self.assertEqual(raw['party'][0]['faith'],faith_battle_source_document(FAITH))
        request=dict(schema_version='1',kind='pc_melee_simulation',request_id='faith:boundary',
            ruleset='towr-pg1.4-gmg1.1',scenario=raw,simulation=dict(master_seed='42',trials=1),
            execution=dict(mode='sequential'))
        with self.assertRaisesRegex(PcMeleeInputError,'automatic Prayers require their actual explicit battlefield'):
            parse_pc_melee_simulation_request(json.dumps(request))
        creature=priest_npc()
        encoded=generated_components_document(creature)
        decoded=parse_generated_components(encoded,path_prefix='/source',error_type=PcMeleeInputError)
        self.assertEqual(decoded,creature)

    def test_dynamic_preflight_and_candidate_builder_cannot_skip_scope_with_custom_simulation(self):
        request=parse_dynamic_encounter_request(json.dumps(dynamic_document())).request
        member=request.party[0]
        priest=replace(member,talents=(*member.talents,*faith_talents(2,deity=DeityId.MORR)),faith=FAITH,talent_facts=FACTS)
        with self.assertRaisesRegex(ValueError,'Morr weapon Favour requires actual creature nature'):
            replace(request,party=(priest,*request.party[1:]))
        # The application builder itself is an execution boundary, including
        # callers which inject an aggregate simulator rather than the runner.
        with self.assertRaisesRegex(ValueError,'Morr weapon Favour requires actual creature nature'):
            request.scenario((replace(priest_npc(),talents=faith_talents(2,deity=DeityId.MORR)),),'candidate:unfinished')

    def test_cached_descriptors_retain_requirement_and_funding_validation(self):
        source=priest_pc()
        for field,value in (('faith',None),('talent_facts',None)):
            forged=deepcopy(source)
            object.__setattr__(forged.party[0],field,value)
            with self.subTest(field=field),self.assertRaises((TypeError,ValueError)):
                prepare_pc_melee_state(forged)
