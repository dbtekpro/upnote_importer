"""Tests for src/walker.py."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import walker  # noqa: E402


class WalksExport(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()

        # Build a fixture mirroring the user's Test Notebook hierarchy.
        (self.root / "Test Notebook" / "Test stacked").mkdir(parents=True)
        (self.root / "Test Notebook" / "Stacked 2" / "Stacked 3").mkdir(parents=True)
        (self.root / "_resources").mkdir()
        (self.root / "Other Notebook").mkdir()

        (self.root / "Test Notebook" / "Test stacked" / "Note 1.md").write_text("n1")
        (self.root / "Test Notebook" / "Test stacked" / "Note 2.md").write_text("n2")
        (self.root / "Test Notebook" / "Stacked 2" / "Wee woo.md").write_text("ww")
        (self.root / "Test Notebook" / "Stacked 2" / "Stacked 3" / "Deep stacking.md").write_text("deep")
        (self.root / "Other Notebook" / "Other.md").write_text("other")
        (self.root / "_resources" / "ignored.png").write_text("not a note")
        (self.root / "Test Notebook" / ".DS_Store").write_text("nope")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _records(self, only: str | None = None) -> list[walker.NoteRecord]:
        return list(walker.walk(self.root, only=only))

    def test_walks_all_notebooks_excluding_resources(self) -> None:
        records = self._records()
        paths = {(r.notebook_path, r.file_path.name) for r in records}
        self.assertIn(("Test Notebook/Test stacked", "Note 1.md"), paths)
        self.assertIn(("Test Notebook/Test stacked", "Note 2.md"), paths)
        self.assertIn(("Test Notebook/Stacked 2", "Wee woo.md"), paths)
        self.assertIn(("Test Notebook/Stacked 2/Stacked 3", "Deep stacking.md"), paths)
        self.assertIn(("Other Notebook", "Other.md"), paths)
        self.assertEqual(len(records), 5)

    def test_only_filters_to_top_level(self) -> None:
        records = self._records(only="Test Notebook")
        names = sorted(r.file_path.name for r in records)
        self.assertEqual(names, ["Deep stacking.md", "Note 1.md", "Note 2.md", "Wee woo.md"])
        for r in records:
            self.assertTrue(r.notebook_path.startswith("Test Notebook"))

    def test_skips_resources_dir(self) -> None:
        records = self._records()
        for r in records:
            self.assertNotIn("_resources", r.notebook_path)

    def test_skips_ds_store_and_dotfiles(self) -> None:
        records = self._records()
        names = [r.file_path.name for r in records]
        self.assertNotIn(".DS_Store", names)

    def test_only_unknown_notebook_returns_nothing(self) -> None:
        records = self._records(only="Does Not Exist")
        self.assertEqual(records, [])


if __name__ == "__main__":
    unittest.main()
