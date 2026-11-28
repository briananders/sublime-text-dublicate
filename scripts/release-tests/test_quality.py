"""Test the source/documentation gate independently of GitHub and publisher credentials."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "check-source.py"
spec = importlib.util.spec_from_file_location("source_quality", SCRIPT)
quality = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quality)


class SourceQualityTests(unittest.TestCase):
    """Keep comments and documentation requirements executable rather than advisory."""

    def test_missing_function_comments_are_rejected(self):
        """Reject uncommented declarations in each supported production language."""
        for filename, source in [("core.py", "def normalize(value):\n    return value\n"), ("core.ts", "export function normalize(value: number): number { return value; }"), ("core.swift", "public func normalize(_ value: Int) -> Int { value }")]:
            with self.subTest(filename=filename):
                self.assertEqual(len(quality.function_issues(Path(filename), source)), 1)

    def test_descriptive_comments_and_docstrings_are_accepted(self):
        """Recognize standard comments including actor-annotated native functions."""
        for filename, source in [("core.py", 'def normalize(value):\n    """Validate a measurement before returning its canonical value."""\n    return value\n'), ("core.ts", "/** Validate the measurement before formatting. */\nexport function normalize(value: number): number { return value; }"), ("core.swift", "/// Bound measurements before conversion.\n@MainActor\npublic func normalize(_ value: Int) -> Int { value }")]:
            with self.subTest(filename=filename):
                self.assertEqual(quality.function_issues(Path(filename), source), [])

    def test_nested_python_helpers_need_their_own_contract(self):
        """An outer function comment cannot hide an undocumented inner helper."""
        source = 'def outer():\n    """Perform a measured conversion."""\n    def hidden():\n        return 1\n    return hidden()\n'
        self.assertEqual(len(quality.function_issues(Path("core.py"), source)), 1)

    def test_documentation_changes_follow_source_changes(self):
        """A functional change must include both maintained project documents."""
        self.assertTrue(quality.continuity_issues(["src/core.ts"]))
        self.assertTrue(quality.continuity_issues(["src/core.ts", "README.md"]))
        self.assertEqual(quality.continuity_issues(["src/core.ts", "README.md", "MEMORY.md"]), [])
        self.assertEqual(quality.continuity_issues(["VERSION", "README.md"]), [])

    def test_discovery_ignores_generated_and_dependency_code(self):
        """Do not lint installed dependencies, generated bundles or temporary build output."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for filename in ["src/core.ts", "node_modules/example/index.js", ".build/generated.swift", "dist/core.js", "scripts/check-source.py"]:
                target = root / filename
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("fixture")
            self.assertEqual([str(path.relative_to(root)) for path in quality.source_paths(root)], ["scripts/check-source.py", "src/core.ts"])


if __name__ == "__main__":
    unittest.main()
