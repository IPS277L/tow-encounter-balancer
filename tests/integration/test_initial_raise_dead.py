"""Initial Raise the Dead shares the real reinforcement and lifetime owners."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from random import Random
from unittest import TestCase

from tests.integration.test_c26_npc_magic_native import mage
from tests.integration.test_countercasting_native import free_dispeller
from tests.integration.test_dynamic_initial_spells import generated_ward_document
from tests.integration.test_initial_battle_spells import with_spells
from tests.integration.test_initial_necromancy_items import seed
from tests.integration.test_initial_spatial_spells import unmemorised
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_necromancy_corpse_spells import ENEMY, RAISE, raise_body, raised_bodies
from tests.integration.test_pc_morr_combat import Constant
from tests.integration.test_social_illusion_spells import checks
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_last_rites_models import pc_last_rites_corpse_facts
from towr.domain.pc_melee_result_models import PcAttackProof, initial_pc_melee_state
from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof
from towr.domain.pc_raise_dead_models import (
    PcInitialSkeletonAppearance, PcSkeletonExpiryProof, PcSkeletonOrderProof, expected_initial_skeleton_appearance,
    raise_dead_exposures, raise_dead_plan,
)
from towr.domain.turn_models import CombatSide, CombatTurnStartResult
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation


def source_for(*bodies, **scene):
    return unmemorised(scenario_for(command_for(RAISE,count=2,initial_range='close',
        necromancy_corpses=list(bodies),**scene)))


class InitialRaiseDeadTests(PcPreparedAssertions, TestCase):
    def test_initial_body_uses_first_round_and_actual_order(self):
        target = 'generated-npc:2'
        source = source_for(raise_body('fallen',close=(ENEMY,target)),
            raise_dead_orders=[dict(caster_id='pc',corpse_id='fallen',round_number=1,
                order=dict(target_id=target),gm_confirmation_id='gm:new-order')],
            raise_dead_corruption=[dict(caster_id='pc',degree='profane',gm_confirmation_id='gm:exposure')])
        source = with_spells(source,seed(RAISE,('fallen',),days=2))
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored,source)
        battle = run_pc_melee_scenario(source,Constant(1))
        appearance, = checks(battle,PcInitialSkeletonAppearance)
        body, = raised_bodies(battle)
        self.assertEqual(appearance.source.history,())
        self.assertEqual(body.first_turn_round,1)
        self.assertFalse(pc_last_rites_corpse_facts(appearance.state))
        self.assertFalse(completed_casting_proofs(battle.state.history))
        self.assertEqual(tuple(row.id for row in raise_dead_exposures(battle.state,'pc')),(body.cast_id,))
        turn, = (step for step in checks(battle,CombatTurnStartResult) if step.proof.turn.actor_id == body.actor_id)
        self.assertEqual(turn.state.round_state.round_number,1)
        order, = checks(battle,PcSkeletonOrderProof)
        self.assertEqual(order.proof.skeleton_id,body.actor_id)
        attack, = (step for step in checks(battle,PcAttackProof) if step.proof.request.actor_id == body.actor_id)
        self.assertEqual(attack.proof.request.target_id,target)
        self.assertFalse(hasattr(appearance.state.enemy(body.actor_id).state,'fate'))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(appearance.source,replace(appearance.proof,
                arrival=replace(body,remaining_days=1)))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(appearance.state,appearance.proof)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_separate_lifetimes_and_initial_dawn_restore_remains(self):
        source = source_for(raise_body('first',target=None),raise_body('second',target=None),
            environment_boundaries=[dict(id='day:one',gm_confirmation_id='gm:dawn',round_number=1,moment='dawn'),
                dict(id='day:two',gm_confirmation_id='gm:next',round_number=2,moment='sunrise')])
        source = with_spells(replace(source,max_rounds=2),
            seed(RAISE,('first',),days=1),
            replace(seed(RAISE,('second',),days=2),instance_id='start:second'))
        battle = run_pc_melee_scenario(source,Constant(1))
        bodies = raised_bodies(battle)
        expiry = checks(battle,PcSkeletonExpiryProof)
        self.assertEqual(tuple((row.proof.round_number,row.proof.skeleton_ids) for row in expiry),
            ((1,(bodies[0].actor_id,)),(2,(bodies[1].actor_id,))))
        self.assertEqual({row.corpse_id for row in pc_last_rites_corpse_facts(battle.state)}, {'first','second'})
        self.assertTrue(all(row.departed for row in battle.state.reinforcements))
        self.assertFalse(any(row.proof.turn.actor_id == bodies[0].actor_id for row in checks(battle,CombatTurnStartResult)))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(expiry[0].source,replace(expiry[0].proof,corpses=()))

    def test_initial_and_runtime_capacity_share_one_limit(self):
        source = source_for(*(raise_body(f'fallen:{i}') for i in range(5)))
        prior = seed(RAISE,('fallen:0','fallen:1','fallen:2'),days=2)
        source = with_spells(source,prior)
        first = initial_pc_melee_state(source)
        for _ in range(3):
            first = complete_pc_melee_step(first,expected_initial_skeleton_appearance(first)).state
        self.assertEqual(raise_dead_plan(first,'pc',3,None,None).targets,('fallen:3',))
        with self.assertRaises(ValueError):
            with_spells(source,prior,replace(seed(RAISE,('fallen:3','fallen:4'),days=2),instance_id='other'))
        with self.assertRaises(ValueError):
            with_spells(source,prior,replace(seed(RAISE,('fallen:0',),days=1),instance_id='duplicate'))

    def test_allied_wizard_and_initial_bilocation_share_the_opening_clock(self):
        from tests.integration.test_initial_bilocation import declaration, seed as bilocation_seed
        from towr.domain.pc_bilocation_combat import PcBilocationAppearance
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition

        ally_id = 'ally:mage'
        source = source_for(raise_body('fallen',close=(ENEMY,)),
            bilocations=[declaration()])
        caster, = source.party
        caster = replace(caster,wizard=replace(caster.wizard,lores=('illusion',)))
        npc = mage(champion=True)
        npc = replace(npc,wizard=replace(npc.wizard,lores=('necromancy',),memorised_spells=()))
        ally = npc.participant(ally_id,side=CombatSide.PLAYERS_AND_ALLIES)
        decisions = tuple(MinionDefeatDecision(ally_id,row.state.actor_id,NpcDefeatDisposition.KNOCKED_OUT,True)
            for row in source.enemies)
        scene = replace(source.battlefield,necromancy_corpses=tuple(
            replace(row,ritual_access_actor_ids=(ally_id,)) for row in source.battlefield.necromancy_corpses))
        source = replace(source,party=(caster,),npc_allies=(ally,),battlefield=scene,
            enemy_target_priority=('pc',ally_id),npc_defeat_decisions=decisions)
        source = with_spells(source,bilocation_seed('pc'),seed(RAISE,('fallen',),caster=ally_id,days=2))
        battle = run_pc_melee_scenario(source,Constant(1))
        self.assertIs(type(battle.state.history[0]),PcBilocationAppearance)
        body, = raised_bodies(battle)
        self.assertEqual(body.summoner_id,ally_id)
        self.assertIs(body.initial_snapshot.state.side,CombatSide.PLAYERS_AND_ALLIES)
        self.assertTrue(any(row.proof.turn.actor_id == body.actor_id for row in checks(battle,CombatTurnStartResult)))
        self.assertFalse(completed_casting_proofs(battle.state.history))

    def test_session_start_game_precedes_initial_skeleton(self):
        from tests.integration.test_pc_ranald_luck import description
        from towr.domain.pc_ranald_luck_models import PcRanaldLuckPreludeProof

        priest = description()
        source = source_for(raise_body('fallen'))
        caster, = source.party
        caster = replace(caster,actor_id='pc:necromancer',
            defeat_decisions=tuple(replace(row,attacker_id='pc:necromancer')
                for row in caster.defeat_decisions),fate=replace(caster.fate,actor_id='pc:necromancer'))
        original = replace(priest.party[0],target_priority=source.enemy_activation_order,
            defeat_decisions=tuple(replace(row,attacker_id='pc') for row in caster.defeat_decisions))
        corpse, = source.battlefield.necromancy_corpses
        scene = replace(source.battlefield,faith_context=priest.battlefield.faith_context,
            necromancy_corpses=(replace(corpse,ritual_access_actor_ids=('pc:necromancer',)),))
        source = replace(source,party=(original,caster),battlefield=scene,
            pc_activation_order=('pc','pc:necromancer'),player_side_activation_order=('pc','pc:necromancer'),
            enemy_target_priority=('pc','pc:necromancer'))
        source = with_spells(source,seed(RAISE,('fallen',),caster='pc:necromancer',days=2))
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        initial = initial_pc_melee_state(source)
        first = resolve_pc_reaction_step(initial,Constant(1),None)
        self.assertIs(type(first),PcRanaldLuckPreludeProof)
        after = complete_pc_melee_step(initial,first).state
        second = resolve_pc_reaction_step(after,Constant(1),None)
        self.assertIs(type(second),PcInitialSkeletonAppearance)
        final = complete_pc_melee_step(after,second).state
        self.assertEqual(len(final.reinforcements),1)
        self.assertFalse(completed_casting_proofs(final.history))

    def test_dispel_releases_initial_body_and_its_corpse(self):
        source = source_for(raise_body('fallen'))
        caster, = source.party
        caster = replace(caster,pc=replace(caster.pc,reason=1,willpower=1),
            talent_facts=replace(caster.talent_facts,reason=1))
        witness = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6)
        source = replace(source,party=(caster,),enemies=(witness.participant(ENEMY),source.enemies[1]),
            facts=replace(source.facts,no_ambush=False),
            battlefield=replace(source.battlefield,ambushing_side=CombatSide.OPPOSITION))
        battle = run_pc_melee_scenario(with_spells(source,seed(RAISE,('fallen',),days=2,access=(ENEMY,))),Constant(1))
        dispel, = checks(battle,PcOngoingDispelCommitProof)
        self.assertTrue(dispel.proof.result.ended)
        expiry, = checks(battle,PcSkeletonExpiryProof)
        body, = raised_bodies(battle)
        self.assertEqual(expiry.proof.skeleton_ids,(body.actor_id,))
        self.assertEqual(tuple(row.corpse_id for row in pc_last_rites_corpse_facts(expiry.state)),('fallen',))

    def test_generated_level_capacity_is_preserved_in_sampling_mutation_and_replay(self):
        document = generated_ward_document()
        actor = 'generated-npc:2'
        sources = json.loads(Path('docs/examples/dynamic/npc-magic.request.json').read_text())
        document['search_space']['allowed_magic_sources'] = sources['search_space']['allowed_magic_sources']
        for allowed in document['search_space']['allowed_magic_sources']:
            allowed['magic'].update(lores=['necromancy'],memorised_spells=[])
        document['scene'].update(range='close',necromancy_corpses=[
            raise_body('first',target='pc',access=(actor,),close=('pc',)),
            raise_body('second',weapon='warbow',target='pc',access=(actor,))])
        document['ongoing_spells'] = [dict(instance_id='start:raise',spell=RAISE.value,caster_id=actor,
            potency=3,recipient_ids=[],gm_confirmation_id='gm:prior',accessible_actor_ids=[],
            target_item_ids=['first','second'],remaining_days=2)]
        document['search'].update(max_candidates=1,exploration_trials=1,finalist_trials=1,top_k=1,max_total_trials=2)
        document['max_rounds'] = 1
        document['targets']['started_rounds'] = dict(numerator=1,denominator=1)
        document['execution'] = dict(mode='sequential')
        command = parse_dynamic_encounter_request(json.dumps(document))
        request = command.request
        rng = Random(42)
        for _ in range(4):
            candidate = request.sample_npc(rng,index=1)
            self.assertEqual(candidate.wizard.wizard_level,2)
            mutated = request.space.mutate(candidate,rng,required_lores=request._required_magic_lores(1),
                minimum_wizard_level=request._required_wizard_level(1))
            self.assertEqual(mutated.wizard.wizard_level,2)
        for change in ({'target_item_ids':['missing']},{'remaining_days':4},{'recipient_ids':['pc']}):
            bad = deepcopy(document)
            bad['ongoing_spells'][0].update(change)
            with self.subTest(change=change), self.assertRaises(DynamicEncounterInputError):
                parse_dynamic_encounter_request(json.dumps(bad))
        bad = deepcopy(document)
        bad['search_space']['allowed_magic_sources'].pop()
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(bad))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        battle = run_pc_melee_scenario(replay.scenario,Constant(1))
        self.assertEqual(len(raised_bodies(battle)),2)
        self.assertTrue(all(row.initial_snapshot.state.side is CombatSide.OPPOSITION for row in raised_bodies(battle)))
        self.assertFalse(completed_casting_proofs(battle.state.history))
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
