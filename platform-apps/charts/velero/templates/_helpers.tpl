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
{{- $cluster := dig "seaweedfs" "cluster" (dict) $bsl -}}
{{- $storage = dict "s3Url" (printf "http://%s-filer.%s.svc:8333" ($cluster.name | default "seaweedfs") ($cluster.namespace | default "seaweedfs")) "region" "us-east-1" "bucket" "velero" -}}
{{- end -}}
{{- $storage = mergeOverwrite $storage (pick $config "s3Url" "region" "bucket" "prefix" "publicUrl" "insecureSkipTLSVerify") -}}
{{- if eq $backend "external" -}}
{{- range list "s3Url" "region" "bucket" -}}
{{- if not (get $storage .) -}}
{{- fail (printf "backupStorageLocation.config.%s is required for the external backend" .) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- toJson $storage -}}
{{- end -}}
