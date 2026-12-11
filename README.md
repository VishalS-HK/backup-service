# Backup Service: Docker + Kubernetes → Google Drive

Backs up a local folder to Google Drive on a schedule. The backup runs in a Docker
container that a Kubernetes CronJob starts. Only new or changed files are uploaded,
yet every snapshot can be restored in full, and every restore is checked file by file
against SHA-256 hashes.

Built for *Cloud Computing (UE21CS351), Problem Statement 5: Backup service using
Docker and Kubernetes*.

## Architecture

```mermaid
flowchart LR
    subgraph mac["Your Mac"]
        data["./data"]
        restored["./restored"]
        token["secrets/token.json"]
    end

    subgraph kind["kind cluster · namespace backup"]
        cron["CronJob backup<br/>every 2 min"] -->|creates| job["Job → Pod<br/>backup-service backup"]
        rjob["Job restore<br/>backup-service restore"]
        pvc1[("PVC backup-data<br/>read-only")]
        pvc2[("PVC backup-restore")]
        secret[["Secret drive-token"]]
        cm[["ConfigMap backup-config"]]
    end

    drive[("Google Drive<br/>Backups/")]

    data -. "extraMount + hostPath PV" .-> pvc1
    restored -. "extraMount + hostPath PV" .-> pvc2
    token -. "kubectl create secret" .-> secret

    pvc1 --> job
    secret --> job
    cm --> job
    job -->|"upload new/changed files"| drive

    drive -->|download + verify| rjob
    secret --> rjob
    rjob --> pvc2
```

### How a backup run works

1. **Scan.** Walk `/data` and compute a SHA-256 hash of every file.
2. **Compare.** Read the newest snapshot's `manifest.json` from Drive and work out what
   was added, changed or deleted. If nothing changed, stop: no empty snapshots.
3. **Upload.** Create a snapshot folder named after the UTC time, for example
   `20261211T053601Z`, and upload only the new and changed files into it.
4. **Commit.** Write `manifest.json` **last**. A run that crashes halfway leaves a folder
   without a manifest, which every later run and restore ignores.

The manifest lists **every** file in the snapshot with its hash, its size and *which
snapshot folder holds its bytes*. An unchanged file isn't uploaded again; its entry just
keeps pointing at the older snapshot. So backups are incremental, but restoring any
snapshot still gives you the complete folder.

```
Backups/
  20261210T100329Z/          first run: every file
    manifest.json
    big.bin
    readme.txt
    notes/…
  20261211T053601Z/          later run: only what changed
    manifest.json            lists all 6 files, 5 of them point at older snapshots
    cron-test.txt
```

### How a restore works

Restore reads a snapshot's manifest, downloads each file from the folder that holds it,
re-hashes it and compares it with the manifest. Any mismatch or missing file fails the
restore (exit code 1). A tampered manifest can't write outside the destination folder.

## Quickstart

Requirements: Python 3.12+, Docker Desktop, `kubectl`, [`kind`](https://kind.sigs.k8s.io/)
(`brew install kind`).

### 1. Google Drive access (one time)

1. In [Google Cloud Console](https://console.cloud.google.com/): create a project and
   enable the **Google Drive API**.
2. Under **Google Auth Platform**, set up the consent screen (External, Testing) and add
   yourself as a test user.
3. Under **Clients**, create an OAuth client of type **Desktop app**, download its JSON
   and save it as `secrets/credentials.json`.
4. Log in once. This opens a browser and saves `secrets/token.json`:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
backup-service auth
backup-service check        # → "drive ok"
```

The app only asks for the `drive.file` scope, so it can see the files it created and
nothing else in your Drive.

> While the OAuth app is in **Testing** mode, Google expires the token after 7 days. If
> you see `token refresh failed`, run `backup-service auth` again (and, for Kubernetes,
> `scripts/cluster-up.sh` to update the Secret).

### 2. Run it locally

```bash
SOURCE_DIR=./data backup-service backup        # one backup
backup-service list                            # snapshots, newest first
backup-service restore --dest ./restored       # restore latest and verify
backup-service restore --dest ./r --snapshot 20261210T100329Z
```

### 3. Run it in Docker

```bash
docker build -t backup-service:dev .
docker run --rm -v "$PWD/secrets:/secrets:ro" -v "$PWD/data:/data:ro" backup-service:dev
docker run --rm -v "$PWD/secrets:/secrets:ro" backup-service:dev list
# outside Kubernetes, repeat every 10 minutes:
docker run -d -v "$PWD/secrets:/secrets:ro" -v "$PWD/data:/data:ro" backup-service:dev backup --interval 600
```

### 4. Run it on Kubernetes (kind)

```bash
./scripts/demo.sh
```

That one command:

1. creates a kind cluster with `./data` and `./restored` mounted into it (`cluster-up.sh`)
2. builds the image and loads it into the cluster
3. applies the namespace, ConfigMap, PVs/PVCs and the `drive-token` Secret
4. schedules the CronJob (every 2 minutes)
5. runs one backup immediately (`backup-now.sh`)
6. restores the latest snapshot into `./restored`, verifies it and compares it with
   `./data` (`restore.sh`)

Then change something and watch the next scheduled run pick it up:

```bash
echo hello > data/new.txt
kubectl -n backup get cronjob,jobs --watch
kubectl -n backup logs job/<job-name>
```

## Operations

| Task                            | Command                                                                                         |
| ------------------------------- | ----------------------------------------------------------------------------------------------- |
| Back up now                     | `scripts/backup-now.sh`                                                                       |
| Restore latest / a snapshot     | `scripts/restore.sh` / `scripts/restore.sh 20261210T100329Z`                                |
| See runs and their status       | `kubectl -n backup get cronjob,jobs`                                                          |
| Read a run's log                | `kubectl -n backup logs job/<job-name>`                                                       |
| Pause / resume backups          | `kubectl -n backup patch cronjob backup -p '{"spec":{"suspend":true}}'` (`false` to resume) |
| Update the token after re-login | `scripts/cluster-up.sh`                                                                       |
| Remove everything               | `kind delete cluster --name backup` (your files stay)                                         |

The schedule is `*/2 * * * *` (every 2 minutes) for the demo. For real use, set it to
`0 2 * * *` (every night at 02:00 UTC) in `k8s/cronjob.yaml`.

### Logging and monitoring

Every log line is one JSON object, so `kubectl logs` output is easy to read and easy to
ship to a log system:

```json
{"ts": "2026-12-11T05:36:10Z", "level": "INFO", "logger": "backup_service.backup",
 "msg": "backup complete", "snapshot": "20261211T053601Z", "uploaded": 1,
 "unchanged": 5, "deleted": 0, "bytes_uploaded": 25, "duration_s": 9.45}
```

Failures show up in Kubernetes itself. A run that fails exits non-zero, is retried twice
(`backoffLimit: 2`), and is then marked **Failed**. The last 5 failed runs are kept for
inspection. `kubectl -n backup get jobs` is the health check, and anything that
watches Job status can alert on it.

## Security

- **The token lives in a Kubernetes Secret**, mounted read-only. It is never in the
  image (`.dockerignore` keeps `secrets/` and `data/` out of the build context) and never
  in Git (`.gitignore`). Only `token.json` goes into the cluster; `credentials.json` is
  only needed for `auth`, which runs on your Mac.
- **Least-privilege Google access:** the `drive.file` scope only reaches files this app
  created.
- **Locked-down pods:** non-root user (uid 10001), read-only root filesystem, no
  privilege escalation, all Linux capabilities dropped, default seccomp profile, CPU and
  memory limits.
- **Read-only source data:** `./data` is mounted read-only at every layer (kind mount,
  PVC and pod), so a backup can't change or delete the files it backs up.
- **Retain policy:** deleting a PVC or the cluster never deletes the folders on your Mac.

## Testing

```bash
ruff check . && ruff format --check . && pytest -q
```

32 tests cover the scanner, manifest diffing, config, the Drive client, backup and
restore. They run against an in-memory fake Drive (`tests/fakes.py`), so they're fast and
never touch the network. Restore tests include corrupted files, missing files and path
traversal attempts.

GitHub Actions runs lint and tests on every push and pull request, builds the Docker
image, and checks that the container starts and fails cleanly without a token.

End-to-end checks run against a real Drive on kind:

| Scenario                              | Result                                                  |
| ------------------------------------- | ------------------------------------------------------- |
| Scheduled run after adding a file     | 1 uploaded, 5 unchanged, new snapshot                   |
| Scheduled run with no changes         | `no changes, skipping snapshot`                       |
| Restore latest                        | 5/5 files verified, `diff -r` identical to `./data` |
| Restore an older snapshot             | 4/4 verified, without the files added later             |
| Restore a snapshot that doesn't exist | Job **Failed**, error `snapshot not found`      |

## How this meets the brief

| Requirement                                                                  | Where                                                                      |
| ---------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| **Week 1:** Google Drive API credentials, `google-api-python-client` | `backup_service/auth.py`, `backup_service/drive.py`                    |
| Dockerfile with dependencies and the script; build the image                 | `Dockerfile` (multi-stage, non-root)                                     |
| Python script that uploads files; can run at regular intervals               | `backup_service/backup.py`; `backup --interval N`                      |
| **Week 2:** CronJob that runs the container on a schedule              | `k8s/cronjob.yaml`                                                       |
| PVC so the container can reach the data                                      | `k8s/storage.yaml`, `scripts/cluster-up.sh`                            |
| Logging; optional failure monitoring                                         | JSON logs (`backup_service/log.py`), Job status + retries                |
| Credentials in Kubernetes Secrets                                            | `drive-token` Secret, read-only mount                                    |
| Test backups for data integrity; validate recovery                           | SHA-256 verified restore, `k8s/restore-job.yaml`, `scripts/restore.sh` |

## Design decisions

- **Hashes, not timestamps, decide what changed.** Modification times change when files
  are copied or touched without their content changing. A SHA-256 hash only changes when
  the bytes do, and the same hash is then used to verify restores.
- **Snapshots reference older snapshots** instead of copying unchanged files. That makes
  backups fast and small, while every snapshot can still be restored in full.
- **The manifest is written last**, as a commit marker. There is no locking or cleanup
  step: an unfinished snapshot simply has no manifest and is ignored.
- **The CronJob only schedules; the program runs once and exits.** Kubernetes handles
  retries, history, timeouts and overlapping runs (`concurrencyPolicy: Forbid`). The
  `--interval` loop exists only for plain Docker.
- **OAuth user login, not a service account.** A service account's files live in its own
  Drive, not yours. The OAuth refresh token lets the pod act as you, limited to
  `drive.file`.
- **The Drive code sits behind a small interface** (`DriveClient`), so backup and restore
  are tested against a fake without network access.
- **Every setting is an environment variable**, so the same image runs on a laptop, in
  Docker and in Kubernetes (from a ConfigMap).

## Limitations

- **No retention policy.** Snapshots are never deleted. They can't simply be removed one
  at a time, because later snapshots point at files stored in earlier ones.
- **Single node, local data.** The PVs are `hostPath` volumes on a one-node kind
  cluster. On a real cluster, use a storage class or NFS for the source data.
- **Files are stored unencrypted in Drive.** Encrypting before upload would protect
  backups if the Google account were compromised.
- **The token must be refreshed weekly** while the OAuth app is in Testing mode.

## Project layout

```
backup_service/
  cli.py          commands: auth, check, backup, restore, list
  config.py       settings from environment variables
  auth.py         OAuth login and token loading
  drive.py        Google Drive client (+ DriveClient interface)
  scanner.py      walk a folder, hash every file
  manifest.py     snapshot manifest and diffing
  backup.py       one backup run
  restore.py      restore + verification, list snapshots
  log.py          JSON logging
tests/            pytest, with an in-memory fake Drive
Dockerfile        multi-stage image, non-root
k8s/
  namespace.yaml  namespace "backup"
  config.yaml     ConfigMap: Drive folder name, log level
  storage.yaml    PVs/PVCs for ./data (read-only) and ./restored
  cronjob.yaml    scheduled backups
  restore-job.yaml  one-off verified restore
scripts/
  demo.sh         everything, end to end
  cluster-up.sh   kind cluster, image, manifests, Secret (safe to re-run)
  backup-now.sh   run a backup immediately
  restore.sh      restore a snapshot into ./restored and compare
```

## Configuration

| Env var               | Default (in the image)        | Purpose                          |
| --------------------- | ----------------------------- | -------------------------------- |
| `SOURCE_DIR`        | `/data`                     | Folder to back up                |
| `DRIVE_ROOT_FOLDER` | `Backups`                   | Top-level folder in Drive        |
| `TOKEN_PATH`        | `/secrets/token.json`       | OAuth token (from `auth`)      |
| `CREDENTIALS_PATH`  | `/secrets/credentials.json` | OAuth client (only for `auth`) |
| `LOG_LEVEL`         | `INFO`                      | DEBUG / INFO / WARNING / ERROR   |

Outside the image, `TOKEN_PATH` and `CREDENTIALS_PATH` default to `secrets/…` relative
to the current folder.
