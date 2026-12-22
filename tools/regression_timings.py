"""Plan whole unittest modules once per run. Historical times only affect placement."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median


SHARDS = {"unit": 2, "integration": 6}
GROUPS = tuple(f"{family}-{number}" for family, count in SHARDS.items()
               for number in range(1, count + 1))


def read_timings(directory: Path) -> dict[str, float]:
    """Discard a corrupt cache. Absent modules can be new, skipped or unmeasured."""
    result = {}
    try:
        for group in GROUPS:
            file = directory / f"{group}.json"
            if not file.exists():
                continue
            seconds = json.loads(file.read_text(encoding="utf-8"))
            family = group.split("-")[0]
            if not isinstance(seconds, dict) or any(
                not module.startswith(family + ".") or module in result
                or type(value) not in (int, float) or not 1e-12 <= value <= 86400
                for module, value in seconds.items()
            ):
                raise ValueError(f"Invalid timings for {group}")
            result.update(seconds)
    except (OSError, ValueError, RecursionError):
        print("Ignoring invalid regression timings. Using discovery order.")
        return {}
    return result


def assignments(counts: Counter[str], seconds: dict[str, float]) -> dict[str, str]:
    """Place long modules first. Estimate unseen modules by family seconds per test."""
    result = {}
    for family in SHARDS:
        modules = [module for module in counts if module.startswith(family + ".")]
        groups = [group for group in GROUPS if group.startswith(family + "-")]
        samples = [seconds[m] / counts[m] for m in modules if m in seconds]
        if not samples:
            for index, module in enumerate(modules):
                result[module] = groups[index % len(groups)]
            continue
        per_case = median(samples)
        weights = {m: seconds.get(m, counts[m] * per_case) for m in modules}
        loads = dict.fromkeys(groups, 0.0)
        for module in sorted(modules, key=weights.get, reverse=True):
            group = min(groups, key=loads.get)
            result[module] = group
            loads[group] += weights[module]
    return result


def module_plan(tests, *, timings: Path | None = None, save_plan: Path | None = None,
                plan: Path | None = None) -> dict[str, str]:
    counts = Counter(test.__class__.__module__ for test in tests)
    for module in counts:
        if module.partition(".")[0] not in SHARDS or "." not in module:
            raise ValueError(f"Unassigned test module {module}")
    signature = hashlib.sha256(json.dumps(sorted(test.id() for test in tests)).encode()).hexdigest()
    if plan is not None:
        # Never silently recalculate on just one runner: it could skip a module.
        data = json.loads(plan.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("discovery") != signature:
            raise ValueError("Test discovery differs from the shared regression plan")
        mapping = data.get("modules")
        if not isinstance(mapping, dict) or mapping.keys() != counts.keys() or any(
            group not in GROUPS or group.partition("-")[0] != module.partition(".")[0]
            for module, group in mapping.items()
        ):
            raise ValueError("Invalid module assignment in the shared regression plan")
        return mapping

    seconds = read_timings(timings) if timings is not None else {}
    if timings is not None:
        print(f"Historical times for {len(counts.keys() & seconds.keys())}/{len(counts)} modules")
    mapping = assignments(counts, seconds)
    if save_plan is not None:
        save_plan.write_text(json.dumps({"discovery": signature, "modules": mapping}, indent=2)
                             + "\n", encoding="utf-8")
    return mapping
