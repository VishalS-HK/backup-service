from datetime import UTC, datetime

import pytest

from backup_service.manifest import Manifest, diff, next_manifest
from backup_service.scanner import scan

NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "a.txt").write_bytes(b"a")
    (tmp_path / "b.txt").write_bytes(b"b")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "c.txt").write_bytes(b"c")
    return tmp_path


def test_first_backup_everything_is_added(folder):
    d = diff(None, scan(folder))
    assert d.added == ["a.txt", "b.txt", "sub/c.txt"]
    assert d.changed == d.unchanged == d.deleted == []
    assert d.to_upload == ["a.txt", "b.txt", "sub/c.txt"]


def test_editing_one_file_is_exactly_one_change(folder):
    first = next_manifest(None, scan(folder), "snap-1", NOW)
    (folder / "b.txt").write_bytes(b"b edited")

    d = diff(first, scan(folder))

    assert d.changed == ["b.txt"]
    assert d.added == d.deleted == []
    assert d.unchanged == ["a.txt", "sub/c.txt"]
    assert d.to_upload == ["b.txt"]


def test_add_and_delete_detected(folder):
    first = next_manifest(None, scan(folder), "snap-1", NOW)
    (folder / "a.txt").unlink()
    (folder / "new.txt").write_bytes(b"new")

    d = diff(first, scan(folder))

    assert d.added == ["new.txt"]
    assert d.deleted == ["a.txt"]
    assert d.has_changes


def test_next_manifest_unchanged_files_point_at_old_snapshot(folder):
    first = next_manifest(None, scan(folder), "snap-1", NOW)
    (folder / "b.txt").write_bytes(b"b edited")
    (folder / "a.txt").unlink()

    second = next_manifest(first, scan(folder), "snap-2", NOW)

    assert second.snapshot == "snap-2"
    assert second.files["sub/c.txt"].snapshot == "snap-1"  # reused, not re-uploaded
    assert second.files["b.txt"].snapshot == "snap-2"  # changed, uploaded again
    assert "a.txt" not in second.files  # deleted


def test_json_round_trip(folder):
    m = next_manifest(None, scan(folder), "snap-1", NOW)
    restored = Manifest.from_json(m.to_json())
    assert restored == m


def test_unknown_version_rejected():
    with pytest.raises(ValueError, match="version"):
        Manifest.from_json('{"version": 99, "snapshot": "x", "created_at": "", "files": {}}')
