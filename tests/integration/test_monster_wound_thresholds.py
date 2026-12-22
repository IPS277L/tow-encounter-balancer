"""Actual wound bands of Monstrosities, GM1.1 VII174/177/179/180/183/185."""
from dataclasses import replace
import json
from random import Random
from unittest import TestCase

from tests.integration.test_native_monstrosity import Constant
from tests.integration.test_generated_brutes import brute_request
from tests.support.magic_weapon_battles import magic_battle, run_native, native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request, DynamicEncounterInputError
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.monstrosity_models import MonstrositySource, MonstrosityReactionKind as Kind, MonstrosityNaturalAttack
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_battlefield_models import PcAirspaceSpec, battlefield_is_midair
from towr.domain.pc_monster_landing_models import PcMonsterLandingProof
from towr.domain.pc_mount_models import actor_can_fly
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import Skill


def monster(source, profile, **changes):
    old = source.enemies[0]
    npc = replace(old.definition.generated_components, injury_policy=TargetInjuryPolicy.MONSTROSITY,
        wound_limit=5, monstrosity=profile, **changes)
    return replace(source, enemies=(npc.participant(old.state.actor_id),))


def flying_battle(*, threshold=1, weapon='pistol'):
    from towr.domain.monstrosity_models import MonstrosityReactionChoice
    source = magic_battle('sword',players=2,pc_strength=10,npc_toughness=1)
    shooter = magic_battle(weapon,players=2,pc_strength=10,npc_toughness=1).party[1]
    source = monster(source,MonstrositySource(2,Kind.FLIGHT,'gm:monster',flight_lost_from_wounds=threshold))
    return replace(source,party=(source.party[0],shooter),battlefield=replace(source.battlefield,airspace=PcAirspaceSpec()),
        monstrosity_reactions=(MonstrosityReactionChoice('r1:pc:kernel:monstrosity-impact',source.enemies[0].state.actor_id),))


class MonsterWoundThresholdTests(PcPreparedAssertions, TestCase):
    def test_airborne_monster_lands_at_its_actual_turn_after_wound(self):
        from towr.engine.pc_melee_runner import complete_pc_melee_step
        from towr.domain.pc_melee_result_models import validate_pc_melee_state_source
        source = flying_battle()
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(1))
        landing, = (step for step in result.steps if type(step.proof) is PcMonsterLandingProof)
        loss, = landing.source.monster_flight_losses
        self.assertEqual(loss.due_round,1)
        self.assertEqual(loss.actor_id,actor)
        self.assertTrue(battlefield_is_midair(landing.source.battlefield,actor))
        self.assertFalse(actor_can_fly(landing.source,actor))
        self.assertFalse(battlefield_is_midair(landing.state.battlefield,actor))
        self.assertIn(actor,landing.state.battlefield.spatial.free_move_used_entity_ids)
        self.assertEqual(landing.source.round_state,landing.state.round_state)
        self.assertEqual(landing.state.enemy(actor).state.injury.wounds,1)
        self.assertIsNone(landing.source.round_state.active_turn.action_slots or None)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(landing.state,landing.proof)
        with self.assertRaises(ValueError):
            validate_pc_melee_state_source(replace(landing.source,monster_flight_losses=()))
        with self.assertRaises(ValueError):
            complete_pc_melee_step(landing.source,replace(landing.proof,loss=replace(loss,wound_index=loss.wound_index-1)))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_multi_wound_crosses_threshold_and_disables_natural_attack(self):
        from towr.domain.pc_monstrosity_attack_models import monster_attack_enabled
        from towr.domain.pc_melee_result_models import PcAttackProof
        from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
        source = magic_battle('sword_of_justice',pc_strength=10,npc_toughness=1)
        profile = MonstrositySource(2,Kind.UNSTEADY,'gm:giant',(
            MonstrosityNaturalAttack('stomp',Skill.BRAWN,0,disabled_from_wounds=2),
            MonstrosityNaturalAttack('claw',Skill.MELEE,1)),speed=MovementSpeed.NORMAL)
        source = monster(source,profile,brawn=4)
        actor = source.enemy_activation_order[0]
        result = run_native(self,source,Constant(1))
        attacks = [step.proof for step in result.steps if type(step.proof) is PcImmediateStrikeProof]
        self.assertEqual([row.weapon_intent.natural_attack.id for row in attacks],['claw'])
        self.assertEqual(result.state.enemy(actor).state.injury.wounds,2)
        stomp = next(row for row in result.state.enemy(actor).definition.attacks if row.id=='stomp')
        self.assertFalse(monster_attack_enabled(result.state,actor,stomp))
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_regeneration_restores_attack_and_unwounded_casting_bonus(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_magic_actor_models import actor_willpower_test
        from towr.domain.pc_monstrosity_attack_models import monster_attack_enabled
        from towr.domain.pc_monster_regeneration_models import PcMonstrousRegenerationProof
        source = magic_battle('sword',pc_strength=10,npc_toughness=1)
        actor = source.enemy_activation_order[0]
        profile = MonstrositySource(2,Kind.REGENERATION,'gm:hag',(
            MonstrosityNaturalAttack('claw',Skill.MELEE,1,disabled_from_wounds=1),),
            unwounded_casting_bonus=True)
        npc = replace(mage(),injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=5,monstrosity=profile)
        source = replace(source,enemies=(npc.participant(actor),))
        result = run_native(self,source,Constant(1))
        healed, = (step for step in result.steps if type(step.proof) is PcMonstrousRegenerationProof)
        claw = next(row for row in healed.state.enemy(actor).definition.attacks if row.id=='claw')
        self.assertFalse(monster_attack_enabled(healed.source,actor,claw))
        self.assertTrue(monster_attack_enabled(healed.state,actor,claw))
        def bonus(state,casting):
            return sum(mod.amount for mod in actor_willpower_test(state,actor,'band:test',casting=casting).dice_modifiers
                if mod.rule_id=='RULE-NPC-005:unwounded-casting')
        self.assertEqual(bonus(healed.source,True),0)
        self.assertEqual(bonus(healed.state,True),1)
        self.assertEqual(bonus(healed.state,False),0)
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_unwounded_monster_casts_with_its_actual_bonus(self):
        from tests.integration.test_c26_npc_magic_native import scene
        from towr.domain.pc_countercasting_models import completed_casting_proofs
        source = monster(scene(),MonstrositySource(2,Kind.REGENERATION,'gm:hag',
            speed=MovementSpeed.NORMAL,unwounded_casting_bonus=True))
        result = run_native(self,source,Constant(1))
        cast, = completed_casting_proofs(tuple(step.proof for step in result.steps))
        actor = source.enemy_activation_order[0]
        self.assertEqual(cast.actor_id,actor)
        self.assertEqual([mod.amount for mod in cast.request.casting_request.test.dice_modifiers
            if mod.rule_id=='RULE-NPC-005:unwounded-casting'],[1])
        self.assert_same(source,factory=lambda _:Constant(1))

    def test_dynamic_sources_bound_thresholds_and_speed(self):
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.adapters._pc_melee_scenario_json import generated_components_document
        from towr.adapters.character_files import parse_character_file
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
        from towr.domain.pc_melee_result_models import initial_pc_melee_state
        raw = brute_request()
        raw['search_space'].update(injury_policy=['monstrosity'],wound_limit=[2,5],
            allowed_monstrosity_sources=[dict(size=2,reaction='undead_monstrosity',gm_confirmation_id='gm:dragon',
                fly=True,speed='fast',flight_lost_from_wounds=3,natural_attacks=[
                    dict(id='stomp',skill='melee',damage_modifier=0,disabled_from_wounds=3)])])
        command = parse_dynamic_encounter_request(json.dumps(raw))
        for seed in range(6):
            npc = command.request.sample_npc(Random(seed))
            self.assertEqual(npc.wound_limit,5)
            self.assertTrue(command.request.space.contains(command.request.space.mutate(npc,Random(seed))))
        source = command.request.scenario((npc,), 'bands:source')
        native = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        self.assertEqual(native,source)
        state = initial_pc_melee_state(native)
        actor = source.enemy_activation_order[0]
        self.assertTrue(actor_can_fly(state,actor))
        self.assertIs(pc_battlefield_actor_speed(state,actor), MovementSpeed.FAST)
        document = generated_components_document(npc)
        self.assertEqual(parse_character_file(json.dumps(document),'npc'),document)
        raw['npc_allies'] = [dict(actor_id='ally',npc=document)]
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        replay = parse_pc_melee_simulation_request(json.dumps(report['explored'][0]['replay'])).request
        self.assertEqual(replay.scenario.npc_allies[0].definition.monstrosity,npc.monstrosity)
        self.assertEqual(replay.scenario.enemies[0].definition.monstrosity,npc.monstrosity)
        self.assertEqual(run_pc_melee_simulation(replay),run_pc_melee_simulation_parallel(replay,workers=2,batch_size=1))
        raw['search_space']['wound_limit'] = [2,3]
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))

    def test_staunch_before_own_turn_cancels_landing(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from towr.domain.pc_magic_source_models import PcSpellId
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        source = flying_battle()
        actor = source.enemy_activation_order[0]
        wizard = mage()
        wizard = replace(wizard,willpower=10,toughness=100,wizard=replace(wizard.wizard,
            lores=('battle_magic',),memorised_spells=(PcSpellId.STAUNCH,)))
        party = tuple(replace(p,target_priority=(*p.target_priority,'healer'),
            defeat_decisions=(*p.defeat_decisions,replace(p.defeat_decisions[0],target_id='healer')))
            for p in source.party)
        source = replace(source,party=party,enemies=(*source.enemies,wizard.participant('healer')),
            enemy_activation_order=('healer',actor))
        result = run_native(self,source,Constant(1))
        healing, = (step for step in result.steps if type(step.proof) is PcMagicEffectProof
            and step.proof.task.kind is PcMagicTaskKind.STAUNCH)
        self.assertEqual(healing.proof.task.target_id,actor)
        self.assertTrue(battlefield_is_midair(healing.source.battlefield,actor))
        self.assertFalse(actor_can_fly(healing.source,actor))
        self.assertTrue(actor_can_fly(healing.state,actor))
        self.assertEqual(healing.state.monster_flight_losses,())
        self.assertFalse(any(type(step.proof) is PcMonsterLandingProof for step in result.steps))

    def test_water_landing_uses_existing_forced_route_owner(self):
        from towr.domain.water_scene_models import WaterScene, WaterZoneFact, WaterPassageFact
        from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof
        from towr.domain.faith_portal_forced_models import PortalForcedPhase
        source = flying_battle()
        # The declared water area permits departure. The forced descent
        # needs no swimming Test and must reach the actual ground Zone.
        zone = source.facts.zone_id+':zone:0'
        water = WaterScene((WaterZoneFact('water','gm:water',zone,True),),(
            WaterPassageFact('up','gm:up',zone,source.facts.zone_id+':air:0',zone,True),))
        source = replace(source,battlefield=replace(source.battlefield,water=water))
        result = run_native(self,source,Constant(1))
        landing, = (step for step in result.steps if type(step.proof) is PcPortalForcedMovementProof
            and step.proof.phase is PortalForcedPhase.COMPULSORY_LANDING)
        self.assertIs(type(landing.proof.producer),PcMonsterLandingProof)
        actor = landing.proof.actor_id
        self.assertFalse(battlefield_is_midair(landing.state.battlefield,actor))
        self.assertEqual(landing.source.enemy(actor).state.injury,landing.state.enemy(actor).state.injury)
        self.assertIn(actor,landing.state.battlefield.spatial.free_move_used_entity_ids)

    def test_arrived_creature_loses_flight_after_actual_wound(self):
        from tests.integration.test_daemon_rift_native import daemon_scene, creature, DAEMON_ROLL, BattleDice, effects, DAEMON
        source = daemon_scene(rounds=2,npc=creature(injury_policy=TargetInjuryPolicy.MONSTROSITY,
            wound_limit=3,monstrosity=MonstrositySource(2,Kind.FLIGHT,'gm:daemon',flight_lost_from_wounds=1),toughness=1))
        result = run_native(self,source,BattleDice(DAEMON_ROLL))
        arrival, = effects(result,DAEMON)
        actor = arrival.proof.result.actor_id
        self.assertTrue(actor_can_fly(arrival.state,actor))
        crossing = next(step for step in result.steps if any(row.actor_id==actor for row in step.state.monster_flight_losses))
        self.assertEqual(crossing.state.enemy(actor).state.injury.wounds,1)
        self.assertFalse(actor_can_fly(crossing.state,actor))

    def test_allied_independent_fly_loses_permission_after_enemy_wound(self):
        from towr.domain.turn_models import CombatSide
        from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
        from towr.domain.pc_monstrosity_attack_models import monster_attack_enabled
        source = magic_battle('sword',rounds=2,npc_toughness=20)
        old = source.enemies[0]
        npc = old.definition.generated_components
        profile = MonstrositySource(2,Kind.UNDEAD,'gm:ally',(
            MonstrosityNaturalAttack('stomp',Skill.MELEE,1,disabled_from_wounds=1),),
            speed=MovementSpeed.FAST,fly=True,flight_lost_from_wounds=1)
        ally = replace(npc,injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=5,monstrosity=profile,toughness=1)
        actor = old.state.actor_id
        source = replace(source,enemies=(replace(npc,strength=10).participant(actor),),
            npc_allies=(ally.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            enemy_target_priority=('ally','pc'),npc_defeat_decisions=(
                MinionDefeatDecision('ally',actor,NpcDefeatDisposition.KNOCKED_OUT,True),
                MinionDefeatDecision(actor,'ally',NpcDefeatDisposition.KNOCKED_OUT,True)))
        result = run_native(self,source,Constant(1))
        crossing = next(step for step in result.steps if any(row.actor_id=='ally' for row in step.state.monster_flight_losses))
        stomp = next(row for row in crossing.state.enemy('ally').definition.attacks if row.id=='stomp')
        self.assertTrue(actor_can_fly(crossing.source,'ally'))
        self.assertFalse(actor_can_fly(crossing.state,'ally'))
        self.assertTrue(monster_attack_enabled(crossing.source,'ally',stomp))
        self.assertFalse(monster_attack_enabled(crossing.state,'ally',stomp))

    def test_wound_on_own_charge_schedules_next_round(self):
        from tests.integration.test_stand_and_shoot_native import scene, paid_talent, TalentId
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
        from towr.domain.pc_stand_and_shoot_models import StandAndShootGrant
        from towr.domain.generated_npc_models import GeneratedWeapon
        from tests.support.generated_weapon_sources import initial_generated_weapons
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        source = scene(npc_careful=True,throwing=False)
        player = replace(source.party[0],pc=replace(source.party[0].pc,initiative=4,awareness=8),
            talents=(paid_talent(TalentId.STAND_AND_SHOOT),))
        old = source.enemies[0]
        npc = replace(old.definition.generated_components,injury_policy=TargetInjuryPolicy.MONSTROSITY,wound_limit=5,
            monstrosity=MonstrositySource(2,Kind.FLIGHT,'gm:monster',flight_lost_from_wounds=1),
            ranged=None,initiative=None,awareness=None,talents=(),talent_facts=None,
            weapons=initial_generated_weapons(GeneratedWeapon.STAFF),toughness=1)
        source = replace(source,party=(player,),enemies=(npc.participant(old.state.actor_id),),npc_ranged_policies=(),max_rounds=2,
            battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.MEDIUM,airspace=PcAirspaceSpec()))
        result = run_pc_melee_scenario(source,Constant(1))
        crossing = next(step for step in result.steps if step.state.monster_flight_losses)
        loss, = crossing.state.monster_flight_losses
        shot = next(pc_melee_proof_event(step.proof) for step in result.steps if
            type(pc_melee_proof_event(step.proof)) is PcImmediateStrikeProof and
            type(pc_melee_proof_event(step.proof).request.decision) is StandAndShootGrant)
        self.assertEqual(shot.request.target_id,loss.actor_id)
        self.assertEqual(crossing.source.round_state.active_turn.actor_id,loss.actor_id)
        self.assertEqual(crossing.source.round_state.round_number,1)
        self.assertEqual(loss.due_round,2)
        self.assertFalse(actor_can_fly(crossing.state,loss.actor_id))
        self.assertIsNone(result.unsupported)
