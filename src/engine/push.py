"""Push local markdown files to Google Docs via the Drive API.

Uses Drive API's native markdown-to-Google Docs conversion by uploading
with content type text/markdown and converting to application/vnd.google-apps.document.
"""

from pathlib import Path

from googleapiclient.http import MediaInMemoryUpload


def push(drive_service, file_path: str, document_id: str | None = None) -> str:
    """Push a local markdown file to Google Docs.

    If document_id is provided, replaces the content of that document.
    If document_id is None, creates a new Google Doc and returns its ID.

    Args:
        drive_service: Authenticated Google Drive API service resource.
        file_path: Path to the local markdown file.
        document_id: Optional Google Docs document ID to update.

    Returns:
        The document ID of the created or updated Google Doc.
    """
    content = Path(file_path).read_text(encoding="utf-8")
    media = MediaInMemoryUpload(
        content.encode("utf-8"),
        mimetype="text/markdown",
        resumable=False,
    )

    if document_id:
        # Update existing document's content with the markdown file.
        # Drive API handles the markdown-to-Docs conversion on upload.
        drive_service.files().update(
            fileId=document_id,
            media_body=media,
        ).execute()
        return document_id
    else:
        # Create a new Google Doc from markdown
        file_metadata = {
            "name": Path(file_path).stem,
            "mimeType": "application/vnd.google-apps.document",
        }
        created = (
            drive_service.files()
            .create(body=file_metadata, media_body=media, fields="id")
            .execute()
        )
        return created["id"]
