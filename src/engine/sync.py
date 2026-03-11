"""Two-way sync coordination between local markdown files and Google Docs.

Compares modification times to determine which direction to sync,
then delegates to push or pull accordingly.
"""

from datetime import datetime, timezone
from pathlib import Path

from engine.pull import pull
from engine.push import push


def sync(drive_service, file_path: str, document_id: str, last_synced: float | None = None):
    """Perform a two-way sync between a local markdown file and a Google Doc.

    Compares local file modification time and remote document modification time
    against the last sync timestamp to determine sync direction.

    Args:
        drive_service: Authenticated Google Drive API service resource.
        file_path: Path to the local markdown file.
        document_id: Google Docs document ID.
        last_synced: Unix timestamp of last successful sync, or None if never synced.

    Returns:
        A dict with sync result information:
            direction: "push", "pull", "conflict", or "none"
            document_id: The document ID
            file_path: The local file path
    """
    local_path = Path(file_path)
    local_exists = local_path.exists()
    local_mtime = local_path.stat().st_mtime if local_exists else None

    # Get remote modification time
    remote_mtime = _get_remote_mtime(drive_service, document_id)

    # First sync: no last_synced timestamp
    if last_synced is None:
        if local_exists:
            # Local file exists, push it (local is source of truth on first sync)
            push(drive_service, file_path, document_id)
            return {"direction": "push", "document_id": document_id, "file_path": file_path}
        else:
            # No local file, pull from remote
            pull(drive_service, document_id, file_path)
            return {"direction": "pull", "document_id": document_id, "file_path": file_path}

    local_changed = local_mtime is not None and local_mtime > last_synced
    remote_changed = remote_mtime is not None and remote_mtime > last_synced

    if local_changed and remote_changed:
        # Both sides changed — conflict. Don't overwrite either.
        return {"direction": "conflict", "document_id": document_id, "file_path": file_path}
    elif local_changed:
        push(drive_service, file_path, document_id)
        return {"direction": "push", "document_id": document_id, "file_path": file_path}
    elif remote_changed:
        pull(drive_service, document_id, file_path)
        return {"direction": "pull", "document_id": document_id, "file_path": file_path}
    else:
        return {"direction": "none", "document_id": document_id, "file_path": file_path}


def _get_remote_mtime(drive_service, document_id: str) -> float | None:
    """Get the modification time of a Google Doc as a Unix timestamp."""
    try:
        meta = (
            drive_service.files()
            .get(fileId=document_id, fields="modifiedTime")
            .execute()
        )
        modified_time = meta.get("modifiedTime")
        if modified_time:
            dt = datetime.fromisoformat(modified_time.replace("Z", "+00:00"))
            return dt.timestamp()
    except Exception:
        pass
    return None
