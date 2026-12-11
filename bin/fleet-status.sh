#!/usr/bin/env bash
# Read-only: Fleet Readiness Argo apps, build namespace resources, pipeline runs, task runs, and app pods. No hostnames.
set -u
export KUBECONFIG=~/.kube/lab-adv-app-platform.config
echo "== Argo apps"; oc get applications.argoproj.io -n rhdh-gitops -o custom-columns=NAME:.metadata.name,SYNC:.status.sync.status,HEALTH:.status.health.status --no-headers | grep fleet
echo "== Argo build app conditions / failing resources"
oc get applications.argoproj.io fleet-readiness-build -n rhdh-gitops -o jsonpath='{range .status.conditions[*]}{.type}: {.message}{"\n"}{end}' | cut -c1-300
oc get applications.argoproj.io fleet-readiness-build -n rhdh-gitops -o jsonpath='{range .status.resources[?(@.status!="Synced")]}{.kind}/{.name} {.status} {.health.status}{"\n"}{end}'
oc get applications.argoproj.io fleet-readiness-build -n rhdh-gitops -o jsonpath='{.status.operationState.phase} {.status.operationState.message}{"\n"}' | cut -c1-400
echo "== build ns: externalsecrets, jobs"
oc get externalsecrets -n fleet-readiness-build --no-headers 2>/dev/null | awk '{print "  " $1 " " $(NF-1) " " $NF}'
oc get jobs -n fleet-readiness-build --no-headers 2>/dev/null
echo "== pipelineruns"
oc get pipelineruns -n fleet-readiness-build -o jsonpath='{range .items[*]}{.metadata.name} {.status.conditions[0].reason} chains={.metadata.annotations.chains\.tekton\.dev/signed}{"\n"}{end}' 2>/dev/null
echo "== taskruns"
oc get taskruns -n fleet-readiness-build -o jsonpath='{range .items[*]}{.metadata.labels.tekton\.dev/pipelineRun} {.metadata.labels.tekton\.dev/pipelineTask} {.status.conditions[0].reason} chains={.metadata.annotations.chains\.tekton\.dev/signed}{"\n"}{end}' 2>/dev/null | sort
for ns in fleet-readiness-dev fleet-readiness-prod; do echo "== pods $ns"; oc get pods -n $ns --no-headers 2>/dev/null; done
