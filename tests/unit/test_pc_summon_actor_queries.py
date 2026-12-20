"""Honest actor-bank views with real paid summons, without native journal claims."""
from copy import copy, deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase

from tests.unit.test_faith_prayer_conditions import PARTICIPANTS, source
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_action_models import execute_faith_prayer, faith_prayer_declaration
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_summon_models import (
    SummonedNpcBattleEnd, SummonedNpcSource, initial_summoned_npc_state,
)
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_actor_models import (
    pc_active_actor_ids, pc_actor_injury, pc_actor_inventory, pc_actor_is_pc,
    pc_actor_npc_snapshot, pc_actor_npc_update, pc_actor_side, pc_opponent_ids,
)
from towr.domain.pc_npc_catalog import PcBookNpcProfile, create_pc_book_npc
from towr.domain.pc_summon_registry_models import pc_summon, pc_summon_bank, pc_summon_turn_eligible
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionSlotRequest, CombatRoundState, CombatSide, CombatTurnStartRequest,
)
from towr.rules.turn_resolution import reserve_combat_action_slot, start_combat_turn


def wolf(actor='pc', *, round_number=1, label=None):
    completed = {'pc': (), 'ally': ('pc',), 'npc': ('pc', 'ally')}[actor]
    paid = source(PrayerId.HOWL_OF_THE_WOLF, actor=actor if actor != 'ally' else 'pc',
        completed=completed if actor != 'ally' else ())
    if actor == 'ally' or round_number != 1 or label is not None:
        label = f'{actor}:{round_number}' if label is None else label
        turn = start_combat_turn(CombatTurnStartRequest('actual:turn:'+label,
            CombatRoundState(round_number, PARTICIPANTS, completed_turn_entity_ids=completed), actor))
        reserved = reserve_combat_action_slot(CombatActionSlotRequest('actual:reserve:'+label,
            turn.state, actor, faith_prayer_declaration(PrayerId.HOWL_OF_THE_WOLF), ActionSlotGrant.STANDARD))
        ledger = paid.payment.source_request.observance
        if ledger.source.actor_id != actor:
            ledger = replace(ledger, source=replace(ledger.source, actor_id=actor))
        request = replace(paid.payment.source_request, id='actual:prayer:'+label, observance=ledger,
            round_state=reserved.state, turn_start=turn,
            activation=replace(paid.activation, instance_id='actual:instance:'+label,
                actor_id=actor, target_ids=(actor,),
                activation_round=round_number, activation_turn_id=turn.request_id,
                activation_action_id='actual:prayer:'+label))
        payment = execute_faith_prayer(request)
        field = replace(paid.activation_battlefield,
            spatial=replace(paid.activation_battlefield.spatial, round_number=round_number))
        paid = PaidPrayerEffectSource(payment, payment.observance, field)
    return initial_summoned_npc_state(SummonedNpcSource(paid))


class ActorView(SimpleNamespace):
    def participant(self, actor):
        return next(row for row in self.party if row.actor_id == actor)

    def enemy(self, actor):
        return next(row for row in self.enemies if row.state.actor_id == actor)


def prepared(*rows, round_number=1):
    enemy = create_pc_book_npc(PcBookNpcProfile.FOOTPAD, 'npc')
    ally = create_pc_book_npc(PcBookNpcProfile.FOOTPAD, 'ally')
    ally = replace(ally, state=replace(ally.state, side=CombatSide.PLAYERS_AND_ALLIES))
    original = SimpleNamespace(id='battle', pc_activation_order=('pc',),
        npc_activation_order=('npc', 'ally'), player_activation_order=('pc', 'ally'),
        enemy_activation_order=('npc',), npc_sources=(enemy, ally),
        battlefield=None, ongoing_spells=())
    return ActorView(source=original,
        party=(SimpleNamespace(actor_id='pc', injury=CharacterInjuryState(), weapon_inventory=None),),
        enemies=(enemy, ally), summons=rows, companions=(), mounts=(), history=(),
        morr_protections=(), casting_window=None,
        exited_npc_ids=(), round_state=CombatRoundState(round_number, PARTICIPANTS))


class PcSummonActorQueryTests(TestCase):
    def test_pc_ally_and_enemy_summons_keep_profile_side_and_independent_source(self):
        rows = tuple(wolf(actor) for actor in ('pc', 'ally', 'npc'))
        state = prepared(*rows)
        for row in rows:
            actor = row.source.actor_id
            with self.subTest(summoner=row.source.summoner_id):
                self.assertIs(pc_summon(state, actor), row)
                self.assertIs(pc_actor_npc_snapshot(state, actor), row.snapshot)
                self.assertIs(pc_actor_injury(state, actor), row.snapshot.state.injury)
                self.assertIs(pc_actor_side(state, actor), row.snapshot.state.side)
                self.assertFalse(pc_actor_is_pc(state, actor))
                self.assertIsNone(pc_actor_inventory(state, actor))
                self.assertFalse(hasattr(row, 'fate'))
                self.assertFalse(hasattr(row, 'rider_id'))
        self.assertIsNone(pc_summon(state, 'pc'))
        with self.assertRaises(ValueError):
            pc_actor_npc_snapshot(state, 'foreign')

    def test_present_immediately_but_first_own_turn_requires_next_actual_round(self):
        one, enemy = wolf(), wolf('npc')
        state = prepared(one, enemy)
        self.assertEqual(pc_active_actor_ids(state), ('pc', one.source.actor_id, 'ally', 'npc', enemy.source.actor_id))
        self.assertEqual(pc_opponent_ids(state, 'pc'), ('npc', enemy.source.actor_id))
        self.assertEqual(pc_opponent_ids(state, enemy.source.actor_id), ('pc', one.source.actor_id, 'ally'))
        self.assertFalse(pc_summon_turn_eligible(state, one.source.actor_id))
        self.assertFalse(pc_summon_turn_eligible(state, enemy.source.actor_id))
        self.assertNotIn(one.source.actor_id, tuple(row.entity_id for row in state.round_state.participants))
        later = prepared(one, enemy, round_number=2)
        self.assertTrue(pc_summon_turn_eligible(later, one.source.actor_id))
        self.assertTrue(pc_summon_turn_eligible(later, enemy.source.actor_id))
        self.assertFalse(pc_summon_turn_eligible(later, 'pc'))

    def test_invocation_order_is_retained_and_summoner_death_or_exit_does_not_remove_wolf(self):
        first, second, enemy = wolf(), wolf(round_number=2), wolf('npc')
        state = prepared(first, enemy, second, round_number=3)
        state.party[0].injury = replace(state.party[0].injury, dead=True)
        state.exited_npc_ids = ('npc',)
        self.assertEqual(pc_active_actor_ids(state),
            (first.source.actor_id, second.source.actor_id, 'ally', enemy.source.actor_id))
        self.assertTrue(pc_summon_turn_eligible(state, first.source.actor_id))
        self.assertTrue(pc_summon_turn_eligible(state, enemy.source.actor_id))

    def test_updates_change_only_actual_summon_body_and_preserve_sources(self):
        first, second = wolf(), wolf('npc')
        state = prepared(first, second)
        injury = replace(first.snapshot.state.injury,
            conditions=first.snapshot.state.injury.conditions.with_condition(Condition.STAGGERED))
        update = pc_actor_npc_update(state, first.source.actor_id, injury=injury)
        self.assertEqual(tuple(update), ('summons',))
        self.assertEqual(update['summons'][0].snapshot.state.injury, injury)
        self.assertIs(update['summons'][0].source, first.source)
        self.assertIs(update['summons'][1], second)
        self.assertIs(state.summons[0], first)
        with self.assertRaises(ValueError):
            pc_actor_npc_update(state, first.source.actor_id,
                snapshot=replace(first.snapshot, state=replace(first.snapshot.state, actor_id='foreign')))
        with self.assertRaises((TypeError, ValueError)):
            pc_actor_npc_update(state, first.source.actor_id, injury=CharacterInjuryState())

    def test_defeated_and_vanished_wolves_leave_candidates_without_erasing_their_source(self):
        original = wolf()
        defeated = replace(original, snapshot=replace(original.snapshot,
            state=replace(original.snapshot.state,
                injury=replace(original.snapshot.state.injury, wounds=2, defeated=True))))
        end = SummonedNpcBattleEnd('battle', 'actual:terminal', original.source.prayer.payment.round_state)
        vanished = replace(original, battle_end=end)
        for row in (defeated, vanished):
            state = prepared(row, round_number=2)
            with self.subTest(vanished=row.vanished):
                self.assertNotIn(row.source.actor_id, pc_active_actor_ids(state))
                self.assertFalse(pc_summon_turn_eligible(state, row.source.actor_id))
                self.assertIs(pc_summon(state, row.source.actor_id), row)
        with self.assertRaises(ValueError):
            pc_actor_npc_update(prepared(vanished), vanished.source.actor_id,
                injury=vanished.snapshot.state.injury)

    def test_bank_rejects_aliases_duplicate_paid_slots_wrong_encounter_and_noncanonical_nested_source(self):
        row = wolf()
        state = prepared(row)
        for rows in ([row], (True,), (row, row), (row, wolf(label='renamed-same-slot'))):
            changed = copy(state)
            changed.summons = rows
            with self.subTest(rows=rows), self.assertRaises((TypeError, ValueError)):
                pc_summon_bank(changed)
        collided = prepared(row)
        collided.source.pc_activation_order = ('pc', row.source.actor_id)
        with self.assertRaises(ValueError):
            pc_summon_bank(collided)
        foreign = prepared(row)
        foreign.source.id = 'foreign'
        with self.assertRaises(ValueError):
            pc_summon_bank(foreign)
        forged = deepcopy(row)
        object.__setattr__(forged.source.profile, 'strength', 99)
        with self.assertRaises((TypeError, ValueError)):
            pc_actor_npc_snapshot(prepared(forged), forged.source.actor_id)
        forged = deepcopy(row)
        object.__setattr__(forged.snapshot.state, 'side', CombatSide.OPPOSITION.value)
        with self.assertRaises((TypeError, ValueError)):
            pc_summon_bank(prepared(forged))

    def test_raw_identifiers_rounds_and_side_filter_cannot_borrow_typed_admission(self):
        row = wolf()
        for actor in (True, 1, None, ''):
            with self.subTest(actor=actor), self.assertRaises(TypeError):
                pc_summon(prepared(row), actor)
        for number in (True, '2', 0):
            state = prepared(row)
            state.round_state = SimpleNamespace(round_number=number)
            with self.subTest(round_number=number), self.assertRaises((TypeError, ValueError)):
                pc_summon_turn_eligible(state, row.source.actor_id)
        with self.assertRaises(TypeError):
            pc_active_actor_ids(prepared(row), CombatSide.PLAYERS_AND_ALLIES.value)
