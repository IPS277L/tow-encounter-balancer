"""Quick Throw through real Charge, finite inventory and the standard runner."""
import json
from random import Random
import unittest

from tests.integration.test_throwing_weapon_execution import Threes
from tests.integration.test_throwing_weapon_json import native_document, request
from tests.support.talent_sources import paid_talent
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_generated_talents import PcWildAttackProof
from towr.domain.pc_melee_result_models import PcAttackProof, PcMeleeStep, initial_pc_melee_state
from towr.domain.test_models import Skill
from towr.domain.weapon_inventory_models import WeaponItemLocation
from towr.engine.pc_melee_runner import apply_pc_melee_step, run_pc_melee_scenario
from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee


class QuickThrowTests(unittest.TestCase):
    def test_charge_throw_then_draws_carried_sword_and_attacks_without_charge_bonus(self):
        raw = request('throwing_spear')
        player = raw['party'][0]
        player['characteristics'].update(weapon_skill=5, ballistic_skill=8, strength=3)
        player['skills'].update(throwing=9, melee=4)
        player['resources']['fate'] = 0
        player['equipment']['weapons'].append(dict(id='sword', weapon='sword', location='carried'))
        player['talents'] = [dict(id='quick_throw', acquisitions=[dict(phase='advancement', funding='xp')])]
        raw['npc_count'] = dict(minimum=1, maximum=1)
        raw['max_rounds'] = 1
        raw['targets']['started_rounds'] = dict(numerator=1, denominator=1)
        raw['search_space'].update(weapon=['staff'], toughness=[20], weapon_skill=[1], defence=[2])
        parsed = parse_dynamic_encounter_request(json.dumps(raw)).request
        scenario = parsed.scenario((parsed.space.sample(Random(1)),), 'quick-throw')
        scenario = parse_pc_melee_simulation_request(json.dumps(native_document(scenario))).request.scenario
        result = run_pc_melee_scenario(scenario, Threes())
        actor = player['actor_id']
        attacks = [row for row in result.state.history if type(row) is PcAttackProof
            and row.request.actor_id == actor]
        first, second = attacks
        self.assertIsNotNone(first.request.charge_movement)
        self.assertIs(first.weapon_intent.attack_skill, Skill.THROWING)
        self.assertIs(first.throwing_inventory.after_inventory.item(
            first.weapon_intent.attack_use.primary_item_id).location, WeaponItemLocation.DROPPED)
        self.assertIs(second.weapon_intent.attack_skill, Skill.MELEE)
        self.assertIsNone(second.request.charge_movement)
        self.assertEqual(second.execution.slot.quick_throw.first_execution, first.execution.slot.execution)
        prepared_attacks = []

        def observe(before, proof, after):
            if type(proof) is PcAttackProof and proof.request.actor_id == actor:
                prepared_attacks.append(proof)

        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(scenario), Threes(), on_transition=observe)
        try:
            self.assertEqual(prepared_attacks, attacks)
        finally:
            prepared.close()
        state = initial_pc_melee_state(scenario)
        for proof in result.state.history:
            state = apply_pc_melee_step(state, PcMeleeStep(state, proof))
        self.assertEqual(state.round_state, result.state.round_state)

    def test_generated_thrower_samples_its_actual_bs_and_uses_melee_backup(self):
        from dataclasses import replace
        from tests.integration.test_throwing_weapon_execution import battle
        from towr.domain.generated_npc_models import GeneratedWeapon
        from towr.domain.talent_catalog import TalentId
        from tests.support.generated_weapon_sources import initial_generated_weapons

        source = battle('throwing_spear', npc_throws=True, rounds=1, distance='medium')
        space_raw = request('throwing_spear')
        space_raw['search_space'].update(weapon_skill=[5], ballistic_skill=[6],
            allowed_talents=['quick_throw'])
        space = parse_dynamic_encounter_request(json.dumps(space_raw)).request.space
        generated = next(npc for seed in range(12) if (npc := space.sample(Random(seed))).talents)
        self.assertEqual(generated.ballistic_skill, 6)
        self.assertIs(generated.talents[0].id, TalentId.QUICK_THROW)
        backup = replace(initial_generated_weapons(GeneratedWeapon.SWORD, item_id='sword')[0],
            initial_location=WeaponItemLocation.CARRIED, initial_grip=None)
        npc = replace(generated, throwing=6, strength=4, toughness=20, melee=2,
            weapons=(*generated.weapons, backup),
            talents=(*generated.talents, paid_talent(TalentId.WILD_ATTACK)))
        actor = source.enemies[0].state.actor_id
        source = replace(source, enemies=(npc.participant(actor),))
        result = run_pc_melee_scenario(source, Threes())
        first, second = (row for row in result.state.history if type(row) is PcAttackProof
            and row.request.actor_id == actor)
        self.assertIs(first.weapon_intent.attack_skill, Skill.THROWING)
        self.assertIs(second.weapon_intent.attack_skill, Skill.MELEE)
        self.assertIsNotNone(second.execution.slot.quick_throw)
        wild, = (row for row in result.state.history if type(row) is PcWildAttackProof
            and row.actor_id == actor)
        self.assertEqual(wild.attack_weapon_intent, second.weapon_intent)
        self.assertEqual(wild.action_id + ':execute', second.request.id)
