#!/usr/bin/env bash
# Approve the supply-chain operators' install plan without moving Service Mesh. OLM writes one install plan per
# namespace, and one Manual subscription makes that plan Manual. In openshift-operators the OpenShift ingress
# operator owns servicemeshoperator3, pinned with Manual approval and a startingCSV to the version whose Istio
# its Gateway API runs on (the MaaS gateway sits on it). The newest mesh operator drops that Istio version, so
# a plan that upgrades the mesh operator is never approved. Approved: a plan whose mesh entry, if any, is the
# CSV that is already installed (or the ingress subscription's startingCSV), alongside the new operators.
# Deleting the ingress subscription does not help: the ingress operator recreates it at once, unlinked from the
# running CSV, and every resolution in the namespace fails until that CSV is reinstalled through it.
#   KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/platform/20-operator-plan.sh
set -euo pipefail
: "${KUBECONFIG:?set KUBECONFIG to the AI lab}"
NS=openshift-operators
MESH=servicemeshoperator3
log() { echo "$(date +%T) $*"; }
pinned=$(oc get sub $MESH -n $NS -o jsonpath='{.spec.startingCSV}')
[ -n "$pinned" ] || { log "$MESH has no startingCSV; nothing pins it"; exit 1; }
for i in $(seq 1 60); do
  plans=$(oc get installplan -n $NS -o json | MESH=$MESH PINNED=$pinned python3 -c '
import json, os, sys
for p in json.load(sys.stdin)["items"]:
    names = p["spec"]["clusterServiceVersionNames"]
    mesh = [n for n in names if n.startswith(os.environ["MESH"] + ".")]
    if not p["spec"]["approved"] and len(names) > len(mesh) and all(n == os.environ["PINNED"] for n in mesh):
        print(p["metadata"]["name"])')
  [ -n "$plans" ] && break
  pending=$(oc get sub -n $NS -o jsonpath='{range .items[*]}{.metadata.name}={.status.state}{"\n"}{end}' | grep -v "^$MESH=" | grep -vc AtLatestKnown || true)
  [ "$pending" = 0 ] && { log "every subscription is installed"; exit 0; }
  sleep 10
done
[ -n "$plans" ] || { log "no install plan for the new operators that keeps $MESH at $pinned"; exit 1; }
for p in $plans; do
  log "approve $p: $(oc get installplan "$p" -n $NS -o jsonpath='{.spec.clusterServiceVersionNames}')"
  oc patch installplan "$p" -n $NS --type merge -p '{"spec":{"approved":true}}' >/dev/null
done
for i in $(seq 1 90); do
  pending=$(oc get sub -n $NS -o jsonpath='{range .items[*]}{.metadata.name}={.status.state}{"\n"}{end}' | grep -v "^$MESH=" | grep -vc AtLatestKnown || true)
  [ "$pending" = 0 ] && break
  sleep 10
done
oc get sub -n $NS -o custom-columns=NAME:.metadata.name,STATE:.status.state,CSV:.status.installedCSV
[ "$pending" = 0 ] || { log "$pending subscriptions still installing"; exit 1; }
