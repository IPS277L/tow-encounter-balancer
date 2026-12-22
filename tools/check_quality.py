"""Fast syntax and import-boundary checks; never import or execute project code."""
from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
import sys


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_DEPENDENCIES = {
    "domain": frozenset(("engine", "controllers", "simulation", "balance", "application", "adapters", "cli")),
    "rules": frozenset(("engine", "controllers", "simulation", "balance", "application", "adapters", "cli")),
    "engine": frozenset(("simulation", "balance", "application", "adapters", "cli")),
}


@dataclass(frozen=True, slots=True)
class QualityIssue:
    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def python_files(root: Path) -> tuple[Path, ...]:
    return tuple(sorted(path for directory in ("src", "tests", "tools")
                        for path in (root / directory).rglob("*.py") if path.is_file()))


def imported_modules(node: ast.AST, package: tuple[str, ...]) -> tuple[str, ...]:
    """Resolve syntactic imports, including relative and from-package imports."""
    if isinstance(node, ast.Import):
        return tuple(alias.name for alias in node.names)
    if not isinstance(node, ast.ImportFrom):
        return ()
    prefix = package[:len(package) - node.level + 1] if node.level else ()
    base = (*prefix, *(node.module.split(".") if node.module else ()))
    modules = (".".join(base),) if base else ()
    return modules + tuple(".".join((*base, alias.name)) for alias in node.names if alias.name != "*")


def check_python_file(path: Path, root: Path) -> tuple[QualityIssue, ...]:
    relative = path.relative_to(root)
    label = relative.as_posix()
    try:
        source = path.read_text(encoding="utf-8-sig")
        compile(source, str(path), "exec", dont_inherit=True)
        tree = ast.parse(source, filename=str(path))
    except (SyntaxError, UnicodeError) as error:
        return (QualityIssue(label, getattr(error, "lineno", None) or 1,
                             "Python syntax: " + (error.msg if isinstance(error, SyntaxError) else str(error))),)
    parts = relative.parts
    if len(parts) < 4 or parts[:2] != ("src", "towr"):
        return ()
    layer = parts[2]
    forbidden = FORBIDDEN_DEPENDENCIES.get(layer, frozenset())
    package = tuple(relative.with_suffix("").parts[1:-1])
    issues = []
    for node in ast.walk(tree):
        for module in imported_modules(node, package):
            target = module.split(".")
            if len(target) > 1 and target[0] == "towr" and target[1] in forbidden:
                issue = QualityIssue(label, node.lineno, f"{layer} must not import {module}")
                # `from towr.adapters import x` exposes the same forbidden
                # edge twice while retaining one useful diagnostic per node.
                if not any(previous.line == issue.line for previous in issues):
                    issues.append(issue)
    return tuple(issues)


def check_javascript(root: Path) -> tuple[QualityIssue, ...]:
    """Ask Node to parse packaged source files; no browser code is executed."""
    node = shutil.which("node")
    if node is None:
        return (QualityIssue("tools/check_quality.py", 1, "JavaScript check requires Node.js on PATH"),)
    issues = []
    for path in sorted((root / "src/towr/adapters/ui_assets").glob("*.js")):
        result = subprocess.run((node, "--check", str(path)), capture_output=True, text=True)
        if result.returncode:
            details = (result.stderr or result.stdout).strip()
            issues.append(QualityIssue(path.relative_to(root).as_posix(), 1, "JavaScript syntax: " + details))
    return tuple(issues)


def check_repository(root: Path, *, javascript: bool = False) -> tuple[int, tuple[QualityIssue, ...]]:
    root = root.resolve()
    files = python_files(root)
    issues = tuple(issue for path in files for issue in check_python_file(path, root))
    if javascript:
        issues += check_javascript(root)
    return len(files), issues


def annotate_error(message: str) -> None:
    """Expose a short diagnostic through the public Actions annotations API."""
    if os.getenv("GITHUB_ACTIONS") == "true":
        escaped = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print(f"::error::{escaped}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=REPOSITORY_ROOT,
                        help="Repository root; defaults to the script's repository, independent of cwd")
    parser.add_argument("--javascript", action="store_true", help="Also parse packaged JavaScript with Node.js")
    args = parser.parse_args(argv)
    count, issues = check_repository(args.root, javascript=args.javascript)
    for issue in issues:
        print(issue, file=sys.stderr)
        annotate_error(str(issue)[:1500])
    if issues:
        print(f"Quality checks failed: {len(issues)} issue(s) in {count} Python files", file=sys.stderr)
        return 1
    suffix = "; JavaScript syntax checked" if args.javascript else ""
    print(f"Quality checks passed: {count} Python files; import boundaries checked{suffix}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
