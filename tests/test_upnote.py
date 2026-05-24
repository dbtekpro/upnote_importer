"""Tests for src/upnote.py (URL construction and dry-run dispatch)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import upnote  # noqa: E402


class BuildsNoteUrl(unittest.TestCase):
    def test_basic(self) -> None:
        payload = upnote.NotePayload(
            title="Hello world",
            body="body text",
            notebook_path="Test Notebook/Sub",
        )
        url = upnote.build_note_url(payload)
        self.assertTrue(url.startswith("upnote://x-callback-url/note/new?"))
        self.assertIn("title=Hello%20world", url)
        self.assertIn("text=body%20text", url)
        self.assertIn("notebook=Test%20Notebook%2FSub", url)
        self.assertIn("markdown=true", url)

    def test_special_chars_in_body(self) -> None:
        payload = upnote.NotePayload(
            title="t",
            body="a & b = c?",
            notebook_path="X",
        )
        url = upnote.build_note_url(payload)
        # ampersand and equals must be encoded so they don't break the query string
        self.assertNotIn("a & b = c?", url)
        self.assertIn("text=a%20%26%20b%20%3D%20c%3F", url)


class FireDryRun(unittest.TestCase):
    def test_dry_run_does_not_invoke_open(self) -> None:
        payload = upnote.NotePayload(title="t", body="b", notebook_path="N")
        url = upnote.build_note_url(payload)
        result = upnote.fire(url, dry_run=True)
        self.assertTrue(result.ok)
        self.assertIsNone(result.error)
        self.assertGreater(result.url_len, 0)

    def test_oversize_url_rejected(self) -> None:
        huge_body = "x" * (upnote.MAX_URL_BYTES + 100)
        payload = upnote.NotePayload(title="t", body=huge_body, notebook_path="N")
        url = upnote.build_note_url(payload)
        result = upnote.fire(url, dry_run=True)
        self.assertFalse(result.ok)
        self.assertIn("exceeds", result.error or "")


if __name__ == "__main__":
    unittest.main()
