#!/usr/bin/env bash
# Run a backup right now instead of waiting for the next scheduled one.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/lib.sh

job="backup-now-$(date +%s)"
kubectl -n "$NS" create job "$job" --from=cronjob/backup
wait_job "$job"
