#!/usr/bin/env bash
# Installs ESO, SeaweedFS and velero (backend seaweedfs) with the kubriX values into the current kube context.
# No OpenBao: the kopia repository password is created as a plain secret.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
charts="$(cd "$here/../../.." && pwd)"
velero="$charts/velero"
seaweedfs="$charts/seaweedfs"

helm repo add external-secrets https://charts.external-secrets.io --force-update >/dev/null
helm dependency update "$velero"
helm dependency update "$seaweedfs"

# the operator creates a Role in every watched namespace
for ns in seaweedfs velero; do
  kubectl create namespace "$ns" --dry-run=client -o yaml | kubectl apply -f -
done
kubectl -n velero create secret generic velero-repo-credentials \
  --from-literal=repository-password=chainsaw --dry-run=client -o yaml | kubectl apply -f -

# webhooks need cert-manager, which this test doesn't install
helm upgrade --install external-secrets external-secrets/external-secrets \
  --version "$(yq '.dependencies[0].version' "$charts/external-secrets/Chart.yaml")" \
  --namespace external-secrets --create-namespace --wait --timeout 5m \
  --set webhook.create=false \
  --set certController.create=false \
  --set crds.conversion.enabled=false &
eso=$!
helm upgrade --install seaweedfs-operator "$seaweedfs"/charts/seaweedfs-operator-*.tgz \
  --namespace seaweedfs --wait --timeout 5m \
  -f <(yq '."seaweedfs-operator"' "$seaweedfs/values-kubrix-default.yaml") \
  -f <(yq '."seaweedfs-operator"' "$seaweedfs/values-consumer-velero.yaml") \
  -f <(yq '."seaweedfs-operator"' "$seaweedfs/values-kind-security.yaml") \
  --set webhook.enabled=false \
  --set serviceMonitor.enabled=false &
operator=$!
wait "$eso"
wait "$operator"

# only the cluster and the consumer grants; ingresses, admin UI and the traefik middleware aren't needed
helm template sx-seaweedfs "$seaweedfs" \
  -s templates/seaweed.yaml -s templates/reference-grants.yaml \
  -f "$seaweedfs/values-kubrix-default.yaml" \
  -f "$seaweedfs/values-consumer-velero.yaml" \
  --set seaweed.admin=null \
  --set seaweed.filer.ingress=null \
  --set seaweed.volume.storage=1Gi \
  | kubectl apply -n seaweedfs -f -

# no --wait: the OpenBao-backed repo ExternalSecret never gets ready here
helm upgrade --install sx-velero "$velero" --namespace velero --timeout 10m \
  -f "$velero/values-kubrix-default.yaml" \
  -f "$here/values-test.yaml"
kubectl -n velero rollout status deployment/velero --timeout 5m
kubectl -n velero rollout status daemonset/node-agent --timeout 5m
