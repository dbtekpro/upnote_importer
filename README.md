# upnote_importer

Automate migrating a [Joplin](https://joplinapp.org/) markdown export into
[UpNote](https://getupnote.com/) while preserving the original notebook /
sub-folder hierarchy as nested UpNote notebooks.

UpNote's built-in markdown importer dumps every note into a single flat
notebook and won't recreate stacked-notebook / sub-folder structure. This
script walks a Joplin export and uses UpNote's `x-callback-url` endpoint
to post each note into the exact nested notebook chain that mirrors the
folder layout on disk.

## Requirements

- **macOS.** The script invokes the `open` command with `upnote://`
  URLs; it will not work on Linux or Windows.
- **UpNote Premium.** The free tier is capped at 50 notes, and "import
  from other apps" is a Premium feature.
- **Python 3.9+**, standard library only — no `pip install` step.
- **A Joplin markdown export** of the notebooks you want to migrate.
  Other markdown-with-frontmatter exports may work, but this is only
  tested against Joplin (see [Caveats](#caveats)).

## Layout

```
upnote_importer/
├── src/
│   ├── joplin_importer.py   # CLI entry point
│   ├── frontmatter.py       # parse + strip Joplin's YAML frontmatter
│   ├── attachments.py       # rewrite ../_resources/X.png → file:// URLs
│   ├── walker.py            # walk the export, yield (notebook_path, file)
│   └── upnote.py            # build & fire upnote:// callbacks
├── tools/
│   └── find_failed_files.py # extract failed file paths from run logs
├── tests/                   # unittest suite (no external deps)
└── logs/                    # run logs, gitignored
```

## Quick start

```bash
# Dry-run against a single top-level notebook to see the plan
python3 src/joplin_importer.py "/path/to/joplin_export" --only "Test Notebook"

# Real run — adds --go to actually fire callbacks at UpNote
python3 src/joplin_importer.py "/path/to/joplin_export" --only "Test Notebook" --go

# Or do the entire export in one shot
python3 src/joplin_importer.py "/path/to/joplin_export" --go
```

Default is dry-run. **You must pass `--go` to actually create anything in
UpNote.** Without `--go`, the script logs exactly what it would have done
but fires zero callbacks.

### Recommended workflow

Import **one top-level notebook at a time** rather than the whole export
in a single run. If something goes wrong mid-run you've only lost
progress on one branch, and you can inspect UpNote between runs:

```bash
for notebook in "Notebook1" "Notebook2" "Notebook3" "Notebook4" "Notebook5"; do
  python3 src/joplin_importer.py "/path/to/joplin_export" --only "$notebook" --go
done
```

## CLI reference

```
python3 src/joplin_importer.py <export_root> [options]

  --only NAME           Restrict to a single top-level notebook
  --files PATH          Newline-delimited list of .md paths to import
                        (overrides --only; used for surgical retries)
  --go                  Actually fire callbacks (default: dry-run)
  --delay SECONDS       Sleep between callbacks (default: 0.4)
  --log-dir DIR         Where to write logs (default: ./logs)
```

## What gets imported

For each `.md` file under the export root:

1. **Frontmatter is stripped.** Joplin's `---` YAML block (title,
   timestamps, lat/lng) is removed so it doesn't appear as raw text
   inside your UpNote note. The `title:` field is extracted for use as
   the note title; if absent, the filename stem is used instead.
2. **The note body is preserved verbatim** as markdown, with one
   exception: image references (`![...](../_resources/...)`) are
   rewritten to absolute `file://` URLs pointing to the originals
   (see [Images](#images-and-attachments)).
3. **The notebook hierarchy is materialized** by sending
   `note/new?notebook=Path/To/Notebook&...`. UpNote auto-creates the
   full chain on first use, so no notebooks need to be created up front.

## Images and attachments

UpNote's `x-callback-url` API has no documented attachment-upload
endpoint. The script rewrites image references in note bodies to
absolute `file://` URLs pointing back at your Joplin export's
`_resources/` folder.

After a run, check `logs/images_needing_manual_paste_<timestamp>.md`
for the full list of notes that referenced images. Then in UpNote:

1. Open each listed note.
2. Look at the image: if UpNote renders the `file://` link, you're done.
3. If the image shows as broken or as a literal `file://` URL, open the
   referenced file in Finder/Preview and paste it into the UpNote note
   manually.

**Don't move or delete the Joplin export until you're sure all images
either rendered or were manually re-pasted** — the `file://` URLs are
absolute paths to your local export.

## Oversized notes

macOS hands `upnote://` URLs to UpNote via LaunchServices, which has an
upper limit (the script uses 60,000 bytes as a safe ceiling). Notes
whose URL-encoded body exceeds this get the **stub-note fallback**:

1. The full body is written to `logs/oversize_<timestamp>/<notebook>/<title>.md`.
2. A small placeholder note is posted to UpNote containing a `file://`
   link to that local copy.
3. Open the placeholder in UpNote, click the link, and paste the content
   in manually.

## Retrying failures without duplicates

UpNote's API has no idempotency — running the importer twice creates two
copies of every note. To re-import only the notes that failed in a
previous run:

```bash
# 1. Extract failed file paths from your logs
python3 tools/find_failed_files.py \
  --export-root "/path/to/joplin_export" \
  --logs-dir logs > /tmp/failed_files.txt

# 2. Re-import only those notes
python3 src/joplin_importer.py "/path/to/joplin_export" \
  --files /tmp/failed_files.txt --go
```

The matcher pairs `FAIL` log entries with on-disk files by reading each
note's frontmatter title (or filename stem). It will tell you on stderr
how many it matched.

## Caveats

- **Only tested against Joplin markdown exports.** Other markdown sources
  with similar YAML frontmatter may work, but the regex-based parser
  assumes Joplin's specific layout (simple `key: value` pairs, no nested
  YAML).
- **macOS only.** The script shells out to `open` to fire `upnote://`
  URLs; on other platforms this won't work.
- **No created/updated timestamp preservation.** UpNote's
  `x-callback-url` API doesn't accept timestamp parameters. Imported
  notes show today's date as both created and updated. The original
  timestamps are stripped from the body along with the rest of the
  frontmatter.
- **No tags.** Joplin's tag system isn't represented in the per-note
  markdown export (tags live elsewhere in the Joplin database); we
  don't attempt to recover them.
- **No idempotency.** Re-runs duplicate notes. Use `--files` for retries.
- **UpNote is the bottleneck.** It opens a window per callback (the
  script asks for `new_window=false` to mitigate this); a 0.4s delay
  between callbacks keeps UpNote responsive. Tune `--delay` up if you
  see drops, down if you're patient.

## Running tests

```bash
python3 -m unittest discover -s tests -t .
```

19 tests, no dependencies, runs in under a second.

## How the nested-notebook trick works

UpNote's `notebook/new?title=A/B/C` endpoint treats the slash as a
literal character (one notebook named `A/B/C`). However, the `note/new`
endpoint's `notebook=A/B/C` parameter **does** interpret the slash as a
path separator and auto-creates the entire chain. This was discovered
empirically — the importer relies on this behavior.

If a future UpNote release changes that, the importer breaks. Easy to
diagnose: notes start landing in single notebooks with literal slashes
in the name instead of nested.
