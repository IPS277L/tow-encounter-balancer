"""A generated NPC takes its own water Test and concrete environmental defeat."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_battlefield_movement import scene,Misses
from tests.unit.test_talent_actor_source import npc
from towr.domain.pc_melee_result_models import prepare_pc_melee_state,PcMeleeOutcome,validate_pc_melee_state_source
from towr.domain.pc_water_hazard_models import PcWaterHazardProof
from towr.domain.pc_water_route_models import PcWaterRouteContinuationProof
from towr.domain.water_scene_models import WaterScene,WaterZoneFact,WaterPassageFact,WaterHazardFact,WaterHazardKind,WaterHazardScope,WaterHazardFrequency
from towr.domain.test_models import Skill
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.engine.pc_melee_runner import run_pc_melee_scenario


def profile_water_source():
    source=scene(rounds=1)
    source=replace(source,enemies=(replace(npc(),endurance=4).participant('minion1'),))
    actual=prepare_pc_melee_state(source)
    waterzone=actual.battlefield.spatial.placement_for('pc1').zone_id
    origin=actual.battlefield.spatial.placement_for('minion1').zone_id
    water=WaterScene((WaterZoneFact('river','gm:river',waterzone,False),),(
        WaterPassageFact('npc-entry','gm:npc-entry',origin,waterzone,waterzone,True),),(
        WaterHazardFact('current-impact','gm:impact',waterzone,WaterHazardKind.OTHER_WATER,
            WaterHazardScope.SURFACE_AND_IMMERSION,WaterHazardFrequency.CROSSING,Skill.ENDURANCE,1,True,(),
            profile_defeat_disposition=NpcDefeatDisposition.KILLED),))
    return replace(source,battlefield=replace(source.battlefield,water=water))


class PcWaterProfileHazardTests(TestCase):
    def test_real_generated_body_dies_from_its_own_crossing_hazard_without_npc_fate_or_later_attack(self):
        result=run_pc_melee_scenario(profile_water_source(),Misses())
        self.assertIs(result.outcome,PcMeleeOutcome.OBJECTIVE_ACHIEVED)
        self.assertIsNone(result.unsupported)
        hazards=tuple(row for row in result.state.history if type(row) is PcWaterHazardProof)
        self.assertEqual(len(hazards),1)
        hazard=hazards[0]
        self.assertEqual(hazard.actor_id,'minion1')
        self.assertEqual(hazard.result.profile_wound.wounds_inflicted,1)
        self.assertTrue(hazard.result.profile_wound.state.defeated)
        self.assertIs(hazard.npc_disposition,NpcDefeatDisposition.KILLED)
        self.assertIsNone(hazard.fate_decline);self.assertIsNone(hazard.glorious)
        continuations=tuple(row for row in result.state.history if type(row) is PcWaterRouteContinuationProof)
        self.assertTrue(continuations)
        self.assertTrue(continuations[-1].cancelled)
        self.assertFalse(hasattr(result.state.enemy('minion1').state,'fate'))
        validate_pc_melee_state_source(result.state)
