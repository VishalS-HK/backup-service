import json
import logging
from pathlib import Path

import pytest

from backup_service.config import ConfigError, Settings
from backup_service.log import JsonFormatter


def test_defaults():
    s = Settings.from_env({})
    assert s.source_dir == Path("/data")
    assert s.drive_root_folder == "Backups"
    assert s.token_path == Path("/secrets/token.json")
    assert s.log_level == "INFO"


def test_overrides():
    s = Settings.from_env({"SOURCE_DIR": "/tmp/src", "LOG_LEVEL": "debug"})
    assert s.source_dir == Path("/tmp/src")
    assert s.log_level == "DEBUG"


def test_empty_value_rejected():
    with pytest.raises(ConfigError, match="DRIVE_ROOT_FOLDER"):
        Settings.from_env({"DRIVE_ROOT_FOLDER": "  "})


def test_bad_log_level_rejected():
    with pytest.raises(ConfigError, match="LOG_LEVEL"):
        Settings.from_env({"LOG_LEVEL": "LOUD"})


def test_json_formatter_includes_extra_fields():
    record = logging.makeLogRecord({"name": "t", "levelname": "INFO", "msg": "done", "uploaded": 3})
    line = json.loads(JsonFormatter().format(record))
    assert line["msg"] == "done"
    assert line["uploaded"] == 3
    assert line["level"] == "INFO"
