#!/usr/bin/env bash
# From inside each running Dev Spaces workspace, list the models OpenShift AI serves ($MAAS_URL/v1/models) and
# ask the workspace's model one question ($OPENAI_BASE_URL/chat/completions), with the variables
# 10-model-env.sh mounts. Then try an outside model endpoint, which the egress firewall should refuse.
# The token stays inside the workspace.
#   KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/devspaces/20-check-models.sh
set -euo pipefail
: "${KUBECONFIG:?set KUBECONFIG to the AI lab}"
CHECK='
set -u
printf "models:   "; curl -sS -m 30 -H "Authorization: Bearer $OPENAI_API_KEY" "$MAAS_URL/v1/models" \
  | python3 -c "import json,sys; print(sorted(m[\"id\"] for m in json.load(sys.stdin)[\"data\"]))"
printf "chat:     "; curl -sS -m 120 -H "Authorization: Bearer $OPENAI_API_KEY" -H "Content-Type: application/json" \
  -d "{\"model\":\"$OPENAI_MODEL\",\"max_tokens\":300,\"messages\":[{\"role\":\"user\",\"content\":\"Reply with the single word: ready\"}]}" \
  "$OPENAI_BASE_URL/chat/completions" | python3 -c "import json,sys; print(json.load(sys.stdin)[\"choices\"][0][\"message\"][\"content\"])"
printf "outside:  "; curl -sS -m 10 -o /dev/null -w "HTTP %{http_code}\n" https://api.openai.com/v1/models 2>&1 | tail -1
'
oc get devworkspaces -A -o jsonpath='{range .items[*]}{.metadata.namespace} {.status.devworkspaceId} {.status.phase}{"\n"}{end}' |
while read -r ns id phase; do
  echo "== $ns ($phase)"
  [ "$phase" = Running ] || continue
  pod=$(oc get pods -n "$ns" -l controller.devfile.io/devworkspace_id="$id" -o name | head -1)
  container=$(oc get "$pod" -n "$ns" -o jsonpath='{.spec.containers[0].name}')
  oc exec -n "$ns" "$pod" -c "$container" -- bash -c "$CHECK" </dev/null
done
