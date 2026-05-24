"""Rewrite Joplin attachment references to absolute file:// URLs.

Joplin's markdown export references images and other binaries via paths
relative to the note's location, hopping up `..` to the export root's
`_resources/` folder. For example, a note at

    export_root/GDC/Teams/Rotowire/Team/foo.md

might contain:

    ![img.png](../../../../_resources/abc.png)

UpNote's x-callback-url has no attachment-upload endpoint, so we rewrite
these references to absolute file:// URLs. If UpNote renders them, great;
if not, the user has the original filenames and can manually re-paste.

We also collect the list of referenced attachments per note so a fallback
report can be emitted at the end of a run.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote


_ATTACHMENT_RE = re.compile(
    r"(?P<prefix>!?\[[^\]]*\])\((?P<path>(?:\.{1,2}/)+_resources/[^)\s]+)\)",
)


@dataclass(frozen=True)
class RewriteResult:
    body: str
    referenced_files: tuple[Path, ...]


def rewrite(body: str, note_path: Path, resources_dir: Path) -> RewriteResult:
    """Rewrite every `../_resources/X` reference in `body` to a file:// URL.

    Args:
        body: the markdown body of the note (frontmatter already stripped).
        note_path: absolute path to the .md file on disk; used to anchor
            relative references when verifying they resolve to existing files.
        resources_dir: absolute path to the export's `_resources/` folder.

    Returns:
        RewriteResult with the rewritten body and a tuple of absolute Paths
        to the referenced attachment files (whether or not they exist on disk).
    """
    referenced: list[Path] = []

    def _replace(match: re.Match[str]) -> str:
        rel = match.group("path")
        resolved = (note_path.parent / rel).resolve()
        referenced.append(resolved)
        url = _file_url(resolved)
        return f"{match.group('prefix')}({url})"

    rewritten = _ATTACHMENT_RE.sub(_replace, body)
    return RewriteResult(body=rewritten, referenced_files=tuple(referenced))


def _file_url(path: Path) -> str:
    """Build a file:// URL with proper percent-encoding of path segments.

    We don't use pathlib's as_uri() because it doesn't quote spaces in the
    way some renderers expect.
    """
    encoded = "/".join(quote(part, safe="") for part in path.parts if part not in ("/",))
    return f"file:///{encoded}"
