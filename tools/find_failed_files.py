#!/usr/bin/env python3
"""Extract source-file paths for every FAILED note across all run logs.

The first batch run's log lines look like:
    ERROR FAIL [Boats Group/Boats Group] Tech Stack study :: url exceeds 7800 ...

That format only includes (notebook_path, displayed_title). The actual .md
filename on disk may differ from the displayed title (the displayed title
comes from the YAML `title:` field). To map back to a file path we have to
walk the export and parse each note's frontmatter.

Usage:
    python3 tools/find_failed_files.py \\
        --export-root "/Users/andrew.simkovsky/Desktop/joplin_export" \\
        --logs-dir logs > /tmp/failed_files.txt

Then feed the list to the importer:
    python3 src/joplin_importer.py "<export-root>" --files /tmp/failed_files.txt --go
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# Reuse the importer's frontmatter parser to identify each file's title.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import frontmatter  # noqa: E402
import walker  # noqa: E402


FAIL_LINE_RE = re.compile(
    r"FAIL(?:-STUB)?\s+\[(?P<notebook>[^\]]+)\]\s+(?P<title>.+?)\s+::\s",
)


def collect_failures(logs_dir: Path) -> list[tuple[str, str]]:
    """Return a list of (notebook_path, title) tuples from every FAIL line."""
    failures: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for log in sorted(logs_dir.glob("run_*.log")):
        for line in log.read_text(encoding="utf-8").splitlines():
            m = FAIL_LINE_RE.search(line)
            if not m:
                continue
            key = (m.group("notebook"), m.group("title"))
            if key not in seen:
                seen.add(key)
                failures.append(key)
    return failures


def index_export(export_root: Path) -> dict[tuple[str, str], Path]:
    """Map (notebook_path, title) → file path by walking + reading frontmatter.

    Title key: frontmatter `title:` if present, else the filename stem.
    Both index keys allow us to match the log's displayed title back to disk.
    """
    index: dict[tuple[str, str], Path] = {}
    for record in walker.walk(export_root):
        try:
            raw = record.file_path.read_text(encoding="utf-8")
        except OSError:
            continue
        parsed = frontmatter.parse(raw)
        candidates = {parsed.title, record.file_path.stem}
        for title in candidates:
            if title:
                index[(record.notebook_path, title)] = record.file_path
    return index


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--export-root", type=Path, required=True)
    p.add_argument(
        "--logs-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "logs",
    )
    args = p.parse_args(argv)

    failures = collect_failures(args.logs_dir)
    if not failures:
        print("# No FAIL entries found in logs.", file=sys.stderr)
        return 1

    index = index_export(args.export_root)
    found = 0
    missing: list[tuple[str, str]] = []

    for key in failures:
        path = index.get(key)
        if path is None:
            missing.append(key)
            continue
        print(path)
        found += 1

    print(f"# Matched {found}/{len(failures)} failures", file=sys.stderr)
    for nb, title in missing:
        print(f"# UNMATCHED: [{nb}] {title}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
