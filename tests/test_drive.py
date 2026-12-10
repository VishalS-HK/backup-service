import pytest
from fakes import FakeDriveClient

from backup_service.auth import AuthError, load_credentials, run_auth_flow
from backup_service.drive import ensure_folder_path, quote


def test_quote_escapes_quotes_and_backslashes():
    assert quote("it's") == r"'it\'s'"
    assert quote("a\\b") == r"'a\\b'"


def test_ensure_folder_path_creates_nested_folders_once():
    client = FakeDriveClient()
    root = client.ensure_folder("Backups")
    cache: dict = {}

    first = ensure_folder_path(client, root, "docs/2024", cache)
    again = ensure_folder_path(client, root, "docs/2024", {})  # fresh cache: found, not duplicated

    assert first == again
    assert client.path_of(first) == "Backups/docs/2024"
    assert sum(i["folder"] for i in client.items.values()) == 3
    assert ensure_folder_path(client, root, "", cache) == root


def test_fake_upload_download_round_trip(tmp_path):
    client = FakeDriveClient()
    root = client.ensure_folder("Backups")
    src = tmp_path / "a.txt"
    src.write_bytes(b"hello")

    file_id = client.upload_file(src, "a.txt", root)
    client.download_file(file_id, tmp_path / "out" / "a.txt")

    assert (tmp_path / "out" / "a.txt").read_bytes() == b"hello"
    assert client.list_children(root) == {"a.txt": file_id}
    assert client.file_paths() == {"Backups/a.txt"}


def test_missing_token_tells_you_to_run_auth(tmp_path):
    with pytest.raises(AuthError, match="backup-service auth"):
        load_credentials(tmp_path / "token.json")


def test_missing_client_file_is_reported(tmp_path):
    with pytest.raises(AuthError, match="OAuth client file not found"):
        run_auth_flow(tmp_path / "credentials.json", tmp_path / "token.json")
