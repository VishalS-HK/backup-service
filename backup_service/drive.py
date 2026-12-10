"""Google Drive access.

The rest of the code talks to Drive only through the small `DriveClient`
interface, so tests can use an in-memory fake and never touch the network.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import BinaryIO, Protocol

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaInMemoryUpload, MediaIoBaseDownload

FOLDER_MIME = "application/vnd.google-apps.folder"
# The Google client retries 429 (rate limit) and 5xx errors itself, with
# exponential backoff, when given num_retries.
RETRIES = 5
CHUNK_SIZE = 8 * 1024 * 1024  # upload/download big files in 8 MiB pieces


class DriveClient(Protocol):
    def ensure_folder(self, name: str, parent_id: str | None = None) -> str: ...
    def list_children(self, parent_id: str) -> dict[str, str]: ...
    def upload_file(self, path: Path, name: str, parent_id: str) -> str: ...
    def upload_text(self, text: str, name: str, parent_id: str) -> str: ...
    def download_file(self, file_id: str, dest: Path) -> None: ...
    def read_text(self, file_id: str) -> str: ...


def quote(value: str) -> str:
    """Quote a value for a Drive search query (escapes \\ and ')."""
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def ensure_folder_path(client: DriveClient, root_id: str, rel_dir: str, cache: dict) -> str:
    """Return the id of `root/rel_dir` (e.g. "docs/2024"), creating missing
    folders. `cache` remembers ids so each folder is looked up only once."""
    if rel_dir in ("", "."):
        return root_id
    if rel_dir not in cache:
        parent, _, name = rel_dir.rpartition("/")
        parent_id = ensure_folder_path(client, root_id, parent, cache)
        cache[rel_dir] = client.ensure_folder(name, parent_id)
    return cache[rel_dir]


class GoogleDriveClient:
    def __init__(self, credentials: Credentials):
        service = build("drive", "v3", credentials=credentials, cache_discovery=False)
        self._files = service.files()

    def ensure_folder(self, name: str, parent_id: str | None = None) -> str:
        parent = parent_id or "root"
        query = (
            f"name = {quote(name)} and {quote(parent)} in parents "
            f"and mimeType = '{FOLDER_MIME}' and trashed = false"
        )
        found = self._files.list(q=query, fields="files(id)", pageSize=1).execute(
            num_retries=RETRIES
        )
        if found.get("files"):
            return found["files"][0]["id"]
        body = {"name": name, "mimeType": FOLDER_MIME, "parents": [parent]}
        return self._files.create(body=body, fields="id").execute(num_retries=RETRIES)["id"]

    def list_children(self, parent_id: str) -> dict[str, str]:
        """Return {name: id} of everything directly inside a folder."""
        children: dict[str, str] = {}
        page_token = None
        while True:
            resp = self._files.list(
                q=f"{quote(parent_id)} in parents and trashed = false",
                fields="nextPageToken, files(id, name)",
                pageSize=1000,
                pageToken=page_token,
            ).execute(num_retries=RETRIES)
            children.update({f["name"]: f["id"] for f in resp.get("files", [])})
            page_token = resp.get("nextPageToken")
            if not page_token:
                return children

    def upload_file(self, path: Path, name: str, parent_id: str) -> str:
        # Resumable uploads survive network hiccups mid-file; empty files can't use them.
        resumable = path.stat().st_size > 0
        media = MediaFileUpload(str(path), resumable=resumable, chunksize=CHUNK_SIZE)
        return self._create(media, name, parent_id)

    def upload_text(self, text: str, name: str, parent_id: str) -> str:
        media = MediaInMemoryUpload(text.encode(), mimetype="application/json")
        return self._create(media, name, parent_id)

    def download_file(self, file_id: str, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("wb") as f:
            self._download(file_id, f)

    def read_text(self, file_id: str) -> str:
        buf = io.BytesIO()
        self._download(file_id, buf)
        return buf.getvalue().decode()

    def _create(self, media, name: str, parent_id: str) -> str:
        request = self._files.create(
            body={"name": name, "parents": [parent_id]}, media_body=media, fields="id"
        )
        if not media.resumable():
            return request.execute(num_retries=RETRIES)["id"]
        response = None
        while response is None:
            _, response = request.next_chunk(num_retries=RETRIES)
        return response["id"]

    def _download(self, file_id: str, out: BinaryIO) -> None:
        request = self._files.get_media(fileId=file_id)
        downloader = MediaIoBaseDownload(out, request, chunksize=CHUNK_SIZE)
        done = False
        while not done:
            _, done = downloader.next_chunk(num_retries=RETRIES)
