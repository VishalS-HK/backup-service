# Backup Service: Docker + Kubernetes → Google Drive

Backs up a local folder to Google Drive on a schedule. It runs as a Docker
container that a Kubernetes CronJob starts, and only new or changed files are
uploaded, detected by comparing SHA-256 hashes.

> 🚧 Work in progress. Built PR by PR.

## Development

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
ruff check . && pytest
backup-service --help
```

## Configuration

| Env var             | Default                      | Purpose                       |
|---------------------|------------------------------|-------------------------------|
| `SOURCE_DIR`        | `/data`                      | Folder to back up             |
| `DRIVE_ROOT_FOLDER` | `Backups`                    | Top-level folder in Drive     |
| `TOKEN_PATH`        | `secrets/token.json`         | OAuth token (from `auth`)     |
| `CREDENTIALS_PATH`  | `secrets/credentials.json`   | OAuth client from GCP console |
| `LOG_LEVEL`         | `INFO`                       | DEBUG / INFO / WARNING / ERROR|
