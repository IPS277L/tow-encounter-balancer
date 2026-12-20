"""Actual Talismans on both sides, using the common combat and clock owners."""
from dataclasses import replace
from unittest import TestCase

from tests.support.magic_weapon_battles import magic_battle, Threes
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.domain.condition_models import Condition
from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
from towr.domain.pc_elemental_weather_models import EnvironmentMoment, PcEnvironmentBoundary
from towr.domain.pc_glamourweave_models import PcGlamourweaveProof
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, initial_pc_melee_state
from towr.domain.pc_scene_feature_models import PcZoneFeatures
from towr.domain.pc_terrain_models import PcTerrainTraversalProof
from towr.domain.talisman_models import TalismanKind, TalismanSource, GLAMOURWEAVE_RULE_ID, PASSKEY_RULE_ID
from towr.domain.test_models import Skill, TestQuality
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def npc_with(source, **changes):
    row = source.enemies[0]
    npc = replace(row.definition.generated_components, **changes)
    return replace(source,enemies=(npc.participant(row.state.actor_id,side=row.state.side),))


def pc_with(source, **changes):
    return replace(source,party=(replace(source.party[0],**changes),))


def steps(result, kind):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return tuple(step for step in result.steps if type(pc_melee_proof_event(step.proof)) is kind)


class TalismansNativeTests(PcPreparedAssertions, TestCase):
    def test_blind_before_attack_recover_immunity_and_dawn(self):
        source = npc_with(magic_battle('staff',rounds=4,pc_ws=1,npc_ws=1),initiative=3,awareness=5)
        source = pc_with(source,talisman=TalismanSource(TalismanKind.GLAMOURWEAVE))
        source = replace(source,battlefield=replace(source.battlefield,environment_boundaries=(
            PcEnvironmentBoundary('day:dawn','gm:dawn',3,EnvironmentMoment.DAWN),)))
        result = run_pc_melee_scenario(source,Threes())
        exposures = steps(result,PcGlamourweaveProof)
        self.assertEqual(tuple(step.source.round_state.round_number for step in exposures),(1,3))
        self.assertEqual(tuple(step.source.round_state.round_number for step in steps(result,PcConditionRecoverProof)),(2,4))
        first = exposures[0]
        attack = result.steps[result.steps.index(first)+1]
        self.assertIs(type(attack.proof),PcAttackProof)
        self.assertTrue(attack.source.enemy('generated-npc:1').state.injury.conditions.has(Condition.BLINDED))
        self.assertIs(attack.proof.execution.resolution.attack.attacker_test.trace.quality,TestQuality.GRIM)
        self.assertEqual(first.source.round_state,first.state.round_state)
        with self.assertRaises(ValueError):
            PcMeleeStep(first.source,attack.proof)
        with self.assertRaises(ValueError):
            PcMeleeStep(first.state,first.proof)
        self.assert_same(source,factory=lambda _:Threes())

    def test_generated_glamourweave_blinds_pc_prior_to_dragon_bow(self):
        from towr.domain.attack_models import AttackOutcome
        source = npc_with(magic_battle('dragon_bow',distance='medium'),
            talisman=TalismanSource(TalismanKind.GLAMOURWEAVE))
        result = run_pc_melee_scenario(source,Threes())
        exposure, = steps(result,PcGlamourweaveProof)
        self.assertEqual(exposure.proof.attacker_id,'pc')
        attack = next(step.proof for step in steps(result,PcAttackProof) if step.proof.request.actor_id=='pc')
        self.assertIs(attack.execution.resolution.attack.outcome,AttackOutcome.MISS)
        self.assertEqual(attack.execution.resolution.attack.attacker_test.trace.applied_rule_ids,(GLAMOURWEAVE_RULE_ID,))
        self.assertEqual(attack.execution.resolution.attack.attacker_test.trace.initial_values,())
        self.assertTrue(attack.execution.slot.closed)

    def test_genuine_stealth_and_inanimate_brawn_qualities(self):
        from towr.domain.pc_scrutiny_models import _social_test
        from towr.domain.pc_bound_object_models import _brawn
        source = magic_battle('staff')
        pc = replace(source.party[0].pc,stealth=4,brawn=4)
        source = pc_with(source,pc=pc,talisman=TalismanSource(TalismanKind.GLAMOURWEAVE))
        state = initial_pc_melee_state(source)
        test = _social_test(state,'pc','stealth',Skill.STEALTH,None,sight_required=False)
        self.assertIn(GLAMOURWEAVE_RULE_ID,tuple(row.rule_id for row in test.quality_modifiers))
        source = pc_with(source,talisman=TalismanSource(TalismanKind.RUNIC_PASSKEY))
        state = initial_pc_melee_state(source)
        test = _brawn(state,'pc','obstacle',obstacle_confirmed=True)
        self.assertIn(PASSKEY_RULE_ID,tuple(row.rule_id for row in test.quality_modifiers))
        test = _social_test(state,'pc','ordinary-brawn',Skill.BRAWN,None)
        self.assertNotIn(PASSKEY_RULE_ID,tuple(row.rule_id for row in test.quality_modifiers))

    def test_runic_passkey_bypasses_actual_route_terrain(self):
        source = magic_battle('staff',distance='short')
        source = replace(source,battlefield=replace(source.battlefield,zone_features=(
            PcZoneFeatures(0,difficult_terrain=True),)))
        baseline = run_pc_melee_scenario(source,Threes())
        self.assertTrue(steps(baseline,PcTerrainTraversalProof))
        protected = pc_with(source,talisman=TalismanSource(TalismanKind.RUNIC_PASSKEY))
        result = run_pc_melee_scenario(protected,Threes())
        self.assertFalse(steps(result,PcTerrainTraversalProof))
        self.assertTrue(steps(result,PcAttackProof))
        self.assert_same(protected,factory=lambda _:Threes())

    def test_lodestone_combines_with_actual_talent_and_initial_spell(self):
        from tests.unit.test_generated_npc_magic_resistance import scenario,npc,execute,proofs
        from towr.domain.pc_magic_models import PcCastingProof,spell_effect_potency
        from towr.domain.pc_magic_source_models import PcSpellId,pc_spell_definition
        from towr.domain.pc_ongoing_spell_models import initial_spell_potency_modifiers
        target = replace(npc(resistant=True),talisman=TalismanSource(TalismanKind.OBSIDIAN_LODESTONE))
        source = scenario((target,),reason=3)
        state = initial_pc_melee_state(source)
        self.assertEqual(spell_effect_potency(state,'minion1',pc_spell_definition(PcSpellId.LIGHTNING_BLAST),2),0)
        self.assertEqual(sum(row.amount for row in initial_spell_potency_modifiers(source,'minion1')),-2)
        result = execute(source,[1,1,1,10,10])
        cast, = proofs(result,PcCastingProof)
        self.assertEqual(cast.targets.targets[0].potency.effective_potency,1)

    def test_interceptor_charge_and_reaction_each_expose_actual_attacker(self):
        from tests.integration.test_interceptor_native import scene, PrefixDice
        from towr.domain.pc_glamourweave_models import GlamourAttackKind
        from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
        source = npc_with(scene(),talisman=TalismanSource(TalismanKind.GLAMOURWEAVE))
        result = run_pc_melee_scenario(source,PrefixDice((10,)*6+(1,)*8))
        first, second = steps(result,PcGlamourweaveProof)
        self.assertEqual((first.proof.kind,second.proof.kind),(
            GlamourAttackKind.ORDINARY,GlamourAttackKind.INTERCEPTOR))
        self.assertEqual((first.proof.attacker_id,second.proof.attacker_id),('pc1','pc2'))
        strike, = steps(result,PcImmediateStrikeProof)
        self.assertEqual(second.state,strike.source)
        self.assertTrue(strike.state.participant('pc2').injury.conditions.has(Condition.BLINDED))

    def test_demigryph_rider_and_mount_are_distinct_attackers(self):
        from tests.integration.test_pc_demigryph import reserved, Ones
        from towr.domain.pc_glamourweave_models import GlamourAttackKind
        from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof
        source = npc_with(reserved().source,toughness=20,
            talisman=TalismanSource(TalismanKind.GLAMOURWEAVE))
        result = run_pc_melee_scenario(source,Ones())
        first, second = steps(result,PcGlamourweaveProof)
        self.assertEqual(first.proof.attacker_id,'pc1')
        self.assertEqual(second.proof.attacker_id,'pc1:mount')
        self.assertIs(second.proof.kind,GlamourAttackKind.DEMIGRYPH)
        strike, = steps(result,PcDemigryphStrikeProof)
        self.assertEqual(second.state,strike.source)
        self.assertTrue(strike.source.companions[0].snapshot.state.injury.conditions.has(Condition.BLINDED))

    def test_stand_and_shoot_pays_shot_after_the_blinding_reaction(self):
        from tests.integration.test_stand_and_shoot_native import scene, paid_talent, TalentId, GeneratedWeapon, initial_generated_weapons
        from towr.domain.pc_glamourweave_models import GlamourAttackKind
        from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        source = scene(npc_careful=True,throwing=False)
        player = source.party[0]
        player = replace(player,pc=replace(player.pc,initiative=4,awareness=8),
            talents=(paid_talent(TalentId.STAND_AND_SHOOT),))
        enemy = source.enemies[0]
        npc = replace(enemy.definition.generated_components,ranged=None,initiative=None,awareness=None,
            talents=(),talent_facts=None,weapons=initial_generated_weapons(GeneratedWeapon.STAFF),
            talisman=TalismanSource(TalismanKind.GLAMOURWEAVE))
        source = replace(source,party=(player,),enemies=(npc.participant(enemy.state.actor_id),),
            npc_ranged_policies=(),max_rounds=1,
            battlefield=replace(source.battlefield,initial_range=RangedWeaponRange.MEDIUM))
        result = run_pc_melee_scenario(source,Threes())
        exposure, = steps(result,PcGlamourweaveProof)
        shot, = steps(result,PcImmediateStrikeProof)
        self.assertIs(pc_melee_proof_event(exposure.proof).kind,GlamourAttackKind.STAND_AND_SHOOT)
        self.assertEqual(exposure.state,shot.source)
        self.assertFalse(shot.state.participant(player.actor_id).ranged.loaded)
        self.assertIs(pc_melee_proof_event(shot.proof).resolution.attack.attacker_test.trace.quality,TestQuality.GRIM)

    def test_passkey_does_not_protect_the_ridden_mount(self):
        from towr.domain.pc_mount_models import CombatMount
        source = magic_battle('staff',distance='short')
        source = replace(source,
            party=(replace(source.party[0],mount=CombatMount.HORSE,talisman=TalismanSource(TalismanKind.RUNIC_PASSKEY)),),
            facts=replace(source.facts,unmounted=False))
        source = replace(source,battlefield=replace(source.battlefield,zone_features=(
            PcZoneFeatures(0,difficult_terrain=True),)))
        result = run_pc_melee_scenario(source,Threes())
        self.assertTrue(any(step.proof.request.actor_id=='pc' for step in steps(result,PcTerrainTraversalProof)))

    def test_announced_inanimate_obstacle_uses_actual_paid_brawn(self):
        from tests.integration.test_investigation_talents_native import lore_request,compile_lore
        from tests.integration.test_distract_native import first_step
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.domain.pc_investigation_models import PcInvestigationProof
        raw = lore_request(kind='lore_test',thirst=False)
        raw['party'][0]['skills']['brawn']=4
        raw['party'][0]['equipment']['talisman'] = dict(kind='runic_passkey')
        raw['scene']['investigation_opportunities'][0].update(skill='brawn',applicable_lore_ids=[],
            obstacle_confirmation_id='gm:obstructing-door')
        source = compile_lore(raw)
        count = source.party[0].pc.strength
        rng = ScriptedD10((10,)*count+(1,)*count)
        step = first_step(source,PcInvestigationProof,rng=rng)
        rng.assert_exhausted()
        self.assertIn(PASSKEY_RULE_ID,step.proof.result.trace.applied_rule_ids)
        self.assertEqual(step.proof.result.successes,count)
        self.assertTrue(step.state.round_state.active_turn.action_slots[-1].closed)

    def test_bilocation_bodies_receive_independent_glamourweave_exposure(self):
        from tests.integration.test_initial_bilocation import seed, with_spells, unmemorised
        from tests.integration.test_pc_bilocation_combat import scenario
        from towr.domain.pc_bilocation_models import BilocationBody, PcBilocationTurn
        from towr.domain.pc_melee_result_models import pc_melee_proof_event
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange

        source = unmemorised(scenario(RangedWeaponRange.CLOSE,damage=1))
        fact, = source.battlefield.bilocations
        fact = replace(fact,second_zone_id='arena:zone:0',turns=(
            PcBilocationTurn(1,BilocationBody.FIRST),PcBilocationTurn(2,BilocationBody.SECOND)))
        npc = magic_battle('staff',npc_ws=1).enemies[0].definition.generated_components
        npc = replace(npc,toughness=20,talisman=TalismanSource(TalismanKind.GLAMOURWEAVE))
        source = replace(source,max_rounds=2,enemies=(npc.participant('minion1'),),
            battlefield=replace(source.battlefield,bilocations=(fact,)))
        source = with_spells(source,seed())
        result = run_pc_melee_scenario(source,Threes())
        first, second = steps(result,PcGlamourweaveProof)
        self.assertEqual(pc_melee_proof_event(first.proof).body_id,'pc1')
        self.assertNotEqual(pc_melee_proof_event(first.proof).body_id,pc_melee_proof_event(second.proof).body_id)
        self.assertEqual(pc_melee_proof_event(second.proof).round_number,2)
        self.assert_same(source,factory=lambda _:Threes())

    def test_morr_protected_attacker_retains_actual_blinded_condition(self):
        from tests.integration.test_pc_morr_combat import patient_scene, paid_patient, finish_turn, start_attack, commit, npc
        from tests.support.faith_terminal_facts import terminal_facts
        from towr.domain.pc_glamourweave_models import expected_glamourweave, GlamourAttackKind

        source = patient_scene()
        context = replace(source.battlefield.faith_context,terminal_wounds=(
            *(replace(row,id=row.id+':pc') for row in terminal_facts('pc')),*terminal_facts('patient')))
        enemy = replace(npc(),talisman=TalismanSource(TalismanKind.GLAMOURWEAVE))
        source = replace(source,battlefield=replace(source.battlefield,faith_context=context),
            enemies=tuple(enemy.participant(actor) for actor in source.enemy_activation_order))
        before = start_attack(finish_turn(paid_patient(source)))
        proof = expected_glamourweave(before,GlamourAttackKind.ORDINARY)
        self.assertEqual(proof.attacker_id,'patient')
        after = commit(before,proof)
        self.assertTrue(after.participant('patient').injury.conditions.has(Condition.BLINDED))
        self.assertEqual(after.morr_protections[0].state,after.participant('patient').injury)
        with self.assertRaisesRegex(ValueError,'committed attack'):
            commit(after,proof)
        from towr.engine.pc_action_execution import resolve_reserved_pc_step
        from towr.engine.pc_melee_runner import _Decisions
        from towr.domain.pc_oath_models import LadyWoundDecisions
        decisions = LadyWoundDecisions(_Decisions())
        decisions.bind_oath_state(after)
        attack = resolve_reserved_pc_step(after,Threes(),decisions)
        resolved = commit(after,attack)
        self.assertTrue(resolved.round_state.active_turn.action_slots[-1].closed)
        self.assertEqual(resolved.morr_protections[0].state,resolved.participant('patient').injury)

    def test_bound_weapon_brawn_requires_confirmed_obstruction(self):
        from tests.integration.test_bound_spell_native import bound_scene, Method, PcBoundWeaponDestructionProof
        from tests.integration.test_casting_window_native import PrefixDice
        from towr.domain.pc_initial_spell_models import PcInitialSpellSeed

        source = pc_with(bound_scene(hands=1,method=Method.BRAWN,target=1),
            talisman=TalismanSource(TalismanKind.RUNIC_PASSKEY))
        seed = PcInitialSpellSeed.from_initial(source.ongoing_spells[0])
        for confirmation in (None,'gm:obstruction'):
            with self.subTest(confirmation=confirmation):
                declaration = replace(seed,bound_object=replace(seed.bound_object,obstacle_confirmation_id=confirmation))
                scene = replace(source,ongoing_spells=(declaration.bind(source),))
                result = run_pc_melee_scenario(scene,PrefixDice((1,)*200))
                destruction, = steps(result,PcBoundWeaponDestructionProof)
                self.assertEqual(PASSKEY_RULE_ID in destruction.proof.result.test_result.trace.applied_rule_ids,
                    confirmation is not None)
                self.assertTrue(destruction.proof.result.destroyed)
