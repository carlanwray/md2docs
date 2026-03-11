"""Pull Google Docs content as markdown via the Drive API.

Uses Drive API's native export with mimeType=text/markdown to get
markdown content from a Google Doc.
"""

from pathlib import Path


def pull(drive_service, document_id: str, file_path: str) -> str:
    """Pull a Google Doc's content as markdown and save it locally.

    Args:
        drive_service: Authenticated Google Drive API service resource.
        document_id: Google Docs document ID to export.
        file_path: Local path to write the markdown content to.

    Returns:
        The file path written to.
    """
    content = export_as_markdown(drive_service, document_id)
    Path(file_path).write_text(content, encoding="utf-8")
    return file_path


def export_as_markdown(drive_service, document_id: str) -> str:
    """Export a Google Doc as markdown text.

    Args:
        drive_service: Authenticated Google Drive API service resource.
        document_id: Google Docs document ID to export.

    Returns:
        The markdown content as a string.
    """
    response = (
        drive_service.files()
        .export(fileId=document_id, mimeType="text/markdown")
        .execute()
    )
    if isinstance(response, bytes):
        return response.decode("utf-8")
    return response
