#!/usr/bin/env bash
# Point the Intelligent Assistant at a model on this cluster, through the OpenShift AI MaaS gateway:
# mint a MaaS token from maas-api with the caller's OpenShift token and write it with the model URL to the
# rhdh21-llm Secret. No token touches disk or stdout.
#   20-llm-secret.sh [model]   default gpt-oss-20b; TOKEN_TTL (default 720h) sets the MaaS token lifetime
set -euo pipefail
: "${KUBECONFIG:?set KUBECONFIG to the AI lab}"
MODEL=${1:-gpt-oss-20b}
host=$(oc get gateway maas-default-gateway -n openshift-ingress -o jsonpath='{.spec.listeners[?(@.name=="https")].hostname}')
token=$(OC_TOKEN=$(oc whoami -t) HOST=$host TTL=${TOKEN_TTL:-720h} python3 -c '
import json, os, urllib.request
e = os.environ
req = urllib.request.Request("https://" + e["HOST"] + "/maas-api/v1/tokens",
    data=json.dumps({"expiration": e["TTL"]}).encode(),
    headers={"Authorization": "Bearer " + e["OC_TOKEN"], "Content-Type": "application/json"})
print(json.load(urllib.request.urlopen(req, timeout=60))["token"])')
oc create secret generic rhdh21-llm -n rhdh21 \
  --from-literal=VLLM_URL="https://$host/llm/$MODEL/v1" --from-file=VLLM_API_KEY=<(printf %s "$token") \
  --from-literal=VLLM_TLS_VERIFY=true --dry-run=client -o yaml | oc apply -f - >/dev/null
echo "rhdh21-llm -> $MODEL through the MaaS gateway"
