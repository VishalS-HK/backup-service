import hashlib

import pytest

from backup_service.scanner import hash_file, scan


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_hash_large_file_in_chunks(tmp_path, monkeypatch):
    monkeypatch.setattr("backup_service.scanner.CHUNK_SIZE", 4)
    f = tmp_path / "big.bin"
    f.write_bytes(b"0123456789" * 3)
    assert hash_file(f) == sha(b"0123456789" * 3)


def test_scan_nested_folders_uses_relative_posix_paths(tmp_path):
    (tmp_path / "docs" / "2024").mkdir(parents=True)
    (tmp_path / "top.txt").write_bytes(b"top")
    (tmp_path / "docs" / "2024" / "report.pdf").write_bytes(b"pdf!")

    result = scan(tmp_path)

    assert set(result) == {"top.txt", "docs/2024/report.pdf"}
    assert result["top.txt"].sha256 == sha(b"top")
    assert result["docs/2024/report.pdf"].size == 4


def test_scan_skips_symlinks(tmp_path):
    (tmp_path / "real.txt").write_bytes(b"x")
    (tmp_path / "link.txt").symlink_to(tmp_path / "real.txt")
    assert set(scan(tmp_path)) == {"real.txt"}


def test_scan_missing_folder_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        scan(tmp_path / "nope")
