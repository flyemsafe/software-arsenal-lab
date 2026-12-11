#!/usr/bin/env bash
# Create the rhdh21-mcp Secret once: a random static token the Intelligent Assistant presents to the hub's own
# MCP server (backend.auth.externalAccess subject mcp-clients). Reruns keep the existing token. Never printed.
set -euo pipefail
: "${KUBECONFIG:?set KUBECONFIG to the AI lab}"
if oc get secret rhdh21-mcp -n rhdh21 >/dev/null 2>&1; then echo "rhdh21-mcp exists"; exit 0; fi
oc create secret generic rhdh21-mcp -n rhdh21 --from-literal=MCP_TOKEN="$(openssl rand -hex 32)" >/dev/null
echo "rhdh21-mcp created"
