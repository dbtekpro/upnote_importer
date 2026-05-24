#!/usr/bin/env python3
"""Joplin -> UpNote importer.

Walks a Joplin markdown export and imports every note into UpNote,
preserving the notebook/sub-folder hierarchy by passing slash-separated
notebook paths to UpNote's `note/new` x-callback-url endpoint.

Usage:
    python3 src/joplin_importer.py <export_root> --only "Test Notebook"
    python3 src/joplin_importer.py <export_root> --only "Test Notebook" --go

Default is dry-run. Add --go to actually fire callbacks at UpNote.
"""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

# Make sibling modules importable whether we're run as a script or a module.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import attachments  # noqa: E402
import frontmatter  # noqa: E402
import upnote  # noqa: E402
import walker  # noqa: E402


@dataclass
class RunStats:
    planned: int = 0
    sent_ok: int = 0
    failed: int = 0
    oversize_stubbed: int = 0
    notes_with_images: int = 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import a Joplin export into UpNote.")
    parser.add_argument("export_root", type=Path, help="Path to the Joplin export root.")
    parser.add_argument(
        "--only",
        type=str,
        default=None,
        help="Restrict to a single top-level notebook (e.g. 'Test Notebook').",
    )
    parser.add_argument(
        "--files",
        type=Path,
        default=None,
        help=(
            "Path to a newline-delimited list of .md file paths to import. "
            "Overrides full-walk; used for surgical retries."
        ),
    )
    parser.add_argument(
        "--go",
        action="store_true",
        help="Actually fire callbacks at UpNote. Without this flag, runs as a dry-run.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.4,
        help="Seconds to sleep between callbacks (default: 0.4).",
    )
    parser.add_argument(
        "--log-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "logs",
        help="Directory for run logs and image-fallback report.",
    )
    return parser.parse_args(argv)


def setup_logging(log_dir: Path, timestamp: str) -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"run_{timestamp}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    return log_path


def derive_title(record: walker.NoteRecord, frontmatter_title: str | None) -> str:
    if frontmatter_title:
        return frontmatter_title
    return record.file_path.stem


def records_from_file_list(list_path: Path, export_root: Path) -> list[walker.NoteRecord]:
    """Read a newline-delimited list of .md paths and synthesize NoteRecords.

    The notebook_path is derived from each file's location relative to
    export_root (same rule the walker uses), so a retry from --files
    lands notes in exactly the same notebooks as a full walk would.
    """
    root = export_root.resolve()
    records: list[walker.NoteRecord] = []
    for line in list_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        p = Path(line).resolve()
        if not p.is_file():
            logging.warning("skipping missing file from list: %s", p)
            continue
        try:
            rel = p.relative_to(root)
        except ValueError:
            logging.warning("skipping file outside export root: %s", p)
            continue
        notebook_path = rel.parent.as_posix()
        records.append(walker.NoteRecord(file_path=p, notebook_path=notebook_path))
    return records


def safe_filename(name: str) -> str:
    """Return a filesystem-safe version of a note title for oversize cache files."""
    bad = '<>:"/\\|?*\0'
    return "".join("_" if c in bad else c for c in name).strip(" .") or "untitled"


def write_oversize_cache(
    log_dir: Path,
    timestamp: str,
    notebook_path: str,
    title: str,
    body: str,
) -> Path:
    """Stash the full body to disk so it can be linked from the stub note.

    Returns the absolute path to the written file.
    """
    cache_dir = log_dir / f"oversize_{timestamp}" / notebook_path
    cache_dir.mkdir(parents=True, exist_ok=True)
    out = cache_dir / f"{safe_filename(title)}.md"
    out.write_text(body, encoding="utf-8")
    return out.resolve()


def build_stub_body(original_path: Path, cache_path: Path, original_bytes: int) -> str:
    """Body for a stub note that points at the full content saved to disk."""
    from urllib.parse import quote as _quote

    cache_url = "file:///" + "/".join(_quote(p, safe="") for p in cache_path.parts if p != "/")
    return (
        "_Note content was too large for UpNote's x-callback-url "
        f"({original_bytes:,} bytes URL-encoded)._\n"
        "\n"
        "Full content saved locally; open and paste into this note manually:\n"
        "\n"
        f"- Saved copy: [{cache_path.name}]({cache_url})\n"
        f"- Original Joplin file: `{original_path}`\n"
    )


def main(argv: list[str]) -> int:
    args = parse_args(argv)

    if not args.export_root.is_dir():
        print(f"error: export_root not a directory: {args.export_root}", file=sys.stderr)
        return 2

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = setup_logging(args.log_dir, timestamp)
    image_report_path = args.log_dir / f"images_needing_manual_paste_{timestamp}.md"

    resources_dir = (args.export_root / "_resources").resolve()
    mode = "LIVE" if args.go else "DRY-RUN"

    if args.files is not None:
        if not args.files.is_file():
            print(f"error: --files path not a file: {args.files}", file=sys.stderr)
            return 2
        records = records_from_file_list(args.files, args.export_root)
        source = f"file list ({args.files})"
    else:
        records = list(walker.walk(args.export_root, only=args.only))
        source = f"walk only={args.only or '(all)'}"

    logging.info("Joplin -> UpNote importer starting")
    logging.info("Mode: %s", mode)
    logging.info("Export root: %s", args.export_root.resolve())
    logging.info("Source: %s (%d records)", source, len(records))
    logging.info("Delay between callbacks: %.3fs", args.delay)
    logging.info("Log file: %s", log_path)

    stats = RunStats()
    image_records: list[tuple[str, str, list[Path]]] = []  # (notebook, title, files)

    for record in records:
        stats.planned += 1
        try:
            raw = record.file_path.read_text(encoding="utf-8")
        except OSError as e:
            logging.error("READ-FAIL %s :: %s", record.file_path, e)
            stats.failed += 1
            continue

        parsed = frontmatter.parse(raw)
        title = derive_title(record, parsed.title)
        rewrite = attachments.rewrite(parsed.body, record.file_path, resources_dir)

        if rewrite.referenced_files:
            stats.notes_with_images += 1
            image_records.append((record.notebook_path, title, list(rewrite.referenced_files)))

        payload = upnote.NotePayload(
            title=title,
            body=rewrite.body,
            notebook_path=record.notebook_path,
        )
        url = upnote.build_note_url(payload)
        result = upnote.fire(url, delay=args.delay, dry_run=not args.go)

        if result.ok:
            stats.sent_ok += 1
            logging.info(
                "OK   [%s] %s (url_len=%d) file=%s",
                record.notebook_path, title, result.url_len, record.file_path,
            )
            continue

        # Oversize → stub-note fallback. Other errors → just log + count failed.
        if "exceeds" in (result.error or ""):
            if args.go:
                cache_path = write_oversize_cache(
                    args.log_dir, timestamp, record.notebook_path, title, rewrite.body,
                )
            else:
                # In dry-run, project the path we *would* write so the planned
                # stub body is still realistic, but don't touch disk.
                cache_path = (
                    args.log_dir / f"oversize_{timestamp}" / record.notebook_path
                    / f"{safe_filename(title)}.md"
                ).resolve()
            stub_body = build_stub_body(record.file_path, cache_path, result.url_len)
            stub_payload = upnote.NotePayload(
                title=title, body=stub_body, notebook_path=record.notebook_path,
            )
            stub_url = upnote.build_note_url(stub_payload)
            stub_result = upnote.fire(stub_url, delay=args.delay, dry_run=not args.go)
            if stub_result.ok:
                stats.oversize_stubbed += 1
                stats.sent_ok += 1
                logging.warning(
                    "STUB [%s] %s (orig url_len=%d, cache=%s) file=%s",
                    record.notebook_path, title, result.url_len, cache_path, record.file_path,
                )
            else:
                stats.failed += 1
                logging.error(
                    "FAIL-STUB [%s] %s :: %s file=%s",
                    record.notebook_path, title, stub_result.error, record.file_path,
                )
            continue

        stats.failed += 1
        logging.error(
            "FAIL [%s] %s :: %s (url_len=%d) file=%s",
            record.notebook_path, title, result.error, result.url_len, record.file_path,
        )

    write_image_report(image_report_path, image_records, mode)

    logging.info("---")
    logging.info(
        "Summary: planned=%d sent_ok=%d failed=%d stubbed=%d notes_with_images=%d",
        stats.planned, stats.sent_ok, stats.failed, stats.oversize_stubbed,
        stats.notes_with_images,
    )
    if image_records:
        logging.info("Image fallback report: %s", image_report_path)
    if stats.oversize_stubbed:
        logging.info(
            "Oversize cache dir: %s", args.log_dir / f"oversize_{timestamp}",
        )

    return 0 if stats.failed == 0 else 1


def write_image_report(
    path: Path,
    records: list[tuple[str, str, list[Path]]],
    mode: str,
) -> None:
    if not records:
        return
    lines: list[str] = []
    lines.append(f"# Notes needing manual image paste ({mode})")
    lines.append("")
    lines.append("UpNote's x-callback-url cannot attach images. The notes below were")
    lines.append("imported with `file://` URLs pointing to the originals; if UpNote")
    lines.append("does not render them, open each note in UpNote and paste the listed")
    lines.append("image files manually.")
    lines.append("")
    for notebook, title, files in records:
        lines.append(f"## [{notebook}] {title}")
        for f in files:
            lines.append(f"- `{f}`")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
