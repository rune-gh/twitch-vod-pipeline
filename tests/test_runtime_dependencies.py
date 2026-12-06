"""The installed Python pipeline requires only the standard library."""

import ast
import sys
import tomllib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


class RuntimeDependencyTests(unittest.TestCase):
    def test_distribution_declares_no_python_runtime_dependencies(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(project["project"].get("dependencies", []), [])
        self.assertNotIn("dependencies", project["project"].get("dynamic", []))

    def test_runtime_imports_are_standard_library_or_local(self):
        allowed = sys.stdlib_module_names | {"vodpipe"}
        external = []
        for source in sorted((ROOT / "vodpipe").rglob("*.py")):
            tree = ast.parse(source.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    names = [node.module]
                else:
                    continue
                external.extend(
                    f"{source.relative_to(ROOT)}:{node.lineno}: {name}"
                    for name in names if name.partition(".")[0] not in allowed
                )
        self.assertEqual(external, [])
