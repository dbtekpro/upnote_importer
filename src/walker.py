"""Walk a Joplin export and yield notes with their notebook paths.

For each `.md` file in the export, we emit a NoteRecord containing:
  - the absolute path to the file
  - the notebook path (relative to the export root, slash-separated) where
    the note should land in UpNote

The notebook path is exactly the directory chain from the export root
down to the note's parent folder. UpNote's `note/new?notebook=A/B/C`
endpoint then auto-creates the chain on first use.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator


SKIP_DIRS = frozenset({"_resources"})
SKIP_FILES = frozenset({".DS_Store"})


@dataclass(frozen=True)
class NoteRecord:
    file_path: Path
    notebook_path: str  # e.g. "Test Notebook/Stacked 2/Stacked 3"


def walk(export_root: Path, only: str | None = None) -> Iterator[NoteRecord]:
    """Yield NoteRecords for every .md file under export_root.

    Args:
        export_root: the root of the Joplin export folder.
        only: optional top-level notebook name to restrict the walk to
              (e.g. "Test Notebook"). Case-sensitive, exact match.
    """
    root = export_root.resolve()

    for current_dir, dirnames, filenames in os.walk(root):
        # Prune unwanted subdirectories in-place so os.walk doesn't descend into them.
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        dirnames.sort()

        current_path = Path(current_dir)
        rel = current_path.relative_to(root)

        if rel == Path("."):
            if only is not None:
                dirnames[:] = [d for d in dirnames if d == only]
            continue  # the export root itself holds no notes

        notebook_path = rel.as_posix()

        for filename in sorted(filenames):
            if filename in SKIP_FILES or filename.startswith("."):
                continue
            if not filename.lower().endswith(".md"):
                continue
            yield NoteRecord(
                file_path=current_path / filename,
                notebook_path=notebook_path,
            )
