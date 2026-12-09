#!/usr/bin/env bash
# Installs the Kyverno dependency of the kyverno chart with the kubriX values into the current kube context.
set -euo pipefail
chart="$(cd "$(dirname "$0")/../.." && pwd)"
helm dependency update "$chart"
helm upgrade --install kyverno "$chart"/charts/kyverno-*.tgz \
  --namespace kyverno --create-namespace --wait --timeout 10m \
  -f <(yq ea '. as $f ireduce ({}; . * $f) | .kyverno' "$chart/values.yaml" "$chart/values-kubrix-default.yaml") \
  --set admissionController.serviceMonitor.enabled=false \
  --set backgroundController.serviceMonitor.enabled=false \
  --set cleanupController.serviceMonitor.enabled=false \
  --set reportsController.serviceMonitor.enabled=false
