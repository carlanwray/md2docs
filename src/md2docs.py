#! /usr/bin/env python3

"""md2docs — Sync local markdown files to/from Google Docs.

This module provides the core orchestration: authentication, settings management,
and coordination between the CLI interface and the engine (push/pull/sync).
"""

import json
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

# Drive API scope — sufficient for creating, reading, updating, and exporting
# files that this app creates or that the user opens with this app.
SCOPES = ["https://www.googleapis.com/auth/drive.file"]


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


def load_settings(settings_file: Path) -> list[dict]:
    if not settings_file.exists():
        raise FileNotFoundError(
            f"Settings file not found. Please create {settings_file}"
        )
    return json.loads(settings_file.read_text())


def save_settings(settings_file: Path, settings: list[dict]):
    settings_file.write_text(json.dumps(settings, indent=4))


def get_auth() -> GoogleAuth:
    """Create and authenticate a GoogleAuth instance using default paths."""
    WORKING_DIR.mkdir(exist_ok=True)
    auth = GoogleAuth(
        credentials_json_file=str(WORKING_DIR / "credentials.json"),
        token_json_file=str(WORKING_DIR / "tokens.json"),
        scopes=SCOPES,
    )
    auth.authenticate()
    return auth


def cmd_push(args):
    """Push local markdown file(s) to Google Docs."""
    auth = get_auth()

    if args.file and args.doc_id:
        # Single file push from CLI args
        doc_id = push(auth.drive_service, args.file, args.doc_id)
        print(f"Pushed {args.file} -> {doc_id}")
        return

    # Batch push from settings
    settings_file = WORKING_DIR / "settings.json"
    settings = load_settings(settings_file)

    for doc in settings:
        source = doc["source"]
        target = doc.get("target")
        last_synced = doc.get("last_synced")
        last_modified = Path(source).stat().st_mtime

        if (not last_synced) or (last_modified > last_synced):
            print(f"Pushing {source} -> {target or '(new doc)'}")
            doc_id = push(auth.drive_service, source, target)
            doc["target"] = doc_id
            doc["last_synced"] = time.time()

    save_settings(settings_file, settings)


def cmd_pull(args):
    """Pull Google Doc(s) as markdown to local files."""
    auth = get_auth()

    if args.doc_id and args.file:
        # Single file pull from CLI args
        pull(auth.drive_service, args.doc_id, args.file)
        print(f"Pulled {args.doc_id} -> {args.file}")
        return

    # Batch pull from settings
    settings_file = WORKING_DIR / "settings.json"
    settings = load_settings(settings_file)

    for doc in settings:
        source = doc["source"]
        target = doc["target"]
        print(f"Pulling {target} -> {source}")
        pull(auth.drive_service, target, source)
        doc["last_synced"] = time.time()

    save_settings(settings_file, settings)


def cmd_sync(args):
    """Two-way sync between local files and Google Docs."""
    auth = get_auth()

    if args.file and args.doc_id:
        result = sync(auth.drive_service, args.file, args.doc_id)
        _print_sync_result(result)
        return

    # Batch sync from settings
    settings_file = WORKING_DIR / "settings.json"
    settings = load_settings(settings_file)

    for doc in settings:
        source = doc["source"]
        target = doc["target"]
        last_synced = doc.get("last_synced")

        result = sync(auth.drive_service, source, target, last_synced)
        _print_sync_result(result)

        if result["direction"] != "conflict":
            doc["last_synced"] = time.time()

    save_settings(settings_file, settings)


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
