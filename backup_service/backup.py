"""One backup run: scan → compare with the last snapshot → upload changes.

Layout in Drive:
    Backups/
      20261210T020000Z/      ← one folder per snapshot (UTC timestamp)
        manifest.json        ← written LAST, so a crashed run is ignored
        docs/report.pdf      ← only files that were new or changed
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from backup_service.drive import DriveClient, ensure_folder_path
from backup_service.manifest import Manifest, diff, next_manifest
from backup_service.scanner import scan

log = logging.getLogger(__name__)

MANIFEST_NAME = "manifest.json"
SNAPSHOT_FORMAT = "%Y%m%dT%H%M%SZ"  # sorts by time when sorted as text


@dataclass(frozen=True)
class BackupResult:
    snapshot: str | None  # None when nothing changed and no snapshot was made
    uploaded: int
    unchanged: int
    deleted: int
    bytes_uploaded: int
    duration_s: float


def iter_snapshots(client: DriveClient, root_id: str) -> Iterator[tuple[str, str]]:
    """Yield (snapshot name, manifest file id) for finished snapshots, newest
    first. Folders without a manifest are crashed runs and are skipped."""
    for name, folder_id in sorted(client.list_children(root_id).items(), reverse=True):
        manifest_id = client.list_children(folder_id).get(MANIFEST_NAME)
        if manifest_id:
            yield name, manifest_id
        else:
            log.warning("ignoring incomplete snapshot", extra={"snapshot": name})


def latest_manifest(client: DriveClient, root_id: str) -> Manifest | None:
    for _, manifest_id in iter_snapshots(client, root_id):
        return Manifest.from_json(client.read_text(manifest_id))
    return None


def run_backup(
    client: DriveClient,
    source_dir: Path,
    root_folder: str,
    now: datetime | None = None,
) -> BackupResult:
    started = time.monotonic()
    now = now or datetime.now(UTC)

    current = scan(source_dir)
    root_id = client.ensure_folder(root_folder)
    previous = latest_manifest(client, root_id)
    changes = diff(previous, current)

    if previous and not changes.has_changes:
        log.info("no changes, skipping snapshot", extra={"files": len(current)})
        return BackupResult(None, 0, len(changes.unchanged), 0, 0, time.monotonic() - started)

    snapshot = now.strftime(SNAPSHOT_FORMAT)
    snapshot_id = client.ensure_folder(snapshot, root_id)
    folders: dict[str, str] = {}
    bytes_uploaded = 0

    for rel in changes.to_upload:
        parent = str(PurePosixPath(rel).parent)
        folder_id = ensure_folder_path(client, snapshot_id, parent, folders)
        client.upload_file(source_dir / rel, PurePosixPath(rel).name, folder_id)
        bytes_uploaded += current[rel].size
        log.debug("uploaded", extra={"path": rel, "size": current[rel].size})

    manifest = next_manifest(previous, current, snapshot, now)
    client.upload_text(manifest.to_json(), MANIFEST_NAME, snapshot_id)

    result = BackupResult(
        snapshot=snapshot,
        uploaded=len(changes.to_upload),
        unchanged=len(changes.unchanged),
        deleted=len(changes.deleted),
        bytes_uploaded=bytes_uploaded,
        duration_s=round(time.monotonic() - started, 2),
    )
    log.info("backup complete", extra=vars(result))
    return result
