"""Small fake discoveries exercise the same plan and result paths as CI."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.regression_timings import GROUPS, read_timings
from tools.run_regression import RegressionResult, cases, partition, run


def discovery():
    suite = unittest.TestSuite()
    for family in ("unit", "integration"):
        for number in range(12):
            case = type("Example", (unittest.TestCase,), {
                "__module__": f"{family}.test_{number}",
                "test_first": lambda self: None,
                "test_second": lambda self: None,
            })
            suite.addTests(unittest.TestLoader().loadTestsFromTestCase(case))
    return suite


def members(group):
    return [test.id() for test in cases(group)]


class RegressionTimingsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.plan = self.directory / "plan.json"

    def test_hot_modules_split_without_changing_test_membership_order_or_fixtures(self):
        suite = discovery()
        hot = {"unit.test_0": 100, "unit.test_2": 90}
        (self.directory / "unit-1.json").write_text(json.dumps({
            **{f"unit.test_{i}": 1 for i in range(12)}, **hot,
        }), encoding="utf-8")
        original = partition(suite)
        groups = partition(suite, timings=self.directory, save_plan=self.plan)
        self.assertEqual(list(groups), list(GROUPS))
        self.assertNotEqual(members(original["unit-1"]), members(groups["unit-1"]))
        self.assertCountEqual([name for group in groups.values() for name in members(group)], members(suite))
        for name, group in groups.items():
            tests = members(group)
            self.assertEqual(tests, [test for test in members(suite) if test in tests])
            if name.startswith("unit"):
                # Both methods from exactly one long module are on each worker.
                self.assertEqual(sum(m.split(".Example")[0] in hot for m in tests), 2)
            else:
                self.assertEqual(tests, members(original[name]))
        # Later cache edits cannot change the groups selected by another worker.
        (self.directory / "unit-1.json").write_text("{}", encoding="utf-8")
        replay = partition(discovery(), plan=self.plan)
        self.assertEqual([members(g) for g in groups.values()], [members(g) for g in replay.values()])

    def test_unknown_modules_still_assigned_and_deleted_samples_ignored(self):
        (self.directory / "integration-2.json").write_text(
            '{"integration.test_9":12,"integration.deleted":9}', encoding="utf-8")
        suite = discovery()
        groups = partition(suite, timings=self.directory)
        self.assertTrue(all(group.countTestCases() for group in groups.values()))
        self.assertCountEqual([name for group in groups.values() for name in members(group)], members(suite))

    def test_invalid_or_missing_cache_reverts_to_discovery_order(self):
        suite = discovery()
        expected = [members(g) for g in partition(suite).values()]
        for raw in (None, "[", "null", '{"unit.x":true}', '{"unit.x":-1}', '{"unit.x":1e309}',
                    '{"unit.x":"1"}', '{"integration.x":1}'):
            with self.subTest(raw=raw), redirect_stdout(StringIO()):
                if raw is not None:
                    (self.directory / "unit-1.json").write_text(raw, encoding="utf-8")
                groups = partition(suite, timings=self.directory)
                self.assertEqual([members(g) for g in groups.values()], expected)

    def test_shared_plan_mismatch_fails_closed_even_when_cache_is_optional(self):
        suite = discovery()
        partition(suite, save_plan=self.plan)
        different = discovery()
        different.addTest(next(cases(suite)))
        with self.assertRaisesRegex(ValueError, "discovery"):
            partition(different, plan=self.plan)
        original = json.loads(self.plan.read_text(encoding="utf-8"))
        for bad in (None, "integration-1", "unit-3"):
            with self.subTest(bad=bad):
                modules = original["modules"].copy()
                if bad is None:
                    del modules["unit.test_0"]
                else:
                    modules["unit.test_0"] = bad
                self.plan.write_text(json.dumps(dict(original, modules=modules)), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "assignment"):
                    partition(suite, plan=self.plan)

    def test_failed_shard_still_records_each_case_duration_once(self):
        def fail(self):
            self.fail("failure with measured duration")
        case = type("Example", (unittest.TestCase,), {
            "__module__": "unit.test_example", "test_first": fail, "test_second": lambda self: None,
            "test_skipped": unittest.skip("no browser")(lambda self: None),
        })
        suite = unittest.TestLoader().loadTestsFromTestCase(case)
        add = RegressionResult.addDuration

        def duration(result, test, elapsed):
            add(result, test, 2.5)

        with (patch.object(RegressionResult, "addDuration", duration), redirect_stderr(StringIO()),
              redirect_stdout(StringIO())):
            self.assertEqual(run(suite, record=self.directory / "unit-1.json"), 1)
        self.assertEqual(read_timings(self.directory), {"unit.test_example": 5.0})
