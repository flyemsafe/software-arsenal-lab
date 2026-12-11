#!/usr/bin/env bash
# Block internet egress from Developer Hub 2.1 and every Dev Spaces user namespace, so the only model they can
# reach is the one this cluster serves through the OpenShift AI MaaS gateway.
#
# One OVN EgressFirewall per namespace. Allowed, in order:
#   - the VPC machine network (API server, nodes, the cluster's load balancers on private addresses)
#   - every host the cluster serves on its apps domain (route hosts and Gateway listener hostnames, such
#     as the MaaS gateway and the hub's own route). Named one by one: a wildcard dnsName needs the
#     DNSNameResolver feature gate, which this cluster does not run. Rerun after adding routes.
#   - any host the hub's app-config names outside the apps domain (GitLab, SonarQube on another lab)
#   - the registries the dynamic-plugin init container pulls plugin images and the plugin catalog index from,
#     and access.redhat.com, where skopeo reads the catalog index's sigstore signature. dnsName rules track the
#     addresses OVN resolves, and quay.io, ghcr.io and their CDNs rotate through more than that, so pulls
#     can still time out here. The hub keeps installed plugins on a volume (rhdh21/11-plugin-cache.yaml) and
#     restarts without pulling; install a new plugin before running this script.
# Everything else (0.0.0.0/0) is denied. Pod and service traffic inside the cluster is not affected.
#   KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/egress/egress-firewall.sh [namespace ...]
set -euo pipefail
: "${KUBECONFIG:?set KUBECONFIG to the AI lab}"
NAMESPACES=("$@")
[ ${#NAMESPACES[@]} -gt 0 ] || mapfile -t NAMESPACES < <(
  { echo rhdh21; oc get ns -l app.kubernetes.io/component=workspaces-namespace -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}'; } | sort -u)
apps=$(oc get ingresses.config.openshift.io cluster -o jsonpath='{.spec.domain}')
machine=$(oc get cm cluster-config-v1 -n kube-system -o jsonpath='{.data.install-config}' \
  | python3 -c 'import sys, yaml; print(" ".join(n["cidr"] for n in yaml.safe_load(sys.stdin)["networking"]["machineNetwork"]))')
config_hosts=$(oc get cm rhdh21-app-config -n rhdh21 -o jsonpath='{.data}' | APPS=$apps python3 -c '
import os, re, sys
apps = os.environ["APPS"]
hosts = {h for h in re.findall(r"https?://([A-Za-z0-9.-]+\.[A-Za-z]{2,})", sys.stdin.read())
         if not h.endswith("." + apps) and not h.endswith(".svc") and not h.endswith(".cluster.local")}
print(" ".join(sorted(hosts)))')
apps_hosts=$({ oc get routes -A -o jsonpath='{range .items[*]}{.spec.host}{"\n"}{end}'
  oc get gateways.gateway.networking.k8s.io -A -o jsonpath='{range .items[*].spec.listeners[*]}{.hostname}{"\n"}{end}'; } \
  | grep -F ".$apps" | grep -v '^\*' | sort -u | tr '\n' ' ')
REGISTRIES="access.redhat.com ghcr.io pkg-containers.githubusercontent.com registry.redhat.io registry.access.redhat.com quay.io cdn01.quay.io cdn02.quay.io cdn03.quay.io"
for ns in "${NAMESPACES[@]}"; do
  MACHINE=$machine HOSTS="$apps_hosts $config_hosts $REGISTRIES" NS=$ns python3 -c '
import json, os
e = os.environ
rules = [{"type": "Allow", "to": {"cidrSelector": c}} for c in e["MACHINE"].split()]
rules += [{"type": "Allow", "to": {"dnsName": h}} for h in e["HOSTS"].split()]
rules.append({"type": "Deny", "to": {"cidrSelector": "0.0.0.0/0"}})
print(json.dumps({"apiVersion": "k8s.ovn.org/v1", "kind": "EgressFirewall",
                  "metadata": {"name": "default", "namespace": e["NS"]}, "spec": {"egress": rules}}))' | oc apply -f -
done
oc get egressfirewall -A
