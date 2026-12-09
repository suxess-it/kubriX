#!/usr/bin/env bash
# Renders a single policy template of the kyverno chart and applies or deletes it.
# usage: policy.sh apply|delete <template file> [extra helm template args, e.g. --set ...]
set -euo pipefail
chart="$(cd "$(dirname "$0")/../.." && pwd)"
action="$1"
template="$2"
shift 2
helm template sx-kyverno "$chart" \
  -f "$chart/values-kubrix-default.yaml" \
  -f "$chart/tests/chainsaw/values-test.yaml" \
  --api-versions kargo.akuity.io/v1alpha1/Project \
  --show-only "templates/$template" \
  "$@" \
  | kubectl "$action" -f - $([ "$action" = delete ] && echo --ignore-not-found)
