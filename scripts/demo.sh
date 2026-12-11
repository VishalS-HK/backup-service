#!/usr/bin/env bash
# The whole thing, end to end: cluster → scheduled backups → backup now → restore + verify.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/lib.sh

./scripts/cluster-up.sh

echo "==> scheduling backups"
kubectl apply -f k8s/cronjob.yaml
kubectl -n "$NS" get cronjob backup

./scripts/backup-now.sh
./scripts/restore.sh latest

cat <<'EOF'

Demo done. The CronJob keeps backing up every 2 minutes. Try:
  echo hello > data/new.txt                 # change something, wait ≤2 min (or scripts/backup-now.sh)
  kubectl -n backup get cronjob,jobs        # see the runs
  kubectl -n backup logs job/<job-name>     # read one run's log
  kubectl -n backup patch cronjob backup -p '{"spec":{"suspend":true}}'   # pause backups
  kind delete cluster --name backup         # remove everything (your files stay)
EOF
