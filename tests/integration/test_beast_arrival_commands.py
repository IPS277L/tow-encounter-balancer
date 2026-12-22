"""PG1.4 VII141: concrete orders to and about an actual arriving creature."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_generated_talents_json import talent_request
from tests.integration.test_pc_reinforcements import reinforcement_source
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.unit.test_generated_faith_sources import faith_source
from tests.unit.test_talent_actor_source import npc
from towr.adapters._faith_json import faith_battle_source_document, faith_scene_context_document
from towr.adapters._talent_json import acquired_talents_document, talent_owner_facts_document
from towr.adapters.dynamic_encounter_json import (
    DynamicEncounterInputError, parse_dynamic_encounter_request, execute_dynamic_encounter,
    encode_dynamic_encounter_result,
)
from towr.adapters.pc_melee_json import PcMeleeInputError, parse_pc_melee_simulation_request
from towr.domain.faith_beast_goal_models import BeastCombatGoal, BeastGoalKind
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_world_context_models import BeastCommandOffer, FaithWorldContext
from towr.domain.faith_world_prayer_models import LordOfTheWildResult
from towr.domain.pc_beast_command_models import bound_beast_offer, pc_beast_command
from towr.domain.pc_faith_tactics import _world_choice
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, prepare_pc_melee_state
from towr.domain.pc_miracle_models import build_pc_miracle
from towr.domain.pc_platter_models import PlatterArrivalKind, PlatterArrivalSource
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.talent_models import DeityId
from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee


def arrival_offer(*, target_arrival=False, goal_kind=BeastGoalKind.ATTACK, enemy='minion1'):
    context = reinforcement_source().battlefield.faith_context
    offer, = context.miracle_offers
    specs = offer.reinforcements if target_arrival else offer.reinforcements[:1]
    # The GM confirms these are beasts and gives their combat stats explicitly.
    # A compact generated source keeps ordinary combat independent of a card.
    specs = tuple(replace(row, npc=replace(npc(), toughness=20),
        arrival=replace(row.arrival, close_actor_ids=('pc', enemy))) for row in specs)
    offer = replace(offer, reinforcements=specs)
    beast = PlatterArrivalSource(PlatterArrivalKind.MIRACLE_REINFORCEMENT, 'pc',
        source_id=offer.id, reinforcement_id='beast')
    target = replace(beast, reinforcement_id='ally') if target_arrival else None
    goal = (BeastCombatGoal(goal_kind, target_id=None if target else enemy, target_arrival_source=target)
        if goal_kind in (BeastGoalKind.ATTACK, BeastGoalKind.FOLLOW) else BeastCombatGoal(goal_kind))
    order = BeastCommandOffer('gm:beast', None, 'order', True, False, False, ('pc',),
        goal, beast_arrival_source=beast)
    return replace(context, miracle_offers=(offer,), world=FaithWorldContext(
        context.gm_confirmation_id, ('pc', enemy), beast_orders=(order,)))


def native_source(*, target_arrival=False, rounds=1, goal_kind=BeastGoalKind.ATTACK):
    source = reinforcement_source()
    member, = source.party
    enemy, = source.enemies
    return replace(source, max_rounds=rounds,
        party=(replace(member, pc=replace(member.pc, reason=3, willpower=5, toughness=20)),),
        enemies=(replace(enemy.definition.generated_components, toughness=20).participant('minion1'),),
        battlefield=replace(source.battlefield, faith_context=arrival_offer(
            target_arrival=target_arrival, goal_kind=goal_kind)))


def dynamic_request():
    raw = talent_request()
    raw['search_space'].update(toughness=[20], shield=[None], allowed_talents=[])
    member = raw['party'][0]
    member['characteristics'].update(reason=3, toughness=20)
    member['skills']['willpower'] = 5
    member['resources']['fate'] = 0
    faith = faith_source(DeityId.TAAL)
    member['faith'] = faith_battle_source_document(faith.faith)
    member['talents'] = acquired_talents_document(faith.talents)
    member['talent_facts'] = talent_owner_facts_document(faith.talent_facts)
    raw['scene']['faith_context'] = faith_scene_context_document(
        arrival_offer(goal_kind=BeastGoalKind.HOLD, enemy='generated-npc:1'))
    return raw


class BeastArrivalCommandTests(TestCase):
    def test_paid_source_resolution_both_arrivals_and_missing_occurrence(self):
        source = native_source(target_arrival=True)
        wire = native_document(source)
        restored = parse_pc_melee_simulation_request(json.dumps(wire)).request.scenario
        self.assertEqual(restored, source)
        before = prepare_pc_melee_state(restored)
        order, = restored.battlefield.faith_context.world.beast_orders
        self.assertIsNone(bound_beast_offer(before, order))
        self.assertIsNone(_world_choice(before, 'pc', PrayerId.LORD_OF_THE_WILD))
        after = PcMeleeStep(before, build_pc_miracle(before, 'pc', 'gm:reinforcements')).state
        beast, target = after.reinforcements
        bound = bound_beast_offer(after, order)
        self.assertEqual((bound.beast_id, bound.combat_goal.target_id),
            (beast.source.actor_id, target.source.actor_id))
        missing = replace(order, combat_goal=replace(order.combat_goal,
            target_arrival_source=replace(order.combat_goal.target_arrival_source, occurrence=2)))
        self.assertIsNone(bound_beast_offer(after, missing))
        self.assertEqual(_world_choice(after, 'pc', PrayerId.LORD_OF_THE_WILD).target_ids,
            (beast.source.actor_id,))
        from towr.engine.pc_prayer_execution import execute_pc_prayer_choice
        from towr.engine.pc_melee_runner import _Decisions
        choice = _world_choice(after, 'pc', PrayerId.LORD_OF_THE_WILD)
        proof = execute_pc_prayer_choice(after, choice, Constant(1), _Decisions())
        paid = PcMeleeStep(after, proof).state
        binding = pc_beast_command(paid, beast.source.actor_id)
        self.assertEqual(binding.goal.target_id, target.source.actor_id)
        self.assertEqual(binding.offer, bound)
        self.assertEqual(paid.round_state.active_turn.actor_id, 'pc')
        self.assertEqual(paid.source, restored)
        self.assertIsNone(_world_choice(paid, 'pc', PrayerId.LORD_OF_THE_WILD))
        from towr.domain.pc_beast_command_models import declared_beast_offer
        self.assertEqual(declared_beast_offer(after, proof.effect.effect), order)
        # Re-admit the actual complete prefix. The source is shared, so this
        # does not compare two deep copies of the battle history.
        self.assertEqual(pc_beast_command(replace(paid), beast.source.actor_id), binding)

    def test_arriving_beast_attacks_only_on_its_own_turn_prepared(self):
        source = native_source(rounds=2)
        commands, attacks = [], []
        def observe(before, proof, after):
            if type(proof) is PcPrayerEffectProof and type(getattr(proof.effect, 'effect', None)) is LordOfTheWildResult:
                commands.append(proof.effect.effect)
            if type(proof) is PcAttackProof and before.reinforcements:
                if proof.request.actor_id == before.reinforcements[0].source.actor_id:
                    self.assertEqual(before.round_state.active_turn.actor_id, proof.request.actor_id)
                    attacks.append(proof)
        result = run_prepared_pc_melee(prepare_pc_melee_scenario(source), Constant(1), on_transition=observe)
        try:
            self.assertIsNone(result.unsupported)
            order, = commands
            self.assertIsNotNone(order.accepted_order_id)
            attack, = attacks
            self.assertEqual(attack.request.actor_id, order.order.beast_id)
            self.assertEqual(attack.request.target_id, 'minion1')
        finally:
            result.close()

    def test_commanded_arrival_can_attack_the_selected_same_side_arrival(self):
        from towr.domain.pc_actor_models import pc_actor_side
        from towr.engine.pc_melee_runner import _run_pc_melee_loop, complete_pc_melee_step
        source = native_source(target_arrival=True, rounds=2)
        class AttackReached(Exception):
            pass
        def consume(before, proof):
            after = complete_pc_melee_step(before, proof).state
            if type(proof) is PcAttackProof and len(before.reinforcements) == 2:
                beast, target = before.reinforcements
                if proof.request.actor_id == beast.source.actor_id:
                    self.assertEqual(proof.request.target_id, target.source.actor_id)
                    self.assertIs(pc_actor_side(after, proof.request.actor_id),
                        pc_actor_side(after, proof.request.target_id))
                    raise AttackReached
            return after
        def terminal(*args):
            self.fail('selected arrival never executed its own Attack')
        with self.assertRaises(AttackReached):
            _run_pc_melee_loop(prepare_pc_melee_state(source), Constant(1), consume, terminal)

    def test_opposing_npc_priest_commands_actual_arrival_without_fate(self):
        from tests.integration.test_pc_world_prayers import initial
        from towr.domain.turn_models import CombatSide
        from towr.engine.pc_prayer_execution import execute_pc_prayer_choice
        from towr.engine.pc_melee_runner import _Decisions
        before, actor = initial(PrayerId.LORD_OF_THE_WILD, role='enemy')
        source = before.source
        context = source.battlefield.faith_context
        template = arrival_offer()
        offer, = template.miracle_offers
        zone = before.battlefield.spatial.placement_for(actor).zone_id
        spec, = offer.reinforcements
        offer = replace(offer, gm_confirmation_id=context.gm_confirmation_id,
            actor_ids=(actor,), reinforcements=(replace(spec, arrival=replace(spec.arrival,
                zone_id=zone, close_actor_ids=(actor,))),))
        declaration, = template.world.beast_orders
        declaration = replace(declaration, accessible_actor_ids=(actor,),
            beast_arrival_source=replace(declaration.beast_arrival_source, owner_id=actor),
            combat_goal=BeastCombatGoal(BeastGoalKind.HOLD))
        world = FaithWorldContext(context.gm_confirmation_id, ('pc', actor), beast_orders=(declaration,))
        source = replace(source, battlefield=replace(source.battlefield,
            faith_context=replace(context, world=world, miracle_offers=(offer,))))
        from tests.integration.test_pc_world_prayers import miss_turn
        before = miss_turn(prepare_pc_melee_state(source))
        state = PcMeleeStep(before, build_pc_miracle(before, actor, offer.id)).state
        choice = _world_choice(state, actor, PrayerId.LORD_OF_THE_WILD)
        proof = execute_pc_prayer_choice(state, choice, Constant(1), _Decisions())
        after = PcMeleeStep(state, proof).state
        beast, = after.reinforcements
        self.assertIs(beast.snapshot.state.side, CombatSide.OPPOSITION)
        self.assertFalse(hasattr(beast.snapshot.state, 'fate'))
        self.assertEqual(pc_beast_command(after, beast.source.actor_id).goal.kind, BeastGoalKind.HOLD)
        self.assertEqual(proof.test_fates, ())

    def test_spectral_recast_does_not_inherit_the_first_body_command(self):
        from tests.integration.test_instant_formal_spells import command_for, scenario_for
        from tests.integration.test_final_necromancy_spells import STEED, steed
        from towr.domain.pc_spectral_steed_models import PcSpectralEnd, spectral_arrival_from_proof
        from towr.domain.faith_scene_models import FaithSceneContext, FaithConsciousnessFact
        from tests.support.faith_terminal_facts import terminal_facts
        from towr.domain.pc_faith_admission_models import validate_pc_faith_execution_source
        source = scenario_for(command_for(STEED, count=1, allies=2, initial_range='close',
            spectral_steeds=[steed(rider='ally:2', recast_round=2)]))
        caster, priest, rider = source.party
        faith = faith_source(DeityId.TAAL)
        priest = replace(priest, talents=faith.talents, talent_facts=faith.talent_facts,
            faith=faith.faith, pc=replace(priest.pc, reason=3, willpower=5))
        owner = caster.actor_id
        reference = PlatterArrivalSource(PlatterArrivalKind.SPECTRAL_STEED, owner, source_id='departed:steed')
        orders = tuple(BeastCommandOffer('gm:steed-command', None, 'hold', True, False, False,
            (priest.actor_id,), BeastCombatGoal(BeastGoalKind.HOLD),
            beast_arrival_source=replace(reference, occurrence=index)) for index in (1,2))
        context = FaithSceneContext('gm:steed-scene',
            (FaithConsciousnessFact('gm:awake', priest.actor_id, True),), terminal_facts(priest.actor_id),
            world=FaithWorldContext('gm:steed-scene',
                (*source.pc_activation_order, *source.enemy_activation_order), beast_orders=orders))
        source = replace(source, party=(caster,priest,rider), max_rounds=2,
            battlefield=replace(source.battlefield, faith_context=context))
        validate_pc_faith_execution_source(source)
        bindings, arrivals, ends = [], [], []
        def observe(before, proof, after):
            if (arrived := spectral_arrival_from_proof(proof)) is not None:
                arrivals.append(arrived)
                if len(arrivals) == 2:
                    self.assertIsNone(pc_beast_command(after, arrived.companion.snapshot.state.actor_id))
            if type(proof) is PcSpectralEnd and proof.disappears:
                ends.append(proof)
                self.assertIsNone(pc_beast_command(after, proof.arrival.companion.snapshot.state.actor_id))
            if type(proof) is PcPrayerEffectProof and type(getattr(proof.effect, 'effect', None)) is LordOfTheWildResult:
                from towr.domain.pc_beast_command_models import declared_beast_offer
                bindings.append(declared_beast_offer(before, proof.effect.effect).beast_arrival_source.occurrence)
        result = run_prepared_pc_melee(prepare_pc_melee_scenario(source), Constant(1), on_transition=observe)
        try:
            self.assertIsNone(result.unsupported)
            self.assertEqual(len(arrivals), 2)
            self.assertEqual(len(ends), 1)
            self.assertEqual(bindings, [1,2])
        finally:
            result.close()

    def test_current_dynamic_and_native_reject_unbound_and_malformed_arrival(self):
        for family in ('native', 'dynamic'):
            for mutation in ({'owner_id':'absent'}, {'source_id':'absent'}, {'reinforcement_id':'absent'},
                    {'occurrence':0}, {'kind':'invented'}, {'extra':True}):
                with self.subTest(family=family, mutation=mutation):
                    if family == 'native':
                        raw = native_document(native_source())
                        context = raw['scenario']['battlefield']['faith_context']
                        parse, error = parse_pc_melee_simulation_request, PcMeleeInputError
                    else:
                        raw = dynamic_request()
                        context = raw['scene']['faith_context']
                        parse, error = parse_dynamic_encounter_request, DynamicEncounterInputError
                    context['world']['beast_orders'][0]['beast_arrival_source'].update(mutation)
                    with self.assertRaises(error):
                        parse(json.dumps(raw))

    def test_dynamic_search_and_native_replay_retain_selector(self):
        raw = dynamic_request()
        raw['execution'] = dict(mode='process', workers=1)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        npc = command.request.space.sample(Random(1))
        self.assertTrue(command.request.space.contains(npc))
        result = execute_dynamic_encounter(command)
        report = json.loads(encode_dynamic_encounter_result(command, result))
        for candidate in (*report['explored'], *report['validations']):
            replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
            self.assertEqual(replay.request.scenario.battlefield.faith_context.world,
                command.request.battlefield.faith_context.world)
