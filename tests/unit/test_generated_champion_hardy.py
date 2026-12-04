"""Actual generated Champion acquisition and prepared Wound boundaries.

Prepared Hazard/Miscast/redirect cases below make no native-history claim.
The companion integration module exercises the genuine battle loop.
"""
from copy import deepcopy
from dataclasses import replace
from random import Random
from unittest import TestCase

from tests.support.pc_melee_scripted import ScriptedD10
from tests.support.pc_tactics_fixtures import automatic_source
from tests.support.talent_sources import free_talent, paid_talent
from tests.unit.test_talent_actor_source import npc
from tests.unit.test_generated_npc_talent_generation import FixedChoices, space
from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState, CharacterWoundRequest, WoundDiceModifier
from towr.domain.pc_magic_models import PcMagicPending, build_magic_effect, project_pc_magic_step
from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind
from towr.domain.pc_melee_result_models import initial_pc_melee_state
from towr.domain.pc_martyr_models import _own_preparation
from towr.domain.pc_weapon_area_models import (
    ABLAZE_HAZARD_RULE_ID, BLAST_IMPACT_RULE_ID, _hazard_request,
    _canonical_hazard, weapon_hazard_resolution_request,
)
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_injury_models import HARDY_RULE_ID
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleRollRequest
from towr.rules.hazard_resolution import resolve_hazard
from towr.rules.test_resolution import resolve_test


HARDY = (paid_talent(TalentId.HARDY),)
MODIFIERS = (WoundDiceModifier(HARDY_RULE_ID, -1),)


def champion_source(*, hardy=True, rounds=2):
    """Independent full generated source; no projected injury or fake journal."""
    source = automatic_source(pc_count=1, enemy_count=1, rounds=rounds)
    member = source.party[0]
    member = replace(member, pc=replace(member.pc, weapon_skill=6, melee=6,
        strength=9, toughness=20, agility=6, defence=6))
    enemy = replace(npc(), weapon_skill=1, melee=2, strength=1, toughness=4,
        agility=1, athletics=2, defence=2, endurance=4,
        injury_policy=TargetInjuryPolicy.CHAMPION, talents=HARDY if hardy else ())
    return replace(source, party=(member,), enemies=(enemy.participant('minion1'),),
        facts=replace(source.facts, outnumbering_bonus_approved=False))


class GeneratedChampionHardyTests(TestCase):
    def test_generator_preserves_eligible_paid_source_at_exact_threshold(self):
        for toughness in (3, 4):
            with self.subTest(toughness=toughness):
                search = space(toughness=(toughness,), allowed_talents=(TalentId.HARDY,),
                    injury_policy=(TargetInjuryPolicy.CHAMPION,), endurance=(4,))
                selected = search.sample(FixedChoices(1))
                self.assertEqual(selected.talents, HARDY if toughness == 4 else ())
                self.assertTrue(search.contains(selected))
                self.assertEqual(selected.participant('generated:champion').definition.talents,
                    selected.talents)
        search = space(toughness=(3, 4), allowed_talents=(TalentId.HARDY,),
            injury_policy=(TargetInjuryPolicy.CHAMPION,), endurance=(4,))
        owned = replace(search.sample(FixedChoices()), toughness=4, talents=HARDY)
        for seed in range(8):
            proposed = search.mutate(owned, Random(seed))
            self.assertTrue(search.contains(proposed))
            if proposed.talents:
                self.assertGreaterEqual(proposed.toughness, 4)

    def test_paid_threshold_and_creation_waiver_use_actual_toughness(self):
        base = champion_source().enemies[0].definition.generated_components
        with self.assertRaises(ValueError):
            replace(base, toughness=3)
        waived = replace(base, toughness=3, talents=(free_talent(TalentId.HARDY),))
        self.assertEqual(waived.participant('waived').definition.talents, waived.talents)
        forged = deepcopy(base)
        object.__setattr__(forged, 'toughness', 3)
        with self.assertRaises(ValueError):
            forged.participant('forged')

    def test_fire_and_direct_hazard_preserve_original_rating_and_shortfall(self):
        state = initial_pc_melee_state(champion_source())
        for rule, rating in ((ABLAZE_HAZARD_RULE_ID, 2), (BLAST_IMPACT_RULE_ID, 3)):
            with self.subTest(rule=rule):
                request = _hazard_request(state, 'minion1', 'prepared:' + rule, rating, rule)
                self.assertEqual(request.wound_dice_modifiers, MODIFIERS)
                rng = ScriptedD10([10] * 4 + [1] * (rating - 1))
                test = resolve_test(request.avoidance_test, rng)
                result = resolve_hazard(weapon_hazard_resolution_request(request, test), rng)
                rng.assert_exhausted()
                wound = result.pending_character_wound
                self.assertEqual((result.rating, result.shortfall), (rating, rating))
                self.assertEqual(wound.source_request.wound.base_dice, rating)
                self.assertEqual(wound.wound_result.table_roll.values, (1,) * (rating - 1))
                _canonical_hazard(request, test, result)
                with self.assertRaises(ValueError):
                    _canonical_hazard(replace(request, wound_dice_modifiers=()), test, result)

    def test_random_miscast_and_repeated_stagger_own_one_modifier_and_minimum(self):
        for kind in (PcMagicTaskKind.RANDOM_WOUND, PcMagicTaskKind.STAGGER):
            with self.subTest(kind=kind):
                from tests.integration.test_c26_npc_magic_native import scene
                source = scene(champion=True)
                creature = source.enemies[0].definition.generated_components
                source = replace(source, enemies=(replace(creature,
                    talents=(*creature.talents, *HARDY)).participant('minion1'),))
                state = initial_pc_melee_state(source)
                if kind is PcMagicTaskKind.STAGGER:
                    enemy = state.enemy('minion1')
                    enemy = replace(enemy, state=replace(enemy.state, injury=replace(enemy.state.injury,
                        conditions=enemy.state.injury.conditions.with_condition(Condition.STAGGERED))))
                    state = replace(state, enemies=(enemy,))
                task = PcMagicTask('prepared:miscast', kind, 'minion1')
                state = replace(state, magic_pending=PcMagicPending('minion1', 'prepared:roll', (task,)))
                rng = ScriptedD10([1])
                proof = build_magic_effect(state, rng)
                rng.assert_exhausted()
                wound = proof.result if kind is PcMagicTaskKind.RANDOM_WOUND else proof.result.pending_character_wound
                self.assertEqual(wound.source_request.wound.dice_modifiers, MODIFIERS)
                self.assertEqual(wound.wound_result.table_roll.values, (1,))
                self.assertIsNotNone(project_pc_magic_step(state, proof).pending_wound)

    def test_redirect_replaces_original_owner_hardy_and_keeps_cause_dice(self):
        state = initial_pc_melee_state(champion_source())
        cause = WoundDiceModifier('authored:actual-cause', 1)
        original = CharacterWoundLifecycleRollRequest('prepared:original', 'pc1',
            CharacterWoundRequest('prepared:original:wound', CharacterInjuryState(),
                dice_modifiers=(cause, *MODIFIERS), base_dice=3))
        own = _own_preparation(state, 'minion1', original)
        self.assertEqual(own.target_id, 'minion1')
        self.assertEqual(own.wound.dice_modifiers, (cause, *MODIFIERS))
        self.assertEqual(own.wound.base_dice, 3)
        plain = initial_pc_melee_state(champion_source(hardy=False))
        self.assertEqual(_own_preparation(plain, 'minion1', original).wound.dice_modifiers, (cause,))

    def test_profile_minion_keeps_its_own_injury_family_without_table_modifier(self):
        source = champion_source()
        enemy = replace(source.enemies[0].definition.generated_components,
            injury_policy=TargetInjuryPolicy.MINION).participant('minion1')
        state = initial_pc_melee_state(replace(source, enemies=(enemy,)))
        request = _hazard_request(state, 'minion1', 'prepared:profile', 2, ABLAZE_HAZARD_RULE_ID)
        self.assertEqual(request.wound_dice_modifiers, ())
        self.assertIs(request.target_policy, TargetInjuryPolicy.MINION)

