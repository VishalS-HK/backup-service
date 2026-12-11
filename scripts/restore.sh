#!/usr/bin/env bash
# Restore a snapshot into ./restored inside the cluster, then compare it with ./data.
# Usage: scripts/restore.sh [SNAPSHOT]   (default: latest; see `backup-service list`)
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/lib.sh
snapshot=${1:-latest}
[[ $snapshot =~ ^(latest|[0-9]{8}T[0-9]{6}Z)$ ]] || {
  echo "snapshot must be 'latest' or a name from \`backup-service list\`, e.g. 20261211T043820Z" >&2
  exit 2
}

# Start from an empty folder so files from an earlier restore can't hide a missing one.
find restored -mindepth 1 -delete

# A Job can't be changed once created, so replace the previous restore Job.
kubectl -n "$NS" delete job restore --ignore-not-found --wait=true
sed "s/value: latest$/value: \"$snapshot\"/" k8s/restore-job.yaml | kubectl apply -f -
wait_job restore

# The pod already verified every file's hash against the manifest. When restoring the
# latest snapshot, also compare with the live folder (older snapshots will differ).
if [[ $snapshot == latest ]]; then
  if diff -r data restored >/dev/null; then
    echo "==> restored/ is identical to data/"
  else
    echo "==> restored/ differs from data/ (did data/ change after the last backup?)"
    diff -rq data restored || true
  fi
fi
