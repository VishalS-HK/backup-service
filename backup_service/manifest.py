"""The manifest: a record of what a snapshot contains.

For every file it stores the hash, the size and which snapshot folder in
Drive holds the bytes. Unchanged files aren't uploaded again; their entry
just keeps pointing at the older snapshot. That's what makes backups
incremental while every snapshot can still be restored in full.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from backup_service.scanner import FileEntry

FORMAT_VERSION = 1


@dataclass(frozen=True)
class ManifestEntry:
    sha256: str
    size: int
    snapshot: str  # id of the snapshot folder that holds this file's bytes


@dataclass
class Manifest:
    snapshot: str
    created_at: str
    files: dict[str, ManifestEntry] = field(default_factory=dict)

    def to_json(self) -> str:
        data = {"version": FORMAT_VERSION, **asdict(self)}
        return json.dumps(data, indent=2, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> Manifest:
        data = json.loads(text)
        if data.get("version") != FORMAT_VERSION:
            raise ValueError(f"unsupported manifest version: {data.get('version')!r}")
        return cls(
            snapshot=data["snapshot"],
            created_at=data["created_at"],
            files={path: ManifestEntry(**entry) for path, entry in data["files"].items()},
        )


@dataclass(frozen=True)
class Diff:
    added: list[str]
    changed: list[str]
    unchanged: list[str]
    deleted: list[str]

    @property
    def to_upload(self) -> list[str]:
        return sorted(self.added + self.changed)

    @property
    def has_changes(self) -> bool:
        return bool(self.added or self.changed or self.deleted)


def diff(previous: Manifest | None, current: dict[str, FileEntry]) -> Diff:
    """Compare the last snapshot with a fresh scan of the folder."""
    old = previous.files if previous else {}
    added, changed, unchanged = [], [], []
    for path in sorted(current):
        if path not in old:
            added.append(path)
        elif old[path].sha256 != current[path].sha256:
            changed.append(path)
        else:
            unchanged.append(path)
    deleted = sorted(set(old) - set(current))
    return Diff(added=added, changed=changed, unchanged=unchanged, deleted=deleted)


def next_manifest(
    previous: Manifest | None,
    current: dict[str, FileEntry],
    snapshot: str,
    now: datetime | None = None,
) -> Manifest:
    """Build the manifest for a new snapshot.

    New or changed files point at the new snapshot (they'll be uploaded
    there). Unchanged files keep pointing at the snapshot that already has
    them. Deleted files are left out.
    """
    old = previous.files if previous else {}
    files = {}
    for path, entry in current.items():
        prior = old.get(path)
        source = prior.snapshot if prior and prior.sha256 == entry.sha256 else snapshot
        files[path] = ManifestEntry(sha256=entry.sha256, size=entry.size, snapshot=source)
    created = (now or datetime.now(UTC)).isoformat()
    return Manifest(snapshot=snapshot, created_at=created, files=files)
