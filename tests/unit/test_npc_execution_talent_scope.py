"""Descriptive NPC Talents never bypass a bounded execution owner's scope."""
from copy import deepcopy
from dataclasses import replace
from importlib import import_module
from unittest import TestCase
from unittest.mock import Mock, patch

from tests.support.talent_sources import paid_talent,free_talent
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_m6_npc_melee_scenario import scenario as melee_scenario
from tests.unit.test_m2_npc_ranged_scenario import scenario as ranged_scenario
from tests.unit.test_m7_npc_mixed_scenario import scenario as mixed_scenario
from tests.unit.test_m8_npc_magic_scenario import scenario as magic_scenario
from towr.domain.npc_roster_models import NpcRoster
from towr.domain.talent_catalog import TalentId,TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts


FAMILIES=(('melee','Melee',melee_scenario),('ranged','Ranged',ranged_scenario),
    ('mixed','Mixed',mixed_scenario),('magic','Magic',magic_scenario))


def attach_legal_talents(source,talents):
    """Change one cached source to a separately legal descriptive acquisition.

    The final participant exercises whole-roster admission, independent of
    which actor/target would be selected for a first attack.
    """
    initial=source.initial
    roster=initial.roster if hasattr(initial,'roster') else initial.current.state.roster
    row=roster.participants[-1]
    definition=replace(row.definition,id=row.definition.id+':descriptive-talents',talents=talents,
        talent_facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN))
    replace(definition)  # The descriptor really is legal, not a forged Talent flag.
    replacement=replace(row,definition=definition,state=replace(row.state,definition_id=definition.id))
    roster=NpcRoster((*roster.participants[:-1],replacement))
    if hasattr(initial,'roster'):
        object.__setattr__(initial,'roster',roster)
        object.__setattr__(initial.champion_attack,'roster',roster)
    else:
        object.__setattr__(source,'initial',replace(initial,
            current=replace(initial.current,state=replace(initial.current.state,roster=roster))))
    return source


class NpcExecutionTalentScopeTests(TestCase):
    def test_faith_and_other_unconnected_descriptors_rejected_by_scenario_readmission(self):
        for kind,_,builder in FAMILIES:
            for talents in (faith_talents(1),(paid_talent(TalentId.MAGIC_RESISTANCE),)):
                with self.subTest(kind=kind,talent=talents[0].id):
                    source=attach_legal_talents(builder(),talents)
                    with self.assertRaisesRegex(ValueError,'Talent execution'):
                        replace(source)

    def test_actual_runner_rejects_cached_faith_before_rng_or_any_round_work(self):
        for kind,_,builder in FAMILIES:
            with self.subTest(kind=kind):
                source=attach_legal_talents(builder(),faith_talents(1))
                runner=import_module('towr.engine.npc_'+kind+'_scenario_runner')
                rng=Mock()
                with self.assertRaisesRegex(ValueError,'Talent execution'):
                    getattr(runner,'run_npc_'+kind+'_scenario')(source,rng)
                rng.randint.assert_not_called()

    def test_parse_and_balance_request_preflight_rejects_original_cached_source_without_rng(self):
        for kind,name,builder in FAMILIES:
            with self.subTest(kind=kind):
                source=attach_legal_talents(builder(),faith_talents(1))
                model=import_module('towr.simulation.npc_'+kind+'_models')
                request=getattr(model,'Npc'+name+'SimulationRequest')
                with self.assertRaisesRegex(ValueError,'Talent execution'):request(source,42,1)
                # The source guard is independent of whether a trial can start.
                with self.assertRaisesRegex(ValueError,'Talent execution'):request(source,42,0)

    def test_sequential_trial_and_batch_reject_mutated_requests_before_rng_factory(self):
        for kind,name,builder in FAMILIES:
            for entry in ('trial','simulation'):
                with self.subTest(kind=kind,entry=entry):
                    model=import_module('towr.simulation.npc_'+kind+'_models')
                    request=getattr(model,'Npc'+name+'SimulationRequest')(builder(),42,1)
                    attach_legal_talents(request.scenario,faith_talents(1))
                    module=import_module('towr.simulation.npc_'+kind+'_simulation')
                    factory=Mock(side_effect=AssertionError('unsupported source cannot allocate RNG'))
                    kwargs={'rng_factory':factory}
                    args=(request,0) if entry=='trial' else (request,)
                    with self.assertRaisesRegex(ValueError,'Talent execution'):
                        getattr(module,'run_npc_'+kind+'_'+entry)(*args,**kwargs)
                    factory.assert_not_called()

    def test_empty_batches_and_parallel_preflight_do_not_skip_scope_or_create_pool(self):
        for kind,name,builder in FAMILIES:
            with self.subTest(kind=kind):
                model=import_module('towr.simulation.npc_'+kind+'_models')
                request=getattr(model,'Npc'+name+'SimulationRequest')(builder(),42,1)
                attach_legal_talents(request.scenario,faith_talents(1))
                object.__setattr__(request,'trials',0)
                sequential=import_module('towr.simulation.npc_'+kind+'_simulation')
                parallel=import_module('towr.simulation.npc_'+kind+'_parallel')
                factory=Mock(side_effect=AssertionError('unsupported source cannot allocate RNG'))
                with self.assertRaisesRegex(ValueError,'Talent execution'):
                    getattr(sequential,'run_npc_'+kind+'_simulation')(request,rng_factory=factory)
                with patch.object(parallel,'ProcessPoolExecutor') as pool:
                    with self.assertRaisesRegex(ValueError,'Talent execution'):
                        getattr(parallel,'run_npc_'+kind+'_simulation_parallel')(
                            request,workers=2,rng_factory=factory)
                    pool.assert_not_called()
                factory.assert_not_called()

    def test_supported_hardy_and_ordinary_sources_still_pass_without_running_trials(self):
        for kind,name,builder in FAMILIES:
            with self.subTest(kind=kind):
                model=import_module('towr.simulation.npc_'+kind+'_models')
                request=getattr(model,'Npc'+name+'SimulationRequest')
                ordinary=builder()
                self.assertEqual(replace(request(ordinary,42,1)).scenario,ordinary)
                # Actual creation provenance bypasses paid T>=4 Requirements;
                # Hardy has no Wounds Table contribution on a profile Minion.
                hardy=attach_legal_talents(deepcopy(ordinary),(free_talent(TalentId.HARDY),))
                self.assertEqual(replace(request(hardy,42,1)).scenario,hardy)
