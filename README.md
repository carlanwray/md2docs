# md2docs

Sync local markdown files to/from Google Docs with full formatting — powered by the Drive API's native markdown conversion.

## How It Works

Instead of parsing markdown into an AST and building dozens of `batchUpdate` formatting requests, md2docs uses the **Google Drive API's native markdown support** (available since mid-2024). Upload markdown with `text/markdown` content type and Google handles all the formatting. Export a Google Doc with `mimeType=text/markdown` to get markdown back.

## Installation

```bash
pipx install git+https://github.com/gavindsouza/md2docs.git
```

## Setup

1. Create a Google Cloud project and enable the **Google Drive API**
2. Create OAuth 2.0 credentials (Desktop application) and download `credentials.json`
3. Place `credentials.json` in `~/.md2docs/`
4. Create `~/.md2docs/settings.json` for batch operations (optional):

```json
[
    {
        "source": "/home/user/notes/meeting-notes.md",
        "target": "1GoocLXXXXXXXXXXXXXXXXXGzIFd866waPxxY"
    }
]
```

`source` is the local markdown file path. `target` is the Google Docs document ID from the URL: `https://docs.google.com/document/d/<DOCUMENT_ID>/edit`

## Usage

### Push (local → Google Docs)

```bash
# Push a single file to an existing doc
md2docs push ./notes.md 1GoocL...aPxxY

# Push a single file as a new Google Doc
md2docs push ./notes.md

# Push all files from settings.json
md2docs push
```

### Pull (Google Docs → local)

```bash
# Pull a single doc to a local file
md2docs pull 1GoocL...aPxxY ./notes.md

# Pull all docs from settings.json
md2docs pull
```

### Sync (two-way)

```bash
# Sync a single file/doc pair
md2docs sync ./notes.md 1GoocL...aPxxY

# Sync all pairs from settings.json
md2docs sync

# Default command (no subcommand = sync)
md2docs
```

Two-way sync compares local and remote modification times against the last sync timestamp. If both sides changed since the last sync, it reports a conflict and skips — resolve by running `push` or `pull` explicitly.

## Architecture

```
src/
├── cli.py              # Interface: argparse CLI, user-facing commands
├── md2docs.py          # Orchestrator: auth, settings, ties interface to engine
└── engine/
    ├── push.py         # Engine: markdown → Google Doc (Drive API upload)
    ├── pull.py         # Engine: Google Doc → markdown (Drive API export)
    └── sync.py         # Engine: two-way sync coordination
```
