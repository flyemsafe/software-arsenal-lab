#!/usr/bin/env bash
# Room for Trusted Profile Analyzer's PostgreSQL. The chart caps it at 250m CPU; while the importers load the
# CVE, OSV and Red Hat CSAF feeds it sits at that cap, its 1-second readiness probe times out, and the TPA
# server drops out of service. The app-of-apps chart passes no resources to tpa-prerequisites, so this sets
# them on that child Application, which syncs itself; the parent (platform) does not auto-sync, so the
# value stays until 10-supply-chain.sh runs again, and site.yml runs this right after it.
#   KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/platform/30-tpa-database.sh
set -euo pipefail
: "${KUBECONFIG:?set KUBECONFIG to the AI lab}"
oc patch application trusted-profile-analyzer-prerequisites -n openshift-gitops --type merge -p \
  '{"spec":{"source":{"helm":{"valuesObject":{"resources":{"requests":{"cpu":"500m","memory":"1Gi"},"limits":{"cpu":"2","memory":"2Gi"}}}}}}}'
oc rollout status deployment/tpa-postgresql -n trusted-profile-analyzer --timeout=10m
oc rollout status deployment/server -n trusted-profile-analyzer --timeout=10m
