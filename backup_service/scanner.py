"""Walk a folder and fingerprint every file with SHA-256.

The result maps each file's path (relative, using forward slashes) to its
hash and size. Comparing two scans tells us exactly which files changed.
"""

from __future__ import annotations

import hashlib
import logging
import os
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

CHUNK_SIZE = 1024 * 1024  # read 1 MiB at a time so large files don't fill memory


@dataclass(frozen=True)
class FileEntry:
    sha256: str
    size: int


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def scan(root: Path) -> dict[str, FileEntry]:
    """Return {relative_path: FileEntry} for every regular file under root.

    Symlinks are skipped (they could point outside the folder or loop).
    Files that can't be read are logged and skipped, so one bad file
    doesn't stop the whole backup.
    """
    if not root.exists():
        raise FileNotFoundError(f"source folder does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"source is not a folder: {root}")

    files: dict[str, FileEntry] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()  # walk in a stable order
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.is_symlink() or not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            try:
                files[rel] = FileEntry(sha256=hash_file(path), size=path.stat().st_size)
            except OSError as exc:
                log.warning("skipping unreadable file", extra={"path": rel, "error": str(exc)})
    return files
