from dataclasses import replace
import unittest

from tests.helpers import SequenceRandom
from towr.domain.pc_melee_result_models import _test_result
from towr.domain.pc_tactical_models import _distribution
from towr.domain.talent_test_source import validate_completed_talent_test
from towr.domain.test_models import (
    DiceModifier, LUCKSTONE_RULE_ID, LuckstoneTiming, LuckstoneUse,
    QualityModifier, RerollLock, SuccessModifier, TestProfile, TestQuality, TestRequest,
)
from towr.rules.test_resolution import (
    RerollAllFailures, complete_test, resolve_test, roll_test_initial,
)


class LuckstoneTestTests(unittest.TestCase):
    def request(self, timing=LuckstoneTiming.BEFORE, count=2, **changes):
        return TestRequest('lucky-test', TestProfile(3, 5),
            luckstone=LuckstoneUse(count, timing), **changes)

    def test_declared_dice_join_the_physical_pool(self):
        for timing in LuckstoneTiming:
            with self.subTest(timing=timing):
                request = self.request(timing)
                initial = roll_test_initial(request, SequenceRandom([1, 6, 8, 2, 4]))
                result = complete_test(initial, SequenceRandom([]))
                self.assertEqual(result.successes, 3)
                self.assertEqual(result.trace.initial_values, (1, 6, 8, 2, 4))
                self.assertEqual(result.trace.lucky_indices, (3, 4))
                self.assertEqual(result.trace.luckstone, request.luckstone)
                self.assertIn(LUCKSTONE_RULE_ID, result.trace.applied_rule_ids)
                _test_result(request, result)
                validate_completed_talent_test(request, result)

    def test_lucky_ten_spoils_rolled_successes_but_retains_raw_faces(self):
        request = self.request(success_modifiers=(SuccessModifier('free-success', 1),))
        result = resolve_test(request, SequenceRandom([1, 2, 3, 4, 10]))
        self.assertEqual(result.trace.final_values, (1, 2, 3, 4, 10))
        self.assertEqual(result.trace.rolled_successes, 0)
        self.assertEqual(result.successes, 1)
        _test_result(request, result)
        validate_completed_talent_test(request, result)

        safe = resolve_test(request, SequenceRandom([10, 2, 3, 4, 5]))
        self.assertEqual(safe.successes, 5)

    def test_normal_rerolls_apply_to_lucky_dice(self):
        glorious = self.request(count=1, quality_modifiers=(
            QualityModifier('glorious', TestQuality.GLORIOUS),))
        rescued = resolve_test(glorious, SequenceRandom([1, 2, 3, 10, 4]),
            decisions=RerollAllFailures())
        self.assertEqual(rescued.successes, 4)
        _test_result(glorious, rescued)

        grim = replace(glorious, quality_modifiers=(QualityModifier('grim', TestQuality.GRIM),))
        spoiled = resolve_test(grim, SequenceRandom([6, 7, 8, 4, 10]))
        self.assertEqual(spoiled.successes, 0)
        self.assertEqual(spoiled.trace.final_values, (6, 7, 8, 10))
        _test_result(grim, spoiled)

        locked = replace(glorious, reroll_locks=(RerollLock('nine', 9),))
        result = resolve_test(locked, SequenceRandom([1, 2, 3, 9]), decisions=RerollAllFailures())
        self.assertEqual(result.trace.rerolls, ())
        self.assertEqual(result.trace.final_values[-1], 9)
        _test_result(locked, result)

    def test_cap_automatic_failure_and_malformed_source(self):
        full = self.request(count=1, dice_modifiers=(DiceModifier('bonus', 3),))
        with self.assertRaisesRegex(ValueError, 'pool cap'):
            roll_test_initial(full, SequenceRandom([]))
        blocked = replace(full, automatic_failure_rule_id='automatic-failure')
        result = resolve_test(blocked, SequenceRandom([]))
        self.assertEqual(result.trace.initial_values, ())
        self.assertIsNone(result.trace.luckstone)
        _test_result(blocked, result)
        with self.assertRaises(ValueError):
            LuckstoneUse(True, LuckstoneTiming.AFTER)
        with self.assertRaises(ValueError):
            LuckstoneUse(4, LuckstoneTiming.BEFORE)
        with self.assertRaises(TypeError):
            LuckstoneUse(1, 'before')

    def test_minimum_die_keeps_threshold_one_for_lucky_dice(self):
        for timing in LuckstoneTiming:
            request = self.request(timing,count=1,dice_modifiers=(DiceModifier('penalty',-3),))
            result = resolve_test(request,SequenceRandom([2,1]))
            self.assertTrue(result.trace.minimum_die_rule_applied)
            self.assertEqual(result.trace.threshold,1)
            self.assertEqual(result.trace.lucky_indices,(1,))
            self.assertEqual(result.successes,1)
            _test_result(request,result)

    def test_cold_validation_rejects_changed_roll_or_lucky_declaration(self):
        request = self.request()
        result = resolve_test(request, SequenceRandom([1, 2, 3, 4, 10]))
        for trace in (
            replace(result.trace, successes=4, rolled_successes=4),
            replace(result.trace, luckstone=LuckstoneUse(2, LuckstoneTiming.AFTER)),
            replace(result.trace, luckstone=None),
        ):
            with self.subTest(trace=trace):
                with self.assertRaisesRegex(ValueError, 'canonical'):
                    _test_result(request, replace(result, trace=trace))
                with self.assertRaisesRegex(ValueError, 'canonical'):
                    validate_completed_talent_test(request, replace(result, trace=trace))
        initial = roll_test_initial(request, SequenceRandom([1, 2, 3, 4, 10]))
        with self.assertRaisesRegex(ValueError, 'snapshotted Test'):
            complete_test(initial, SequenceRandom([]), request=replace(request, luckstone=None))

    def test_tactical_distribution_includes_lucky_ten_failure(self):
        request = TestRequest('forecast', TestProfile(1, 5),
            luckstone=LuckstoneUse(1, LuckstoneTiming.AFTER))
        expected = (0.30, 0.45, 0.25)
        for actual, probability in zip(_distribution(request), expected, strict=True):
            self.assertAlmostEqual(actual, probability)


class NativeLuckstoneTests(unittest.TestCase):
    def test_pc_attack_spends_actual_declared_dice_in_both_execution_paths(self):
        from tests.support.pc_melee_fixtures import make_pc_melee_scenario, replace_pc_melee_member
        from tests.support.pc_melee_scripted import ScriptedD10
        from towr.domain.pc_luckstone_models import luckstone_spent_from_history
        from towr.domain.talisman_models import LuckstoneDeclaration, TalismanKind, TalismanSource
        from towr.engine.pc_melee_runner import run_pc_melee_scenario
        from towr.engine.pc_prepared import prepare_pc_melee_scenario, run_prepared_pc_melee

        talisman = TalismanSource(TalismanKind.LUCKSTONE, 2, (
            LuckstoneDeclaration('pc-melee:r1:pc:attack', 1, LuckstoneTiming.AFTER),
            LuckstoneDeclaration('unreached-test', 1, LuckstoneTiming.BEFORE),))
        scenario = replace_pc_melee_member(make_pc_melee_scenario(), 'pc', talisman=talisman)
        rng = ScriptedD10([1, 1, 1, 1, 10, 10])
        native = run_pc_melee_scenario(scenario,rng)
        rng.assert_exhausted()
        spent = luckstone_spent_from_history(native.state, 'pc')
        self.assertEqual(len(spent), 1)
        self.assertEqual(spent[0].trace.luckstone, LuckstoneUse(1, LuckstoneTiming.AFTER, actor_id='pc'))
        self.assertEqual(spent[0].successes, 4)
        prepared_rng = ScriptedD10([1, 1, 1, 1, 10, 10])
        prepared = run_prepared_pc_melee(prepare_pc_melee_scenario(scenario),prepared_rng)
        try:
            prepared_rng.assert_exhausted()
            self.assertEqual(prepared.outcome, native.outcome)
        finally:
            prepared.close()

    def test_generated_npc_protection_and_attack_share_one_daily_stock(self):
        from random import Random
        from tests.unit.test_generated_npc_equipment import component, source_for
        from towr.domain.pc_luckstone_models import luckstone_spent_from_history, prepare_luckstone_test
        from towr.domain.talisman_models import LuckstoneDeclaration, TalismanKind, TalismanSource
        from towr.engine.pc_melee_runner import run_pc_melee_scenario

        talisman = TalismanSource(TalismanKind.LUCKSTONE, 2, (
            LuckstoneDeclaration('pc-melee:r1:pc1:protection', 1, LuckstoneTiming.BEFORE),
            LuckstoneDeclaration('pc-melee:r1:minion1:attack', 1, LuckstoneTiming.AFTER),))
        scenario = source_for(replace(component(),talisman=talisman))
        native = run_pc_melee_scenario(scenario,Random(2))
        spent = luckstone_spent_from_history(native.state,'minion1')
        self.assertEqual(tuple(row.trace.request_id for row in spent), tuple(row.test_id for row in talisman.uses))
        self.assertEqual(sum(row.trace.luckstone.count for row in spent), 2)
        self.assertEqual(luckstone_spent_from_history(native.state,'pc1'), ())
        old = TestRequest(talisman.uses[0].test_id, TestProfile(1,4))
        self.assertEqual(prepare_luckstone_test(native.state,'minion1',old),old)

    def test_declared_dawn_refreshes_once_even_with_sunrise_in_same_round(self):
        from random import Random
        from tests.unit.test_generated_npc_equipment import component, source_for
        from towr.domain.pc_luckstone_models import luckstone_spent_from_history, validate_luckstone_dawns
        from towr.domain.pc_battlefield_models import PcBattlefieldSpec
        from towr.domain.pc_elemental_weather_models import EnvironmentMoment, PcEnvironmentBoundary
        from towr.domain.pc_melee_models import PcMeleePolicy
        from towr.domain.ranged_weapon_profiles import RangedWeaponRange
        from towr.domain.talisman_models import LuckstoneDeclaration, TalismanKind, TalismanSource
        from towr.engine.pc_melee_runner import run_pc_melee_scenario

        dawn = PcEnvironmentBoundary('day2','gm:dawn',2,EnvironmentMoment.DAWN)
        sunrise = PcEnvironmentBoundary('rise2','gm:rise',2,EnvironmentMoment.SUNRISE)
        scene = PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
            environment_boundaries=(dawn,sunrise))
        talisman = TalismanSource(TalismanKind.LUCKSTONE,1,(
            LuckstoneDeclaration('pc-melee:r1:pc1:attack',1,LuckstoneTiming.BEFORE),
            LuckstoneDeclaration('pc-melee:r2:pc1:attack',1,LuckstoneTiming.AFTER,'rise2'),))
        source = source_for(component(toughness=20),rounds=2)
        member = replace(source.party[0],policy=PcMeleePolicy.AUTOMATIC_COMBAT,talisman=talisman)
        scenario = replace(source,party=(member,),battlefield=scene,facts=replace(source.facts,can_leave_zone=True))
        result = run_pc_melee_scenario(scenario,Random(2))
        spent = luckstone_spent_from_history(result.state,'pc1')
        self.assertEqual(tuple(row.trace.request_id for row in spent),tuple(row.test_id for row in talisman.uses))
        oversized = replace(talisman,uses=(LuckstoneDeclaration('a',2,LuckstoneTiming.BEFORE,'day2'),
            LuckstoneDeclaration('b',2,LuckstoneTiming.AFTER,'rise2')))
        with self.assertRaisesRegex(ValueError,'same actual dawn'):
            validate_luckstone_dawns((oversized,),scene)
        with self.assertRaisesRegex(ValueError,'declared dawn'):
            validate_luckstone_dawns((talisman,),None)

    def test_casting_contribution_uses_dice_once_before_committing_spell(self):
        from random import Random
        from tests.unit.test_generated_npc_magic_resistance import scenario, npc
        from towr.domain.pc_luckstone_models import luckstone_spent_from_history
        from towr.domain.talisman_models import LuckstoneDeclaration, TalismanKind, TalismanSource
        from towr.engine.pc_melee_runner import run_pc_melee_scenario

        source = scenario((npc(resistant=False),),reason=3,willpower=10,level=4)
        talisman = TalismanSource(TalismanKind.LUCKSTONE,1,(
            LuckstoneDeclaration('pc-melee:r1:pc1:willpower',1,LuckstoneTiming.AFTER),))
        native = run_pc_melee_scenario(replace(source,party=(replace(source.party[0],talisman=talisman),)),Random(2))
        spent = luckstone_spent_from_history(native.state,'pc1')
        self.assertEqual(len(spent),1)
        self.assertEqual(spent[0].trace.luckstone, LuckstoneUse(1,LuckstoneTiming.AFTER,actor_id='pc1'))
