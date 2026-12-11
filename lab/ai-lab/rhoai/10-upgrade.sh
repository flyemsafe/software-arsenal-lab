#!/usr/bin/env bash
# Bring OpenShift AI on the AI lab to the head of a 3.x channel (default 3.5), one install plan at a time.
# The lab ships RHOAI 3.2 on fast-3.x with Manual approval, and its Argo CD app openshift-ai-operator would
# put the channel back, so that app's automated sync is removed first. stable-3.5 has no path from 3.3,
# so the subscription moves to stable-3.x, which chains 3.2 -> 3.3 -> 3.4 -> 3.5. After each hop it waits
# for the CSV and prints the DataScienceCluster phase. Reruns on a lab already at the target do nothing.
#   KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/rhoai/10-upgrade.sh [target minor, default 3.5]
set -euo pipefail
: "${KUBECONFIG:?set KUBECONFIG to the AI lab}"
MINOR=${1:-3.5}
NS=redhat-ods-operator
log() { echo "$(date +%T) $*"; }
target=$(oc get packagemanifest rhods-operator -n openshift-marketplace \
  -o jsonpath="{.status.channels[?(@.name==\"stable-$MINOR\")].currentCSV}")
[ -n "$target" ] || { log "no channel stable-$MINOR in the catalog"; exit 1; }
log "target $target"
if oc get application openshift-ai-operator -n openshift-gitops -o jsonpath='{.spec.syncPolicy.automated}' 2>/dev/null | grep -q .; then
  oc patch application openshift-ai-operator -n openshift-gitops --type json -p '[{"op":"remove","path":"/spec/syncPolicy/automated"}]'
fi
oc patch sub rhods-operator -n $NS --type merge -p '{"spec":{"channel":"stable-3.x"}}' >/dev/null
for hop in $(seq 1 12); do
  cur=$(oc get sub rhods-operator -n $NS -o jsonpath='{.status.installedCSV}')
  log "installed $cur"
  [ "$cur" = "$target" ] && { log "DSC $(oc get datasciencecluster -o jsonpath='{.items[0].status.phase}')"; exit 0; }
  plan=""
  for i in $(seq 1 60); do
    plan=$(oc get installplan -n $NS -o json | python3 -c '
import json, sys
for p in json.load(sys.stdin)["items"]:
    if not p["spec"]["approved"]:
        print(p["metadata"]["name"], p["spec"]["clusterServiceVersionNames"][0]); break')
    [ -n "$plan" ] && break
    sleep 10
  done
  [ -n "$plan" ] || { log "no install plan after $cur"; exit 1; }
  set -- $plan
  log "approve $1 -> $2"
  oc patch installplan "$1" -n $NS --type merge -p '{"spec":{"approved":true}}' >/dev/null
  phase=""
  for i in $(seq 1 90); do
    phase=$(oc get csv "$2" -n $NS -o jsonpath='{.status.phase}' 2>/dev/null || true)
    [ "$phase" = Succeeded ] && break
    [ "$phase" = Failed ] && { log "csv $2 Failed"; exit 1; }
    sleep 20
  done
  [ "$phase" = Succeeded ] || { log "csv $2 phase $phase"; exit 1; }
done
log "too many hops"; exit 1
