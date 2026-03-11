#! /usr/bin/env python3

"""md2docs — Sync local markdown files to/from Google Docs.

This module provides the core orchestration: authentication, settings management,
and coordination between the CLI interface and the engine (push/pull/sync).
"""

import json
import sys
import time
from functools import cached_property
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import Resource, build

from engine import pull, push, sync

HOME_DIR = Path.home()
WORKING_DIR = HOME_DIR / ".md2docs"
SETTINGS_FILE = WORKING_DIR / "settings.json"
STATE_FILE = WORKING_DIR / "state.json"
CREDENTIALS_FILE = WORKING_DIR / "credentials.json"
TOKEN_FILE = WORKING_DIR / "tokens.json"

# Drive API scope — sufficient for creating, reading, updating, and exporting
# files that this app creates or that the user opens with this app.
SCOPES = ["https://www.googleapis.com/auth/drive.file"]

SETUP_INSTRUCTIONS = """\
md2docs requires Google API credentials to access Google Drive.

To set up:

  1. Go to https://console.cloud.google.com/
  2. Create a project (or select an existing one)
  3. Enable the Google Drive API:
     - Navigate to APIs & Services > Library
     - Search for "Google Drive API" and click Enable
  4. Create OAuth credentials:
     - Navigate to APIs & Services > Credentials
     - Click "Create Credentials" > "OAuth client ID"
     - Choose "Desktop app" as the application type
     - Download the JSON file
  5. Save it as: {credentials_path}

Then run md2docs again.
"""


class GoogleAuth:
    """Handles OAuth 2.0 authentication for Google APIs."""

    def __init__(
        self,
        credentials_json_file: str,
        token_json_file: str,
        scopes: list[str],
    ):
        self.credentials_json_file = credentials_json_file
        self.token_json_file = token_json_file
        self.scopes = scopes
        self.creds: Credentials = None
        self.authenticated = False

    def authenticate(self):
        new_token = False

        if Path(self.token_json_file).exists():
            self.creds = Credentials.from_authorized_user_file(
                self.token_json_file, self.scopes
            )
            if self.creds.expired and self.creds.refresh_token:
                try:
                    self.creds.refresh(Request())
                    new_token = True
                except RefreshError:
                    print("Token expired. Re-authenticating...")
                    Path(self.token_json_file).unlink(missing_ok=True)
                    self.creds = None

        if not self.creds or not self.creds.valid:
            flow = InstalledAppFlow.from_client_secrets_file(
                self.credentials_json_file, self.scopes
            )
            self.creds = flow.run_local_server(port=0)
            new_token = True

        if new_token:
            Path(self.token_json_file).write_text(self.creds.to_json())

        self.authenticated = True

    @cached_property
    def drive_service(self) -> Resource:
        return build("drive", "v3", credentials=self.creds)


def load_settings() -> list[dict]:
    if not SETTINGS_FILE.exists():
        raise FileNotFoundError(
            f"No settings file found. Create {SETTINGS_FILE} with your sync pairs.\n"
            f"Example:\n"
            f'[\n    {{"source": "/path/to/notes.md", "target": "GOOGLE_DOC_ID"}}\n]'
        )
    return json.loads(SETTINGS_FILE.read_text())


def load_state() -> dict:
    """Load sync state (last_synced timestamps keyed by source path)."""
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {}


def save_state(state: dict):
    STATE_FILE.write_text(json.dumps(state, indent=4))


def get_auth() -> GoogleAuth:
    """Create and authenticate a GoogleAuth instance using default paths."""
    WORKING_DIR.mkdir(exist_ok=True)

    if not CREDENTIALS_FILE.exists():
        print(SETUP_INSTRUCTIONS.format(credentials_path=CREDENTIALS_FILE))
        sys.exit(1)

    auth = GoogleAuth(
        credentials_json_file=str(CREDENTIALS_FILE),
        token_json_file=str(TOKEN_FILE),
        scopes=SCOPES,
    )
    auth.authenticate()
    return auth


def _state_key(source: str, target: str) -> str:
    """Generate a unique key for a source/target pair in the state file."""
    return f"{source}::{target}"


def cmd_push(args):
    """Push local markdown file(s) to Google Docs."""
    auth = get_auth()
    state = load_state()

    if args.file:
        doc_id = push(auth.drive_service, args.file, args.doc_id)
        print(f"Pushed {args.file} -> {doc_id}")
        state[_state_key(args.file, doc_id)] = time.time()
        save_state(state)
        return

    # Batch push from settings
    settings = load_settings()

    for entry in settings:
        source = entry["source"]
        target = entry.get("target")
        key = _state_key(source, target or "")
        last_synced = state.get(key)
        last_modified = Path(source).stat().st_mtime

        if (not last_synced) or (last_modified > last_synced):
            print(f"Pushing {source} -> {target or '(new doc)'}")
            doc_id = push(auth.drive_service, source, target)
            # If a new doc was created, update settings with the new ID
            if not target:
                entry["target"] = doc_id
                SETTINGS_FILE.write_text(json.dumps(settings, indent=4))
            state[_state_key(source, doc_id)] = time.time()

    save_state(state)


def cmd_pull(args):
    """Pull Google Doc(s) as markdown to local files."""
    auth = get_auth()
    state = load_state()

    if args.doc_id and args.file:
        pull(auth.drive_service, args.doc_id, args.file)
        print(f"Pulled {args.doc_id} -> {args.file}")
        state[_state_key(args.file, args.doc_id)] = time.time()
        save_state(state)
        return

    # Batch pull from settings
    settings = load_settings()

    for entry in settings:
        source = entry["source"]
        target = entry["target"]
        print(f"Pulling {target} -> {source}")
        pull(auth.drive_service, target, source)
        state[_state_key(source, target)] = time.time()

    save_state(state)


def cmd_sync(args):
    """Two-way sync between local files and Google Docs."""
    auth = get_auth()
    state = load_state()

    if args.file and args.doc_id:
        key = _state_key(args.file, args.doc_id)
        last_synced = state.get(key)
        result = sync(auth.drive_service, args.file, args.doc_id, last_synced)
        _print_sync_result(result)
        if result["direction"] != "conflict":
            state[key] = time.time()
            save_state(state)
        return

    # Batch sync from settings
    settings = load_settings()

    for entry in settings:
        source = entry["source"]
        target = entry["target"]
        key = _state_key(source, target)
        last_synced = state.get(key)

        result = sync(auth.drive_service, source, target, last_synced)
        _print_sync_result(result)

        if result["direction"] != "conflict":
            state[key] = time.time()

    save_state(state)


def _print_sync_result(result: dict):
    direction = result["direction"]
    fp = result["file_path"]
    doc_id = result["document_id"]

    if direction == "push":
        print(f"Pushed {fp} -> {doc_id}")
    elif direction == "pull":
        print(f"Pulled {doc_id} -> {fp}")
    elif direction == "conflict":
        print(f"CONFLICT: Both local ({fp}) and remote ({doc_id}) changed. Skipping.")
        print(f"  Resolve by running 'md2docs push' or 'md2docs pull' for this file.")
    elif direction == "none":
        print(f"No changes: {fp}")
