"""Contracts for scripts/sync_production.py, the daily production inventory refresh."""

from __future__ import annotations

import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("sync_production", ROOT / "scripts" / "sync_production.py")
sync = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sync)

INVENTORY = {
    "tracked_files": 10, "python_modules": 2, "python_lines": 1234, "js_files": 3, "ts_files": 4,
    "html_files": 1, "css_files": 1, "test_files": 5, "python_test_files": 4, "python_test_lines": 99,
    "python_test_functions": 7,
}


class ProductionSyncTests(unittest.TestCase):
    def test_replace_block_rewrites_only_the_marked_region(self) -> None:
        text = "before\n<!-- production-sync:x:start -->\nold\n<!-- production-sync:x:end -->\nafter\n"
        result = sync.replace_block(text, "x", "new")
        self.assertEqual(result, "before\n<!-- production-sync:x:start -->\nnew\n<!-- production-sync:x:end -->\nafter\n")

    def test_replace_block_refuses_a_missing_or_doubled_block(self) -> None:
        with self.assertRaises(ValueError):
            sync.replace_block("no markers here", "x", "new")
        doubled = "<!-- production-sync:x:start -->a<!-- production-sync:x:end -->" * 2
        with self.assertRaises(ValueError):
            sync.replace_block(doubled, "x", "new")

    def test_readme_block_carries_the_date_and_formatted_counts(self) -> None:
        block = sync.readme_block(INVENTORY, "2026-12-20")
        self.assertIn("as of 2026-12-20", block)
        self.assertIn("| Python lines in the main application package | 1,234 |", block)
        self.assertIn("| JavaScript / TypeScript files | 7 |", block)

    def test_changelog_entry_goes_above_the_newest_release(self) -> None:
        entry = sync.changelog_entry("2026-12-20", "2026-12-11", 3, INVENTORY, {"tracked_files": 8})
        text = sync.add_changelog_entry("# Changelog\n\nIntro.\n\n## [Unreleased] - 2026-12-11\n", entry)
        self.assertLess(text.index("## [Production sync] - 2026-12-20"), text.index("## [Unreleased]"))
        self.assertIn("3 changes merged since 2026-12-11", text)
        self.assertIn("tracked files 8 to 10", text)

    def test_the_repository_carries_both_marked_blocks_and_a_state_file(self) -> None:
        sync.replace_block((ROOT / "README.md").read_text(encoding="utf-8"), "readme", "x")
        sync.replace_block((ROOT / "docs" / "CODEBASE_MAP.md").read_text(encoding="utf-8"), "map", "x")
        self.assertTrue((ROOT / sync.STATE_PATH).is_file())

    def test_measure_counts_tracked_files_tests_and_test_functions(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            repo = Path(scratch)
            files = {
                "server/src/forge/a.py": "x = 1\ny = 2\n",
                "tests/test_a.py": "def test_one():\n    pass\n\nasync def test_two():\n    pass\n\ndef helper():\n    pass\n",
                "ui/app.spec.ts": "test('x', () => {});\n",
                "ui/app.js": "",
                "ui/page.html": "",
                "untracked.py": "",
            }
            for name, body in files.items():
                (repo / name).parent.mkdir(parents=True, exist_ok=True)
                (repo / name).write_text(body, encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "add", *[n for n in files if n != "untracked.py"]], cwd=repo, check=True)
            counts = sync.measure(repo)
        self.assertEqual(counts["tracked_files"], 5)
        self.assertEqual(counts["python_modules"], 1)
        self.assertEqual(counts["python_lines"], 2)
        self.assertEqual(counts["test_files"], 2)
        self.assertEqual(counts["python_test_functions"], 2)
        self.assertEqual((counts["ts_files"], counts["js_files"], counts["html_files"]), (1, 1, 1))


if __name__ == "__main__":
    unittest.main()
