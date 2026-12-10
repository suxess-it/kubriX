#!/usr/bin/env bash
# Rotates the seaweedfs S3 keys of velero (recreates the S3Credentials), waits until ESO has
# templated the new key into velero-cloud-credentials, runs a file system backup and checks
# that neither velero nor node-agent restarted.
# usage: rotate-and-backup.sh <backup-name>
set -euo pipefail
backup="$1"

pods() {
  kubectl -n velero get pods -l 'name in (velero,node-agent)' \
    -o jsonpath='{range .items[*]}{.metadata.uid}:{.status.containerStatuses[0].restartCount}{"\n"}{end}' | sort
}

before="$(pods)"
old="$(kubectl -n velero get s3credentials velero -o jsonpath='{.status.accessKey}')"

manifest="$(kubectl -n velero get s3credentials velero -o json \
  | jq 'del(.metadata.uid, .metadata.resourceVersion, .metadata.creationTimestamp, .metadata.generation, .metadata.managedFields, .status)')"
kubectl -n velero delete s3credentials velero --wait
kubectl apply -f - <<<"$manifest"

for _ in $(seq 90); do
  new="$(kubectl -n velero get s3credentials velero -o jsonpath='{.status.accessKey}')"
  cloud="$(kubectl -n velero get secret velero-cloud-credentials -o jsonpath='{.data.cloud}' | base64 -d)"
  if [[ -n "$new" && "$new" != "$old" && "$cloud" == *"$new"* ]]; then
    break
  fi
  sleep 2
done
if [[ -z "$new" || "$new" == "$old" || "$cloud" != *"$new"* ]]; then
  echo "velero-cloud-credentials didn't get the rotated key" >&2
  exit 1
fi
echo "rotated access key $old -> $new"

kubectl apply -f - <<EOF
apiVersion: velero.io/v1
kind: Backup
metadata:
  name: $backup
  namespace: velero
spec:
  includedNamespaces: [velero-e2e]
  defaultVolumesToFsBackup: true
  ttl: 1h0m0s
EOF
kubectl -n velero wait "backup/$backup" --for=jsonpath='{.status.phase}'=Completed --timeout=180s
# a failed backup never reaches Completed, but report the phase for clarity
kubectl -n velero get "backup/$backup" -o jsonpath='{.status.phase}{"\n"}'

after="$(pods)"
if [[ "$before" != "$after" ]]; then
  printf 'velero pods changed\nbefore:\n%s\nafter:\n%s\n' "$before" "$after" >&2
  exit 1
fi
echo "backup $backup completed with the rotated key, no pod restarted"
