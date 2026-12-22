"""Run one deterministic slice of the project's unittest discovery on GitHub Actions."""
import argparse
from pathlib import Path
import unittest

from tools.check_quality import annotate_error


ROOT = Path(__file__).resolve().parents[1]
SHARDS = {"unit": 2, "integration": 6}


def cases(suite):
    for entry in suite:
        if isinstance(entry, unittest.TestSuite):
            yield from cases(entry)
        else:
            yield entry


def partition(suite):
    """Keep module fixtures together and preserve discovery order within a shard."""
    groups = {f"{family}-{index}": unittest.TestSuite()
              for family, count in SHARDS.items() for index in range(1, count + 1)}
    next_module = dict.fromkeys(SHARDS, 0)
    assigned = {}
    for test in cases(suite):
        module = test.__class__.__module__
        family = module.split(".", 1)[0]
        if family not in SHARDS:
            raise ValueError(f"Unassigned test {test.id()}")
        if module not in assigned:
            number = next_module[family] % SHARDS[family] + 1
            assigned[module] = groups[f"{family}-{number}"]
            next_module[family] += 1
        assigned[module].addTest(test)
    return groups


def run(suite):
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    for test, detail in result.failures + result.errors:
        annotate_error(f"{test.id()}\n{detail.strip()[-1200:]}")
    for test in result.unexpectedSuccesses:
        annotate_error(f"{test.id()} unexpectedly succeeded")
    return int(not result.wasSuccessful())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shard", help="e.g. integration-2, or list for discovery only")
    args = parser.parse_args()
    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / "tests"))
    if loader.errors:
        for error in loader.errors:
            print(error)
            annotate_error(error[-1200:])
        return 1
    groups = partition(suite)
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
    return run(groups[args.shard])


if __name__ == "__main__":
    raise SystemExit(main())
