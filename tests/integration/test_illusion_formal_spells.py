"""Book Illusions on the ordinary combat, protection and magic owners."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_morr_combat import Constant
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_countercasting_models import completed_casting_proofs
from towr.domain.pc_illusion_spell_models import ROBE_RULE_ID, glittering_robe_effects
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.pc_magic_models import PcMagicEffectProof
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.domain.test_models import OpposedSide, Skill
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


def effects(battle):
    return tuple(step for step in battle.steps if type(step.proof) is PcMagicEffectProof)


class IllusionFormalSpellTests(PcPreparedAssertions, TestCase):
    def test_robe_wins_a_real_incoming_tie_and_expires_on_its_clock(self):
        source = scenario_for(command_for(PcSpellId.GLITTERING_ROBE,count=1,initial_range='close'))
        caster, = source.party
        caster = replace(caster,pc=replace(caster.pc,reason=1,weapon_skill=1,agility=1),
            talent_facts=None)
        enemy, = source.enemies
        npc = replace(enemy.definition.generated_components,weapon_skill=2,agility=1)
        source = replace(source,party=(caster,),enemies=(npc.participant(enemy.state.actor_id),),max_rounds=2)
        battle = run_pc_melee_scenario(source,Constant(1))
        attacks = [step for step in battle.steps if type(step.proof) is PcAttackProof
            and step.proof.request.actor_id!='pc']
        self.assertTrue(attacks)
        attack = attacks[0]
        request = attack.proof.request.kernel_request.attack
        self.assertIs(request.tie_break.winner,OpposedSide.OPPONENT)
        self.assertIn(ROBE_RULE_ID,request.tie_break.rule_id)
        from towr.domain.attack_models import AttackOutcome
        resolved = attack.proof.execution.resolution.attack
        self.assertTrue(resolved.tie_break_applied)
        self.assertIs(resolved.outcome,AttackOutcome.MISS)
        from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
        expired = [row for row in pc_cast_spell_lifetimes(battle.state) if not row.active]
        self.assertTrue(expired)
        self.assert_same(source,factory=lambda seed:Constant(1))

    def test_robe_blocks_actual_opposed_perception_stealth_without_dice(self):
        from tests.integration.test_perception_native import KEEN, perception_source
        from towr.domain.pc_perception_models import PcPerceptionProof
        from towr.domain.pc_scrutiny_models import _social_test
        from towr.domain.pc_melee_result_models import _test_result
        from towr.rules.test_resolution import resolve_test

        source = scenario_for(command_for(PcSpellId.GLITTERING_ROBE,count=1,initial_range='close'))
        caster, = source.party
        caster = replace(caster,pc=replace(caster.pc,stealth=4))
        enemy, = source.enemies
        npc = replace(enemy.definition.generated_components,initiative=4,awareness=5,talents=KEEN,
            perception=perception_source('pc'))
        source = replace(source,party=(caster,),enemies=(npc.participant(enemy.state.actor_id),))
        battle = run_pc_melee_scenario(source,Constant(1))
        observation, = [step for step in battle.steps if type(step.proof) is PcPerceptionProof]
        proof = observation.proof
        self.assertTrue(glittering_robe_effects(observation.source,'pc'))
        self.assertEqual(proof.result.opposition_test.trace.initial_values,())
        self.assertEqual(proof.result.opposition_test.trace.applied_rule_ids,(ROBE_RULE_ID,))
        self.assertEqual(proof.result.opposition_test.effective_successes,0)
        self.assertIsNone(proof.opposition_glorious)
        ordinary = _social_test(observation.source,'pc','stealth:probe',Skill.STEALTH,enemy.state.actor_id)
        ordinary = replace(ordinary,automatic_failure_rule_id=None)
        with self.assertRaises(ValueError):
            _test_result(proof.request.opposition_test,resolve_test(ordinary,Constant(1)))

    def test_mind_razor_pierces_armour_before_failed_willpower(self):
        from towr.domain.armour_models import ArmourLoadout, BodyArmour
        from towr.domain.resolution_models import TargetInjuryPolicy

        source = scenario_for(command_for(PcSpellId.MIND_RAZOR,count=1,initial_range='long'))
        enemy, = source.enemies
        npc = replace(enemy.definition.generated_components,toughness=5,reason=3,willpower=4,endurance=6,
            talents=(),talent_facts=None,
            injury_policy=TargetInjuryPolicy.CHAMPION,armour=ArmourLoadout((BodyArmour.HEAVY,),BodyArmour.HEAVY))
        source = replace(source,enemies=(npc.participant(enemy.state.actor_id),))
        source = parse_pc_melee_simulation_request(json.dumps(native_document(source))).request.scenario
        battle = run_pc_melee_scenario(source,PrefixDice((1,1,1,1)))
        damage, resistance = effects(battle)[:2]
        self.assertIs(damage.proof.task.kind,PcMagicTaskKind.DAMAGE)
        self.assertTrue(damage.proof.task.ignores_armour)
        body = damage.source.enemy(enemy.state.actor_id).state.current_resilience
        self.assertGreater(damage.proof.task.value,body.without_armour)
        self.assertLessEqual(damage.proof.task.value,body.total)
        self.assertIs(resistance.proof.task.kind,PcMagicTaskKind.MIND_RAZOR_RESISTANCE)
        self.assertFalse(resistance.proof.result.succeeded)
        self.assertTrue(resistance.state.enemy(enemy.state.actor_id).state.injury.conditions.has(Condition.BROKEN))
        self.assertIsNone(resistance.proof.glorious)
        with self.assertRaises(ValueError):
            complete_pc_melee_step(damage.source,replace(damage.proof,
                task=replace(damage.proof.task,ignores_armour=False)))

    def test_mind_razor_uses_actual_target_willpower_and_staggers_at_equal_damage(self):
        source = scenario_for(command_for(PcSpellId.MIND_RAZOR,count=1,initial_range='long'))
        enemy, = source.enemies
        npc = replace(enemy.definition.generated_components,toughness=6,reason=2,willpower=4,talents=(),talent_facts=None)
        source = replace(source,enemies=(npc.participant(enemy.state.actor_id),))
        battle = run_pc_melee_scenario(source,Constant(1))
        damage, resistance = effects(battle)[:2]
        self.assertTrue(damage.state.enemy(enemy.state.actor_id).state.injury.conditions.has(Condition.STAGGERED))
        self.assertEqual(resistance.proof.result.trace.initial_values,(1,1))
        self.assertTrue(resistance.proof.result.succeeded)
        self.assertFalse(resistance.state.enemy(enemy.state.actor_id).state.injury.conditions.has(Condition.BROKEN))

    def test_mind_razor_does_not_make_a_defeated_minion_test(self):
        source = scenario_for(command_for(PcSpellId.MIND_RAZOR,count=1))
        enemy, = source.enemies
        npc = replace(enemy.definition.generated_components,toughness=3,talents=(),talent_facts=None)
        source = replace(source,enemies=(npc.participant(enemy.state.actor_id),))
        battle = run_pc_melee_scenario(source,Constant(1))
        damage, resistance = effects(battle)[:2]
        self.assertTrue(damage.state.enemy(damage.proof.task.target_id).state.injury.defeated)
        self.assertIsNone(resistance.proof.result)
        cast, = completed_casting_proofs(battle.state.history)
        self.assertIs(cast.spell_id,PcSpellId.MIND_RAZOR)

    def test_magic_resistance_at_zero_potency_suppresses_the_entire_razor(self):
        from tests.support.talent_sources import paid_talent
        from tests.support.pc_tactics_fixtures import tactical_snapshot
        from towr.domain.pc_magic_models import spell_effect_potency, spell_plan
        from towr.domain.pc_magic_source_models import pc_spell_definition
        from towr.domain.talent_catalog import TalentId

        source = scenario_for(command_for(PcSpellId.MIND_RAZOR,count=1,initial_range='close'))
        enemy, = source.enemies
        npc = replace(enemy.definition.generated_components,
            talents=(paid_talent(TalentId.MAGIC_RESISTANCE),))
        source = replace(source,enemies=(npc.participant(enemy.state.actor_id),))
        state = tactical_snapshot(source,'pc')
        spell = PcSpellId.MIND_RAZOR
        self.assertEqual(spell_effect_potency(state,enemy.state.actor_id,pc_spell_definition(spell),1),0)
        self.assertIsNone(spell_plan(state,'pc',1).spell)
        battle = run_pc_melee_scenario(source,Constant(1))
        cast, = completed_casting_proofs(battle.state.history)
        applied, = cast.targets.follow_ups
        self.assertEqual(applied.potency,2)
        damage, _ = effects(battle)[:2]
        self.assertEqual(damage.proof.task.value,5)

    def test_skeletal_steed_immunity_blocks_both_razor_phases(self):
        from tests.unit.test_companion_broken_movement import CompanionBrokenMovementTests
        from towr.domain.magic_models import SpellEffectApplicationRequest
        from towr.domain.pc_illusion_spell_models import RAZOR_RULE_ID, mind_razor_tasks
        from towr.domain.pc_mount_models import CombatMount

        state, actor = CompanionBrokenMovementTests().prepared(kind=CombatMount.SKELETAL_STEED,broken=False)
        effect = SpellEffectApplicationRequest('razor:steed','razor:cast','enemy',
            RAZOR_RULE_ID,'illusion',actor,3,RAZOR_RULE_ID)
        self.assertEqual(mind_razor_tasks(state,(effect,)),())

    def test_npc_caster_applies_razor_to_pc_with_fate_window(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.support.pc_magic_scenarios import magic_scenario
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
        from towr.domain.turn_models import CombatSide

        source = magic_scenario(reason=2,willpower=5,enemies=1,spells=(),lores=('illusion',))
        target = replace(source.party[0],talents=(),wizard=None)
        enemy = mage()
        npc = replace(enemy,willpower=10,wizard=replace(enemy.wizard,lores=('illusion',),
            memorised_spells=(PcSpellId.MIND_RAZOR,)))
        source = replace(source,party=(target,),enemies=(npc.participant('minion1'),),
            facts=replace(source.facts,no_ambush=False,all_opponents_close=False,can_leave_zone=True),
            battlefield=PcBattlefieldSpec(Range.LONG,Range.LONG,ambushing_side=CombatSide.OPPOSITION))
        result = run_pc_melee_scenario(source,PrefixDice((1,)*3))
        resistance, = [step for step in effects(result)
            if step.proof.task.kind is PcMagicTaskKind.MIND_RAZOR_RESISTANCE]
        self.assertEqual(resistance.proof.task.target_id,'pc1')
        self.assertEqual(resistance.proof.result.trace.initial_values,(10,10))
        self.assertTrue(resistance.state.participant('pc1').injury.conditions.has(Condition.BROKEN))
        self.assertIsNotNone(resistance.proof.fate_decline)

    def test_dispel_ends_robe_before_the_next_defence(self):
        from tests.integration.test_c26_npc_magic_native import mage
        from tests.integration.test_countercasting_native import free_dispeller
        from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof

        actor = 'generated-npc:1'
        spell = PcSpellId.GLITTERING_ROBE
        access = dict(caster_id='pc',spell=spell.value,accessible_actor_ids=[actor],gm_confirmation_id='gm:robe')
        source = scenario_for(command_for(spell,count=1,initial_range='close',runtime_dispel_access=[access]))
        dispeller = replace(mage(champion=True),talents=(free_dispeller(),),wizard=None,willpower=8,reason=6,endurance=6)
        battle = run_pc_melee_scenario(replace(source,enemies=(dispeller.participant(actor),)),
            PrefixDice((1,)*3+(10,)*6+(1,)*30))
        dispel, = [step for step in battle.steps if type(step.proof) is PcOngoingDispelCommitProof]
        self.assertTrue(dispel.proof.result.ended)
        self.assertTrue(glittering_robe_effects(dispel.source,'pc'))
        self.assertFalse(glittering_robe_effects(dispel.state,'pc'))

    def test_dynamic_search_replay_preserves_illusion_and_resistance_profiles(self):
        from towr.adapters.dynamic_encounter_json import execute_dynamic_encounter, encode_dynamic_encounter_result
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        command = command_for(PcSpellId.MIND_RAZOR,count=1,initial_range='long')
        result = execute_dynamic_encounter(command)
        replay = json.loads(encode_dynamic_encounter_result(command,result))['explored'][0]['replay']
        request = parse_pc_melee_simulation_request(json.dumps(replay)).request
        self.assertEqual(request.scenario.party[0].wizard.memorised_spells,(PcSpellId.MIND_RAZOR,))
        self.assertIsNotNone(request.scenario.enemies[0].definition.generated_components.willpower_profile)
        self.assertEqual(run_pc_melee_simulation(request),
            run_pc_melee_simulation_parallel(request,workers=2,batch_size=1))
        self.assert_same(request.scenario,factory=lambda seed:Constant(1))
