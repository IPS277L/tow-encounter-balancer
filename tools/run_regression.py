"""Run one deterministic slice of the project's unittest discovery on GitHub Actions."""
import argparse
from collections import Counter
import json
from pathlib import Path
import unittest

from tools.check_quality import annotate_error
from tools.regression_timings import GROUPS, module_plan


ROOT = Path(__file__).resolve().parents[1]


def cases(suite):
    for entry in suite:
        if isinstance(entry, unittest.TestSuite):
            yield from cases(entry)
        else:
            yield entry


def partition(suite, *, timings=None, save_plan=None, plan=None):
    """Keep module fixtures together and preserve discovery order within a shard."""
    tests = tuple(cases(suite))
    assigned = module_plan(tests, timings=timings, save_plan=save_plan, plan=plan)
    groups = {name: unittest.TestSuite() for name in GROUPS}
    for test in tests:
        groups[assigned[test.__class__.__module__]].addTest(test)
    return groups


class RegressionResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.module_seconds = Counter()

    def addDuration(self, test, elapsed):
        super().addDuration(test, elapsed)
        if elapsed > 0:
            self.module_seconds[test.__class__.__module__] += elapsed

    def printErrors(self):
        # The Actions Python matcher may use up the annotations on the first
        # repeated traceback. Emit one example per test method before those.
        examples = {}
        for test, detail in self.failures + self.errors:
            name = test.id()
            examples.setdefault(name.partition(" ")[0], (name, detail))
        for name, detail in examples.values():
            annotate_error(f"{name[:300]}\n{detail.strip()[-950:]}")
        for test in self.unexpectedSuccesses:
            annotate_error(f"{test.id()} unexpectedly succeeded")
        super().printErrors()


def run(suite, *, record=None):
    result = unittest.TextTestRunner(verbosity=2, resultclass=RegressionResult).run(suite)
    if record is not None:
        record.write_text(json.dumps(result.module_seconds, indent=2, sort_keys=True) + "\n",
                          encoding="utf-8")
        for module, seconds in result.module_seconds.most_common(5):
            print(f"{module}: {seconds:.3f}s")
    return int(not result.wasSuccessful())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shard", help="e.g. integration-2, or list for discovery only")
    parser.add_argument("--timings", type=Path, help="directory with previous shard JSON timings")
    parser.add_argument("--save-plan", type=Path, help="write shared module assignments during list")
    parser.add_argument("--plan", type=Path, help="use the shared assignments for this discovery")
    parser.add_argument("--record", type=Path, help="write module times after running the shard")
    args = parser.parse_args()
    if args.plan and (args.timings or args.save_plan):
        parser.error("--plan cannot be used with --timings or --save-plan")
    if args.shard != "list" and (args.timings or args.save_plan):
        parser.error("Plan timings once with list, then run each shard with --plan")
    if args.shard == "list" and args.record:
        parser.error("--record requires a test shard")
    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / "tests"))
    if loader.errors:
        for error in loader.errors:
            print(error)
            annotate_error(error[-1200:])
        return 1
    groups = partition(suite, timings=args.timings, save_plan=args.save_plan, plan=args.plan)
    for name, group in groups.items():
        count = group.countTestCases()
        if not count:
            parser.error(f"Empty shard {name}")
        if args.shard in ("list", name):
            print(f"{name}: {count} tests", flush=True)
    if args.shard == "list":
        return 0
    if args.shard not in groups:
        parser.error(f"Unknown shard {args.shard}")
    return run(groups[args.shard], record=args.record)


if __name__ == "__main__":
    raise SystemExit(main())
