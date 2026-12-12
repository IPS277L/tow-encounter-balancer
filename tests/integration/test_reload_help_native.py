"""Declared Help funds one actual Reload and preserves Rapid Reload."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.support.magic_weapon_fixtures import native, request
from tests.support.pc_pistol_scenarios import make_pc_pistol_scenario
from tests.support.talent_sources import paid_talent
from tests.unit.test_talent_rapid_reload_execution import npc_source
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.domain.pc_melee_result_models import PcAttackProof, PcHelpProof
from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
from towr.domain.pc_ranged_models import PcRangedReloadProof
from towr.domain.pc_reload_help_models import PcReloadHelp
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def scene(announcement):
    return PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,reload_help=(announcement,))


class ReloadHelpTests(TestCase):
    def test_paid_help_enables_actual_pc_rapid_reload_after_json_round_trip(self):
        base = make_pc_pistol_scenario(pc_count=2,max_rounds=2,ballistic_skill=4,initiative=2,dexterity=5)
        helper, shooter = (replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT) for member in base.party)
        helper = replace(helper,pc=replace(helper.pc,initiative=4))
        shooter = replace(shooter,pc=replace(shooter.pc,toughness=20),
            talents=(paid_talent(TalentId.RAPID_RELOAD),),combat_equipment=tuple(
                replace(item,initially_loaded=False) for item in shooter.combat_equipment))
        declaration = PcReloadHelp(helper.actor_id,shooter.actor_id,shooter.combat_equipment[0].id,
            1,Skill.DEXTERITY,'gm:prepare-the-charge')
        source = replace(base,party=(helper,shooter),battlefield=scene(declaration),
            facts=replace(base.facts,can_leave_zone=True,outnumbering_bonus_approved=False))
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        self.assertEqual(source.battlefield.reload_help,(declaration,))
        result = run_pc_melee_scenario(source,PrefixDice((1,)*8))
        help, = (step.proof for step in result.steps if type(step.proof) is PcHelpProof
            and step.proof.request.beneficiary_skill is Skill.DEXTERITY)
        first = next(step.proof for step in result.steps if type(step.proof) is PcRangedReloadProof
            and step.proof.request.actor_id==shooter.actor_id)
        self.assertTrue(help.execution.slot.executed)
        self.assertEqual(help.request.beneficiary_test_id,first.request.dexterity_test.id)
        self.assertEqual(tuple(mod.amount for mod in first.request.dexterity_test.dice_modifiers
            if mod.rule_id==HELP_BONUS_RULE_ID),(4,))
        self.assertTrue(first.result.completed)
        self.assertEqual(first.result.exacting.test_result.trace.initial_values,(1,1,1,1))
        self.assertEqual(first.result.exacting.contribution.successes,4)
        self.assertTrue(any(type(step.proof) is PcAttackProof and step.proof.request.actor_id==shooter.actor_id
            and step.proof.request.slot_index==2 for step in result.steps))
        from towr.domain.pc_reload_help_models import apply_reload_help, reload_test_id
        from towr.domain.reload_models import begin_reload_cycle
        state = result.state
        another_cycle = begin_reload_cycle(first.result.state,'different-cycle')
        same_round = next(step.state for step in result.steps if step.proof is first)
        for frame, weapon in ((same_round,another_cycle),(state,first.request.weapon_state)):
            identifier = reload_test_id(frame,shooter.actor_id,weapon)
            self.assertNotEqual(identifier,help.request.beneficiary_test_id)
            test = replace(first.request.dexterity_test,id=identifier,dice_modifiers=())
            self.assertEqual(apply_reload_help(frame,shooter.actor_id,test),test)
        from towr.domain.condition_models import Condition
        from towr.domain.pc_medical_advice import MedicalAdviceView
        member = same_round.participant(shooter.actor_id)
        drained = replace(member,injury=replace(member.injury,
            conditions=member.injury.conditions.with_condition(Condition.DRAINED)))
        view = MedicalAdviceView(same_round,party=tuple(drained if row.actor_id==shooter.actor_id else row
            for row in same_round.party))
        unassisted = replace(first.request.dexterity_test,dice_modifiers=())
        self.assertEqual(apply_reload_help(view,shooter.actor_id,unassisted),unassisted)

    def test_npc_helper_funds_ordinary_npc_reload(self):
        from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition

        base = npc_source(rounds=1)
        reloader = base.enemies[0].definition.generated_components
        helper = replace(reloader,talents=(),weapons=tuple(replace(item,initially_loaded=True)
            for item in reloader.weapons))
        party = tuple(replace(member,policy=PcMeleePolicy.AUTOMATIC_COMBAT,target_priority=('minion1','helper'),
            defeat_decisions=(*member.defeat_decisions,
            MinionDefeatDecision(member.actor_id,'helper',NpcDefeatDisposition.KILLED,True))) for member in base.party)
        declaration = PcReloadHelp('helper','minion1',reloader.weapons[0].id,1,Skill.DEXTERITY,'gm:powder')
        source = replace(base,party=party,enemies=(*base.enemies,helper.participant('helper')),
            enemy_activation_order=('helper','minion1'),battlefield=scene(declaration),
            npc_ranged_policies=(*base.npc_ranged_policies,pc_npc_ranged_policy_for_generated(helper,'helper')),
            facts=replace(base.facts,can_leave_zone=True))
        result = run_pc_melee_scenario(source,PrefixDice((10,)*6+(1,)*7))
        help, = (step.proof for step in result.steps if type(step.proof) is PcHelpProof)
        reload, = (step.proof for step in result.steps if type(step.proof) is PcNpcRangedReloadProof)
        self.assertIsNone(help.fate_decline)
        self.assertEqual(help.request.beneficiary_test_id,reload.request.dexterity_test.id)
        self.assertGreater(help.execution.bonus.bonus_dice,0)
        self.assertEqual(tuple(mod.amount for mod in reload.request.dexterity_test.dice_modifiers
            if mod.rule_id==HELP_BONUS_RULE_ID),(help.execution.bonus.bonus_dice,))

    def test_dynamic_search_replay_keeps_reload_help_across_processes(self):
        from towr.adapters.dynamic_encounter_json import (DynamicEncounterInputError,
            encode_dynamic_encounter_result,execute_dynamic_encounter,parse_dynamic_encounter_request)
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        raw = request('sword')
        raw['npc_count'] = {'minimum':2,'maximum':2}
        raw['max_rounds'] = 1
        raw['targets']['started_rounds']['numerator'] = 1
        raw['search_space'].update(weapon=['pistol'],initial_loaded=[False])
        raw['scene'].update(range='close',reload_help=[{'helper_id':'generated-npc:1','reloader_id':'generated-npc:2',
            'weapon_source_id':'item:1','round_number':1,'skill':'recall','gm_confirmation_id':'gm:assist'}])
        raw['search'].update(max_candidates=1,exploration_trials=2,finalist_trials=2,top_k=1,max_total_trials=4)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate, = report['validations']
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        self.assertEqual(replay.request.scenario.battlefield.reload_help,command.request.battlefield.reload_help)
        sequential = run_pc_melee_simulation(replay.request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1))
        self.assertTrue(any(any(row.actor_id=='generated-npc:1' and row.count==1
            for row in trial.npc_help_action_counts) for trial in sequential.records))
        raw['scene']['reload_help'][0]['reloader_id'] = 'pc'
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
        raw['scene']['reload_help'][0]['reloader_id'] = 'generated-npc:2'
        raw['scene']['reload_help'].append(dict(raw['scene']['reload_help'][0],weapon_source_id='item:2'))
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
