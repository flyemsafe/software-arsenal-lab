#!/usr/bin/env bash
# The Advanced App Platform's supply chain on the AI lab, from the same upstream Argo CD charts that build that
# catalog item (redhat-ads-tech/ocp-app-platform-demo-helm, app-of-apps), with this cluster's domain:
# GitLab, Quay, SonarQube, Vault with External Secrets, Pipelines with Chains, ACS, Trusted Artifact Signer,
# Trusted Profile Analyzer, the rhdh-gitops Argo CD instance, AMQ Streams and the infra app-of-apps.
#
# What differs from the catalog item, because the AI lab already runs it:
#   - Developer Hub: the lab runs Developer Hub 2.1 (rhdh21/), so the chart's 1.x hub, its operator
#     subscription and the orchestrator are not synced.
#   - Keycloak: the lab's own Keycloak (namespace keycloak, route sso.<apps>) gets the chart's backstage
#     realm imported (keycloak/keycloak-realm-import) instead of a second Keycloak.
#   - Dev Spaces and the OpenShift OAuth identity provider are the lab's own; the chart's are turned off.
#   - Object storage: the catalog item's cluster ships ODF, whose NooBaa backs Quay and TPA buckets. The AI lab
#     has none, so the chart's noobaa component runs as its own Application (noobaa-mcg) on the default
#     storage class, with the MCG operator channel the live catalog carries for this OpenShift.
#   - Service Mesh, ztunnel, OpenVSX, Serverless and the Parasol sample apps are not synced: the AI lab's
#     Gateway API ingress already runs on Service Mesh 3, and Fleet Readiness needs none of them.
# The parent Application has no automated sync; this script syncs only the children named in APPS, and
# each child then syncs itself. Passwords and client secrets are generated once into the
# platform-passwords Secret in openshift-gitops and reused on every rerun; none is printed.
#   KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/platform/10-supply-chain.sh
set -euo pipefail
: "${KUBECONFIG:?set KUBECONFIG to the AI lab}"
REVISION=${PLATFORM_REVISION:-v1.4.5}
REPO=https://github.com/redhat-ads-tech/ocp-app-platform-demo-helm.git
APPS="catalog-sources vault external-secrets openshift-pipelines tekton-chains-config gitlab quay sonarqube acs
  trusted-artifact-signer trusted-profile-analyzer-prerequisites trusted-profile-analyzer rhdh-gitops amq-streams
  infra-app-of-apps"
NS=openshift-gitops

if ! oc get secret platform-passwords -n $NS >/dev/null 2>&1; then
  python3 -c '
import json, secrets, string
alnum = string.ascii_letters + string.digits
pw = lambda n: "".join(secrets.choice(alnum) for _ in range(n))
keys = {"common": pw(16), "backstage": secrets.token_hex(16), "plugin": secrets.token_hex(16),
        "openshift": secrets.token_hex(16), "tpacli": secrets.token_hex(16), "orchestrator": pw(24),
        "argocd": secrets.token_hex(16), "postgres": pw(12)}
print(json.dumps({"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "platform-passwords", "namespace": "'$NS'"},
                  "type": "Opaque", "stringData": keys}))' | oc apply -f - >/dev/null
  echo "platform-passwords created"
fi

apps=$(oc get ingresses.config.openshift.io cluster -o jsonpath='{.spec.domain}')
api=$(oc whoami --show-server)
storage_class=$(oc get sc -o jsonpath='{range .items[?(@.metadata.annotations.storageclass\.kubernetes\.io/is-default-class=="true")]}{.metadata.name}{end}')
mcg_channel=$(oc get packagemanifest -n openshift-marketplace -l catalog=redhat-operators -o json | python3 -c '
import json, sys
print(next(p["status"]["defaultChannel"] for p in json.load(sys.stdin)["items"] if p["metadata"]["name"] == "mcg-operator"))')
maas=$(oc get gateway maas-default-gateway -n openshift-ingress -o jsonpath='{.spec.listeners[?(@.name=="https")].hostname}')
maas_token=$(OC_TOKEN=$(oc whoami -t) HOST=$maas python3 -c '
import json, os, urllib.request
e = os.environ
req = urllib.request.Request("https://" + e["HOST"] + "/maas-api/v1/tokens", data=json.dumps({"expiration": "720h"}).encode(),
    headers={"Authorization": "Bearer " + e["OC_TOKEN"], "Content-Type": "application/json"})
print(json.load(urllib.request.urlopen(req, timeout=60))["token"])')

oc get secret platform-passwords -n $NS -o json | APPS_DOMAIN=$apps API=$api MAAS=$maas MAAS_TOKEN=$maas_token \
  STORAGE_CLASS=$storage_class MCG_CHANNEL=$mcg_channel \
  REVISION=$REVISION REPO=$REPO NS=$NS python3 -c '
import base64, json, os, sys
e = os.environ
s = {k: base64.b64decode(v).decode() for k, v in json.load(sys.stdin)["data"].items()}
a, api, maas, P = e["APPS_DOMAIN"], e["API"], e["MAAS"], s["common"]
gitlab, quay, sso = f"gitlab-gitlab.{a}", f"quay.{a}", f"sso.{a}"
hub, gitops = f"backstage-developer-hub-rhdh.{a}", f"rhdh-gitops-server-rhdh-gitops.{a}"
values = {
  "gitops": {"repoURL": e["REPO"], "targetRevision": e["REVISION"]},
  "argocd": {"namespace": e["NS"]},
  "catalogSource": {"enabled": True, "image": "quay.io/gpte-devops-automation/olm_snapshot_redhat_catalog",
                    "tag": "v4.20_2026_02_11", "name": "redhat-operators-snapshot", "namespace": "openshift-marketplace"},
  "cluster": {"subdomain": a, "apiServer": api},
  "common": {"password": P},
  "vault": {"secrets": {
    "common": {"password": P}, "gitlab": {"rootPassword": P}, "kafka": {"userPassword": P},
    "keycloak": {"clientId": "backstage", "clientSecret": s["backstage"], "pluginClientSecret": s["plugin"],
                 "openshiftClientSecret": s["openshift"]},
    "rhdh": {"argocdPassword": s["argocd"], "postgresqlPassword": s["postgres"]},
    "orchestrator": {"token": s["orchestrator"]},
    "litellm": {"apiUrl": f"https://{maas}/llm/gpt-oss-20b/v1", "apiKey": e["MAAS_TOKEN"]},
    "tpa": {"cliClientSecret": s["tpacli"]}}},
  "noobaa": {"enabled": False},
  "gitlab": {"host": gitlab, "smtp": {"host": f"smtp.{gitlab}"}, "ssh": {"host": f"ssh.{gitlab}"},
             "rootPassword": P, "usersPassword": P, "cluster": {"subdomain": a},
             "gitops": {"namespace": "rhdh-gitops"}, "quay": {"host": quay}},
  "keycloak": {"disabled": True, "route": {"host": sso},
               "client": {"backstage": {"secret": s["backstage"]}, "backstagePlugin": {"secret": s["plugin"]},
                          "openshift": {"secret": s["openshift"]}, "tpaCli": {"secret": s["tpacli"]}},
               "users": {"password": P}},
  "quay": {"host": quay, "adminUserPassword": P,
           "users": [{"username": "dev1", "email": "dev1@rhdh.com", "password": P},
                     {"username": "dev2", "email": "dev2@rhdh.com", "password": P}]},
  "developerHub": {"config": {"backstage": {"host": hub}, "gitlab": {"host": gitlab}, "argocd": {"host": gitops},
                              "kubernetes": {"apiUrl": api}, "keycloak": {"host": sso}}},
  "rhdhGitops": {"password": P},
  "rhdh": {"configTemplate": {"gitlab": {"rootPassword": P, "host": gitlab}, "backstage": {"host": hub},
                              "keycloak": {"host": sso, "clientSecret": s["plugin"]}, "gitops": {"host": gitops},
                              "kubernetes": {"api": api}, "cluster": {"subdomain": a}},
           "application": {"helm": {"values": {"git": {"host": gitlab}}}}},
  "orchestrator": {"backstage": {"backend": {"url": f"https://{hub}"}}, "openshift": {"url": api},
                   "gitlab": {"url": f"https://{gitlab}"}},
  "tpa": {"appDomain": f"-trusted-profile-analyzer.{a}", "oidcIssuer": f"https://{sso}/realms/backstage",
          "s3": {"region": f"https://s3-openshift-storage.{a}:443"}},
  "rhtas": {"oidcIssuer": f"{sso}/realms/backstage"},
  "openshiftOAuth": {"disabled": True},
  "devspaces": {"enabled": False},
  "acs": {"adminPassword": P},
}
realm = {
  "keycloak": {"name": "keycloak"}, "cluster": {"subdomain": a}, "realm": {"name": "backstage"},
  "client": {
    "backstage": {"name": "backstage", "redirectUri": f"https://{hub}/api/auth/oidc/handler/frame",
                  "webOrigin": f"https://{hub}", "secret": s["backstage"]},
    "backstagePlugin": {"name": "backstage-plugin", "secret": s["plugin"]},
    "openshift": {"name": "openshift", "redirectUri": f"https://oauth-openshift.{a}/oauth2callback/developers",
                  "secret": s["openshift"]},
    "tpaFrontend": {"name": "tpa-frontend", "redirectUri": [f"https://server-trusted-profile-analyzer.{a}",
                                                             f"https://server-trusted-profile-analyzer.{a}/*"]},
    "tpaCli": {"name": "tpa-cli", "secret": s["tpacli"]}},
  "users": {"password": P},
}
noobaa = {"noobaa-operator": {"noobaa": {"subscription": {"channel": e["MCG_CHANNEL"], "source": "redhat-operators"}}},
          "noobaa": {"nameOverride": "noobaa", "backingStore": {"storageClass": e["STORAGE_CLASS"]}}}
policy = {"retry": {"backoff": {"duration": "10s", "factor": 2, "maxDuration": "10m"}, "limit": 15},
          "syncOptions": ["CreateNamespace=true", "RespectIgnoreDifferences=true"]}
def app(name, path, ns, vals, auto):
    return {"apiVersion": "argoproj.io/v1alpha1", "kind": "Application",
            "metadata": {"name": name, "namespace": e["NS"]},
            "spec": {"project": "default", "destination": {"server": "https://kubernetes.default.svc", "namespace": ns},
                     "source": {"repoURL": e["REPO"], "targetRevision": e["REVISION"], "path": path,
                                "helm": {"valuesObject": vals}},
                     "syncPolicy": {**policy, **({"automated": {"prune": True, "selfHeal": False}} if auto else {})}}}
print(json.dumps({"apiVersion": "v1", "kind": "List", "items": [
  app("platform", "app-of-apps", e["NS"], values, False),
  app("keycloak-backstage-realm", "keycloak/keycloak-realm-import", "keycloak", realm, True),
  app("noobaa-mcg", "noobaa", "openshift-storage", noobaa, True)]}))' | oc apply -f -

# The catalog item installs the GitOps operator with rhdh-gitops as a cluster-scoped instance, so its apps
# (Fleet Readiness) can deploy into namespaces of their own. The AI lab's operator subscription has no such
# setting; give it the catalog item's.
gitops_sub=$(oc get sub -A -o jsonpath='{range .items[?(@.spec.name=="openshift-gitops-operator")]}{.metadata.namespace}/{.metadata.name}{end}')
oc patch sub "${gitops_sub#*/}" -n "${gitops_sub%/*}" --type merge \
  -p '{"spec":{"config":{"env":[{"name":"ARGOCD_CLUSTER_CONFIG_NAMESPACES","value":"rhdh-gitops,openshift-gitops"}]}}}'

# Sync only the wanted children of the parent.
resources=$(for a in $APPS; do printf '{"group":"argoproj.io","kind":"Application","namespace":"%s","name":"%s"},' $NS "$a"; done)
oc patch application platform -n $NS --type merge -p "{\"operation\":{\"initiatedBy\":{\"username\":\"10-supply-chain.sh\"},\"sync\":{\"resources\":[${resources%,}]}}}"
echo "syncing: $(echo $APPS)"
