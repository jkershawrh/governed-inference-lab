{{- define "governed-lab.fullname" -}}
{{- .Release.Name -}}
{{- end -}}

{{- define "governed-lab.labels" -}}
app.kubernetes.io/name: {{ include "governed-lab.fullname" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end -}}
