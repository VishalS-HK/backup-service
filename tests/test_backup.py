import json
from datetime import UTC, datetime

import pytest
from fakes import FakeDriveClient

from backup_service.backup import run_backup

T1 = datetime(2026, 12, 10, 2, 0, tzinfo=UTC)
T2 = datetime(2026, 12, 11, 2, 0, tzinfo=UTC)
T3 = datetime(2026, 12, 12, 2, 0, tzinfo=UTC)


@pytest.fixture
def folder(tmp_path):
    src = tmp_path / "data"
    (src / "docs").mkdir(parents=True)
    (src / "a.txt").write_bytes(b"aaa")
    (src / "b.txt").write_bytes(b"bb")
    (src / "docs" / "c.txt").write_bytes(b"c")
    return src


def manifest_of(client, snapshot):
    path = f"Backups/{snapshot}/manifest.json"
    file_id = next(fid for fid in client.items if client.path_of(fid) == path)
    return json.loads(client.read_text(file_id))


def test_first_run_uploads_everything_with_folder_structure(folder):
    client = FakeDriveClient()

    result = run_backup(client, folder, "Backups", now=T1)

    assert result.snapshot == "20261210T020000Z"
    assert result.uploaded == 3
    assert result.bytes_uploaded == 6
    assert client.file_paths() == {
        "Backups/20261210T020000Z/a.txt",
        "Backups/20261210T020000Z/b.txt",
        "Backups/20261210T020000Z/docs/c.txt",
        "Backups/20261210T020000Z/manifest.json",
    }


def test_second_run_uploads_only_the_edited_file(folder):
    client = FakeDriveClient()
    run_backup(client, folder, "Backups", now=T1)
    (folder / "b.txt").write_bytes(b"bb edited")

    result = run_backup(client, folder, "Backups", now=T2)

    assert (result.uploaded, result.unchanged) == (1, 2)
    new_files = {p for p in client.file_paths() if "20261211" in p}
    assert new_files == {
        "Backups/20261211T020000Z/b.txt",
        "Backups/20261211T020000Z/manifest.json",
    }
    files = manifest_of(client, "20261211T020000Z")["files"]
    assert files["a.txt"]["snapshot"] == "20261210T020000Z"  # reused from first run
    assert files["b.txt"]["snapshot"] == "20261211T020000Z"


def test_no_changes_creates_no_snapshot(folder):
    client = FakeDriveClient()
    run_backup(client, folder, "Backups", now=T1)

    result = run_backup(client, folder, "Backups", now=T2)

    assert result.snapshot is None
    assert result.uploaded == 0
    assert not any("20261211" in p for p in client.file_paths())


def test_deleted_file_is_dropped_from_new_manifest_but_kept_in_old(folder):
    client = FakeDriveClient()
    run_backup(client, folder, "Backups", now=T1)
    (folder / "a.txt").unlink()

    result = run_backup(client, folder, "Backups", now=T2)

    assert result.deleted == 1
    assert "a.txt" not in manifest_of(client, "20261211T020000Z")["files"]
    assert "Backups/20261210T020000Z/a.txt" in client.file_paths()


def test_crashed_snapshot_without_manifest_is_ignored(folder):
    client = FakeDriveClient()
    run_backup(client, folder, "Backups", now=T1)
    root = client.ensure_folder("Backups")
    client.ensure_folder("20261211T020000Z", root)  # a run that died before its manifest
    (folder / "b.txt").write_bytes(b"changed")

    result = run_backup(client, folder, "Backups", now=T3)

    assert result.uploaded == 1  # compared against the T1 snapshot, not the broken one
