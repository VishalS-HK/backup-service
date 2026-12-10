"""Restore a snapshot from Drive and prove it's intact.

The snapshot's manifest lists every file, which snapshot folder holds its
bytes and what its SHA-256 should be. Restore downloads each file from the
right folder, re-hashes it and compares. Any mismatch = the restore fails.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from backup_service.backup import iter_snapshots
from backup_service.drive import DriveClient
from backup_service.manifest import Manifest
from backup_service.scanner import hash_file

log = logging.getLogger(__name__)


class RestoreError(RuntimeError):
    pass


@dataclass(frozen=True)
class SnapshotInfo:
    name: str
    files: int
    total_bytes: int


@dataclass
class RestoreResult:
    snapshot: str
    verified: int = 0
    mismatched: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.mismatched and not self.missing


def list_snapshots(client: DriveClient, root_folder: str) -> list[SnapshotInfo]:
    root_id = client.ensure_folder(root_folder)
    snapshots = []
    for name, manifest_id in iter_snapshots(client, root_id):
        files = Manifest.from_json(client.read_text(manifest_id)).files
        snapshots.append(SnapshotInfo(name, len(files), sum(e.size for e in files.values())))
    return snapshots


def _find_file(client: DriveClient, folder_id: str, rel: str, listings: dict) -> str | None:
    """Walk "docs/2024/a.txt" folder by folder; `listings` caches each folder's contents."""
    for part in PurePosixPath(rel).parts:
        if folder_id not in listings:
            listings[folder_id] = client.list_children(folder_id)
        folder_id = listings[folder_id].get(part)
        if folder_id is None:
            return None
    return folder_id


def restore(client: DriveClient, root_folder: str, snapshot: str, dest: Path) -> RestoreResult:
    root_id = client.ensure_folder(root_folder)
    snapshot_folders = client.list_children(root_id)
    complete = dict(iter_snapshots(client, root_id))
    if snapshot == "latest":
        if not complete:
            raise RestoreError("no snapshots found")
        snapshot = max(complete)
    if snapshot not in complete:
        raise RestoreError(f"snapshot not found: {snapshot}")

    manifest = Manifest.from_json(client.read_text(complete[snapshot]))
    dest = dest.resolve()
    result = RestoreResult(snapshot=snapshot)
    listings: dict[str, dict[str, str]] = {}

    for rel, entry in sorted(manifest.files.items()):
        target = (dest / rel).resolve()
        # Never write outside dest, even if a tampered manifest says "../something".
        if not target.is_relative_to(dest):
            raise RestoreError(f"unsafe path in manifest: {rel}")
        folder_id = snapshot_folders.get(entry.snapshot)
        file_id = folder_id and _find_file(client, folder_id, rel, listings)
        if not file_id:
            log.error("file missing from backup", extra={"path": rel, "in": entry.snapshot})
            result.missing.append(rel)
            continue
        client.download_file(file_id, target)
        if hash_file(target) == entry.sha256:
            result.verified += 1
        else:
            log.error("hash mismatch", extra={"path": rel})
            result.mismatched.append(rel)

    log.info(
        "restore complete" if result.ok else "restore FAILED verification",
        extra={
            "snapshot": snapshot,
            "verified": f"{result.verified}/{len(manifest.files)}",
            "mismatched": len(result.mismatched),
            "missing": len(result.missing),
            "dest": str(dest),
        },
    )
    return result
