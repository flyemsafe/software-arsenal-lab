#!/usr/bin/env bash
# Add one bare-metal AWS worker so OpenShift Virtualization can run the edge VMs on the AI lab.
# Clones the first plain worker MachineSet (same AMI, subnet, security groups and zone) under the
# name <infra>-worker-metal-<zone>, with the instance type in METAL_TYPE (default m5.metal).
#   KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/virt/10-metal-machineset.sh
set -euo pipefail
METAL_TYPE=${METAL_TYPE:-m5.metal}
NS=openshift-machine-api
src=$(oc get machineset -n $NS -o name | grep -v -e gpu -e metal | head -1)
oc get "$src" -n $NS -o json | METAL_TYPE=$METAL_TYPE python3 -c '
import json, os, sys
m = json.load(sys.stdin)
zone = m["spec"]["template"]["spec"]["providerSpec"]["value"]["placement"]["availabilityZone"]
infra = m["metadata"]["labels"]["machine.openshift.io/cluster-api-cluster"]
name = f"{infra}-worker-metal-{zone}"
for k in ("uid", "resourceVersion", "creationTimestamp", "generation", "annotations", "managedFields"):
    m["metadata"].pop(k, None)
m.pop("status", None)
m["metadata"]["name"] = name
m["spec"]["replicas"] = 1
m["spec"]["selector"]["matchLabels"]["machine.openshift.io/cluster-api-machineset"] = name
t = m["spec"]["template"]
t["metadata"]["labels"]["machine.openshift.io/cluster-api-machineset"] = name
t["spec"].setdefault("metadata", {}).setdefault("labels", {})["node-role.kubernetes.io/metal"] = ""
pv = t["spec"]["providerSpec"]["value"]
pv["instanceType"] = os.environ["METAL_TYPE"]
pv["blockDevices"][0]["ebs"]["volumeSize"] = 200
json.dump(m, sys.stdout)' | oc apply -f -
oc get machineset -n $NS | grep metal
