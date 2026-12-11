#!/usr/bin/env bash
# Set up the local kind cluster and everything the backup pods need:
# the image, namespace, config, storage for ./data and ./restored, and the Drive token Secret.
#
# Safe to re-run. Re-run it after `backup-service auth` to put the new token in the cluster.
set -euo pipefail
cd "$(dirname "$0")/.."

CLUSTER=backup
IMAGE=backup-service:dev
NS=backup

for tool in docker kind kubectl; do
  command -v "$tool" >/dev/null || { echo "missing tool: $tool" >&2; exit 1; }
done
[[ -f secrets/token.json ]] || { echo "secrets/token.json not found: run 'backup-service auth' first" >&2; exit 1; }
mkdir -p restored

if ! kind get clusters | grep -qx "$CLUSTER"; then
  # kind needs absolute paths for extraMounts, so the config is written here with $PWD.
  # The mounts are fixed when the cluster is created: if you move the repo, delete the
  # cluster (kind delete cluster --name backup) and run this again.
  kind create cluster --name "$CLUSTER" --config - <<EOF
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
    extraMounts:
      - hostPath: $PWD/data
        containerPath: /mnt/backup-data
        readOnly: true
      - hostPath: $PWD/restored
        containerPath: /mnt/backup-restore
EOF
fi
kubectl config use-context "kind-$CLUSTER" >/dev/null

echo "==> building and loading $IMAGE"
docker build -q -t "$IMAGE" . >/dev/null
kind load docker-image "$IMAGE" --name "$CLUSTER"

echo "==> applying manifests"
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/config.yaml -f k8s/storage.yaml

# Only token.json goes in: credentials.json is needed just for `auth`, which runs on the Mac.
kubectl -n "$NS" create secret generic drive-token \
  --from-file=token.json=secrets/token.json \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl -n "$NS" get pvc
