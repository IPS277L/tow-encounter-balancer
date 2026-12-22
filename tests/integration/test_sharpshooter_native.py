"""GM1.1 VII114: distinct rifle and source-bound NPC Rapid Reload."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_generated_talents_json import talent_request
from tests.integration.test_talent_rapid_reload_json import command
from tests.support.magic_weapon_battles import run_native
from tests.unit.test_faith_reinforcement_json import spec, parse, validator
from towr.adapters._faith_reinforcement_json import reinforcements_document
from towr.adapters.dynamic_encounter_json import (
    parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.book_brute_sources import hochland_sharpshooter_creature_source
from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_proof_event
from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
from towr.domain.ranged_weapon_attack_preparation_models import SHARPSHOOTER_UNAIMED_RULE_ID
from towr.domain.ranged_weapon_profiles import RangedWeaponId, ranged_weapon_combat_profile
from towr.domain.talent_action_grant_models import SHARPSHOOTER_RAPID_RELOAD_RULE_ID
from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
from towr.simulation.pc_melee_summary import summarize_pc_melee_simulation


def request():
    raw = talent_request()
    raw['scene']['range'] = 'medium'
    member = raw['party'][0]
    member['equipment'] = dict(weapons=[dict(id='bow', weapon='warbow', location='both_hands')], armour=[])
    member['characteristics'].update(ballistic_skill=4, initiative=4, toughness=20)
    member['skills'].update(shooting=5, awareness=4, dexterity=5)
    member['ranged'] = dict(ammunition_supply_confirmed=True, has_blackpowder_kit=None, has_blackpowder_lore=None)
    member['resources']['fate'] = 0
    raw['search_space'].update(weapon=['hochland_sharpshooter_rifle'], initial_loaded=[False],
        ballistic_skill=[4], shooting=[5], initiative=[4], dexterity=[5], awareness=[4],
        toughness=[20], shield=[None], allowed_talents=[],
        allowed_support_sources=[dict(gm_confirmation_id='gm:sharpshooter', rapid_reload=True, snipers_nest=True)])
    return raw


class MissThenReload:
    def __init__(self):
        self.count = 0

    def randint(self, low, high):
        assert (low, high) == (1, 10)
        self.count += 1
        return 10 if self.count <= 4 else 3


def dice(seed):
    return MissThenReload()


class SharpshooterTests(TestCase):
    def test_exact_card_and_rifle_admission(self):
        card = hochland_sharpshooter_creature_source('gm:book', initially_loaded=False)
        self.assertEqual(card.definition.wound_limit, 2)
        self.assertEqual(card.definition.resilience.total, 5)
        self.assertTrue(card.definition.brute_wounds.cancel_aim)
        self.assertTrue(card.definition.support.rapid_reload and card.definition.support.snipers_nest)
        rifle = ranged_weapon_combat_profile(RangedWeaponId.HOCHLAND_SHARPSHOOTER_RIFLE)
        ordinary = ranged_weapon_combat_profile(RangedWeaponId.HOCHLAND_LONG_RIFLE)
        self.assertEqual(rifle.reload.required_successes, 3)
        self.assertTrue(rifle.unaimed_attack_grim)
        self.assertEqual(ordinary.reload.required_successes, 4)
        self.assertTrue(ordinary.requires_aim_before_attack)
        sources = (spec(identifier='sharpshooter', npc=card),)
        document = reinforcements_document(sources)
        validator().validate(document)
        self.assertEqual(parse(json.loads(json.dumps(document))), sources)
        with self.assertRaisesRegex(ValueError, 'Sharpshooter rifle'):
            replace(card, definition=replace(card.definition, support=None))

    def test_actual_reload_attack_and_prepared_counts(self):
        parsed = parse_dynamic_encounter_request(json.dumps(request()))
        npc = parsed.request.space.sample(Random(0))
        self.assertTrue(parsed.request.space.contains(npc))
        mutated = parsed.request.space.mutate(npc, Random(5))
        self.assertTrue(parsed.request.space.contains(mutated))
        self.assertTrue(mutated.support.rapid_reload and mutated.support.snipers_nest)
        with self.assertRaisesRegex(ValueError, 'Sharpshooter rifle'):
            replace(npc, support=None)
        source = parsed.request.scenario((npc,), 'sharpshooter')
        result = run_native(self, source, MissThenReload())
        reload, = (pc_melee_proof_event(step.proof) for step in result.steps
            if type(pc_melee_proof_event(step.proof)) is PcNpcRangedReloadProof)
        shot, = (pc_melee_proof_event(step.proof) for step in result.steps
            if type(pc_melee_proof_event(step.proof)) is PcAttackProof
            and pc_melee_proof_event(step.proof).request.actor_id == 'generated-npc:1')
        self.assertTrue(reload.result.completed)
        self.assertEqual(shot.execution.slot.rapid_reload.rule_id, SHARPSHOOTER_RAPID_RELOAD_RULE_ID)
        self.assertEqual(shot.execution.slot.rapid_reload.weapon_instance_id, reload.result.state.weapon_instance_id)
        self.assertIn(SHARPSHOOTER_UNAIMED_RULE_ID,
            {row.rule_id for row in shot.request.kernel_request.attack.attacker_test.quality_modifiers})
        native = command(source, trials=2)
        sequential = run_pc_melee_simulation(native.request, rng_factory=dice)
        parallel = run_pc_melee_simulation_parallel(native.request, workers=2, batch_size=1, rng_factory=dice)
        self.assertEqual(sequential, parallel)
        self.assertEqual(summarize_pc_melee_simulation(sequential).rapid_reload_counts[0].count, 2)

    def test_extreme_reload_grants_aim(self):
        from towr.domain.pc_npc_aim_models import PcNpcAimProof
        from towr.domain.turn_models import CombatSide
        from tests.support.magic_weapon_battles import Threes
        raw = request()
        raw['scene'].update(range='extreme', two_handed_max_range='extreme')
        parsed = parse_dynamic_encounter_request(json.dumps(raw))
        npc = parsed.request.space.sample(Random(0))
        source = parsed.request.scenario((npc,), 'sharpshooter:extreme')
        source = replace(source, facts=replace(source.facts, no_ambush=False),
            battlefield=replace(source.battlefield, ambushing_side=CombatSide.OPPOSITION))
        result = run_native(self, source, Threes())
        aim, = (pc_melee_proof_event(step.proof) for step in result.steps
            if type(pc_melee_proof_event(step.proof)) is PcNpcAimProof)
        self.assertEqual(aim.result.slot.rapid_reload.rule_id, SHARPSHOOTER_RAPID_RELOAD_RULE_ID)
        summary = summarize_pc_melee_simulation(run_pc_melee_simulation(command(source).request,
            rng_factory=lambda seed: Threes()))
        self.assertEqual(summary.rapid_reload_counts[0].count, 1)
        self.assertEqual(summary.npc_aim_counts[0].count, 1)

    def test_allied_npc_uses_same_grant_without_fate(self):
        from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
        from towr.domain.turn_models import CombatSide
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
        parsed = parse_dynamic_encounter_request(json.dumps(request()))
        npc = parsed.request.space.sample(Random(0))
        foe = replace(npc, weapons=tuple(replace(item, initially_loaded=True) for item in npc.weapons))
        source = parsed.request.scenario((foe,), 'allied-sharpshooter')
        source = replace(source, npc_allies=(npc.participant('ally', side=CombatSide.PLAYERS_AND_ALLIES),),
            player_side_activation_order=('pc', 'ally'),
            enemy_target_priority=('pc', 'ally'),
            npc_defeat_decisions=(*source.npc_defeat_decisions,
                MinionDefeatDecision('ally', 'generated-npc:1', NpcDefeatDisposition.KILLED, True),
                MinionDefeatDecision('generated-npc:1', 'ally', NpcDefeatDisposition.KILLED, True)),
            npc_ranged_policies=(*source.npc_ranged_policies, pc_npc_ranged_policy_for_generated(npc, 'ally')))
        result = run_native(self, source, MissThenReload())
        shot, = (pc_melee_proof_event(step.proof) for step in result.steps
            if type(pc_melee_proof_event(step.proof)) is PcAttackProof
            and pc_melee_proof_event(step.proof).request.actor_id == 'ally')
        self.assertEqual(shot.execution.slot.rapid_reload.rule_id, SHARPSHOOTER_RAPID_RELOAD_RULE_ID)
        self.assertFalse(hasattr(result.state.enemy('ally').state, 'fate'))

    def test_arrival_actual_reload_and_extra_attack(self):
        from tests.integration.test_daemon_rift_native import daemon_scene, DAEMON_ROLL, BattleDice, DAEMON, effects
        # A rifle-only loadout keeps the arrived fighter from reasonably
        # switching to its carried Axe and charging in this short scenario.
        card = hochland_sharpshooter_creature_source('gm:book', initially_loaded=False)
        card = replace(card, weapons=card.weapons[:1],
            definition=replace(card.definition, attacks=card.definition.attacks[:1]))
        source = daemon_scene(npc=card)
        fact, = source.battlefield.daemon_rifts
        source = replace(source, battlefield=replace(source.battlefield,
            daemon_rifts=(replace(fact, zone=2, close_actor_ids=()),)))
        result = run_native(self, source, BattleDice(DAEMON_ROLL, follow_up=3))
        actor = effects(result, DAEMON)[0].proof.result.actor_id
        shot, = (pc_melee_proof_event(step.proof) for step in result.steps
            if type(pc_melee_proof_event(step.proof)) is PcAttackProof
            and pc_melee_proof_event(step.proof).request.actor_id == actor)
        self.assertEqual(shot.execution.slot.rapid_reload.rule_id, SHARPSHOOTER_RAPID_RELOAD_RULE_ID)
        self.assertIn(SHARPSHOOTER_UNAIMED_RULE_ID,
            {row.rule_id for row in shot.request.kernel_request.attack.attacker_test.quality_modifiers})
        from tests.support.pc_prepared_assertions import PcPreparedAssertions
        PcPreparedAssertions.assert_same(self, source, factory=lambda seed: BattleDice(DAEMON_ROLL, follow_up=3))

    def test_dynamic_search_replay(self):
        parsed = parse_dynamic_encounter_request(json.dumps(request()))
        result = execute_dynamic_encounter(parsed)
        report = json.loads(encode_dynamic_encounter_result(parsed, result))
        for candidate in (*report['explored'], *report['validations']):
            self.assertTrue(candidate['npcs'][0]['support']['rapid_reload'])
            self.assertEqual(len(candidate['rapid_reload_counts']), 1)
            native = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
            self.assertTrue(native.request.scenario.enemies[0].definition.support.rapid_reload)
