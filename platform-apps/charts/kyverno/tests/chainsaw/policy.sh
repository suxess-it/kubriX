#!/usr/bin/env bash
# Renders a single policy template of the kyverno chart and applies or deletes it.
# usage: policy.sh apply|delete <template file>
set -euo pipefail
chart="$(cd "$(dirname "$0")/../.." && pwd)"
helm template sx-kyverno "$chart" \
  -f "$chart/values-kubrix-default.yaml" \
  -f "$chart/tests/chainsaw/values-test.yaml" \
  --api-versions kargo.akuity.io/v1alpha1/Project \
  --show-only "templates/$2" \
  | kubectl "$1" -f - $([ "$1" = delete ] && echo --ignore-not-found)
