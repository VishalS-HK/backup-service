"""Command-line entry point: `backup-service <command>`."""

from __future__ import annotations

import logging
import time
from pathlib import Path

import typer
from googleapiclient.errors import HttpError

from backup_service.auth import AuthError, load_credentials, run_auth_flow
from backup_service.backup import run_backup
from backup_service.config import ConfigError, Settings
from backup_service.drive import GoogleDriveClient
from backup_service.log import setup_logging
from backup_service.restore import RestoreError, list_snapshots
from backup_service.restore import restore as run_restore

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
def backup(
    interval: int = typer.Option(
        0, help="Repeat every N seconds (for plain Docker). 0 = run once and exit."
    ),
) -> None:
    """Back up SOURCE_DIR to Google Drive (only new/changed files)."""
    settings = _load_settings()
    while True:
        try:
            client = GoogleDriveClient(load_credentials(settings.token_path))
            run_backup(client, settings.source_dir, settings.drive_root_folder)
        except (AuthError, HttpError, OSError) as exc:
            if not interval:
                _fail("backup failed", exc)
            log.error("backup failed, will retry next interval", extra={"error": str(exc)})
        if not interval:
            return
        time.sleep(interval)


@app.command()
def restore(
    dest: Path = typer.Option(..., help="Folder to restore into."),
    snapshot: str = typer.Option("latest", help="Snapshot name from `list`, or 'latest'."),
) -> None:
    """Restore a snapshot from Google Drive and verify every file's hash."""
    settings = _load_settings()
    try:
        client = GoogleDriveClient(load_credentials(settings.token_path))
        result = run_restore(client, settings.drive_root_folder, snapshot, dest)
    except (AuthError, HttpError, OSError, RestoreError) as exc:
        _fail("restore failed", exc)
    if not result.ok:
        raise typer.Exit(code=1)


@app.command(name="list")
def list_cmd() -> None:
    """List finished snapshots in Google Drive, newest first."""
    settings = _load_settings()
    try:
        client = GoogleDriveClient(load_credentials(settings.token_path))
        snapshots = list_snapshots(client, settings.drive_root_folder)
    except (AuthError, HttpError) as exc:
        _fail("list failed", exc)
    if not snapshots:
        typer.echo("no snapshots yet")
    for i, s in enumerate(snapshots):
        latest = "  (latest)" if i == 0 else ""
        typer.echo(f"{s.name}  {s.files:>6} files  {s.total_bytes / 1e6:>9.1f} MB{latest}")


if __name__ == "__main__":
    app()
