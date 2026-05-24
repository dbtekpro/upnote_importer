"""Tests for src/frontmatter.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import frontmatter  # noqa: E402


class StripsJoplinFrontmatter(unittest.TestCase):
    def test_extracts_title_and_strips_block(self) -> None:
        raw = (
            "---\n"
            "title: Deep stacking\n"
            "updated: 2026-05-22 14:12:54Z\n"
            "created: 2026-05-22 14:12:48Z\n"
            "latitude: 25.75494630\n"
            "longitude: -80.32733240\n"
            "altitude: 0.0000\n"
            "---\n"
            "\n"
            "Deep stacking\n"
            "\n"
            "&nbsp;\n"
        )
        parsed = frontmatter.parse(raw)
        self.assertEqual(parsed.title, "Deep stacking")
        self.assertEqual(parsed.body, "Deep stacking\n\n&nbsp;\n")

    def test_no_frontmatter_returns_raw_body(self) -> None:
        raw = "no frontmatter here\nsecond line\n"
        parsed = frontmatter.parse(raw)
        self.assertIsNone(parsed.title)
        self.assertEqual(parsed.body, raw)

    def test_quoted_title_unquoted(self) -> None:
        raw = (
            "---\n"
            'title: "A: quoted title"\n'
            "---\n"
            "body\n"
        )
        parsed = frontmatter.parse(raw)
        self.assertEqual(parsed.title, "A: quoted title")
        self.assertEqual(parsed.body, "body\n")

    def test_missing_title_field(self) -> None:
        raw = (
            "---\n"
            "created: 2026-05-22 14:12:48Z\n"
            "---\n"
            "body only\n"
        )
        parsed = frontmatter.parse(raw)
        self.assertIsNone(parsed.title)
        self.assertEqual(parsed.body, "body only\n")

    def test_crlf_line_endings(self) -> None:
        raw = "---\r\ntitle: CRLF\r\n---\r\nbody\r\n"
        parsed = frontmatter.parse(raw)
        self.assertEqual(parsed.title, "CRLF")
        self.assertEqual(parsed.body, "body\r\n")


if __name__ == "__main__":
    unittest.main()
