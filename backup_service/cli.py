"""Command-line entry point: `backup-service <command>`."""

from __future__ import annotations

import logging

import typer

from backup_service.config import ConfigError, Settings
from backup_service.log import setup_logging

app = typer.Typer(help="Incremental folder backup to Google Drive.", no_args_is_help=True)
log = logging.getLogger("backup_service")


def _load_settings() -> Settings:
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        typer.echo(f"config error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    setup_logging(settings.log_level)
    return settings


def _not_implemented(command: str) -> None:
    log.error("command not implemented yet", extra={"command": command})
    raise typer.Exit(code=1)


@app.command()
def auth() -> None:
    """Run the one-time Google OAuth flow and save token.json."""
    _load_settings()
    _not_implemented("auth")


@app.command()
def backup() -> None:
    """Back up SOURCE_DIR to Google Drive (only new/changed files)."""
    _load_settings()
    _not_implemented("backup")


@app.command()
def restore() -> None:
    """Restore a snapshot from Google Drive and verify file hashes."""
    _load_settings()
    _not_implemented("restore")


@app.command(name="list")
def list_snapshots() -> None:
    """List snapshots stored in Google Drive."""
    _load_settings()
    _not_implemented("list")


if __name__ == "__main__":
    app()
