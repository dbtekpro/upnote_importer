"""Strip YAML frontmatter from Joplin-exported markdown notes.

Joplin emits a fenced YAML block at the top of every exported note:

    ---
    title: My Note
    updated: 2026-05-22 14:12:54Z
    created: 2026-05-22 14:12:48Z
    latitude: 25.75494630
    longitude: -80.32733240
    altitude: 0.0000
    ---

    actual body...

This module returns (title, body) where the frontmatter has been removed
and the title field is extracted (falls back to None if absent).
"""

from __future__ import annotations

import re
from dataclasses import dataclass


_FRONTMATTER_RE = re.compile(
    r"\A---\r?\n(.*?)\r?\n---\r?\n?",
    re.DOTALL,
)


@dataclass(frozen=True)
class ParsedNote:
    title: str | None
    body: str


def parse(raw: str) -> ParsedNote:
    """Return ParsedNote with frontmatter stripped and title extracted.

    If no frontmatter block is present, returns the raw text as body with
    title=None. The body is left-stripped of any leading blank lines that
    sat between the frontmatter and the real content.
    """
    match = _FRONTMATTER_RE.match(raw)
    if not match:
        return ParsedNote(title=None, body=raw)

    block = match.group(1)
    title = _extract_field(block, "title")
    body = raw[match.end():].lstrip("\r\n")
    return ParsedNote(title=title, body=body)


def _extract_field(block: str, field: str) -> str | None:
    """Pull a top-level scalar field out of a YAML-ish block.

    Joplin frontmatter is consistently simple `key: value` pairs without
    nesting, lists, or multiline values — so a regex is sufficient and
    avoids needing PyYAML.
    """
    pattern = re.compile(rf"^{re.escape(field)}\s*:\s*(.*?)\s*$", re.MULTILINE)
    m = pattern.search(block)
    if not m:
        return None
    value = m.group(1).strip()
    if (value.startswith('"') and value.endswith('"')) or (
        value.startswith("'") and value.endswith("'")
    ):
        value = value[1:-1]
    return value or None
