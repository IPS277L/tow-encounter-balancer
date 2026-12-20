"""One actual Dispel Scroll use funds a native magical Willpower Test (GM VI87)."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_countercasting_native import counter_scene, free_dispeller
from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_ongoing_dispelling_native import scene
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.arcane_item_models import ArcaneItems
from towr.domain.magic_willpower_models import DISPEL_SCROLL_RULE_ID
from towr.domain.pc_countercasting_models import PcCountercastingProof
from towr.domain.pc_dispel_scroll_models import used_dispel_scroll_ids
from towr.domain.pc_melee_result_models import PcMeleeStep, pc_melee_proof_event
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof, PcOngoingDispelTestProof
from towr.domain.test_models import TestQuality
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def steps(result, kind):
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


def counter_source(*, talent=False, declared=True, rounds=1):
    source = counter_scene(enemies=1)
    identifier = f'{source.id}:r1:pc1:casting:execute:counter:7:minion1:willpower'
    npc = mage()
    npc = replace(npc, talents=(*npc.talents, *((free_dispeller(),) if talent else ())),
        wizard=replace(npc.wizard, arcane_items=ArcaneItems(dispel_scrolls=(identifier,) if declared else ())))
    return replace(source,enemies=(npc.participant('minion1'),),max_rounds=rounds), identifier


def ongoing_source(*, rounds=3, declarations=(1,2), talent=False):
    source = scene(include_dispeller=talent)
    ids = tuple(f'{source.id}:r{number}:pc1:dispelling:5:ward0:willpower' for number in declarations)
    pc, = source.party
    pc = replace(pc,wizard=replace(pc.wizard,arcane_items=ArcaneItems(dispel_scrolls=ids)))
    return replace(source,party=(pc,),max_rounds=rounds),ids


class DispelScrollNativeTests(PcPreparedAssertions, TestCase):
    def test_exact_scroll_enables_npc_counter_without_acquiring_talent(self):
        source, identifier = counter_source()
        prefix = (1,1,1,1,10,10)
        result = run_pc_melee_scenario(source,PrefixDice(prefix))
        reaction, = steps(result,PcCountercastingProof)
        proof = pc_melee_proof_event(reaction.proof)
        self.assertTrue(proof.request.dispel_scroll)
        self.assertEqual(proof.request.test.id,identifier)
        self.assertEqual(proof.result.test.trace.quality,TestQuality.NORMAL)
        self.assertEqual(used_dispel_scroll_ids(result.state,'minion1'),frozenset((identifier,)))
        self.assertIn(DISPEL_SCROLL_RULE_ID,proof.result.applied_rule_ids)
        self.assertNotEqual(proof.request.actor_id,'pc1')
        self.assertIsNone(proof.fate_decline)
        with self.assertRaises(ValueError):
            PcMeleeStep(reaction.state,reaction.proof)
        forged=deepcopy(reaction.proof)
        object.__setattr__(pc_melee_proof_event(forged).request,'dispel_scroll',False)
        with self.assertRaises(ValueError):
            PcMeleeStep(reaction.source,forged)
        self.assert_same(source, factory=lambda _:PrefixDice(prefix))

    def test_existing_dispeller_scroll_grants_glorious_but_nine_is_locked(self):
        source, identifier = counter_source(talent=True)
        result = run_pc_melee_scenario(source,PrefixDice((1,1,1,9,10,10,1,1)))
        reaction, = steps(result,PcCountercastingProof)
        proof = pc_melee_proof_event(reaction.proof)
        self.assertEqual(proof.result.test.trace.quality,TestQuality.GLORIOUS)
        self.assertEqual(proof.result.test.trace.final_values,(9,1,1))
        self.assertEqual(proof.result.miscast_dice_added,1)
        self.assertEqual(used_dispel_scroll_ids(result.state,'minion1'),frozenset((identifier,)))

    def test_no_declaration_no_counter(self):
        source, _ = counter_source(declared=False)
        result = run_pc_melee_scenario(source,PrefixDice((1,1,1)))
        self.assertFalse(steps(result,PcCountercastingProof))
        self.assertFalse(used_dispel_scroll_ids(result.state,'minion1'))

    def test_dispel_progress_requires_another_scroll_but_keeps_accumulated_successes(self):
        prefix = (1,10,10,10,10,10,10,10,10,10,10,10,1,1,1,1,1,10,10,10)
        source, ids = ongoing_source(declarations=(1,2))
        result = run_pc_melee_scenario(source,PrefixDice(prefix))
        tests = steps(result,PcOngoingDispelTestProof)
        self.assertEqual(tuple(step.proof.request.test.id for step in tests),ids)
        self.assertTrue(all(step.proof.request.dispel_scroll for step in tests))
        self.assertEqual(tuple(step.proof.result.progress.accumulated_successes
            for step in steps(result,PcOngoingDispelCommitProof)),(1,2))
        self.assertEqual(used_dispel_scroll_ids(result.state,'pc1'),frozenset(ids))
        self.assert_same(source, factory=lambda _:PrefixDice(prefix))
        one, ids = ongoing_source(declarations=(1,))
        result = run_pc_melee_scenario(one,PrefixDice(prefix))
        self.assertEqual(len(steps(result,PcOngoingDispelTestProof)),1)
        self.assertEqual(used_dispel_scroll_ids(result.state,'pc1'),frozenset(ids))
        self.assertEqual(steps(result,PcOngoingDispelCommitProof)[0].proof.result.progress.accumulated_successes,1)

    def test_existing_dispeller_can_enhance_maintenance(self):
        from towr.domain.pc_ongoing_spell_models import PcOngoingMaintenanceProof
        source, _ = ongoing_source(rounds=1,declarations=(1,))
        npc = source.enemies[0].definition.generated_components
        identifier = f'{source.id}:r1:pc1:dispelling:5:ward0:maintaining:willpower'
        npc = replace(npc,wizard=replace(npc.wizard,arcane_items=ArcaneItems(dispel_scrolls=(identifier,))),
            talents=(*npc.talents,free_dispeller()))
        source = replace(source,enemies=(npc.participant('minion1'),))
        result = run_pc_melee_scenario(source,PrefixDice((1,1,1,1,1,9,10,10,1,1)))
        maintenance, = steps(result,PcOngoingMaintenanceProof)
        self.assertTrue(maintenance.proof.request.dispel_scroll)
        self.assertIs(maintenance.proof.result.test.trace.quality,TestQuality.GLORIOUS)
        self.assertEqual(maintenance.proof.result.test.trace.final_values,(9,1,1))
        self.assertEqual(used_dispel_scroll_ids(result.state,'minion1'),frozenset((identifier,)))
        self.assertTrue(steps(result,PcOngoingDispelCommitProof)[0].proof.result.ended)
        untrained = replace(npc,talents=(npc.talents[0],))
        alternative = replace(source,enemies=(untrained.participant('minion1'),))
        result = run_pc_melee_scenario(alternative,PrefixDice((1,1,1,1,1,9,10,10,1,1)))
        maintenance, = steps(result,PcOngoingMaintenanceProof)
        self.assertFalse(maintenance.proof.request.dispel_scroll)
        self.assertFalse(used_dispel_scroll_ids(result.state,'minion1'))

    def test_two_declared_scrolls_cannot_react_twice_in_one_round(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        source = magic_scenario(reason=3,willpower=5,level=4,enemies=1,pc_count=2)
        first, second = source.party
        second = replace(second,pc=replace(second.pc,reason=3,willpower=5,weapon_skill=1,melee=1),
            talents=first.talents,wizard=first.wizard)
        ids = tuple(f'{source.id}:r1:{actor}:casting:execute:counter:7:minion1:willpower'
            for actor in ('pc1','pc2'))
        npc = mage()
        npc = replace(npc,wizard=replace(npc.wizard,arcane_items=ArcaneItems(dispel_scrolls=ids)))
        source = replace(source,party=(first,second),enemies=(npc.participant('minion1'),))
        result = run_pc_melee_scenario(source,PrefixDice((1,)*9))
        self.assertEqual(len(steps(result,PcCountercastingProof)),1)
        self.assertEqual(used_dispel_scroll_ids(result.state,'minion1'),frozenset((ids[0],)))

    def test_paid_help_reaches_scroll_only_dispeller(self):
        from tests.integration.test_action_help_native import field, help_for
        from tests.integration.test_distract_native import first_step
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.domain.help_models import HELP_BONUS_RULE_ID
        from towr.domain.pc_action_help_models import AssistedAction, PcActionHelp
        from towr.domain.test_models import Skill
        source = scene(pc_count=2,include_dispeller=False)
        wizard, helper = source.party
        identifier = f'{source.id}:r1:pc1:dispelling:5:ward0:willpower'
        wizard = replace(wizard,wizard=replace(wizard.wizard,arcane_items=ArcaneItems(dispel_scrolls=(identifier,))))
        helper = replace(helper,pc=replace(helper.pc,reason=3,willpower=5))
        help_row = PcActionHelp(helper.actor_id,'pc1',1,Skill.WILLPOWER,AssistedAction.DISPEL,'gm:follow-the-threads')
        source = replace(source,party=(wizard,helper),player_side_activation_order=('pc2','pc1'),
            battlefield=replace(field(),action_help=(help_row,)),facts=replace(source.facts,can_leave_zone=True))
        rolls = ScriptedD10((1,)*3+(10,)*5+(1,1,9))
        step = first_step(source,PcOngoingDispelTestProof,rng=rolls)
        rolls.assert_exhausted()
        proof = pc_melee_proof_event(step.proof)
        self.assertTrue(proof.request.dispel_scroll)
        helping = help_for(step,'pc2')
        self.assertEqual(helping.request.beneficiary_test_id,identifier)
        self.assertEqual(sum(row.amount for row in proof.request.test.dice_modifiers
            if row.rule_id == HELP_BONUS_RULE_ID),3)

    def test_dynamic_generated_scroll_uses_actual_bound_test_id(self):
        import json
        from pathlib import Path
        from random import Random
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.adapters._pc_melee_scenario_json import scenario_document, _parse_scenario
        from towr.adapters.pc_melee_json_errors import PcMeleeInputError
        base = Path('docs/examples/dynamic')
        raw = json.loads((base/'initial-spells.request.json').read_text())
        space = json.loads((base/'npc-magic.request.json').read_text())['search_space']
        raw['search_space'] = space
        relative = 'r1:generated-npc:1:dispelling:6:ward:1:willpower'
        space['allowed_magic_sources'] = space['allowed_magic_sources'][:1]
        magic = space['allowed_magic_sources'][0]['magic']
        magic['memorised_spells'] = []
        magic['arcane_items'] = {'dispel_scrolls':[relative]}
        space['allowed_talents'] = []
        request = parse_dynamic_encounter_request(json.dumps(raw)).request
        npc = next(npc for seed in range(100) if (npc := request.space.sample(Random(seed))).wizard is not None)
        self.assertEqual(npc.wizard.arcane_items.dispel_scrolls,(relative,))
        scenario = request.scenario((npc,),'candidate:scroll')
        full = f'{scenario.id}:{relative}'
        self.assertEqual(scenario.enemies[0].definition.generated_components.wizard.arcane_items.dispel_scrolls,(full,))
        scenario = _parse_scenario(scenario_document(scenario),path_prefix='/scenario',error_type=PcMeleeInputError)
        result = run_pc_melee_scenario(scenario,PrefixDice((1,)*25))
        attempt, = steps(result,PcOngoingDispelTestProof)
        self.assertTrue(attempt.proof.request.dispel_scroll)
        self.assertEqual(attempt.proof.request.test.id,full)
        self.assertEqual(used_dispel_scroll_ids(result.state,'generated-npc:1'),frozenset((full,)))
