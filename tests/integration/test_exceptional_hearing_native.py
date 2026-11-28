"""Real Wounds-table blindness survives while PG75 changes the next Attack."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.pc_melee_scripted import ScriptedD10,heavy_prefix
from tests.support.talent_sources import free_talent
from towr.adapters._pc_melee_scenario_json import scenario_document
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.condition_models import Condition
from towr.domain.pc_melee_result_models import PcAttackProof
from towr.domain.talent_catalog import TalentId
from towr.engine.pc_melee_runner import run_pc_melee_scenario


class ExceptionalHearingNativeTests(TestCase):
    def test_actual_eye_wound_then_attack_and_protection_keep_real_blindness(self):
        source=make_pc_melee_scenario(enemy_count=3,max_rounds=2)
        source=replace(source,party=(replace(source.party[0],talents=(
            free_talent(TalentId.EXCEPTIONAL_HEARING),)),))
        raw=dict(schema_version='1',kind='pc_melee_simulation',request_id='public:hearing',
            ruleset='towr-pg1.4-gmg1.1',scenario=scenario_document(source),
            simulation=dict(master_seed='42',trials=1),execution=dict(mode='sequential'))
        source=parse_pc_melee_simulation_request(json.dumps(raw)).request.scenario
        rng=ScriptedD10(heavy_prefix(19,endurance_success=True)+[1]*100)
        result=run_pc_melee_scenario(source,rng)
        self.assertIsNone(result.unsupported)
        later=[step for step in result.steps if type(step.proof) is PcAttackProof
            and step.source.participant('pc').injury.conditions.has(Condition.BLINDED)]
        self.assertTrue(later)
        attacks=[step for step in later if step.proof.weapon_intent.actor_id=='pc']
        protections=[step for step in later if step.proof.weapon_intent.target_id=='pc']
        self.assertTrue(attacks)
        self.assertTrue(protections)
        for step in attacks:
            self.assertNotIn('RULE-HEALTH-008:blinded',tuple(mod.rule_id
                for mod in step.proof.request.kernel_request.attack.attacker_test.quality_modifiers))
        for step in protections:
            self.assertNotIn('RULE-HEALTH-008:blinded',tuple(mod.rule_id
                for mod in step.proof.protection.attack.defender_test.quality_modifiers))
        self.assertTrue(result.state.participant('pc').injury.conditions.has(Condition.BLINDED))
        self.assertIn(19,tuple(wound.table_total for wound in result.state.participant('pc').injury.wounds))
