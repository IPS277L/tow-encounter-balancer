"""Repository checks catch real syntax/layer violations without executing code."""
from unittest import TestCase
from unittest.mock import patch

from tests.support.workspace_temp import workspace_temp_directory
from tools.check_quality import check_javascript, check_python_file, check_repository


class QualityCheckTests(TestCase):
    def check_source(self, source, relative="src/towr/domain/example.py"):
        with workspace_temp_directory("quality-source-") as root:
            path = root / relative
            path.parent.mkdir(parents=True)
            path.write_text(source, encoding="utf-8")
            return check_python_file(path, root)

    def test_compile_refuses_return_outside_function_without_importing_project_code(self):
        issues = self.check_source("return 1\n")
        self.assertEqual(len(issues), 1)
        self.assertIn("Python syntax", issues[0].message)
        self.assertEqual(issues[0].line, 1)
        self.assertFalse(self.check_source("raise RuntimeError('must never execute')\n"))

    def test_absolute_relative_and_type_only_outer_dependencies_are_refused(self):
        sources = ("import towr.adapters.local_ui\n", "from ..adapters import local_ui\n",
                   "from towr import adapters\n", "from typing import TYPE_CHECKING\n"
                   "if TYPE_CHECKING:\n    from towr.engine.events import BattleEvent\n")
        for source in sources:
            with self.subTest(source=source):
                issues = self.check_source(source)
                self.assertEqual(len(issues), 1)
                self.assertIn("domain must not import towr.", issues[0].message)

    def test_engine_cannot_depend_on_simulation_but_rules_can_use_domain(self):
        self.assertTrue(self.check_source("from towr.simulation import pc_melee_models\n",
                                          "src/towr/engine/example.py"))
        self.assertFalse(self.check_source("from ..domain import test_models\n",
                                           "src/towr/rules/example.py"))

    def test_checks_cover_source_tests_and_tools_without_writing_bytecode(self):
        with workspace_temp_directory("quality-files-") as root:
            for relative in ("src/towr/domain/example.py", "tests/test_example.py", "tools/example.py"):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("answer = 42\n", encoding="utf-8")
            count, issues = check_repository(root)
            self.assertEqual(count, 3)
            self.assertEqual(issues, ())
            self.assertFalse(list(root.rglob("__pycache__")))

    def test_requested_javascript_check_does_not_silently_skip_missing_node(self):
        with workspace_temp_directory("quality-node-") as root, patch("tools.check_quality.shutil.which", return_value=None):
            issues = check_javascript(root)
        self.assertEqual(len(issues), 1)
        self.assertIn("requires Node.js", issues[0].message)
