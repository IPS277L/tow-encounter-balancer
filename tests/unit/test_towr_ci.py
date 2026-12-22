"""Offline checks for GitHub Actions diagnostics and deterministic unittest partitioning."""
from contextlib import redirect_stdout, redirect_stderr
from io import BytesIO, StringIO
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from tools import run_regression, towr_ci


HEAD = "a" * 40
OLDER = "b" * 40


def workflow(name, identifier, *, branch="main", sha=HEAD, result="success"):
    return {"id": identifier, "path": f".github/workflows/{name}.yml", "event": "push",
            "head_sha": sha, "head_branch": branch, "created_at": "2026-01-01T12:00:00Z",
            "status": "completed" if result else "in_progress", "conclusion": result}


class ActionsTests(unittest.TestCase):
    def report(self, runs, *responses, sha=None, **options):
        output = StringIO()
        with patch.object(towr_ci, "read", side_effect=[{"workflow_runs": runs}, *responses]) as read:
            with redirect_stdout(output):
                code = towr_ci.report(HEAD, "main", sha, **options)
        return code, output.getvalue(), read.call_args_list

    def test_latest_push_does_not_inherit_older_or_foreign_success(self):
        runs = [workflow("regression", 1, sha=OLDER), workflow("quality", 2),
                workflow("regression", 3, branch="other")]
        code, output, _ = self.report(runs)
        self.assertEqual(code, 2)
        self.assertIn("regression.yml: no run", output)
        self.assertEqual(self.report([*runs, workflow("regression", 4)])[0], 0)
        code, output, calls = self.report(runs, sha=OLDER)
        self.assertEqual(code, 2)
        self.assertIn("Local HEAD differs", output)
        self.assertIn(f"head_sha={OLDER}", calls[0].args[0])

    def test_incomplete_or_cancelled_run_cannot_pass(self):
        for result in (None, "cancelled", "skipped"):
            with self.subTest(result=result):
                runs = [workflow("quality", 1), workflow("regression", 2, result=result)]
                self.assertEqual(self.report(runs, {"jobs": []})[0], 2)
        self.assertEqual(self.report([])[0], 2)

    def test_job_api_error_retains_failure_and_reports_other_workflow(self):
        runs = [workflow("quality", 1, result="failure"), workflow("regression", 2)]
        code, output, _ = self.report(runs, TimeoutError())
        self.assertEqual(code, 1)
        self.assertIn("Job details unavailable", output)
        self.assertIn("regression.yml: success", output)

    def test_failed_shard_uses_only_its_own_check_annotation(self):
        runs = [workflow("regression", 1), workflow("regression", 2, result="failure")]
        jobs = {"jobs": [{"id": 4, "name": "unit-1", "conclusion": "success"},
                         {"id": 5, "name": "integration-2", "conclusion": "failure",
                          "steps": [{"name": "Run tests", "conclusion": "failure"}],
                          "check_run_url": towr_ci.API + "/check-runs/6"}]}
        notes = [{"annotation_level": "failure", "message": "integration.test_example.Case.test_dice"}]
        code, output, calls = self.report(runs, jobs, notes)
        self.assertEqual(code, 1)
        self.assertIn("integration-2", output)
        self.assertNotIn("unit-1", output)
        self.assertIn("Case.test_dice", output)
        self.assertIn("/runs/2/jobs?filter=latest", calls[1].args[0])
        self.assertIn("/check-runs/6/annotations", calls[2].args[0])

    def test_summary_and_targeted_diagnostics_keep_all_failures_without_unrelated_requests(self):
        runs = [workflow("quality", 1), workflow("regression", 2, result=None)]
        jobs = {"jobs": [dict(id=i, name=f"unit-{i}", conclusion="failure",
                              check_run_url=towr_ci.API + f"/check-runs/{i}") for i in (3, 4)]}
        code, output, calls = self.report(runs, jobs, summary=True)
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 2)
        self.assertIn("unit-3", output)
        self.assertIn("unit-4", output)
        code, output, calls = self.report(runs, jobs, [{"annotation_level": "failure", "message": "example"}],
                                          job_name="unit-4")
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 3)
        self.assertIn("/check-runs/4/annotations", calls[-1].args[0])
        self.assertIn("example", output)
        self.assertIn("unit-3", output)

    def test_repeated_matcher_annotations_keep_location_and_distinct_failures(self):
        notes = [dict(annotation_level="failure", path="src/example.py", start_line=118,
                      message="missing rider")] * 10
        notes.append(dict(notes[0], start_line=122))
        notes.append(dict(annotation_level="failure", message="unit.test_mount.Case.test_other"))
        with patch.object(towr_ci, "read", return_value=notes), redirect_stdout(StringIO()) as output:
            towr_ci.diagnostic(dict(check_run_url=towr_ci.API + "/check-runs/6"))
        self.assertEqual(output.getvalue().splitlines(), [
            "[10x] src/example.py:118: missing rider", "src/example.py:122: missing rider",
            "unit.test_mount.Case.test_other"])

    def test_no_detailed_annotation_and_no_access_to_logs_still_reports_failure(self):
        runs = [workflow("quality", 1, result="failure")]
        jobs = {"jobs": [{"id": 5, "name": "quality", "conclusion": "failure"}]}
        with patch.dict("os.environ", TOWR_ACTIONS_TOKEN=""):
            code, output, calls = self.report(runs, jobs)
            self.assertEqual(len(calls), 2)
            self.assertIn("TOWR_ACTIONS_TOKEN", output)
            self.assertEqual(code, 1)
        with patch.dict("os.environ", TOWR_ACTIONS_TOKEN="fake"):
            error = HTTPError("url", 403, "Forbidden", {}, None)
            code, output, calls = self.report(runs, jobs, error)
            self.assertEqual(code, 1)
            self.assertIn("unavailable", output)
            self.assertEqual(calls[-1].args[0], "/actions/jobs/5/logs")

    def test_only_get_and_token_does_not_follow_redirect(self):
        with patch.dict("os.environ", TOWR_ACTIONS_TOKEN="fake"), patch.object(towr_ci, "build_opener") as build:
            build.return_value.open.return_value = BytesIO(b"123")
            self.assertEqual(towr_ci.read("/actions/jobs/42/logs", log=True), "123")
            request = build.return_value.open.call_args.args[0]
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer fake")
            redirect = towr_ci.HttpsRedirect()
            target = redirect.redirect_request(request, None, 302, "", {}, "https://example.org/archive")
            self.assertFalse(target.has_header("Authorization"))
            with self.assertRaises(ValueError):
                redirect.redirect_request(request, None, 302, "", {}, "http://example.org/archive")

    def test_excerpts_preserve_failure_and_limit_noise(self):
        log = "unrelated\n" * 1000 + "FAIL: test_dice\n" + "frame\n" * 500 + "AssertionError: 1 != 2\n"
        excerpt = towr_ci.failure_excerpt(log)
        self.assertIn("test_dice", excerpt)
        self.assertIn("AssertionError: 1 != 2", excerpt)
        self.assertNotIn("unrelated", excerpt)
        self.assertLess(len(excerpt), 1000)


class RegressionTests(unittest.TestCase):
    def test_partition_covers_every_case_once_and_keeps_module_fixtures_together(self):
        groups = []
        for family in ("unit", "integration"):
            for number in range(12):
                case = type("Example", (unittest.TestCase,), {"__module__": f"{family}.test_{number}",
                            "test_first": lambda self: None, "test_second": lambda self: None})
                groups.append(unittest.TestLoader().loadTestsFromTestCase(case))
        suite = unittest.TestSuite(groups)
        shards = run_regression.partition(suite)
        self.assertEqual(len(shards), 8)
        locations = {}
        for name, shard in shards.items():
            self.assertGreater(shard.countTestCases(), 0)
            for test in run_regression.cases(shard):
                module = test.__class__.__module__
                self.assertEqual(locations.setdefault(module, name), name)
        self.assertCountEqual([test.id() for test in run_regression.cases(suite)],
                              [test.id() for shard in shards.values() for test in run_regression.cases(shard)])
        with self.assertRaises(ValueError):
            run_regression.partition(unittest.TestSuite([unittest.FunctionTestCase(lambda: None)]))

    def test_distinct_methods_reported_before_tracebacks_and_all_subtests_logged(self):
        class Cases(unittest.TestCase):
            def test_many(self):
                for index in range(12):
                    with self.subTest("mount", index=index):
                        raise ValueError("missing rider")

            def test_other(self):
                self.fail("other failure")

        output = StringIO()
        with patch.dict("os.environ", GITHUB_ACTIONS="true"), redirect_stderr(output), redirect_stdout(output):
            self.assertEqual(run_regression.run(unittest.defaultTestLoader.loadTestsFromTestCase(Cases)), 1)
        annotations = [line for line in output.getvalue().splitlines() if line.startswith("::error::")]
        self.assertEqual(len(annotations), 2)
        self.assertTrue(any("Cases.test_other" in line for line in annotations))
        self.assertTrue(any("Cases.test_many" in line for line in annotations))
        self.assertLess(output.getvalue().rindex("::error::"), output.getvalue().index("FAIL: test_other"))
        self.assertEqual(output.getvalue().count("ERROR: test_many"), 12)

    def test_failure_is_reported_as_one_escaped_annotation_and_nonzero_exit(self):
        def fail():
            raise AssertionError("100%\n::warning::second command")

        output = StringIO()
        with patch.dict("os.environ", GITHUB_ACTIONS="true"), redirect_stderr(StringIO()), redirect_stdout(output):
            self.assertEqual(run_regression.run(unittest.TestSuite([unittest.FunctionTestCase(fail)])), 1)
            self.assertEqual(run_regression.run(unittest.TestSuite([unittest.FunctionTestCase(lambda: None)])), 0)
        self.assertEqual(len(output.getvalue().splitlines()), 1)
        self.assertIn("100%25%0A::warning::", output.getvalue())
