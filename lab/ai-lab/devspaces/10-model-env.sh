#!/usr/bin/env bash
# Give every Dev Spaces user namespace the cluster's own model: a Secret in each one that the
# DevWorkspace controller mounts as environment variables (OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL,
# MAAS_URL), so Continue, the openai SDK or curl in the workspace reach gpt-oss-20b through the OpenShift AI
# MaaS gateway. One MaaS token per namespace, minted with the caller's OpenShift token. No token touches disk
# or stdout. Running workspaces restart to pick the variables up.
#   KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/devspaces/10-model-env.sh [model]
#   TOKEN_TTL (default 720h) sets the MaaS token lifetime.
set -euo pipefail
: "${KUBECONFIG:?set KUBECONFIG to the AI lab}"
MODEL=${1:-gpt-oss-20b}
host=$(oc get gateway maas-default-gateway -n openshift-ingress -o jsonpath='{.spec.listeners[?(@.name=="https")].hostname}')
# Every Dev Spaces user namespace, with or without a workspace yet (guests/ makes some ahead of use).
mapfile -t NAMESPACES < <(oc get ns -l app.kubernetes.io/component=workspaces-namespace -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}')
for ns in "${NAMESPACES[@]}"; do
  token=$(OC_TOKEN=$(oc whoami -t) HOST=$host TTL=${TOKEN_TTL:-720h} python3 -c '
import json, os, urllib.request
e = os.environ
req = urllib.request.Request("https://" + e["HOST"] + "/maas-api/v1/tokens",
    data=json.dumps({"expiration": e["TTL"]}).encode(),
    headers={"Authorization": "Bearer " + e["OC_TOKEN"], "Content-Type": "application/json"})
print(json.load(urllib.request.urlopen(req, timeout=60))["token"])')
  oc create secret generic openshift-ai-model -n "$ns" \
    --from-literal=OPENAI_BASE_URL="https://$host/llm/$MODEL/v1" --from-literal=OPENAI_MODEL="$MODEL" \
    --from-literal=MAAS_URL="https://$host" --from-file=OPENAI_API_KEY=<(printf %s "$token") \
    --dry-run=client -o json | python3 -c '
import json, sys
s = json.load(sys.stdin)
s["metadata"]["labels"] = {"controller.devfile.io/mount-to-devworkspace": "true",
                           "controller.devfile.io/watch-secret": "true"}
s["metadata"]["annotations"] = {"controller.devfile.io/mount-as": "env"}
json.dump(s, sys.stdout)' | oc apply -f - >/dev/null
  echo "$ns: openshift-ai-model -> $MODEL through the MaaS gateway"
done
