"""Tests for src/attachments.py."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import attachments  # noqa: E402


class RewritesAttachmentPaths(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        (self.root / "_resources").mkdir()
        self.resources = self.root / "_resources"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_rewrites_single_level_relative(self) -> None:
        note_path = self.root / "Notebook" / "note.md"
        note_path.parent.mkdir(parents=True)
        body = "before ![alt](../_resources/abc.png) after"
        result = attachments.rewrite(body, note_path, self.resources)
        self.assertIn("file:///", result.body)
        self.assertIn("abc.png", result.body)
        self.assertNotIn("../_resources/abc.png", result.body)
        self.assertEqual(len(result.referenced_files), 1)
        self.assertTrue(str(result.referenced_files[0]).endswith("abc.png"))

    def test_rewrites_deep_relative(self) -> None:
        note_path = self.root / "A" / "B" / "C" / "D" / "note.md"
        note_path.parent.mkdir(parents=True)
        body = "![x](../../../../_resources/deep.png)"
        result = attachments.rewrite(body, note_path, self.resources)
        self.assertIn("deep.png", result.body)
        self.assertTrue(str(result.referenced_files[0]).endswith("_resources/deep.png"))

    def test_no_attachments_returns_body_unchanged(self) -> None:
        note_path = self.root / "note.md"
        body = "no images here\njust text\n"
        result = attachments.rewrite(body, note_path, self.resources)
        self.assertEqual(result.body, body)
        self.assertEqual(result.referenced_files, ())

    def test_multiple_attachments(self) -> None:
        note_path = self.root / "Notebook" / "note.md"
        note_path.parent.mkdir(parents=True)
        body = (
            "![a](../_resources/one.png)\n"
            "text\n"
            "![b](../_resources/two.jpg)\n"
        )
        result = attachments.rewrite(body, note_path, self.resources)
        self.assertEqual(len(result.referenced_files), 2)
        self.assertIn("one.png", result.body)
        self.assertIn("two.jpg", result.body)

    def test_filenames_with_spaces_are_url_encoded(self) -> None:
        note_path = self.root / "Notebook" / "note.md"
        note_path.parent.mkdir(parents=True)
        body = "![x](../_resources/file%20with%20spaces.png)"
        # Joplin would have already percent-encoded these in the export,
        # but we still want to round-trip cleanly.
        result = attachments.rewrite(body, note_path, self.resources)
        self.assertIn("file%2520with%2520spaces.png", result.body)


if __name__ == "__main__":
    unittest.main()
