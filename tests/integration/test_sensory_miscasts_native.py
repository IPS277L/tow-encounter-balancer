"""Sensory Miscasts retain native range, witnesses and the actual moon phase."""
from dataclasses import replace
import json
from unittest import TestCase

from tests.integration.test_casting_window_native import PrefixDice
from tests.integration.test_instant_formal_spells import command_for, scenario_for
from tests.integration.test_pc_bilocation_combat import scenario as bilocation_scenario
from tests.integration.test_spatial_miscast_native import effects, scene
from tests.integration.test_sunlight_blindness_native import bow_wizard
from tests.support.magic_weapon_battles import native_document
from tests.support.pc_prepared_assertions import PcPreparedAssertions
from towr.adapters.pc_melee_json import parse_pc_melee_simulation_request
from towr.domain.pc_elemental_weather_models import EnvironmentMoment, PcEnvironmentBoundary
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind as Kind
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_miscast_sensory_models import active_shadow_chittering
from towr.domain.ranged_weapon_profiles import RangedWeaponRange as Range
from towr.engine.pc_melee_runner import complete_pc_melee_step, run_pc_melee_scenario


class SensoryMiscastTests(PcPreparedAssertions, TestCase):
    def test_loss_and_nausea_use_distinct_ranges_without_changing_bodies(self):
        for entry,roll,name,distance,expected in (
                (Kind.SENSE_OF_LOSS,[1,1],'sense_of_loss',Range.MEDIUM,('pc1','minion1')),
                (Kind.SENSE_OF_LOSS,[1,1],'sense_of_loss',Range.LONG,('pc1',)),
                (Kind.NAUSEATING_WAVE,[1,2],'nausea',Range.SHORT,('pc1','minion1')),
                (Kind.NAUSEATING_WAVE,[1,2],'nausea',Range.MEDIUM,('pc1',))):
            with self.subTest(entry=entry,distance=distance):
                source = bow_wizard() if distance is Range.LONG else scene()
                member, = source.party
                member = replace(member,pc=replace(member.pc,willpower=8))
                scenario = replace(source,party=(member,),facts=replace(source.facts,all_opponents_close=False),
                    battlefield=replace(source.battlefield,initial_range=distance))
                result = run_pc_melee_scenario(scenario,PrefixDice([9,9,10]+roll))
                step, = effects(result,entry)
                impression = getattr(step.proof.result,name)
                self.assertEqual(impression.affected_target_ids,expected)
                self.assertEqual(step.source.party,step.state.party)
                self.assertEqual(step.source.enemies,step.state.enemies)
                self.assertEqual(step.source.battlefield,step.state.battlefield)
                self.assertEqual(step.state.magic_modifiers,())
                with self.assertRaises(ValueError):
                    changed = replace(impression,affected_target_ids=())
                    complete_pc_melee_step(step.source,replace(step.proof,
                        result=replace(step.proof.result,**{name:changed})))

    def test_bilocation_nausea_retains_two_ranges_from_one_roll(self):
        source = bilocation_scenario(Range.CLOSE,reason=7)
        dice = [1]*5+[9,9]+[1,1,2]
        result = run_pc_melee_scenario(source,PrefixDice(dice))
        first,second = effects(result,Kind.NAUSEATING_WAVE)
        self.assertIn('minion1',first.proof.result.nausea.affected_target_ids)
        self.assertNotIn('minion1',second.proof.result.nausea.affected_target_ids)
        for step in (first,second):
            self.assertEqual(len(step.proof.result.nausea.affected_target_ids),len(step.proof.task.affected_ids))
            self.assertFalse(step.proof.result.nausea.has_other_effect)
        self.assert_same(source,factory=lambda seed:PrefixDice(dice))

    def test_mannslieb_full_expires_shadows_and_rise_does_not(self):
        source = scene()
        member, = source.party
        member = replace(member,pc=replace(member.pc,willpower=1))
        for moment in (EnvironmentMoment.MANNSLIEB_FULL,EnvironmentMoment.MANNSLIEB_RISE,
                EnvironmentMoment.MORRSLIEB_FULL):
            with self.subTest(moment=moment):
                moon = PcEnvironmentBoundary('moon','gm:moon',2,moment)
                scenario = replace(source,party=(member,),max_rounds=2,
                    battlefield=replace(source.battlefield,environment_boundaries=(moon,)))
                battle = run_pc_melee_scenario(scenario,PrefixDice([9,9,9,2,2,3]))
                step, = effects(battle,Kind.SHADOW_CHITTERING)
                sound = active_shadow_chittering(step.state,'pc1')
                self.assertEqual(sound,step.proof.result.observation.chittering)
                self.assertIsNone(active_shadow_chittering(step.state,'minion1'))
                self.assertFalse(sound.rule_defines_mechanical_consequences)
                self.assertEqual(active_shadow_chittering(battle.state,'pc1') is None,
                    moment is EnvironmentMoment.MANNSLIEB_FULL)
        self.assert_same(scenario,factory=lambda seed:PrefixDice([9,9,9,2,2,3]))

    def test_dynamic_and_native_keep_the_announced_full_mannslieb(self):
        raw = dict(id='full-mannslieb',gm_confirmation_id='gm:moon',round_number=2,moment='mannslieb_full')
        command = command_for(PcSpellId.LIGHTNING_BLAST,count=1,environment_boundaries=[raw])
        scenario = scenario_for(command)
        restored = parse_pc_melee_simulation_request(json.dumps(native_document(scenario))).request.scenario
        self.assertEqual(restored,scenario)
        self.assertIs(restored.battlefield.environment_boundaries[0].moment,EnvironmentMoment.MANNSLIEB_FULL)
