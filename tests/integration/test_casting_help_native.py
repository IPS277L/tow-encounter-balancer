"""Declared casting Help spends a real action and funds only its named Test."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_magic_scenarios import magic_scenario
from tests.unit.test_allies_in_arms_npc_execution import npc_source
from tests.unit.test_talent_allies_in_arms_execution import with_allies
from towr.adapters.dynamic_encounter_json import (
    encode_dynamic_encounter_result, execute_dynamic_encounter, parse_dynamic_encounter_request,
)
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_casting_help_models import PcCastingHelp
from towr.domain.pc_countercasting_models import PcCastingTestProof
from towr.domain.pc_improvised_spell_models import PcImprovisedSpell, PettyEffect
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.domain.pc_melee_result_models import PcHelpProof, PcMeleeStep
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.magic_models import SpellRange
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.test_models import Skill
from towr.domain.touched_by_winds_models import generated_touched_talent
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def field(help, **scene):
    return PcBattlefieldSpec(RangedWeaponRange.CLOSE, RangedWeaponRange.LONG,
        casting_help=(help,), **scene)


class CastingHelpTests(TestCase):
    def test_pc_help_funds_only_the_named_casting_test_after_json_round_trip(self):
        base = magic_scenario(reason=2,willpower=8,rounds=2,enemies=1,pc_count=2,
            spells=(PcSpellId.LIGHTNING_BLAST,))
        caster, helper = base.party
        helper = with_allies(replace(helper,pc=replace(helper.pc,fellowship=4,leadership=8)))
        announced = PcCastingHelp(helper.actor_id,caster.actor_id,1,Skill.LEADERSHIP,'gm:hold-the-line')
        source = replace(base,party=(caster,helper),pc_activation_order=(helper.actor_id,caster.actor_id),
            facts=replace(base.facts,can_leave_zone=True),battlefield=field(announced))
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        self.assertEqual(source.battlefield.casting_help,(announced,))
        result = run_pc_melee_scenario(source,PrefixDice((1,)*6))
        help_step, = (step for step in result.steps if type(step.proof) is PcHelpProof)
        casts = tuple(step.proof for step in result.steps if type(step.proof) is PcCastingTestProof)
        self.assertTrue(casts)
        help = help_step.proof
        self.assertTrue(help.execution.slot.executed)
        self.assertEqual(help.request.help_skill,Skill.LEADERSHIP)
        self.assertTrue(help.request.different_skill_approved_by_gm)
        test = casts[0].request.casting_request.test
        self.assertEqual(help.request.beneficiary_test_id,test.id)
        self.assertEqual(tuple(mod.amount for mod in test.dice_modifiers if mod.rule_id == HELP_BONUS_RULE_ID),
            (help.execution.help_test_result.successes,))
        self.assertFalse(any(mod.rule_id == HELP_BONUS_RULE_ID for cast in casts[1:]
            for mod in cast.request.casting_request.test.dice_modifiers))
        with self.assertRaises(ValueError):
            PcMeleeStep(help_step.state,help)

    def test_opposing_npc_zero_success_help_removes_its_actual_staggered(self):
        base = npc_source()
        helper, caster = (row.definition.generated_components for row in base.enemies)
        helper = replace(helper,fellowship=4,leadership=4)
        caster = replace(caster,weapon_skill=1,melee=2,reason=6,willpower=8,
            talents=(generated_touched_talent('battle_magic'),),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HUMAN))
        announced = PcCastingHelp('minion1','minion2',1,Skill.LEADERSHIP,'gm:chant')
        spell = PcImprovisedSpell('dust','minion2','gm','battle_magic','pc',PettyEffect.CONDITION,
            'Dust in the eyes',SpellRange.CLOSE,arcane_paraphernalia=True,condition=Condition.BLINDED)
        source = replace(base,party=(replace(base.party[0],policy=PcMeleePolicy.AUTOMATIC_COMBAT),),
            enemies=(helper.participant('minion1'),caster.participant('minion2')),
            facts=replace(base.facts,can_leave_zone=True),battlefield=field(announced,improvised_spells=(spell,)))
        result = run_pc_melee_scenario(source,PrefixDice((1,)*6+(10,)*6+(1,)*6))
        help_step, = (step for step in result.steps if type(step.proof) is PcHelpProof)
        self.assertEqual(help_step.proof.execution.help_test_result.successes,0)
        self.assertEqual(help_step.proof.allies_in_arms.target_id,'minion1')
        self.assertTrue(help_step.source.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertFalse(help_step.state.enemy('minion1').state.injury.conditions.has(Condition.STAGGERED))
        self.assertIsNone(help_step.proof.fate_decline)
        self.assertIsNone(help_step.proof.glorious)
        self.assertTrue(any(type(step.proof) is PcCastingTestProof for step in result.steps))

    def test_dynamic_scene_prepares_the_declared_generated_npc_skill(self):
        raw = request('sword')
        raw['npc_count'] = {'minimum':2,'maximum':2}
        raw['scene']['casting_help'] = [{'helper_id':'generated-npc:1','caster_id':'generated-npc:2',
            'round_number':1,'skill':'leadership','gm_confirmation_id':'gm:chant'}]
        from random import Random
        command = parse_dynamic_encounter_request(json.dumps(raw))
        rng = Random(31)
        generated = tuple(command.request.sample_npc(rng) for _ in range(2))
        scenario = command.request.scenario(generated,'casting-help:probe')
        self.assertEqual(scenario.battlefield.casting_help,command.request.battlefield.casting_help)
        self.assertGreaterEqual(generated[0].leadership_profile.base_dice,1)
        self.assertGreaterEqual(generated[1].willpower_profile.base_dice,1)
        replay = parse_pc_melee_simulation_request(json.dumps(native(scenario)))
        self.assertEqual(replay.request.scenario.battlefield.casting_help,scenario.battlefield.casting_help)

    def test_dynamic_search_replay_keeps_casting_help_and_process_parity(self):
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        raw = request('sword')
        helper = raw['party'][0]
        helper['skills']['leadership'] = 5
        helper['characteristics']['fellowship'] = 4
        caster = json.loads(json.dumps(helper))
        caster['actor_id'] = 'mage'
        caster['characteristics']['reason'] = 6
        caster['skills']['willpower'] = 8
        caster['talents'] = [{'id':'touched_by_the_winds','acquisitions':[
            {'phase':'creation','funding':'free','choice':{'lore_id':'battle_magic'}}]}]
        raw['party'].append(caster)
        raw['npc_count'] = {'minimum':1,'maximum':1}
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['scene'].update(range='close',casting_help=[{'helper_id':helper['actor_id'],
            'caster_id':'mage','round_number':1,'skill':'leadership','gm_confirmation_id':'gm:keep-focus'}],
            improvised_spells=[{'id':'dust','actor_id':'mage','target_id':'generated-npc:1','gm_confirmation_id':'gm',
                'lore_id':'battle_magic','tier':'petty','effect':'condition','condition':'blinded','description':'Dust in the eyes',
                'range':'close','arcane_paraphernalia':True}])
        raw['search'].update(max_candidates=1,exploration_trials=2,finalist_trials=2,top_k=1,max_total_trials=4)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate, = report['validations']
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        self.assertEqual(replay.request.scenario.battlefield.casting_help,command.request.battlefield.casting_help)
        sequential = run_pc_melee_simulation(replay.request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1))
        self.assertTrue(all(any(row.actor_id == helper['actor_id'] and row.count == 1
            for row in trial.help_action_counts) for trial in sequential.records))

    def test_completed_caster_turn_leaves_no_help_and_invalid_actors_are_rejected(self):
        from towr.adapters.pc_melee_json_errors import PcMeleeSimulationInputError

        base = magic_scenario(reason=3,willpower=8,enemies=1,pc_count=2)
        caster, helper = base.party
        helper = replace(helper,pc=replace(helper.pc,reason=3,willpower=5))
        announced = PcCastingHelp(helper.actor_id,caster.actor_id,1,Skill.WILLPOWER,'gm:focus')
        source = replace(base,party=(caster,helper),facts=replace(base.facts,can_leave_zone=True),
            battlefield=field(announced))
        result = run_pc_melee_scenario(source,PrefixDice((1,)*3))
        self.assertTrue(any(type(step.proof) is PcCastingTestProof for step in result.steps))
        self.assertFalse(any(type(step.proof) is PcHelpProof for step in result.steps))
        raw = native(source)
        raw['scenario']['battlefield']['casting_help'][0]['caster_id'] = source.enemy_activation_order[0]
        with self.assertRaises(PcMeleeSimulationInputError):
            parse_pc_melee_simulation_request(json.dumps(raw))

    def test_sole_pc_can_help_an_allied_npc_cast_and_trial_counts_the_action(self):
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
        from towr.domain.turn_models import CombatSide
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        base = npc_source()
        caster = replace(base.enemies[1].definition.generated_components,weapon_skill=1,melee=2,
            reason=6,willpower=8,talents=(generated_touched_talent('battle_magic'),),
            talent_facts=TalentOwnerFacts(origin=TalentOrigin.HUMAN))
        helper = replace(base.party[0],policy=PcMeleePolicy.AUTOMATIC_COMBAT,
            pc=replace(base.party[0].pc,fellowship=4,leadership=5))
        announced = PcCastingHelp('pc','ally',1,Skill.LEADERSHIP,'gm:focus')
        spell = PcImprovisedSpell('dust','ally','gm','battle_magic','minion1',PettyEffect.CONDITION,
            'Dust in the eyes',SpellRange.CLOSE,arcane_paraphernalia=True,condition=Condition.BLINDED)
        defeat = NpcDefeatDisposition.KNOCKED_OUT
        source = replace(base,party=(helper,),npc_allies=(caster.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),
            player_side_activation_order=('pc','ally'),enemy_target_priority=('pc','ally'),
            npc_defeat_decisions=tuple(MinionDefeatDecision(cause,target,defeat,True)
                for enemy in base.enemy_activation_order for cause,target in (('ally',enemy),(enemy,'ally'))),
            facts=replace(base.facts,can_leave_zone=True),battlefield=field(announced,improvised_spells=(spell,)))
        result = run_pc_melee_scenario(source,PrefixDice((1,)*10))
        cast, = (step.proof for step in result.steps if type(step.proof) is PcCastingTestProof)
        self.assertEqual(cast.actor_id,'ally')
        self.assertTrue(any(mod.rule_id == HELP_BONUS_RULE_ID for mod in cast.request.casting_request.test.dice_modifiers))
        command = parse_pc_melee_simulation_request(json.dumps(native(source)))
        simulation = run_pc_melee_simulation(command.request,rng_factory=lambda _: PrefixDice((1,)*10))
        self.assertEqual(simulation.records[0].help_action_counts[0].count,1)
