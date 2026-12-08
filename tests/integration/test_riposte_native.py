"""Riposte follows actual Melee Defence and uses the ordinary retreat route."""
from dataclasses import replace
import json
from pathlib import Path
from random import Random
import unittest

from tests.integration.test_throwing_weapon_execution import Threes
from tests.integration.test_throwing_weapon_json import native_document
from tests.helpers import SequenceRandom
from tests.support.generated_weapon_sources import initial_generated_weapons
from tests.support.pc_melee_fixtures import make_pc_melee_party_scenario
from tests.support.talent_sources import paid_talent
from towr.adapters.dynamic_encounter_json import parse_dynamic_encounter_request
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.armour_models import ArmourLoadout
from towr.domain.condition_models import Condition, StaggerChoice
from towr.domain.generated_npc_models import GeneratedNpc, GeneratedWeapon
from towr.domain.pc_demigryph_models import pc_kernel_resolution
from towr.domain.pc_melee_result_models import PcAttackProof, PcAttackerStaggerProof
from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProof
from towr.domain.pc_riposte_models import PcRiposteProfileAck, PcRiposteProof
from towr.domain.talent_catalog import TalentId
from towr.engine.pc_melee_runner import run_pc_melee_scenario


class RiposteTests(unittest.TestCase):
    def test_attacker_falls_prone_when_retreat_is_unavailable(self):
        source = make_pc_melee_party_scenario(pc_count=1, enemy_count=1, max_rounds=1)
        player = source.party[0]
        player = replace(player, pc=replace(player.pc, weapon_skill=8, melee=2, defence=8),
            talents=(paid_talent(TalentId.RIPOSTE),))
        enemy_id = source.enemies[0].state.actor_id
        enemy = GeneratedNpc(1, 3, 10, 1, 2, 2, initial_generated_weapons(GeneratedWeapon.STAFF),
            ArmourLoadout(), defence=2)
        source = replace(source, party=(player,), enemies=(enemy.participant(enemy_id),))
        result = run_pc_melee_scenario(source, Threes())
        riposte, = (row for row in result.state.history if type(row) is PcRiposteProof)
        self.assertIs(riposte.result.stagger.selected_choice, StaggerChoice.FALL_PRONE)
        self.assertTrue(result.state.enemy(enemy_id).state.injury.conditions.has(Condition.PRONE))

    def test_authored_attacker_can_take_a_real_defeating_wound(self):
        source = make_pc_melee_party_scenario(pc_count=1, enemy_count=1, max_rounds=1)
        player = source.party[0]
        player = replace(player, pc=replace(player.pc, weapon_skill=8, melee=2, defence=8),
            talents=(paid_talent(TalentId.RIPOSTE),))
        source = replace(source, party=(player,))

        class Dice:
            def __init__(self):
                self.rolls = 0

            def randint(self, low, high):
                self.rolls += 1
                return 10 if self.rolls <= 16 else 1

        result = run_pc_melee_scenario(source, Dice())
        riposte, = (row for row in result.state.history if type(row) is PcRiposteProof)
        self.assertIs(riposte.result.stagger.selected_choice, StaggerChoice.SUFFER_WOUND)
        ack, = (row for row in result.state.history if type(row) is PcRiposteProfileAck)
        self.assertEqual(ack.impact_id, riposte.id)
        self.assertEqual(ack.decision, player.defeat_decision(ack.target_id))
        self.assertTrue(result.state.enemy(ack.target_id).state.injury.defeated)

    def test_defence_win_resolves_miss_stagger_then_actual_riposte_retreat(self):
        raw = json.loads(Path('docs/examples/dynamic/brawn.request.json').read_text())
        player = raw['party'][0]
        player['characteristics'].update(weapon_skill=8, toughness=20)
        player['skills'].update(melee=2, defence=8)
        player['resources']['fate'] = 0
        player['equipment'] = dict(weapons=[dict(id='sword', weapon='sword', location='left_hand')], armour=[])
        player['talents'] = [dict(id='riposte', acquisitions=[dict(phase='advancement', funding='xp')])]
        raw['npc_count'] = dict(minimum=1, maximum=1)
        raw['max_rounds'] = 1
        raw['targets']['started_rounds'] = dict(numerator=1, denominator=1)
        raw['scene']['range'] = 'close'
        raw['search_space'].update(weapon=['sword'], weapon_count=[1], toughness=[20], melee=[3],
            weapon_skill=[4], strength=[2], brawn=[2], abilities=[[]], allowed_talents=[])
        parsed = parse_dynamic_encounter_request(json.dumps(raw)).request
        scenario = parsed.scenario((parsed.space.sample(Random(1)),), 'riposte')
        scenario = parse_pc_melee_simulation_request(json.dumps(native_document(scenario))).request.scenario
        result = run_pc_melee_scenario(scenario, Threes())
        riposte, = (row for row in result.state.history if type(row) is PcRiposteProof)
        attack = result.state.history[riposte.attack_index]
        self.assertEqual(pc_kernel_resolution(attack).attack.outcome.value, 'miss')
        self.assertTrue(any(type(row) is PcAttackerStaggerProof for row in
            riposte.source.history[riposte.attack_index + 1:]))
        self.assertIs(riposte.result.stagger.selected_choice, StaggerChoice.GIVE_GROUND)
        retreat, = (row for row in result.state.history if type(row) is PcPortalGiveGroundProof
            and row.request.pending.producer == riposte)
        self.assertEqual(retreat.actor_id, attack.request.actor_id)

    def test_two_successful_defences_in_one_round_create_one_riposte(self):
        source = make_pc_melee_party_scenario(pc_count=1, enemy_count=2, max_rounds=1)
        player = source.party[0]
        player = replace(player, pc=replace(player.pc, weapon_skill=8, melee=2, defence=8),
            talents=(paid_talent(TalentId.RIPOSTE),))
        source = replace(source, party=(player,))
        result = run_pc_melee_scenario(source, SequenceRandom([10] * 16 + [1] * 100))
        defended = tuple(row for row in result.state.history if type(row) is PcAttackProof
            and row.request.target_id == player.actor_id)
        self.assertEqual(len(defended), 2)
        self.assertTrue(all(pc_kernel_resolution(row).attack.outcome.value == 'miss' for row in defended))
        self.assertEqual(sum(type(row) is PcRiposteProof for row in result.state.history), 1)
