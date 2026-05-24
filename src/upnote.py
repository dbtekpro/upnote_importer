"""Build and fire UpNote x-callback-url commands via macOS `open`.

The only endpoint we use is `note/new`, which auto-creates any nested
notebook chain when passed `notebook=A/B/C` (verified empirically against
UpNote — see README for the underlying experiment results).

URL-length pre-flight: macOS hands the URL to UpNote via LaunchServices,
which has historically choked above ~8KB. We measure the encoded URL and
refuse to fire it if oversize; the caller logs and skips.
"""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from urllib.parse import quote


# 60000 is empirically safe on modern macOS via LaunchServices/CFURL.
# The earlier 7800 figure was over-conservative; raising it after observing
# that the first batch run produced 44 false positives in the 8–25KB range.
MAX_URL_BYTES = 60000
NOTE_NEW_PATH = "note/new"


@dataclass(frozen=True)
class NotePayload:
    title: str
    body: str
    notebook_path: str


@dataclass(frozen=True)
class FireResult:
    ok: bool
    url_len: int
    error: str | None = None


def build_note_url(payload: NotePayload) -> str:
    """Build a fully-encoded upnote:// URL for creating a note.

    new_window=false suppresses UpNote's per-callback window popping during
    bulk imports.
    """
    params = {
        "title": payload.title,
        "text": payload.body,
        "notebook": payload.notebook_path,
        "markdown": "true",
        "new_window": "false",
    }
    qs = "&".join(f"{k}={quote(v, safe='')}" for k, v in params.items())
    return f"upnote://x-callback-url/{NOTE_NEW_PATH}?{qs}"


def fire(url: str, *, delay: float = 0.0, dry_run: bool = False) -> FireResult:
    """Fire a URL at UpNote via macOS `open`.

    Returns FireResult with ok=False if the URL exceeds MAX_URL_BYTES or
    if `open` returns a non-zero exit code.
    """
    url_len = len(url.encode("utf-8"))
    if url_len > MAX_URL_BYTES:
        return FireResult(
            ok=False,
            url_len=url_len,
            error=f"url exceeds {MAX_URL_BYTES} bytes ({url_len})",
        )

    if dry_run:
        return FireResult(ok=True, url_len=url_len)

    result = subprocess.run(["open", url], capture_output=True, text=True)
    if delay > 0:
        time.sleep(delay)

    if result.returncode != 0:
        return FireResult(
            ok=False,
            url_len=url_len,
            error=f"open exit={result.returncode} stderr={result.stderr.strip()}",
        )
    return FireResult(ok=True, url_len=url_len)
