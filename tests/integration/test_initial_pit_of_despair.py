"""Confirmed pre-battle burial uses the existing Pit action and death owners."""
from copy import deepcopy
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_pit_of_despair import pit_scenario
from tests.integration.test_social_illusion_spells import checks
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.monstrosity_models import MonstrositySource, MonstrosityReactionKind
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter,
    parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeOutcome, pc_melee_proof_event
from towr.domain.pc_pit_of_despair_models import (
    PcInitialPitFact, PcInitialPitBurial, PcPitDeadline, PcPitRelease, active_pit_burials,
)
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

ENEMY = 'generated-npc:1'


def buried(source, actor=ENEMY, *, remaining=None, caster='pc'):
    fact = PcInitialPitFact('pit:prior',caster,actor,'gm:prior-burial',remaining)
    return replace(source,battlefield=replace(source.battlefield,initial_pit_burials=(fact,)))


class InitialPitTests(PcPreparedAssertions, TestCase):
    def test_deadline_is_independent_of_future_casts_and_prior_checks_are_not_repeated(self):
        base = unmemorised(pit_scenario(deadline=5,rounds=2))
        for remaining in (None,1):
            with self.subTest(remaining=remaining):
                source = buried(base,remaining=remaining)
                request = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request
                self.assertEqual(request.scenario,source)
                result = run_pc_melee_scenario(source,Constant(1))
                opening, = checks(result,PcInitialPitBurial)
                self.assertFalse(opening.source.history)
                proof = pc_melee_proof_event(opening.proof)
                self.assertEqual(proof.burial.death_round,None if remaining is None else 2)
                self.assertEqual(opening.state.enemies,opening.source.enemies)
                self.assertFalse(completed_casting_proofs(result.state.history))
                self.assertFalse(any(step.proof.request.actor_id == ENEMY for step in checks(result,PcAttackProof)))
                deadlines = checks(result,PcPitDeadline)
                if remaining is None:
                    self.assertFalse(deadlines)
                    self.assertEqual(result.outcome,PcMeleeOutcome.ROUND_LIMIT)
                    self.assertEqual(active_pit_burials(result.state),(proof.burial,))
                else:
                    death, = deadlines
                    self.assertEqual(death.source.round_state.round_number,2)
                    self.assertEqual(result.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
                    self.assertEqual(result.state.enemy(ENEMY).state.injury.wounds,0)
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(opening.source,replace(proof,burial=replace(proof.burial,id='foreign')))
                with self.assertRaises(ValueError):
                    complete_pc_melee_step(opening.state,proof)
                self.assert_same(source,factory=lambda _:Constant(1))

    def test_npc_digs_out_its_ally_before_deadline(self):
        source = unmemorised(pit_scenario(rounds=2,count=2))
        first,second = source.enemies
        rescuer = replace(second.definition.generated_components,brawn=5,strength=5)
        source = buried(replace(source,enemies=(first,rescuer.participant(second.state.actor_id))),remaining=1)
        result = run_pc_melee_scenario(source,Constant(1))
        release, = checks(result,PcPitRelease)
        proof = pc_melee_proof_event(release.proof)
        self.assertEqual(proof.actor_id,second.state.actor_id)
        self.assertEqual(proof.burial.actor_id,ENEMY)
        self.assertTrue(proof.test.succeeded)
        self.assertTrue(release.state.round_state.active_turn.action_slots[0].closed)
        self.assertFalse(checks(result,PcPitDeadline))
        self.assertFalse(active_pit_burials(result.state))

    def test_player_digs_out_ally_using_own_brawn(self):
        from tests.integration.test_instant_formal_spells import command_for, scenario_for
        from towr.domain.pc_magic_source_models import PcSpellId
        source = unmemorised(scenario_for(command_for(PcSpellId.PIT_OF_DESPAIR,count=1,allies=1,initial_range='long')))
        caster,ally = source.party
        caster = replace(caster,pc=replace(caster.pc,brawn=5))
        source = buried(replace(source,party=(caster,ally)),actor=ally.actor_id,remaining=1)
        result = run_pc_melee_scenario(source,Constant(1))
        release, = checks(result,PcPitRelease)
        proof = pc_melee_proof_event(release.proof)
        self.assertEqual(proof.actor_id,caster.actor_id)
        self.assertTrue(proof.test.succeeded)
        self.assertFalse(active_pit_burials(release.state))

    def test_initial_bilocated_target_requires_a_physical_body_source(self):
        from tests.integration.test_initial_bilocation import declaration, seed
        from tests.integration.test_initial_battle_spells import with_spells
        from tests.integration.test_instant_formal_spells import command_for, scenario_for
        from towr.domain.pc_magic_source_models import PcSpellId
        source = unmemorised(scenario_for(command_for(PcSpellId.BILOCATION,count=1,
            initial_range='close',bilocations=[declaration()])))
        caster, = source.party
        caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion','battle_magic')))
        source = with_spells(replace(source,party=(caster,)),seed('pc'))
        with self.assertRaisesRegex(ValueError,'physical body source'):
            buried(source,actor='pc')

    def test_fixed_npc_ally_can_be_source_of_the_prior_release(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        document = generated_ward_document()
        document.pop('ongoing_spells')
        caster = mage()
        caster = replace(caster,wizard=replace(caster.wizard,lores=('battle_magic',),memorised_spells=()))
        document['npc_allies'] = [dict(actor_id='ally:mage',npc=generated_components_document(caster))]
        document['scene']['initial_pit_burials'] = [dict(id='pit:ally',caster_id='ally:mage',actor_id='pc',
            gm_confirmation_id='gm:prior')]
        request = parse_dynamic_encounter_request(json.dumps(document)).request
        rng = Random(23)
        source = request.scenario(tuple(request.sample_npc(rng,index=index) for index in range(request.minimum_npcs)), 'ally:pit')
        result = run_pc_melee_scenario(source,Constant(1))
        opening, = checks(result,PcInitialPitBurial)
        self.assertEqual(pc_melee_proof_event(opening.proof).burial.caster_id,'ally:mage')
        self.assertEqual(pc_melee_proof_event(opening.proof).burial.actor_id,'pc')

    def test_monstrosity_escapes_for_its_turn_without_death_or_test(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from towr.domain.pc_magic_source_models import PcSpellId
        source = magic_scenario(reason=4,willpower=10,rounds=1,enemies=1,
            spells=(PcSpellId.PIT_OF_DESPAIR,),lores=('battle_magic',))
        original, = source.enemies
        monster = replace(original,definition=replace(original.definition,injury_policy=TargetInjuryPolicy.MONSTROSITY,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNDEAD,'gm:fixture-monster')))
        source = replace(unmemorised(source),enemies=(monster,),battlefield=pit_scenario().battlefield,
            facts=replace(source.facts,all_opponents_close=False,can_leave_zone=True))
        source = buried(source,actor=monster.state.actor_id,remaining=1,caster=source.party[0].actor_id)
        caster = source.party[0].actor_id
        source = replace(source,battlefield=replace(source.battlefield,initial_pit_burials=(
            *source.battlefield.initial_pit_burials,PcInitialPitFact('pit:caster',caster,caster,'gm:caster-burial'))))
        # Put the monster first, while it has no enemy within attack range.
        from towr.domain.turn_models import CombatSide
        source = replace(source,facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        result = run_pc_melee_scenario(source,Constant(1))
        release, = checks(result,PcPitRelease)
        proof = pc_melee_proof_event(release.proof)
        self.assertTrue(proof.burial.monstrosity)
        self.assertIsNone(proof.burial.death_round)
        self.assertIsNone(proof.test)
        self.assertEqual(tuple(row.actor_id for row in active_pit_burials(release.state)),(caster,))

    def test_buried_pc_and_opening_faith_journal(self):
        from towr.domain.faith_ailment_prayer_models import FaithAilment, FaithAilmentKind, FaithAilmentState
        from towr.domain.faith_scene_models import FaithSceneContext
        from towr.domain.pc_faith_combat_models import PcFaithCombatProof
        source = buried(unmemorised(pit_scenario(rounds=2)),actor='pc',remaining=1)
        ailment = FaithAilment('sickness','gm:sickness',FaithAilmentKind.DISEASE)
        context = FaithSceneContext('gm:scene',(),(),ailments=(FaithAilmentState('pc',(ailment,)),))
        source = replace(source,battlefield=replace(source.battlefield,faith_context=context))
        result = run_pc_melee_scenario(source,Constant(1))
        opening, = checks(result,PcInitialPitBurial)
        self.assertIs(type(opening.proof),PcFaithCombatProof)
        self.assertEqual(opening.source.party,opening.state.party)
        self.assertFalse(any(pc_melee_proof_event(step.proof).request.actor_id == 'pc' for step in checks(result,PcAttackProof)))
        deadline, = checks(result,PcPitDeadline)
        self.assertEqual(deadline.source.round_state.round_number,2)
        self.assertEqual(result.outcome,PcMeleeOutcome.PARTY_DEFEATED)
        self.assertTrue(result.state.participant('pc').injury.dead)

    def test_generated_caster_and_target_admission_and_replay(self):
        document = generated_ward_document()
        document.pop('ongoing_spells')
        caster = 'generated-npc:2'
        document['scene']['initial_pit_burials'] = [dict(id='pit:prior',caster_id=caster,actor_id=ENEMY,
            gm_confirmation_id='gm:prior',remaining_rounds=1)]
        document['search_space']['allowed_magic_sources'][1]['magic']['memorised_spells'] = []
        document['max_rounds'] = 1
        document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['execution'] = dict(mode='sequential')
        request = parse_dynamic_encounter_request(json.dumps(document)).request
        self.assertEqual(request._initial_spell_fixed_prefix(),2)
        rng = Random(23)
        for _ in range(3):
            npc = request.sample_npc(rng,index=1)
            self.assertIn('battle_magic',npc.wizard.lores)
            npc = request.space.mutate(npc,rng,required_lores=request._required_magic_lores(1))
            self.assertIn('battle_magic',npc.wizard.lores)
        for update in (dict(actor_id='missing'),dict(caster_id='missing'),dict(remaining_rounds=True),dict(remaining_rounds=0)):
            bad = deepcopy(document)
            bad['scene']['initial_pit_burials'][0].update(update)
            with self.subTest(update=update),self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(bad))
        bad = deepcopy(document)
        bad['search_space']['allowed_magic_sources'].pop()
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(bad))
        bad = deepcopy(document)
        bad['scene']['initial_pit_burials'].append(dict(bad['scene']['initial_pit_burials'][0],id='duplicate'))
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(bad))
        command = parse_dynamic_encounter_request(json.dumps(document))
        result = execute_dynamic_encounter(command)
        replay = json.loads(encode_dynamic_encounter_result(command,result))['explored'][0]['replay']
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(request.scenario.battlefield.initial_pit_burials,command.request.battlefield.initial_pit_burials)
        self.assertEqual(run_pc_melee_simulation(request),run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
