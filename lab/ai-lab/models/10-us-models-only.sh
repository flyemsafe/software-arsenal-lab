#!/usr/bin/env bash
# Defense demos show US-made models only (Granite, gpt-oss, Llama). The lab's own bootstrap serves
# qwen3-4b-instruct; remove every Qwen or DeepSeek LLMInferenceService so /v1/models, the OpenShift AI
# dashboard and the Developer Hub assistant never list one. The lab's Argo CD app `models` would recreate
# it, so that app's automated sync is removed first.
#   KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/models/10-us-models-only.sh
set -euo pipefail
: "${KUBECONFIG:?set KUBECONFIG to the AI lab}"
if oc get application models -n openshift-gitops -o jsonpath='{.spec.syncPolicy.automated}' 2>/dev/null | grep -q .; then
  oc patch application models -n openshift-gitops --type json -p '[{"op":"remove","path":"/spec/syncPolicy/automated"}]'
fi
oc get llminferenceservices -A -o jsonpath='{range .items[*]}{.metadata.namespace} {.metadata.name}{"\n"}{end}' |
  grep -iE ' (qwen|deepseek)' | while read -r ns name; do
    oc delete llminferenceservice "$name" -n "$ns"
  done
oc get llminferenceservices -A
