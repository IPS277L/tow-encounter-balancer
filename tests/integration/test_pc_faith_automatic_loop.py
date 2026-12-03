"""Actual automatic Prayer turns through the shared native combat loop."""
from dataclasses import replace
from unittest import TestCase

from tests.integration.test_pc_initial_morr_prayer import source
from tests.unit.test_pc_faith_prepared import RecordingD10
from towr.domain.faith_catalog import PrayerId
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
from towr.domain.talent_models import DeityId
from towr.engine.pc_prepared import _run_canonical_faith


def battle(deity):
    description = source(held=True, rank=2, deity=deity)
    member = description.party[0]
    member = replace(member, pc=replace(member.pc, reason=3, willpower=4))
    enemy = description.enemies[0].definition.generated_components
    enemy = replace(enemy, reason=3, willpower=4, endurance=4)
    context = description.battlefield.faith_context
    return replace(description, party=(member,), enemies=(enemy.participant('minion1'),),
        battlefield=replace(description.battlefield, faith_context=replace(context,
            summon_defeat_disposition=NpcDefeatDisposition.KILLED)))


class AutomaticFaithLoopTests(TestCase):
    def test_self_defence_prayer_pays_one_action_and_the_enemy_continues(self):
        initial = prepare_pc_melee_state(battle(DeityId.MYRMIDIA))
        rng = RecordingD10()
        result = _run_canonical_faith(initial, rng)
        prayers = tuple(row for row in result.state.history if type(row) is PcPrayerEffectProof)
        self.assertEqual(len(prayers), 1)
        self.assertIs(prayers[0].source_request.prayer_id, PrayerId.SHIELD_OF_MYRMIDIA)
        self.assertEqual(result.executed_actions, 2)
        self.assertEqual(replace(result.state), result.state)
        self.assertTrue(rng.calls)

    def test_ulric_chooses_one_preparatory_prayer_then_the_enemy_gets_its_turn(self):
        initial = prepare_pc_melee_state(battle(DeityId.ULRIC))
        result = _run_canonical_faith(initial, RecordingD10())
        prayers = tuple(row for row in result.state.history if type(row) is PcPrayerEffectProof)
        self.assertEqual(len(prayers), 1)
        self.assertIs(prayers[0].source_request.prayer_id, PrayerId.HOARFROSTS_CHILL)
        self.assertFalse(result.state.summons)
        self.assertEqual(result.executed_actions, 2)
        self.assertEqual(replace(result.state), result.state)
