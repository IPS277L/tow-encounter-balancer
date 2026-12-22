"""Actual Monstrous Regeneration, GM1.1 VII153/183."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_native_monstrosity import monster_battle, Constant
from tests.support.magic_weapon_battles import run_native
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition
from towr.domain.monstrosity_models import MonstrosityReactionKind, MonstrositySource
from towr.domain.pc_monster_regeneration_models import (
    PcMonstrousRegenerationProof, regeneration_bank,
)
from towr.domain.resolution_models import MonstrousRegenerationOutcome as Outcome, TargetInjuryPolicy
from towr.engine.pc_melee_runner import complete_pc_melee_step


def regenerative(source, *, limit=5, **changes):
    old = source.enemies[0]
    npc = replace(old.definition.generated_components, injury_policy=TargetInjuryPolicy.MONSTROSITY,
        wound_limit=limit, monstrosity=MonstrositySource(2,MonstrosityReactionKind.REGENERATION,'gm:regeneration'),
        **changes)
    return replace(source,enemies=(npc.participant(old.state.actor_id),))


def regeneration_steps(result):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is PcMonstrousRegenerationProof)


class MonsterRegenerationTests(PcPreparedAssertions, TestCase):
    def test_non_fire_wounds_heal_and_stagger_at_each_own_turn_end(self):
        source = monster_battle(rounds=2,kind=MonstrosityReactionKind.REGENERATION)
        result = run_native(self,source,Constant(1))
        first,second = regeneration_steps(result)
        for step in (first,second):
            self.assertIs(step.proof.result.outcome,Outcome.HEALED)
            self.assertEqual(step.source.enemy('minion1').state.injury.wounds,1)
            self.assertTrue(step.state.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
            self.assertEqual(regeneration_bank(step.state,'minion1').wounds,())
            self.assertEqual(step.state.round_state,step.source.round_state)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(first.state,first.proof)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(first.source,replace(first.proof,request=replace(first.proof.request,has_non_fire_wound=False)))
        # The recorded end cannot skip its mandatory Regeneration.
        following = result.steps[result.steps.index(first)+1]
        with self.assertRaises(ValueError):
            complete_pc_melee_step(first.source,following.proof)
        from towr.engine.pc_melee_runner import apply_pc_melee_step
        bank, = first.source.regeneration
        wound, = bank.wounds
        forged = replace(first.source,regeneration=(replace(bank,wounds=(replace(wound,fire=True),)),))
        with self.assertRaises(ValueError):
            apply_pc_melee_step(forged,first)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_reaction_suppresses_once_even_without_wounds(self):
        source = monster_battle(rounds=2,choose_reaction=True,kind=MonstrosityReactionKind.REGENERATION)
        result = run_native(self,source,Constant(1))
        first,second = regeneration_steps(result)
        self.assertIs(first.proof.result.outcome,Outcome.SUPPRESSED_AND_CONSUMED)
        self.assertEqual(first.proof.request.target_state.wounds,0)
        self.assertEqual(len(regeneration_bank(first.source,'minion1').suppressions),1)
        self.assertEqual(regeneration_bank(first.state,'minion1').suppressions,())
        self.assertIs(second.proof.result.outcome,Outcome.HEALED)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_fireball_wound_cannot_regenerate(self):
        from tests.integration.test_instant_formal_spells import command_for,scenario_for
        from towr.domain.pc_magic_source_models import PcSpellId
        source = regenerative(scenario_for(command_for(PcSpellId.FIREBALL,count=1)),toughness=1,talents=())
        result = run_native(self,source,Constant(1))
        step, = regeneration_steps(result)
        self.assertIs(step.proof.result.outcome,Outcome.UNAVAILABLE_FIRE_WOUNDS)
        wound, = regeneration_bank(step.state,source.enemies[0].state.actor_id).wounds
        self.assertTrue(wound.fire)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_ablaze_hazard_records_each_actual_fire_wound(self):
        from tests.integration.test_instant_formal_spells import command_for,scenario_for
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_magic_source_models import PcSpellId
        source = regenerative(scenario_for(command_for(PcSpellId.SPONTANEOUS_COMBUSTION,count=1)),
            athletics=2,endurance=2)
        def dice():
            return PrefixDice((1,1,1)+(10,)*100)
        result = run_native(self,source,dice())
        step, = regeneration_steps(result)
        self.assertIs(step.proof.result.outcome,Outcome.UNAVAILABLE_FIRE_WOUNDS)
        wounds = regeneration_bank(step.state,source.enemies[0].state.actor_id).wounds
        self.assertEqual(len(wounds),3)
        self.assertTrue(all(row.fire for row in wounds))
        self.assert_same(source,factory=lambda _:dice())

    def test_flaming_weapon_then_ordinary_wound_and_potion(self):
        from tests.integration.test_initial_item_spells import prepared_sword,prior_item,SWORD,with_spells
        from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof
        from towr.domain.potion_models import ConsumableKind,ConsumableItem
        source = regenerative(prepared_sword(),toughness=1,talents=(),
            consumables=(ConsumableItem('health',ConsumableKind.HEALING,1,None),))
        source = replace(source,max_rounds=3,party=(replace(source.party[0],pc=replace(source.party[0].pc,strength=10)),))
        source = with_spells(source,prior_item(SWORD,'pc',remaining=1,weapon_source_item_id=source.party[0].combat_equipment[0].id))
        result = run_native(self,source,Constant(1))
        first,second,third = regeneration_steps(result)
        actor = source.enemies[0].state.actor_id
        self.assertIs(first.proof.result.outcome,Outcome.UNAVAILABLE_FIRE_WOUNDS)
        potion, = (step for step in result.steps if type(step.proof) is PcNpcPotionRecoverProof)
        self.assertEqual(tuple(w.fire for w in regeneration_bank(potion.source,actor).wounds),(True,False))
        self.assertEqual(tuple(w.fire for w in regeneration_bank(potion.state,actor).wounds),(False,))
        self.assertIs(second.proof.result.outcome,Outcome.HEALED)
        self.assertEqual(regeneration_bank(third.state,actor).wounds,())
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_ignited_ammunition_is_fire_and_normal_ammunition_regenerates(self):
        from tests.integration.test_initial_item_spells import prepare_ammunition
        source = regenerative(prepare_ammunition(shots=1,turns=3,rounds=2),toughness=1,talents=())
        result = run_native(self,source,Constant(1))
        first,second = regeneration_steps(result)
        actor = source.enemies[0].state.actor_id
        self.assertIs(first.proof.result.outcome,Outcome.UNAVAILABLE_FIRE_WOUNDS)
        self.assertEqual(tuple(w.fire for w in regeneration_bank(second.source,actor).wounds),(True,False))
        self.assertIs(second.proof.result.outcome,Outcome.HEALED)
        self.assertEqual(tuple(w.fire for w in regeneration_bank(second.state,actor).wounds),(True,))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_reaction_during_own_charge_suppresses_next_turn_not_current(self):
        from tests.integration.test_stand_and_shoot_native import scene,paid_talent,TalentId
        from tests.support.generated_weapon_sources import initial_generated_weapons
        from towr.domain.generated_npc_models import GeneratedWeapon
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.monstrosity_models import MonstrosityReactionChoice
        from towr.domain.pc_monstrosity_models import PcMonstrosityReactionProof
        source = scene(npc_careful=True,throwing=False)
        player = replace(source.party[0],pc=replace(source.party[0].pc,initiative=4,awareness=8),
            talents=(paid_talent(TalentId.STAND_AND_SHOOT),))
        old = source.enemies[0]
        actor = old.state.actor_id
        npc = replace(old.definition.generated_components,ranged=None,initiative=None,awareness=None,
            talents=(),talent_facts=None,weapons=initial_generated_weapons(GeneratedWeapon.STAFF),toughness=1,
            injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=5,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.REGENERATION,'gm:monster'))
        source = replace(source,party=(player,),enemies=(npc.participant(actor),),npc_ranged_policies=(),
            max_rounds=2,battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.MEDIUM),
            monstrosity_reactions=(MonstrosityReactionChoice(
                f'r1:{actor}:battlefield:charge:stand-and-shoot:kernel:monstrosity-impact',actor),))
        # Faith-bound Stand and Shoot has the full actual source journal.
        # Avoid replaying every long copied prefix in the test fixture.
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        result = run_pc_melee_scenario(source,Constant(1))
        reaction, = (row for row in result.state.history if type(row) is PcMonstrosityReactionProof)
        end, = (row for row in result.state.history if type(row) is PcMonstrousRegenerationProof)
        self.assertEqual(end.request.id,f'{source.id}:r2:{actor}:monstrous-regeneration')
        self.assertEqual(end.result.consumed_suppression,reaction.result.follow_ups[0])
        self.assertIs(end.result.outcome,Outcome.SUPPRESSED_AND_CONSUMED)
        self.assertEqual(regeneration_bank(result.state,actor).suppressions,())

    def test_arrived_daemon_retains_regeneration_suppression_from_actual_spell(self):
        from tests.integration.test_daemon_rift_native import daemon_scene,creature,DAEMON_ROLL,BattleDice,effects,DAEMON
        from towr.domain.pc_platter_models import PlatterArrivalKind,PlatterArrivalSource
        from towr.domain.monstrosity_models import MonstrosityReactionChoice
        source = daemon_scene(rounds=2,npc=creature(injury_policy=TargetInjuryPolicy.MONSTROSITY,
            wound_limit=3,monstrosity=MonstrositySource(2,MonstrosityReactionKind.REGENERATION,'gm:daemon'),toughness=1))
        choice = MonstrosityReactionChoice(
            'r2:pc1:casting:execute:preflight:targets:target:1:effect:monstrosity-impact',
            arrival_source=PlatterArrivalSource(PlatterArrivalKind.DAEMON_RIFT,'pc1'))
        source = replace(source,monstrosity_reactions=(choice,))
        result = run_native(self,source,BattleDice(DAEMON_ROLL))
        arrival, = effects(result,DAEMON)
        actor = arrival.proof.result.actor_id
        records = tuple(row for row in result.state.history if type(row) is PcMonstrousRegenerationProof)
        self.assertEqual(len(records),1)
        self.assertEqual(records[0].actor_id,actor)
        self.assertIs(records[0].result.outcome,Outcome.SUPPRESSED_AND_CONSUMED)
        self.assert_same(source,factory=lambda _:BattleDice(DAEMON_ROLL))

    def test_morr_protected_regeneration_updates_actual_mortality_ledger(self):
        from tests.integration.test_pc_morr_combat import patient_scene,commit,finish_turn,start_attack,strike
        from towr.domain.pc_initial_morr_prayer_models import build_initial_pc_morr_prayer,execute_initial_pc_morr_prayer
        from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeStep
        from towr.domain.pc_melee_models import PcMeleeWeapon,PcWeaponHand
        from towr.domain.pc_combat_equipment_models import PcWeaponItem,PcItemLocation
        from towr.domain.injury_models import ProfileInjuryState
        from towr.engine.pc_pending_resolution import resolve_pending_pc_step
        from towr.engine.pc_turn_completion import resolve_pc_turn_end
        from towr.engine.pc_melee_runner import _Decisions
        source = patient_scene(enemy_count=2)
        old = source.enemies[0]
        monster = replace(old,definition=replace(old.definition,id='monster-profile',
            injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=2,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.REGENERATION,'gm:monster')),
            state=replace(old.state,definition_id='monster-profile',injury=ProfileInjuryState(0,2)))
        priest,patient = source.party
        patient = replace(patient,pc=replace(patient.pc,weapon=PcMeleeWeapon.SWORD),
            initial_weapon_hand=PcWeaponHand.LEFT,
            combat_equipment=(PcWeaponItem('sword',PcMeleeWeapon.SWORD,PcItemLocation.HELD,PcWeaponHand.LEFT),))
        source = replace(source,enemies=(monster,source.enemies[1]),party=(priest,patient))
        initial = prepare_pc_melee_state(source)
        state = PcMeleeStep(initial,execute_initial_pc_morr_prayer(
            build_initial_pc_morr_prayer(initial,'pc','minion1'))).state
        state = strike(start_attack(finish_turn(state)))
        while state.pending:
            state = commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
        self.assertEqual(state.enemy('minion1').state.injury.wounds,1)
        state = strike(start_attack(finish_turn(state)),attacker_value=10)
        while state.pending:
            state = commit(state,resolve_pending_pc_step(state,Constant(1),_Decisions()))
        proof = resolve_pc_turn_end(state,Constant(1),_Decisions())
        self.assertIs(type(proof),PcMonstrousRegenerationProof)
        state = commit(state,proof)
        ledger, = state.morr_protections
        self.assertEqual(ledger.state.wounds,0)
        self.assertEqual(ledger.state,state.enemy('minion1').state.injury)
        self.assertEqual(regeneration_bank(state,'minion1').wounds,())
        self.assertEqual(replace(state),state)

    def test_generated_and_saved_sources_replay_on_both_sides(self):
        from tests.integration.test_native_monstrosity import NativeMonstrosityTests
        NativeMonstrosityTests._generated_sources_both_sides_saved_search_and_replay(
            self,'monstrous_regeneration')

    def test_allied_monstrosity_regenerates_actual_enemy_wound(self):
        from tests.support.magic_weapon_battles import magic_battle
        from towr.domain.turn_models import CombatSide
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        source = magic_battle('sword',rounds=2,npc_toughness=20)
        old = source.enemies[0]
        npc = old.definition.generated_components
        monster = replace(npc,injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=2,
            monstrosity=MonstrositySource(2,MonstrosityReactionKind.REGENERATION,'gm:ally'),toughness=1)
        actor = old.state.actor_id
        source = replace(source,enemies=(replace(npc,strength=10).participant(actor),),
            npc_allies=(monster.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            enemy_target_priority=('ally','pc'),npc_defeat_decisions=(
                MinionDefeatDecision('ally',actor,NpcDefeatDisposition.KNOCKED_OUT,True),
                MinionDefeatDecision(actor,'ally',NpcDefeatDisposition.KNOCKED_OUT,True)))
        result = run_native(self,source,Constant(1))
        healed, = (row for row in result.state.history if type(row) is PcMonstrousRegenerationProof
            and row.result.outcome is Outcome.HEALED)
        self.assertEqual(healed.actor_id,'ally')
        self.assertEqual(healed.result.state.wounds,0)
        self.assertTrue(healed.result.state.conditions.has(Condition.STAGGERED))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_dragon_fire_arrow_records_fire_wound(self):
        from tests.support.magic_weapon_battles import magic_battle
        source = regenerative(magic_battle('dragon_bow',distance='medium',npc_ws=1),toughness=1)
        result = run_native(self,source,Constant(1))
        step, = regeneration_steps(result)
        self.assertIs(step.proof.result.outcome,Outcome.UNAVAILABLE_FIRE_WOUNDS)
        wounds = regeneration_bank(step.state,step.proof.actor_id).wounds
        self.assertTrue(wounds)
        self.assertTrue(all(wound.fire for wound in wounds))

    def test_environmental_fire_hazard_keeps_its_actual_wound_origin(self):
        from tests.integration.test_elemental_fire_spells import heat
        from tests.integration.test_instant_formal_spells import command_for,scenario_for
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        from towr.domain.pc_magic_models import PcMagicEffectProof
        fire = heat()
        fire['hazard'].update(inflicts_wound=True,failure_conditions=[],profile_defeat_disposition='knocked_out')
        source = regenerative(scenario_for(command_for(PcSpellId.FIERY_AEGIS,initial_range='close',
            count=1,fire_zones=[fire])),endurance=2,talents=())
        result = run_native(self,source,PrefixDice((1,1,1)+(10,)*100))
        step, = regeneration_steps(result)
        self.assertIs(step.proof.result.outcome,Outcome.UNAVAILABLE_FIRE_WOUNDS)
        wound, = regeneration_bank(step.state,step.proof.actor_id).wounds
        self.assertTrue(wound.fire)
        producer = step.state.history[wound.history_index]
        self.assertIs(type(producer),PcMagicEffectProof)
        self.assertIs(producer.task.kind,PcMagicTaskKind.SPELL_HAZARD_WOUND)
