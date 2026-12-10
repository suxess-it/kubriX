{{/*
Selected object storage backend for the federated store: seaweedfs (default) or external.
*/}}
{{- define "kubecost.backend" -}}
{{- $backend := dig "backend" "seaweedfs" (.Values.storage | default dict) -}}
{{- if not (has $backend (list "seaweedfs" "external")) -}}
{{- fail (printf "storage.backend %q is not supported, use seaweedfs or external (see platform-apps/charts/kubecost/README.md)" $backend) -}}
{{- end -}}
{{- $backend -}}
{{- end -}}

{{/*
federated-store.yaml (thanos objstore format) with ESO template placeholders for the keys.
Pass a dict with endpoint, region, bucket and optionally insecure and caFile.
*/}}
{{- define "kubecost.federatedStore" -}}
type: S3
config:
  bucket: {{ .bucket }}
  endpoint: {{ .endpoint }}
  region: {{ .region }}
  {{- if .insecure }}
  insecure: true
  {{- end }}
  access_key: "{{ `{{ .aws_access_key_id }}` }}"
  secret_key: "{{ `{{ .aws_secret_access_key }}` }}"
  {{- with .caFile }}
  http_config:
    tls_config:
      ca_file: {{ . }}
  {{- end }}
{{- end -}}
