"""Actual Help → Awareness → Aim → ranged Attack on both sides."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_careful_aim_native import scene as careful_scene
from tests.integration.test_casting_window_native import PrefixDice
from tests.support.magic_weapon_fixtures import native, request
from tests.unit.test_pc_npc_aim import source as npc_aim_source
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.aim_models import AIM_FOLLOW_UP_RULE_ID, AimFollowUpOutcome
from towr.domain.help_models import HELP_BONUS_RULE_ID
from towr.domain.pc_aim_help_models import PcAimHelp, aim_test_id, apply_aim_help
from towr.domain.pc_aim_models import PcAimConsumptionProof, PcAimProof
from towr.domain.pc_melee_result_models import PcAttackProof, PcHelpProof
from towr.domain.pc_npc_aim_models import PcNpcAimConsumptionProof, PcNpcAimProof
from towr.domain.test_models import Skill
from towr.engine.pc_melee_runner import run_pc_melee_scenario


class AimHelpTests(TestCase):
    def assert_help_and_shot(self, result, actor, aim_type, consumption_type, *, careful=False):
        paid, = (step.proof for step in result.steps if type(step.proof) is PcHelpProof
            and step.proof.request.beneficiary_skill is Skill.AWARENESS)
        aim_step = next(step for step in result.steps if type(step.proof) is aim_type
            and step.proof.request.actor_id==actor
            and step.proof.request.awareness_test.id==paid.request.beneficiary_test_id)
        aim = aim_step.proof
        test = aim.request.awareness_test
        self.assertTrue(paid.execution.slot.executed)
        self.assertGreater(paid.execution.bonus.bonus_dice,0)
        self.assertEqual(tuple(mod.amount for mod in test.dice_modifiers
            if mod.rule_id==HELP_BONUS_RULE_ID),(paid.execution.bonus.bonus_dice,))
        self.assertEqual(aim.careful_aim is not None,careful)
        consumed, = (step.proof for step in result.steps if type(step.proof) is consumption_type
            and step.proof.follow_up.source_request.aim==aim.result)
        self.assertIs(consumed.follow_up.outcome,AimFollowUpOutcome.APPLIED_TO_RANGED_ATTACK)
        attack = next(step.proof for step in result.steps if type(step.proof) is PcAttackProof
            and step.proof.request.id==consumed.follow_up.attack.id)
        dice = attack.request.kernel_request.attack.attacker_test.dice_modifiers
        self.assertEqual(tuple(mod.amount for mod in dice if mod.rule_id==AIM_FOLLOW_UP_RULE_ID),
            (aim.result.awareness_test_result.effective_successes,))
        self.assertFalse(any(mod.rule_id==HELP_BONUS_RULE_ID for mod in dice))
        return aim_step

    def test_paid_help_enables_careful_aim_and_is_bound_to_weapon_and_target(self):
        base = careful_scene(throwing=False)
        helper, shooter = base.party
        declaration = PcAimHelp(helper.actor_id,shooter.actor_id,shooter.combat_equipment[0].id,
            'generated-npc:1',2,Skill.ATHLETICS,'gm:spot-the-target')
        source = replace(base,battlefield=replace(base.battlefield,aim_help=(declaration,)))
        source = parse_pc_melee_simulation_request(json.dumps(native(source))).request.scenario
        self.assertEqual(source.battlefield.aim_help,(declaration,))
        result = run_pc_melee_scenario(source,PrefixDice((10,10)+(1,)*100))
        step = self.assert_help_and_shot(result,shooter.actor_id,PcAimProof,PcAimConsumptionProof,careful=True)
        test = step.proof.request.awareness_test
        weapon = step.source.participant(shooter.actor_id).weapon_inventory.active_item_id
        for target,item in (('another-target',weapon),(declaration.target_id,'another-weapon')):
            identifier = aim_test_id(step.source,shooter.actor_id,target,item)
            unassisted = replace(test,id=identifier,dice_modifiers=())
            self.assertEqual(apply_aim_help(step.source,shooter.actor_id,unassisted,drained=False),unassisted)
        unassisted = replace(test,dice_modifiers=tuple(mod for mod in test.dice_modifiers
            if mod.rule_id!=HELP_BONUS_RULE_ID))
        self.assertEqual(apply_aim_help(step.source,shooter.actor_id,unassisted,drained=True),unassisted)

    def test_npc_helper_funds_mandatory_aim_and_the_next_shot(self):
        from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
        from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from tests.support.pc_pistol_scenarios import make_pc_pistol_scenario

        base = npc_aim_source(distance=RangedWeaponRange.LONG)
        shooter = base.enemies[0].definition.generated_components
        helper = replace(shooter,awareness=5)
        pistol = make_pc_pistol_scenario().party[0]
        pc = replace(base.party[0],pc=replace(pistol.pc,toughness=20),
            combat_equipment=pistol.combat_equipment,
            target_priority=('minion1','helper'),defeat_decisions=(*base.party[0].defeat_decisions,
                MinionDefeatDecision('pc1','helper',NpcDefeatDisposition.KILLED,True)))
        declaration = PcAimHelp('helper','minion1',shooter.weapons[0].id,'pc1',1,Skill.AWARENESS,'gm:spot')
        source = replace(base,party=(pc,),enemies=(*base.enemies,helper.participant('helper')),
            enemy_activation_order=('helper','minion1'),battlefield=replace(base.battlefield,aim_help=(declaration,)),
            npc_ranged_policies=(*base.npc_ranged_policies,pc_npc_ranged_policy_for_generated(helper,'helper')))
        result = run_pc_melee_scenario(source,PrefixDice((1,)*35))
        self.assert_help_and_shot(result,'minion1',PcNpcAimProof,PcNpcAimConsumptionProof)

    def test_dynamic_search_replay_preserves_generated_aim_help(self):
        from towr.adapters.dynamic_encounter_json import (DynamicEncounterInputError,
            encode_dynamic_encounter_result,execute_dynamic_encounter,parse_dynamic_encounter_request)
        from towr.simulation.pc_melee_parallel import run_pc_melee_simulation_parallel
        from towr.simulation.pc_melee_simulation import run_pc_melee_simulation

        raw = request('sword')
        raw['npc_count'] = {'minimum':2,'maximum':2}
        raw['max_rounds'] = 2
        raw['targets']['started_rounds']['numerator'] = 2
        raw['search_space'].update(weapon=['hochland_long_rifle'],initial_loaded=[True])
        raw['scene'].update(aim_help=[{'helper_id':'generated-npc:1','aimer_id':'generated-npc:2',
            'weapon_source_id':'item:1','target_id':'pc','round_number':1,'skill':'recall',
            'gm_confirmation_id':'gm:assist'}])
        raw['search'].update(max_candidates=1,exploration_trials=2,finalist_trials=2,top_k=1,max_total_trials=4)
        command = parse_dynamic_encounter_request(json.dumps(raw))
        report = json.loads(encode_dynamic_encounter_result(command,execute_dynamic_encounter(command)))
        candidate, = report['validations']
        replay = parse_pc_melee_simulation_request(json.dumps(candidate['replay']))
        self.assertEqual(replay.request.scenario.battlefield.aim_help,command.request.battlefield.aim_help)
        sequential = run_pc_melee_simulation(replay.request)
        self.assertEqual(sequential,run_pc_melee_simulation_parallel(replay.request,workers=2,batch_size=1))
        self.assertTrue(any(any(row.actor_id=='generated-npc:1' and row.count==1
            for row in trial.npc_help_action_counts) for trial in sequential.records))
        raw['scene']['aim_help'][0]['target_id'] = 'generated-npc:1'
        with self.assertRaises(DynamicEncounterInputError):
            parse_dynamic_encounter_request(json.dumps(raw))
