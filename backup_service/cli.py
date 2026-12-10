"""Command-line entry point: `backup-service <command>`."""

from __future__ import annotations

import logging

import typer
from googleapiclient.errors import HttpError

from backup_service.auth import AuthError, load_credentials, run_auth_flow
from backup_service.config import ConfigError, Settings
from backup_service.drive import GoogleDriveClient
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


def _fail(message: str, exc: Exception) -> None:
    log.error(message, extra={"error": str(exc)})
    raise typer.Exit(code=1) from exc


def _not_implemented(command: str) -> None:
    log.error("command not implemented yet", extra={"command": command})
    raise typer.Exit(code=1)


@app.command()
def auth() -> None:
    """Run the one-time Google OAuth flow and save token.json."""
    settings = _load_settings()
    try:
        run_auth_flow(settings.credentials_path, settings.token_path)
    except AuthError as exc:
        _fail("login failed", exc)
    log.info("login saved", extra={"token_path": str(settings.token_path)})


@app.command()
def check() -> None:
    """Check Drive access: log in with the saved token and create the root folder."""
    settings = _load_settings()
    try:
        client = GoogleDriveClient(load_credentials(settings.token_path))
        folder_id = client.ensure_folder(settings.drive_root_folder)
    except (AuthError, HttpError) as exc:
        _fail("drive check failed", exc)
    log.info("drive ok", extra={"folder": settings.drive_root_folder, "folder_id": folder_id})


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
