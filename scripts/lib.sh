# Shared helpers for the scripts in this folder. Source it, don't run it.
NS=backup

# wait_job NAME: wait until the Job finishes, print its logs, and fail if the Job failed.
wait_job() {
  local job=$1 state=""
  echo "==> waiting for job/$job"
  for _ in $(seq 1 180); do
    state=$(kubectl -n "$NS" get job "$job" \
      -o jsonpath='{.status.conditions[?(@.status=="True")].type}' 2>/dev/null || true)
    [[ $state == *Complete* || $state == *Failed* ]] && break
    sleep 2
  done
  kubectl -n "$NS" logs "job/$job" --all-containers || true
  [[ $state == *Complete* ]] || { echo "job/$job did not complete (state: ${state:-timeout})" >&2; return 1; }
}
