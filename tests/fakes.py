"""In-memory stand-in for GoogleDriveClient, used by tests (no network)."""

from __future__ import annotations

from pathlib import Path


class FakeDriveClient:
    def __init__(self):
        # id -> {"name", "parent", "folder", "data"}
        self.items: dict[str, dict] = {}

    def _add(self, name: str, parent_id: str | None, folder: bool, data: bytes = b"") -> str:
        file_id = f"id{len(self.items) + 1}"
        self.items[file_id] = {
            "name": name,
            "parent": parent_id or "root",
            "folder": folder,
            "data": data,
        }
        return file_id

    def ensure_folder(self, name: str, parent_id: str | None = None) -> str:
        for file_id, item in self.items.items():
            if item["folder"] and item["name"] == name and item["parent"] == (parent_id or "root"):
                return file_id
        return self._add(name, parent_id, folder=True)

    def list_children(self, parent_id: str) -> dict[str, str]:
        return {i["name"]: fid for fid, i in self.items.items() if i["parent"] == parent_id}

    def upload_file(self, path: Path, name: str, parent_id: str) -> str:
        return self._add(name, parent_id, folder=False, data=path.read_bytes())

    def upload_text(self, text: str, name: str, parent_id: str) -> str:
        return self._add(name, parent_id, folder=False, data=text.encode())

    def download_file(self, file_id: str, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self.items[file_id]["data"])

    def read_text(self, file_id: str) -> str:
        return self.items[file_id]["data"].decode()

    # --- test helpers ---
    def path_of(self, file_id: str) -> str:
        """Full path like "Backups/snap-1/docs/a.txt", for assertions."""
        parts = []
        while file_id != "root":
            parts.append(self.items[file_id]["name"])
            file_id = self.items[file_id]["parent"]
        return "/".join(reversed(parts))

    def file_paths(self) -> set[str]:
        return {self.path_of(fid) for fid, i in self.items.items() if not i["folder"]}
