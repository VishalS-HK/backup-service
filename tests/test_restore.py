import json
from datetime import UTC, datetime

import pytest
from fakes import FakeDriveClient

from backup_service.backup import run_backup
from backup_service.restore import RestoreError, list_snapshots, restore

T1 = datetime(2026, 12, 10, 2, 0, tzinfo=UTC)
T2 = datetime(2026, 12, 11, 2, 0, tzinfo=UTC)


def read_tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def setup(tmp_path):
    """Two snapshots: T1 has a.txt + docs/b.txt (v1); T2 edits b and deletes a."""
    src = tmp_path / "data"
    (src / "docs").mkdir(parents=True)
    (src / "a.txt").write_bytes(b"aaa")
    (src / "docs" / "b.txt").write_bytes(b"b v1")
    client = FakeDriveClient()
    run_backup(client, src, "Backups", now=T1)
    (src / "docs" / "b.txt").write_bytes(b"b v2")
    (src / "a.txt").unlink()
    run_backup(client, src, "Backups", now=T2)
    return client, src, tmp_path


def test_restore_latest_matches_current_folder(setup):
    client, src, tmp = setup
    result = restore(client, "Backups", "latest", tmp / "out")
    assert result.ok and result.verified == 1
    assert result.snapshot == "20261211T020000Z"
    assert read_tree(tmp / "out") == read_tree(src)


def test_restore_older_snapshot_brings_back_deleted_file_and_old_version(setup):
    client, _, tmp = setup
    result = restore(client, "Backups", "20261210T020000Z", tmp / "out")
    assert result.ok and result.verified == 2
    assert read_tree(tmp / "out") == {"a.txt": b"aaa", "docs/b.txt": b"b v1"}


def test_corrupted_file_fails_verification(setup):
    client, _, tmp = setup
    stored = next(i for fid, i in client.items.items() if client.path_of(fid).endswith("b.txt"))
    stored["data"] = b"tampered"  # corrupt one stored copy

    result = restore(client, "Backups", "20261210T020000Z", tmp / "out")

    assert not result.ok
    assert result.mismatched == ["docs/b.txt"]


def test_missing_file_is_reported(setup):
    client, _, tmp = setup
    a_id = next(fid for fid in client.items if client.path_of(fid).endswith("a.txt"))
    del client.items[a_id]
    result = restore(client, "Backups", "20261210T020000Z", tmp / "out")
    assert result.missing == ["a.txt"]


def test_unknown_snapshot_raises(setup):
    client, _, tmp = setup
    with pytest.raises(RestoreError, match="not found"):
        restore(client, "Backups", "19990101T000000Z", tmp / "out")


def test_manifest_cannot_write_outside_destination(setup):
    client, _, tmp = setup
    m_id = next(
        fid for fid in client.items if client.path_of(fid).endswith("11T020000Z/manifest.json")
    )
    manifest = json.loads(client.read_text(m_id))
    manifest["files"]["../evil.txt"] = manifest["files"].pop("docs/b.txt")
    client.items[m_id]["data"] = json.dumps(manifest).encode()

    with pytest.raises(RestoreError, match="unsafe path"):
        restore(client, "Backups", "latest", tmp / "out")


def test_list_snapshots_newest_first(setup):
    client, _, _ = setup
    snaps = list_snapshots(client, "Backups")
    assert [(s.name, s.files, s.total_bytes) for s in snaps] == [
        ("20261211T020000Z", 1, 4),
        ("20261210T020000Z", 2, 7),
    ]
