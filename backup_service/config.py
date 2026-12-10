"""Runtime settings, read from environment variables.

Everything is configurable via env vars so the same image runs locally,
in plain Docker and in a Kubernetes CronJob (via a ConfigMap/Secret).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULTS = {
    "SOURCE_DIR": "/data",
    "DRIVE_ROOT_FOLDER": "Backups",
    "TOKEN_PATH": "/secrets/token.json",
    "CREDENTIALS_PATH": "/secrets/credentials.json",
    "LOG_LEVEL": "INFO",
}

LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR"}


class ConfigError(ValueError):
    """Raised when a setting is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    source_dir: Path
    drive_root_folder: str
    token_path: Path
    credentials_path: Path
    log_level: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env

        def get(key: str) -> str:
            value = env.get(key, DEFAULTS[key]).strip()
            if not value:
                raise ConfigError(f"{key} must not be empty")
            return value

        log_level = get("LOG_LEVEL").upper()
        if log_level not in LOG_LEVELS:
            raise ConfigError(f"LOG_LEVEL must be one of {sorted(LOG_LEVELS)}, got {log_level!r}")

        return cls(
            source_dir=Path(get("SOURCE_DIR")),
            drive_root_folder=get("DRIVE_ROOT_FOLDER"),
            token_path=Path(get("TOKEN_PATH")),
            credentials_path=Path(get("CREDENTIALS_PATH")),
            log_level=log_level,
        )
