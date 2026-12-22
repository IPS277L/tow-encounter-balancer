"""Actual Monstrosity Attack and Reaction receipts, GM1.1 VII92,174."""
from dataclasses import replace
from unittest import TestCase

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from tests.support.magic_weapon_battles import run_native
from towr.domain.attack_models import ResilienceProfile
from towr.domain.condition_models import Condition
from towr.domain.injury_models import DecisionOwner, MonstrosityImpactChoice, ProfileInjuryState
from towr.domain.monstrosity_models import MonstrosityReactionChoice, MonstrosityReactionKind, MonstrositySource
from towr.domain.pc_melee_result_models import PcAttackProof, PcProfileWoundProof
from towr.domain.pc_monstrosity_models import PcMonstrosityReactionProof
from towr.domain.resolution_models import TargetInjuryPolicy


class Constant:
    def __init__(self, value):
        self.value = value

    def randint(self, a, b):
        if (a, b) != (1, 10):
            raise AssertionError('unexpected die')
        return self.value


def monster_battle(*, toughness=1, rounds=2, choose_reaction=False,kind=MonstrosityReactionKind.UNDEAD):
    source = make_pc_melee_scenario(max_rounds=rounds)
    old = source.enemies[0]
    definition = replace(old.definition, injury_policy=TargetInjuryPolicy.MONSTROSITY,
        wound_limit=2, resilience=ResilienceProfile(toughness),
        monstrosity=MonstrositySource(2, kind, 'gm:monster'))
    snapshot = replace(old, definition=definition, state=replace(old.state,
        current_resilience=definition.resilience, injury=ProfileInjuryState(0, 2)))
    choices = (MonstrosityReactionChoice('r1:pc:kernel:monstrosity-impact', 'minion1'),) if choose_reaction else ()
    return replace(source, enemies=(snapshot,), monstrosity_reactions=choices)


class NativeMonstrosityTests(PcPreparedAssertions, TestCase):
    def test_unsteady_reaction_uses_real_athletics_and_only_other_bodies(self):
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        from towr.domain.pc_unsteady_models import UNSTEADY_RULE_ID
        from towr.domain.test_models import Skill
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        source = monster_battle(rounds=1, choose_reaction=True, kind=MonstrosityReactionKind.UNSTEADY)
        result = run_native(self, source, Constant(1))
        fall, = result.state.unsteady_falls
        self.assertEqual(fall.reactor_id, 'minion1')
        self.assertEqual(fall.targets, (('pc', None),))
        step, = (step for step in result.steps if type(step.proof) is PcWeaponHazardProof)
        self.assertIs(step.proof.request.exposure.avoidance_skill, Skill.ATHLETICS)
        self.assertEqual(step.proof.request.exposure.rating, 3)
        self.assertEqual(step.proof.request.exposure.rule_id, UNSTEADY_RULE_ID)
        self.assertEqual(step.proof.request.actor_id, 'pc')
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.state, step.proof)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.source, replace(step.proof,
                request=replace(step.proof.request, actor_id='minion1')))
        from towr.engine.pc_melee_runner import apply_pc_melee_step
        with self.assertRaises(ValueError):
            apply_pc_melee_step(replace(step.source,unsteady_falls=()),step)
        self.assert_same(source, factory=lambda seed:Constant(1))

    def test_already_prone_does_not_repeat_wave(self):
        from tests.support.pc_melee_fixtures import make_pc_melee_party_scenario
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source = make_pc_melee_party_scenario(pc_count=2, enemy_count=1,max_rounds=2)
        monster = monster_battle(kind=MonstrosityReactionKind.UNSTEADY).enemies[0]
        source = replace(source,enemies=(monster,),monstrosity_reactions=tuple(
            MonstrosityReactionChoice(f'r{number}:{member.actor_id}:kernel:monstrosity-impact','minion1')
            for number in (1,2) for member in source.party))
        result = run_native(self,source,Constant(1))
        fall, = result.state.unsteady_falls
        self.assertEqual(fall.targets,(('pc1',None),('pc2',None)))
        reactions = tuple(step.proof.result for step in result.steps if type(step.proof) is PcMonstrosityReactionProof)
        self.assertEqual(len(reactions),4)
        self.assertEqual(tuple(row.outcome.value for row in reactions),('fall_prone', *('already_prone',)*3))
        self.assertEqual(tuple(step.proof.request.actor_id for step in result.steps
            if type(step.proof) is PcWeaponHazardProof),('pc1','pc2'))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_voluntary_recovery_allows_new_fall(self):
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source = magic_battle('sword',rounds=2,npc_toughness=1)
        old = source.enemies[0]
        monster = replace(old.definition.generated_components, injury_policy=TargetInjuryPolicy.MONSTROSITY,
            wound_limit=3,monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNSTEADY,'gm:monster'))
        actor = old.state.actor_id
        source = replace(source,enemies=(monster.participant(actor),),monstrosity_reactions=tuple(
            MonstrosityReactionChoice(f'r{number}:pc:kernel:monstrosity-impact',actor) for number in (1,2)))
        result = run_native(self,source,Constant(1))
        self.assertEqual(len(result.state.unsteady_falls),2)
        self.assertEqual(len(tuple(row for row in result.steps if type(row.proof) is PcWeaponHazardProof)),2)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_wind_blast_fall_freezes_same_zone_and_inflicts_profile_wound(self):
        from tests.integration.test_instant_formal_spells import command_for, scenario_for
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source = scenario_for(command_for(PcSpellId.WIND_BLAST, count=2))
        old = source.enemies[0]
        monster = replace(old.definition.generated_components, injury_policy=TargetInjuryPolicy.MONSTROSITY,
            wound_limit=2, monstrosity=MonstrositySource(2, MonstrosityReactionKind.UNSTEADY, 'gm:monster'))
        source = replace(source, enemies=(monster.participant(old.state.actor_id), source.enemies[1]))
        result = run_native(self, source, Constant(1))
        fall, = result.state.unsteady_falls
        self.assertEqual(fall.targets, (('generated-npc:2', None),))
        step, = (step for step in result.steps if type(step.proof) is PcWeaponHazardProof)
        self.assertEqual(step.proof.result.shortfall, 1)
        self.assertTrue(step.proof.result.state.defeated)
        trigger = next(row for row in result.steps if row.state.unsteady_falls and not row.source.unsteady_falls)
        self.assertIs(type(trigger.proof), PcMagicEffectProof)
        self.assert_same(source, factory=lambda seed:Constant(1))

    def test_empty_unsteady_zone_has_no_synthetic_test(self):
        from tests.integration.test_instant_formal_spells import command_for,scenario_for
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source = scenario_for(command_for(PcSpellId.WIND_BLAST,count=1))
        old = source.enemies[0]
        monster = replace(old.definition.generated_components, injury_policy=TargetInjuryPolicy.MONSTROSITY,
            wound_limit=2,monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNSTEADY,'gm:monster'))
        source = replace(source,enemies=(monster.participant(old.state.actor_id),))
        result = run_native(self,source,Constant(1))
        fall, = result.state.unsteady_falls
        self.assertEqual(fall.targets,())
        self.assertFalse(any(type(row.proof) is PcWeaponHazardProof for row in result.steps))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_attached_mount_has_its_own_athletics_check(self):
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.pc_mount_models import CombatMount
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source = magic_battle('sword',rounds=1,npc_toughness=1)
        old = source.enemies[0]
        monster = replace(old.definition.generated_components,injury_policy=TargetInjuryPolicy.MONSTROSITY,
            wound_limit=2,monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNSTEADY,'gm:monster'))
        source = replace(source,enemies=(monster.participant(old.state.actor_id),),
            party=(replace(source.party[0],mount=CombatMount.HORSE),),facts=replace(source.facts,unmounted=False),
            monstrosity_reactions=(MonstrosityReactionChoice('r1:pc:kernel:monstrosity-impact',old.state.actor_id),))
        result = run_native(self,source,Constant(1))
        fall, = result.state.unsteady_falls
        self.assertEqual(fall.targets,(('pc',None),('pc:mount',None)))
        checks = tuple(row.proof for row in result.steps if type(row.proof) is PcWeaponHazardProof)
        self.assertEqual(tuple(row.request.actor_id for row in checks),('pc','pc:mount'))
        self.assertIsNone(checks[1].glorious)
        self.assertIsNone(checks[1].fate_decline)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_unsteady_keeps_both_frozen_bilocation_targets_after_reveal(self):
        from tests.integration.test_initial_bilocation import (
            unmemorised, scenario_for, command_for, SPELL, declaration, with_spells, seed)
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source = unmemorised(scenario_for(command_for(SPELL,count=1,initial_range='close',
            bilocations=[declaration()])))
        source = with_spells(source,seed('pc'))
        old = source.enemies[0]
        monster = replace(old.definition.generated_components,injury_policy=TargetInjuryPolicy.MONSTROSITY,
            wound_limit=2,monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNSTEADY,'gm:monster'),
            toughness=1,talents=())
        source = replace(source,enemies=(monster.participant(old.state.actor_id),),
            party=(replace(source.party[0],pc=replace(source.party[0].pc,strength=10,agility=1)),),
            monstrosity_reactions=(MonstrosityReactionChoice('r1:pc:kernel:monstrosity-impact',old.state.actor_id),))
        result = run_native(self,source,Constant(1))
        fall, = result.state.unsteady_falls
        first,second = tuple(step.proof for step in result.steps if type(step.proof) is PcWeaponHazardProof)
        self.assertEqual(tuple(row.request.placement_id for row in (first,second)),
            tuple(placement for placement,_ in fall.targets))
        self.assertIsNotNone(first.result.bilocation_reveal)
        self.assertIsNotNone(second.result.pending_character_wound)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_unsteady_fall_of_actual_arrived_daemon(self):
        from tests.integration.test_daemon_rift_native import daemon_scene, creature, DAEMON_ROLL, BattleDice, effects, DAEMON
        from towr.domain.pc_platter_models import PlatterArrivalKind, PlatterArrivalSource
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source = daemon_scene(rounds=2, npc=creature(injury_policy=TargetInjuryPolicy.MONSTROSITY,
            wound_limit=2, monstrosity=MonstrositySource(2, MonstrosityReactionKind.UNSTEADY, 'gm:daemon'), toughness=1))
        choice = MonstrosityReactionChoice(
            'r2:pc1:casting:execute:preflight:targets:target:1:effect:monstrosity-impact',
            arrival_source=PlatterArrivalSource(PlatterArrivalKind.DAEMON_RIFT, 'pc1'))
        source = replace(source, monstrosity_reactions=(choice,))
        result = run_native(self, source, BattleDice(DAEMON_ROLL))
        arrival, = effects(result, DAEMON)
        fall, = result.state.unsteady_falls
        self.assertEqual(fall.reactor_id, arrival.proof.result.actor_id)
        self.assertNotIn(fall.reactor_id, tuple(target for target, _ in fall.targets))
        self.assertTrue(any(type(row.proof) is PcWeaponHazardProof for row in result.steps))
        self.assert_same(source, factory=lambda seed:BattleDice(DAEMON_ROLL))

    def test_unsteady_profile_wound_with_actual_morr_contact(self):
        from tests.integration.test_pc_morr_combat import patient_scene,commit,finish_turn,start_attack,strike
        from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
        from towr.domain.pc_combat_equipment_models import PcWeaponItem,PcItemLocation
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_priority_reactions import resolve_pc_reaction_step
        from towr.engine.pc_melee_runner import _Decisions
        source = patient_scene(enemy_count=2)
        old = source.enemies[0]
        monster = replace(old,definition=replace(old.definition,id='monster-profile',
            injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=2,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNSTEADY,'gm:monster')),
            state=replace(old.state,definition_id='monster-profile',injury=ProfileInjuryState(0,2)))
        priest,patient = tuple(replace(row,defeat_decisions=tuple(replace(d,disposition=NpcDefeatDisposition.KILLED)
            for d in row.defeat_decisions)) for row in source.party)
        patient = replace(patient,pc=replace(patient.pc,weapon=PcMeleeWeapon.SWORD),
            initial_weapon_hand=PcWeaponHand.LEFT,
            combat_equipment=(PcWeaponItem('sword',PcMeleeWeapon.SWORD,PcItemLocation.HELD,PcWeaponHand.LEFT),))
        source = replace(source,enemies=(monster,source.enemies[1]),party=(priest,patient),
            monstrosity_reactions=(MonstrosityReactionChoice('r1:patient:kernel:monstrosity-impact','minion1'),))
        initial = prepare_pc_melee_state(source)
        state = PcMeleeStep(initial,execute_initial_pc_morr_prayer(
            build_initial_pc_morr_prayer(initial,'pc','minion2'))).state
        state = strike(start_attack(finish_turn(state)))
        state = commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
        fall, = state.unsteady_falls
        self.assertEqual(fall.targets,(('pc',None),('patient',None),('minion2',None)))
        for actor in ('pc','patient','minion2'):
            proof = resolve_pc_reaction_step(state,Constant(1),_Decisions())
            self.assertIs(type(proof),PcWeaponHazardProof)
            self.assertEqual(proof.request.actor_id,actor)
            state = commit(state,proof)
        from towr.domain.pc_weapon_area_models import PcWeaponAreaEndProof
        end = resolve_pc_reaction_step(state,Constant(1),_Decisions())
        self.assertEqual(end,PcWeaponAreaEndProof(fall.event_id))
        state = commit(state,end)
        ledger, = state.morr_protections
        self.assertTrue(ledger.state.defeated)
        self.assertFalse(ledger.dead)
        self.assertEqual(len(ledger.pending_causes),1)
        self.assertEqual(replace(state),state)

    def test_allied_monstrosity_falls_on_both_sides(self):
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        from towr.domain.turn_models import CombatSide
        from towr.domain.pc_weapon_area_models import PcWeaponHazardProof
        source = magic_battle('sword',rounds=1,npc_toughness=20)
        old = source.enemies[0]
        npc = old.definition.generated_components
        monster = replace(npc,injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=2,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNSTEADY,'gm:monster'),toughness=1)
        actor = old.state.actor_id
        source = replace(source,enemies=(replace(npc,strength=10).participant(actor),),
            npc_allies=(monster.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            enemy_target_priority=('ally','pc'),npc_defeat_decisions=(
                MinionDefeatDecision('ally',actor,NpcDefeatDisposition.KNOCKED_OUT,True),
                MinionDefeatDecision(actor,'ally',NpcDefeatDisposition.KNOCKED_OUT,True)),
            monstrosity_reactions=(MonstrosityReactionChoice(f'r1:{actor}:kernel:monstrosity-impact','ally'),))
        result = run_native(self,source,Constant(1))
        fall, = result.state.unsteady_falls
        self.assertEqual(fall.reactor_id,'ally')
        self.assertEqual(tuple(row.proof.request.actor_id for row in result.steps
            if type(row.proof) is PcWeaponHazardProof),('pc',actor))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_generated_unsteady_sources_both_sides_saved_search_and_replay(self):
        self._generated_sources_both_sides_saved_search_and_replay('unsteady')

    def test_flight_reaction_prefers_actual_air_zone_from_close(self):
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec,PcAirspaceSpec,battlefield_is_midair
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
        from towr.domain.pc_battlefield_movement_models import aerialmovement_permission
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        source=monster_battle(rounds=1,choose_reaction=True,kind=MonstrosityReactionKind.FLIGHT)
        source=replace(source,party=(replace(source.party[0],policy=PcMeleePolicy.AUTOMATIC_COMBAT),),
            battlefield=PcBattlefieldSpec(R.CLOSE,R.LONG,airspace=PcAirspaceSpec()),
            facts=replace(source.facts,can_leave_zone=True))
        state=prepare_pc_melee_state(source)
        zone=state.battlefield.spatial.placement_for('minion1').zone_id
        air=next(a for a,g in state.battlefield.air_to_ground if g==zone)
        self.assertFalse(aerialmovement_permission(state,'minion1',(air,)))
        result=run_native(self,source,Constant(1))
        movement,=(step.proof for step in result.steps if type(step.proof) is PcPortalGiveGroundProof
            and step.proof.request.pending.reaction is not None)
        self.assertEqual(movement.give_ground_result.destination_zone_id,air)
        self.assertTrue(battlefield_is_midair(movement.battlefield,'minion1'))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_flight_without_route_causes_profile_wound(self):
        source=monster_battle(rounds=1,choose_reaction=True,kind=MonstrosityReactionKind.FLIGHT)
        result=run_native(self,source,Constant(1))
        reaction,=(step.proof for step in result.steps if type(step.proof) is PcMonstrosityReactionProof)
        self.assertEqual(reaction.result.profile_wound.wounds_inflicted,1)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_scarab_credits_actual_reaction_wound_once(self):
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.pc_magic_weapon_models import PcScarabChargeProof
        source=magic_battle('scarab_knife',rounds=1,npc_toughness=1)
        old=source.enemies[0]
        monster=replace(old.definition.generated_components,injury_policy=TargetInjuryPolicy.MONSTROSITY,
            wound_limit=2,monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNDEAD,'gm:monster'))
        target=old.state.actor_id
        source=replace(source,enemies=(monster.participant(target),),
            monstrosity_reactions=(MonstrosityReactionChoice('r1:pc:kernel:monstrosity-impact',target),))
        result=run_native(self,source,Constant(1))
        charge,=(step.proof for step in result.steps if type(step.proof) is PcScarabChargeProof)
        self.assertEqual(charge.transition.wound.wounds_inflicted,1)
        self.assertEqual(charge.transition.after_inventory.items[0].charges,1)

    def test_flight_can_retreat_on_two_different_turns_in_one_round(self):
        from tests.support.pc_melee_fixtures import make_pc_melee_party_scenario
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
        from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
        from towr.domain.pc_give_ground_models import given_ground_this_turn
        source=make_pc_melee_party_scenario(pc_count=2,enemy_count=1,max_rounds=1)
        monster=monster_battle(kind=MonstrosityReactionKind.FLIGHT).enemies[0]
        source=replace(source,enemies=(monster,),party=tuple(replace(p,policy=PcMeleePolicy.AUTOMATIC_COMBAT)
            for p in source.party),battlefield=PcBattlefieldSpec(R.CLOSE,R.LONG),
            facts=replace(source.facts,can_leave_zone=True),monstrosity_reactions=tuple(
                MonstrosityReactionChoice(f'r1:{p.actor_id}:kernel:monstrosity-impact','minion1') for p in source.party))
        result=run_native(self,source,Constant(1))
        retreats=tuple(step for step in result.steps if type(step.proof) is PcPortalGiveGroundProof
            and step.proof.request.pending.reaction is not None)
        self.assertEqual(len(retreats),2)
        for step in retreats:
            from towr.domain.pc_give_ground_models import pc_give_ground_context
            from towr.domain.resolution_models import GiveGroundDestinationPreference
            self.assertEqual(step.state.battlefield.spatial.gave_ground_entity_ids,('minion1',))
            self.assertTrue(given_ground_this_turn(step.state,'minion1'))
            self.assertFalse(step.proof.request.pending.reaction.context.has_given_ground_this_turn)
            context=pc_give_ground_context(step.state,'minion1',step.proof.request.pending.inflictor_id,
                destination_preference=GiveGroundDestinationPreference.VERTICAL_MIDAIR_IF_ABLE)
            self.assertTrue(context.given_this_round)
            self.assertFalse(context.can_leave)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_magic_flight_reaction_moves_actual_target(self):
        from tests.support.pc_magic_scenarios import magic_scenario
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec,PcAirspaceSpec,battlefield_is_midair
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as R
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
        source=magic_scenario(reason=3,willpower=10,rounds=2,enemies=1,
            spells=(PcSpellId.FIREBALL,),lores=('battle_magic',))
        monster=source.enemies[0]
        monster=replace(monster,definition=replace(monster.definition,injury_policy=TargetInjuryPolicy.MONSTROSITY,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.FLIGHT,'gm:monster')))
        source=replace(source,enemies=(monster,),facts=replace(source.facts,all_opponents_close=False,
            can_leave_zone=True),battlefield=PcBattlefieldSpec(R.LONG,R.LONG,airspace=PcAirspaceSpec()),
            monstrosity_reactions=(MonstrosityReactionChoice(
                'r2:pc1:casting:execute:preflight:targets:target:0:effect:monstrosity-impact','minion1'),))
        result=run_native(self,source,Constant(2))
        effect,=(step.proof for step in result.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.monstrosity_reaction is not None)
        retreat,=(step.proof for step in result.steps if type(step.proof) is PcPortalGiveGroundProof
            and step.proof.request.pending.reaction is not None)
        self.assertEqual(retreat.request.pending.reaction,effect.monstrosity_request)
        self.assertTrue(battlefield_is_midair(retreat.battlefield,'minion1'))
        self.assert_same(source,factory=lambda seed:Constant(2))

    def test_refused_portal_flight_pays_actual_wound_and_ack(self):
        from tests.support.portal_give_ground import paid_portal_retreat
        from tests.integration.test_pc_morr_combat import finish_turn,start_attack,strike,commit
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        from towr.domain.pc_portal_give_ground_models import (build_pc_portal_give_ground,
            execute_pc_portal_give_ground,expected_pc_portal_give_ground_profile_ack)
        def transform(source):
            npc=replace(source.enemies[0].definition.generated_components,injury_policy=TargetInjuryPolicy.MONSTROSITY,
                wound_limit=2,monstrosity=MonstrositySource(2,MonstrosityReactionKind.FLIGHT,'gm:monster'),
                reason=3,willpower=5,toughness=1)
            context=source.battlefield.faith_context
            portal=context.portal_scene
            portal=replace(portal,undead_minds=tuple(replace(x,actor_id='minion1') for x in portal.undead_minds),
                initial_sides=tuple(replace(x,actor_id='minion1') for x in portal.initial_sides))
            context=replace(context,portal_scene=portal,creatures=tuple(replace(x,undead=True)
                if x.actor_id=='minion1' else x for x in context.creatures))
            return replace(source,enemies=(npc.participant('minion1'),),
                battlefield=replace(source.battlefield,faith_context=context),
                monstrosity_reactions=(MonstrosityReactionChoice('r1:pc:kernel:monstrosity-impact','minion1'),))
        state,_=paid_portal_retreat(lines=1,source_transform=transform)
        state=strike(start_attack(finish_turn(state)))
        state=commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
        proof=execute_pc_portal_give_ground(build_pc_portal_give_ground(state),Constant(10),_Decisions())
        self.assertTrue(proof.segment.blocked)
        self.assertEqual(proof.reaction_price.profile_wound.wounds_inflicted,1)
        self.assertIsNone(proof.give_ground_result)
        after=commit(state,proof)
        self.assertEqual(after.battlefield,state.battlefield)
        self.assertEqual(after.round_state,state.round_state)
        after=commit(after,expected_pc_portal_give_ground_profile_ack(after))
        self.assertFalse(after.pending)
        self.assertEqual(after.enemy('minion1').state.injury.wounds,1)

    def test_strong_hit_wound_in_both_execution_paths(self):
        source = monster_battle()
        result = run_native(self, source, Constant(1))
        attacks = [step.proof.execution.resolution for step in result.steps
            if type(step.proof) is PcAttackProof and step.proof.request.target_id == 'minion1']
        self.assertIs(attacks[0].monstrosity_impact.decision_owner, DecisionOwner.ATTACKER)
        self.assertIs(attacks[0].monstrosity_impact.selected_choice, MonstrosityImpactChoice.SUFFER_WOUND)
        self.assertEqual(attacks[0].profile_wound.wounds_inflicted, 1)
        self.assert_same(source, factory=lambda seed: Constant(1))

    def test_declared_undead_reaction_then_profile_ack(self):
        source = monster_battle(choose_reaction=True)
        result = run_native(self, source, Constant(1))
        reaction, = (step.proof for step in result.steps if type(step.proof) is PcMonstrosityReactionProof)
        self.assertEqual(reaction.result.profile_wound.wounds_inflicted, 1)
        self.assertTrue(any(type(step.proof) is PcProfileWoundProof
            and step.proof.source == reaction.result.profile_wound.state_change for step in result.steps))
        self.assert_same(source, factory=lambda seed: Constant(1))

    def test_weak_hit_applies_stagger_without_wound(self):
        source = monster_battle(toughness=20, rounds=1)
        result = run_native(self, source, Constant(1))
        attack = next(step.proof.execution.resolution for step in result.steps
            if type(step.proof) is PcAttackProof and step.proof.request.target_id == 'minion1')
        self.assertTrue(attack.monstrosity_impact.staggered_applied)
        self.assertIsNone(attack.monstrosity_impact.selected_choice)
        self.assertIsNone(attack.profile_wound)
        self.assertTrue(attack.target_state.conditions.has(Condition.STAGGERED))

    def test_defeating_reaction_cannot_be_forged_or_repeated(self):
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        source = monster_battle(choose_reaction=True)
        target = source.enemies[0]
        source = replace(source,enemies=(replace(target,definition=replace(target.definition,wound_limit=1),
            state=replace(target.state,injury=ProfileInjuryState(0,1))),))
        result = run_native(self,source,Constant(1))
        step, = (step for step in result.steps if type(step.proof) is PcMonstrosityReactionProof)
        self.assertTrue(step.proof.result.state.defeated)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.state,step.proof)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(step.source,replace(step.proof,result=replace(step.proof.result,follow_ups=())))
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_generated_sources_both_sides_saved_search_and_replay(self):
        self._generated_sources_both_sides_saved_search_and_replay('undead_monstrosity')

    def test_generated_flight_sources_both_sides_saved_search_and_replay(self):
        self._generated_sources_both_sides_saved_search_and_replay('monstrous_flight')

    def test_arriving_daemon_keeps_actual_monstrosity_flight_source(self):
        from tests.integration.test_daemon_rift_native import daemon_scene,creature,DAEMON_ROLL,BattleDice,effects,DAEMON
        from towr.domain.pc_mount_models import actor_can_fly
        from towr.domain.pc_platter_models import PlatterArrivalKind,PlatterArrivalSource
        from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
        source=daemon_scene(rounds=2,npc=creature(injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=2,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.FLIGHT,'gm:daemon-monster'),toughness=1))
        choice=MonstrosityReactionChoice('r2:pc1:casting:execute:preflight:targets:target:1:effect:monstrosity-impact',
            arrival_source=PlatterArrivalSource(PlatterArrivalKind.DAEMON_RIFT,'pc1'))
        source=replace(source,monstrosity_reactions=(choice,))
        with self.assertRaises(ValueError):
            replace(source,monstrosity_reactions=(replace(choice,arrival_source=replace(choice.arrival_source,owner_id='unknown')),))
        result=run_native(self,source,BattleDice(DAEMON_ROLL))
        arrival,=effects(result,DAEMON)
        self.assertTrue(actor_can_fly(arrival.state,arrival.proof.result.actor_id))
        retreat,=(step.proof for step in result.steps if type(step.proof) is PcPortalGiveGroundProof
            and step.proof.request.pending.reaction is not None)
        self.assertEqual(retreat.actor_id,arrival.proof.result.actor_id)
        self.assert_same(source,factory=lambda seed:BattleDice(DAEMON_ROLL))

    def test_dynamic_arrival_reaction_selector_roundtrips(self):
        import json
        from pathlib import Path
        from tests.integration.test_daemon_rift_native import creature,Course
        from towr.adapters._faith_reinforcement_json import _npc_document
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from tests.integration.test_instant_formal_spells import scenario_for
        from tests.support.magic_weapon_battles import native_document
        raw=json.loads(Path('docs/examples/dynamic/elemental-mage.request.json').read_text())
        raw['npc_count']={'minimum':1,'maximum':1}
        monster=creature(injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=2,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.FLIGHT,'gm:daemon-monster'))
        raw['scene']['daemon_rifts']=[dict(caster_id='pc',gm_confirmation_id='gm:dynamic-daemon',
            npc=_npc_document(monster),zone=0,course=Course.ACT_IMMEDIATELY.value,
            profile_defeat_disposition='knocked_out',manifestation_defeat_disposition='killed')]
        raw['monstrosity_reactions']=[dict(impact_id='r2:pc:kernel:monstrosity-impact',
            arrival_source=dict(kind='daemon_rift',owner_id='pc',occurrence=1))]
        command=parse_dynamic_encounter_request(json.dumps(raw))
        source=scenario_for(command)
        restored=parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(restored.monstrosity_reactions,source.monstrosity_reactions)

    def test_miracle_arrival_selector_binds_only_actual_monster(self):
        from tests.integration.test_pc_reinforcements import reinforcement_source
        from towr.domain.pc_platter_models import PlatterArrivalKind,PlatterArrivalSource
        from towr.domain.pc_miracle_models import build_pc_miracle
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
        from towr.domain.pc_monstrosity_models import monstrosity_impact_choice
        from towr.domain.injury_models import MonstrosityImpactRequest
        from towr.domain.pc_mount_models import actor_can_fly
        source=reinforcement_source()
        context=source.battlefield.faith_context
        offer,=context.miracle_offers
        spec=offer.reinforcements[1]
        monster=replace(spec.npc,injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=2,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.FLIGHT,'gm:miracle-monster'))
        offer=replace(offer,reinforcements=(offer.reinforcements[0],replace(spec,npc=monster)))
        reference=PlatterArrivalSource(PlatterArrivalKind.MIRACLE_REINFORCEMENT,'pc',source_id=offer.id,
            reinforcement_id=spec.id)
        choice=MonstrosityReactionChoice('actual:impact',arrival_source=reference)
        source=replace(source,battlefield=replace(source.battlefield,faith_context=replace(context,miracle_offers=(offer,))),
            monstrosity_reactions=(choice,))
        before=prepare_pc_melee_state(source)
        self.assertIsNone(reference.actor(before))
        after=PcMeleeStep(before,build_pc_miracle(before,'pc',offer.id)).state
        actor=after.reinforcements[1].source.actor_id
        self.assertEqual(reference.actor(after),actor)
        self.assertIsNone(replace(reference,occurrence=2).actor(after))
        self.assertTrue(actor_can_fly(after,actor))
        impact=MonstrosityImpactRequest(source.id+':actual:impact',after.enemy(actor).state.injury,5,1)
        self.assertIs(monstrosity_impact_choice(after,impact,actor),MonstrosityImpactChoice.TRIGGER_REACTION)
        self.assertIs(monstrosity_impact_choice(after,impact,after.reinforcements[0].source.actor_id),
            MonstrosityImpactChoice.SUFFER_WOUND)

    def _generated_sources_both_sides_saved_search_and_replay(self,kind):
        from tests.integration.test_generated_brutes import brute_request
        from random import Random
        import json
        from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request, execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        raw=brute_request()
        raw['search_space'].update(injury_policy=['monstrosity'],allowed_monstrosity_sources=[dict(
            size=2,reaction=kind,gm_confirmation_id='gm:monster')])
        command=parse_dynamic_encounter_request(json.dumps(raw))
        npc=command.request.sample_npc(Random(1))
        self.assertEqual(npc.monstrosity.size,2)
        self.assertTrue(command.request.space.contains(command.request.space.mutate(npc,Random(2))))
        from towr.adapters.character_files import parse_character_file
        document=generated_components_document(npc)
        self.assertEqual(parse_character_file(json.dumps(document),'npc'),document)
        raw['npc_allies']=[dict(actor_id='ally',npc=document)]
        command=parse_dynamic_encounter_request(json.dumps(raw))
        report=json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate=report['explored'][0]
        request=parse_pc_melee_simulation_request(json.dumps(candidate['replay'])).request
        self.assertEqual(request.scenario.npc_allies[0].definition.monstrosity,npc.monstrosity)
        self.assertEqual(run_pc_melee_simulation(request),run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))

    def test_confirmed_size_allows_passage_of_smaller_opponents(self):
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_movement_block_models import pc_enemy_path_blockers
        source=monster_battle()
        from towr.domain.pc_melee_models import PcMeleePolicy
        source=replace(source,party=(replace(source.party[0],policy=PcMeleePolicy.AUTOMATIC_COMBAT),),battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
            enemy_zone_blocking=True),facts=replace(source.facts,can_leave_zone=True))
        state=prepare_pc_melee_state(source)
        origin=state.battlefield.spatial.placement_for('minion1').zone_id
        path=(state.battlefield.spatial.graph.adjacent_zone_ids(origin)[0],)
        self.assertEqual(pc_enemy_path_blockers(state,'minion1',path),())
        self.assertEqual(pc_enemy_path_blockers(state,'pc',path),('minion1',))

    def test_missed_melee_does_not_stagger_monster(self):
        source=monster_battle(toughness=20,rounds=1)
        result=run_native(self,source,Constant(10))
        from towr.domain.attack_models import AttackOutcome, MissConsequence
        attack=next(step.proof for step in result.steps if type(step.proof) is PcAttackProof
            and step.proof.request.actor_id=='minion1')
        self.assertIs(attack.execution.resolution.attack.outcome,AttackOutcome.MISS)
        self.assertIs(attack.execution.resolution.attack.miss_consequence,MissConsequence.NONE)

    def test_undead_immunity_is_not_minion_defeat(self):
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state
        from towr.domain.pc_undead_minion_models import pc_undead_minion_source,pc_undead_psychological_immunities
        from towr.domain.condition_models import EffectClassification
        state=prepare_pc_melee_state(monster_battle())
        self.assertIsNone(pc_undead_minion_source(state,'minion1'))
        immunity,=pc_undead_psychological_immunities(state,'minion1')
        self.assertIs(immunity.classification,EffectClassification.PSYCHOLOGICAL)

    def test_morr_protected_reaction_keeps_actual_mortal_wound(self):
        from tests.integration.test_pc_morr_combat import patient_scene,finish_turn,start_attack,strike,commit
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
        from towr.domain.pc_combat_equipment_models import PcWeaponItem,PcItemLocation
        from towr.domain.minion_defeat_models import NpcDefeatDisposition
        from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        source=patient_scene(enemy_count=2)
        old=source.enemies[0]
        monster=replace(old,definition=replace(old.definition,id='monster-profile',injury_policy=TargetInjuryPolicy.MONSTROSITY,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.UNDEAD,'gm:monster')),
            state=replace(old.state,definition_id='monster-profile'))
        source=replace(source,enemies=(monster,source.enemies[1]),party=tuple(replace(row,pc=replace(row.pc,weapon=PcMeleeWeapon.SWORD),
            defeat_decisions=tuple(replace(decision,disposition=NpcDefeatDisposition.KILLED)
                for decision in row.defeat_decisions),initial_weapon_hand=PcWeaponHand.LEFT,
            combat_equipment=(PcWeaponItem('sword',PcMeleeWeapon.SWORD,PcItemLocation.HELD,PcWeaponHand.LEFT),))
            if row.actor_id=='patient' else row for row in source.party),
            monstrosity_reactions=(MonstrosityReactionChoice('r1:patient:kernel:monstrosity-impact','minion1'),))
        initial=prepare_pc_melee_state(source)
        prayer=execute_initial_pc_morr_prayer(build_initial_pc_morr_prayer(initial,'pc','minion1'))
        state=PcMeleeStep(initial,prayer).state
        state=strike(start_attack(finish_turn(state)))
        proof=resolve_pending_pc_step(state,Constant(1),_Decisions())
        self.assertIs(type(proof),PcMonstrosityReactionProof)
        state=commit(state,proof)
        ledger=state.morr_protections[0]
        self.assertTrue(ledger.state.defeated)
        self.assertFalse(ledger.dead)
        self.assertEqual(len(ledger.pending_causes),1)
        state=commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
        self.assertIn('minion1',state.round_state.excluded_turn_entity_ids)
