"""Source-bound summon query/action components; no fabricated native journals."""
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tests.helpers import SequenceRandom
from tests.unit.test_pc_summon_actor_queries import prepared, wolf
from towr.domain.condition_models import Condition, ConditionState
from towr.domain.pc_actor_models import pc_actor_injury
from towr.domain.pc_battlefield_models import PcBattlefieldSpec, with_actor_placement
from towr.domain.pc_battlefield_manoeuvre_models import (
    PcBattlefieldChargeProof, PcBattlefieldRunProof, battlefield_after_manoeuvre,
    build_pc_battlefield_charge, build_pc_battlefield_run, build_pc_battlefield_run_extension,
    pc_battlefield_actor_speed, project_pc_battlefield_manoeuvre, proposed_pc_battlefield_manoeuvre,
)
from towr.domain.pc_battlefield_movement_models import (
    aerialmovement_permission, battlefield_recovered_injury, expected_pc_action_positioning,
)
from towr.domain.pc_generated_equipment import npc_protection_test
from towr.domain.pc_magic_models import PcMagicModifier, PcMagicTaskKind
from towr.domain.pc_summon_tactics_models import (
    build_pc_summon_recover, pc_summon_selected_action, summon_test_request,
)
from towr.domain.movement_models import MovementSpeed
from towr.domain.npc_roster_models import NpcProtectionProfile
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import DiceModifier, InlineProfile, Skill, TestQuality
from towr.domain.turn_models import (
    ActionSlotGrant, CombatActionDeclaration, CombatActionKind, CombatActionSlotRequest,
    CombatRoundState, CombatTurnParticipant, CombatTurnStartRequest, ManoeuvreKind,
)
from towr.rules.charge_action_execution import execute_charge_movement
from towr.rules.run_action_execution import execute_run_action, resolve_run_athletics_extension
from towr.rules.recover_resolution import execute_recover_action
from towr.rules.turn_resolution import reserve_combat_action_slot, start_combat_turn


def active(*, target_zone='b', used_free=False, conditions=(), wounds=0):
    from towr.domain.enchanted_item_models import EnchantedItems
    creature = wolf()
    injury = replace(creature.snapshot.state.injury, wounds=wounds,
        conditions=ConditionState(frozenset(conditions)))
    creature = replace(creature, snapshot=replace(creature.snapshot,
        state=replace(creature.snapshot.state, injury=injury)))
    state = prepared(creature, round_number=2)
    state.source.battlefield = PcBattlefieldSpec(RangedWeaponRange.MEDIUM, RangedWeaponRange.LONG)
    state.source.party = (SimpleNamespace(actor_id='pc',talents=(),enchanted_items=EnchantedItems()),)
    state.source.participant = lambda actor: next(row for row in state.source.party if row.actor_id==actor)
    state.source.enemy = lambda actor: next(row for row in state.source.npc_sources if row.state.actor_id == actor)
    field = replace(creature.source.initial_battlefield,
        spatial=replace(creature.source.initial_battlefield.spatial, round_number=2))
    state.battlefield = with_actor_placement(field, 'npc', target_zone)
    if used_free:
        state.battlefield = replace(state.battlefield, spatial=replace(state.battlefield.spatial,
            free_move_used_entity_ids=(creature.source.actor_id,)))
    participants = (*state.round_state.participants,
        CombatTurnParticipant(creature.source.actor_id, creature.snapshot.state.side))
    state.round_state = start_combat_turn(CombatTurnStartRequest('actual:wolf:turn',
        CombatRoundState(2, participants, completed_turn_entity_ids=('pc', 'ally')),
        creature.source.actor_id)).state
    original_enemy = state.enemy
    state.enemy = lambda actor: (creature.snapshot if actor == creature.source.actor_id else original_enemy(actor))
    state.magic_modifiers = ()
    state.faith_actors = ()
    state.oaths = ()
    state.pending = ()
    state.pending_wound = None
    state.magic_pending = None
    state.ongoing_dispel_window = None
    state.interceptions = ()
    state.reinforcements = ()
    state.briarroot_bindings = ()
    state.weighted_nets = ()
    state.live_party = state.party
    state.live_enemies = state.enemies[:1]
    return state, creature.source.actor_id


def reserve(state, action, manoeuvre=None):
    state.round_state = reserve_combat_action_slot(CombatActionSlotRequest('actual:wolf:reserve',
        state.round_state, state.round_state.active_turn.actor_id,
        CombatActionDeclaration(action, manoeuvre=manoeuvre), ActionSlotGrant.STANDARD)).state


class PcSummonTacticsTests(TestCase):
    def test_selected_net_release_precedes_standard_summoned_recover_and_has_finite_faith_proof(self):
        from tests.unit.test_summon_restraints import prepared
        from tests.unit.test_companion_weighted_net import throw, release, reserve as reserve_actor
        from towr.domain.pc_weighted_net_models import weighted_net_for_actor
        from towr.domain.pc_faith_combat_models import faith_combat_proof_types,faith_combat_proof_id
        state,actor=prepared(wounded=True)
        bound,_=throw(state,'minion1',actor)
        zone=bound.battlefield.spatial.placement_for(actor).zone_id
        destination=bound.battlefield.spatial.graph.adjacent_zone_ids(zone)[0]
        bound.battlefield=with_actor_placement(bound.battlefield,'minion1',destination)
        reserve_actor(bound,actor,CombatActionKind.RECOVER)
        self.assertIs(pc_summon_selected_action(bound),CombatActionKind.RECOVER)
        with self.assertRaises(ValueError):build_pc_summon_recover(bound)
        proof,updates=release(bound,actor,weighted_net_for_actor(bound,'minion1'))
        self.assertIn(type(proof),faith_combat_proof_types())
        self.assertEqual(faith_combat_proof_id(proof),proof.request.id)
        self.assertTrue(updates['summons'][0].snapshot.state.injury.conditions.has(Condition.DRAINED))

    def test_real_briarroot_proofs_have_finite_faith_ids_without_an_unneeded_release_policy(self):
        from tests.unit.test_summon_restraints import natural_defended
        from tests.unit.test_companion_weighted_net import reserve as reserve_actor
        from towr.domain.pc_briarroot_models import build_briarroot_release,PcBriarrootReleaseProof
        from towr.domain.pc_melee_result_models import pc_melee_briarroot_recovery
        from towr.domain.pc_faith_combat_models import faith_combat_proof_types,faith_combat_proof_id
        state,actor,reaction=natural_defended()
        self.assertIn(type(reaction),faith_combat_proof_types())
        self.assertEqual(faith_combat_proof_id(reaction),reaction.id)
        reserve_actor(state,actor,CombatActionKind.ATTACK)
        self.assertIsNone(pc_melee_briarroot_recovery(state))
        self.assertIs(pc_summon_selected_action(state),CombatActionKind.ATTACK)
        reserve_actor(state,actor,CombatActionKind.RECOVER)
        request=build_briarroot_release(state,state.briarroot_bindings[0].id)
        result=execute_recover_action(request,SequenceRandom([1]*5))
        release=PcBriarrootReleaseProof(request,result,state.briarroot_bindings[0].id,state.briarroot_bindings,())
        self.assertIn(type(release),faith_combat_proof_types())
        self.assertEqual(faith_combat_proof_id(release),request.id)

    def test_actual_skills_default_skills_and_ongoing_penalty_use_own_body(self):
        state, actor = active()
        for skill, profile in ((Skill.MELEE, InlineProfile(3,4)), (Skill.ATHLETICS, InlineProfile(4,4)),
                (Skill.ENDURANCE, InlineProfile(5,3)), (Skill.WILLPOWER, InlineProfile(2,4)),
                (Skill.CHARM, InlineProfile(1,1))):
            with self.subTest(skill=skill):
                self.assertEqual(summon_test_request(state, actor, 'actual:test', skill).profile, profile)
        state.magic_modifiers = (PcMagicModifier('actual:penalty', actor, PcMagicTaskKind.NEXT_TEST_PENALTY),)
        self.assertEqual(summon_test_request(state,actor,'actual:athletics',Skill.ATHLETICS).dice_modifiers,
            (DiceModifier('actual:penalty',-1),))
        with self.assertRaises(ValueError):
            summon_test_request(state, actor, 'actual:shooting', Skill.SHOOTING)
        with self.assertRaises(TypeError):
            summon_test_request(state, actor, 'actual:raw-skill', Skill.ATHLETICS.value)

    def test_natural_protection_selects_actual_athletics_or_explicit_endurance(self):
        state, actor = active()
        profile, test = npc_protection_test(state, actor, 'npc', 'actual:protection')
        self.assertIs(profile.skill, Skill.ATHLETICS)
        self.assertEqual(test.profile, InlineProfile(4,4))
        profile, test = npc_protection_test(state, actor, 'npc', 'actual:brawn', attack_skill=Skill.BRAWN)
        self.assertIs(profile.skill, Skill.ATHLETICS)
        endurance = NpcProtectionProfile(state.summons[0].snapshot.definition.source_rule_id,
            Skill.ENDURANCE, InlineProfile(5,3))
        self.assertEqual(npc_protection_test(state, actor, 'npc', 'actual:endurance', endurance,
            attack_skill=Skill.BRAWN)[1].profile, InlineProfile(5,3))
        with self.assertRaises(ValueError):
            npc_protection_test(state, actor, 'npc', 'actual:illegal-endurance', endurance)

    def test_blinded_and_drained_retain_penalties_and_suppress_positive_bonus(self):
        state, actor = active(conditions=(Condition.BLINDED, Condition.DRAINED), wounds=1)
        test = summon_test_request(state, actor, 'actual:athletics', Skill.ATHLETICS,
            dice_modifiers=(DiceModifier('actual:bonus',2), DiceModifier('actual:penalty',-1)))
        self.assertEqual(test.dice_modifiers, (DiceModifier('actual:penalty',-1),))
        self.assertIn(TestQuality.GRIM, tuple(row.quality for row in test.quality_modifiers))
        self.assertFalse(summon_test_request(state, actor, 'actual:endurance', Skill.ENDURANCE).quality_modifiers)

    def test_actual_deep_formation_support_is_applied_once_then_suppressed_by_drained(self):
        from tests.unit.test_deep_formation import source as supporting_source
        from towr.domain.generated_npc_models import generated_initial_weapon_inventory
        state, actor = active()
        components = supporting_source().enemies[1].definition.generated_components
        ally = components.participant('ally')
        ally = replace(ally, state=replace(ally.state, side=state.summons[0].snapshot.state.side,
            weapon_inventory=generated_initial_weapon_inventory(components, 'ally')))
        state.enemies = (state.enemies[0], ally)
        state.source.npc_sources = state.enemies
        with patch('towr.domain.pc_battlefield_manoeuvre_models.current_pc_charge',
                return_value=SimpleNamespace(target_id=actor)):
            test = npc_protection_test(state, actor, 'npc', 'actual:formation')[1]
            self.assertEqual(tuple(mod.amount for mod in test.dice_modifiers
                if mod.rule_id.startswith('RULE-TALENT-002:deep-formation')), (1,))
            row = state.summons[0]
            state.summons = (replace(row, snapshot=replace(row.snapshot, state=replace(row.snapshot.state,
                injury=replace(row.snapshot.state.injury,
                    conditions=row.snapshot.state.injury.conditions.with_condition(Condition.DRAINED))))),)
            test = npc_protection_test(state, actor, 'npc', 'actual:drained-formation')[1]
            self.assertFalse(any(mod.rule_id.startswith('RULE-TALENT-002:deep-formation')
                for mod in test.dice_modifiers))

    def test_medium_charge_uses_actual_fast_speed_and_projects_only_own_body(self):
        state, actor = active()
        self.assertIs(pc_battlefield_actor_speed(state, actor), MovementSpeed.FAST)
        self.assertIs(proposed_pc_battlefield_manoeuvre(state).kind, ManoeuvreKind.CHARGE)
        self.assertIs(pc_summon_selected_action(state), CombatActionKind.MANOEUVRE)
        self.assertIsNone(expected_pc_action_positioning(state))
        reserve(state, CombatActionKind.MANOEUVRE, ManoeuvreKind.CHARGE)
        request = build_pc_battlefield_charge(state, 'npc')
        result = execute_charge_movement(request, SequenceRandom([]))
        proof = PcBattlefieldChargeProof(request, result, state.battlefield,
            battlefield_after_manoeuvre(state, result, 'npc'))
        updates = project_pc_battlefield_manoeuvre(state, proof)
        self.assertTrue(result.attack_allowed)
        self.assertIn('summons', updates)
        self.assertNotIn('enemies', updates)
        self.assertEqual(updates['summons'][0].snapshot.state.injury, pc_actor_injury(state,actor))
        with self.assertRaises(ValueError):
            build_pc_battlefield_charge(state, 'npc', speed=MovementSpeed.NORMAL)

    def test_far_free_move_uses_two_zones_and_subsequent_run_failure_staggers_actual_wolf(self):
        state, actor = active(target_zone='d')
        movement = expected_pc_action_positioning(state)
        self.assertIsNotNone(movement)
        self.assertEqual(len(movement.movement_request.traversed_zone_ids), 2)
        state, actor = active(target_zone='d', used_free=True)
        self.assertIs(proposed_pc_battlefield_manoeuvre(state).kind, ManoeuvreKind.RUN)
        reserve(state, CombatActionKind.MANOEUVRE, ManoeuvreKind.RUN)
        request = build_pc_battlefield_run(state, 'npc')
        result = execute_run_action(request)
        extension = build_pc_battlefield_run_extension(state, result, 'npc')
        self.assertEqual(extension.athletics_test.profile, InlineProfile(4,4))
        extended = resolve_run_athletics_extension(extension, SequenceRandom([10]*4))
        proof = PcBattlefieldRunProof(request,result,state.battlefield,
            battlefield_after_manoeuvre(state,result,'npc',extension_result=extended), target_id='npc',
            extension_request=extension, extension_result=extended)
        updates = project_pc_battlefield_manoeuvre(state, proof)
        self.assertTrue(updates['summons'][0].snapshot.state.injury.conditions.has(Condition.STAGGERED))
        self.assertNotIn('enemies', updates)

    def test_standard_self_recover_removes_actual_prone_staggered_preserving_wound_drained(self):
        state, actor = active(target_zone='a', conditions=(Condition.PRONE,Condition.STAGGERED,Condition.DRAINED), wounds=1)
        self.assertIs(pc_summon_selected_action(state), CombatActionKind.RECOVER)
        reserve(state, CombatActionKind.RECOVER)
        request = build_pc_summon_recover(state)
        result = execute_recover_action(request, SequenceRandom([]))
        after = battlefield_recovered_injury(pc_actor_injury(state,actor), result)
        self.assertEqual(after.wounds,1)
        self.assertTrue(after.conditions.has(Condition.DRAINED))
        self.assertFalse(after.conditions.has(Condition.PRONE))
        self.assertFalse(after.conditions.has(Condition.STAGGERED))
        self.assertIsNone(request.choice.mount)
        self.assertIsNone(request.choice.object_interaction)

    def test_ground_creature_cannot_fly_or_use_early_turn_and_close_enemy_prevents_charge(self):
        state, actor = active(target_zone='a')
        state.battlefield = with_actor_placement(state.battlefield,actor,'a',close_to_ids=('npc',))
        self.assertIsNone(proposed_pc_battlefield_manoeuvre(state))
        self.assertIs(pc_summon_selected_action(state),CombatActionKind.ATTACK)
        state.battlefield = replace(state.battlefield,air_to_ground=(('b','a'),))
        self.assertFalse(aerialmovement_permission(state,actor,('b',)))
        state.round_state = replace(state.round_state,round_number=1)
        with self.assertRaises(ValueError):
            pc_summon_selected_action(state)
