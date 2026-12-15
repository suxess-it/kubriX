{{/*
Selected object storage backend: seaweedfs (default) or external.
*/}}
{{- define "velero.backend" -}}
{{- $backend := dig "backend" "seaweedfs" (.Values.backupStorageLocation | default dict) -}}
{{- if not (has $backend (list "seaweedfs" "external")) -}}
{{- fail (printf "backupStorageLocation.backend %q is not supported, use seaweedfs or external (see platform-apps/charts/velero/README.md)" $backend) -}}
{{- end -}}
{{- $backend -}}
{{- end -}}

{{/*
Effective storage settings as JSON: backend defaults, overridden by explicit backupStorageLocation.config values.
*/}}
{{- define "velero.storage" -}}
{{- $bsl := .Values.backupStorageLocation | default dict -}}
{{- $config := $bsl.config | default dict -}}
{{- $backend := include "velero.backend" . -}}
{{- $storage := dict -}}
{{- if eq $backend "seaweedfs" -}}
{{- /* endpoint values are meant for another S3; the seaweedfs keys would not work there */ -}}
{{- range list "s3Url" "region" "bucket" "usecaCert" -}}
{{- if get $config . -}}
{{- fail (printf "backupStorageLocation.config.%s is set, but backend is seaweedfs. Set backend: external for your own S3, or remove it (see platform-apps/charts/velero/README.md)" .) -}}
{{- end -}}
{{- end -}}
{{- $cluster := dig "seaweedfs" "cluster" (dict) $bsl -}}
{{- $storage = dict "s3Url" (printf "http://%s-filer.%s.svc:8333" ($cluster.name | default "seaweedfs") ($cluster.namespace | default "seaweedfs")) "bucket" "velero" -}}
{{- end -}}
{{- $storage = mergeOverwrite $storage (pick $config "s3Url" "region" "bucket" "prefix" "publicUrl" "insecureSkipTLSVerify") -}}
{{- /* us-east-1 was the BSL default before, many S3-compatible stores ignore the region */ -}}
{{- $_ := set $storage "region" ($storage.region | default "us-east-1") -}}
{{- if eq $backend "external" -}}
{{- range list "s3Url" "bucket" -}}
{{- if not (get $storage .) -}}
{{- fail (printf "backupStorageLocation.config.%s is required for the external backend" .) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- toJson $storage -}}
{{- end -}}
