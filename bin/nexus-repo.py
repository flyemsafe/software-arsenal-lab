#!/usr/bin/env python3
"""A Nexus Repository for the lab's Maven packages, so the build's open source arrives through a repository manager
with a UI: the artifact, its versions, where it came from.

Installed from OperatorHub: Sonatype's certified Nexus Repository operator (nexus-repository-ha-operator-certified)
in its own namespace, one instance in Community Edition mode (no license, embedded H2 database). Repositories:

  lightwell-remediated   hosted, release: Red Hat Lightwell builds (remediated open source, for example the
                         PostgreSQL JDBC driver 42.3.3.rhlw-00006), copied in from the lab's GitLab Maven mirror
  maven-central          proxy of Maven Central (Nexus default)
  maven-public           group the build reads: lightwell-remediated first, then the Nexus defaults

  install                operator, instance, Route, admin password (Secret nexus-admin), EULA, repositories, and a
                         read-only user for builds (Secret nexus-build-reader). Safe to rerun.
  seed <g:a:v>           copies <artifact>-<version>.jar and .pom from GitLab fleet/maven-mirror into lightwell-remediated
  check                  a throwaway pod resolves the Lightwell driver and the community 42.3.3 through maven-public
  build-settings         points the fleet-readiness build at maven-public: Secret maven-settings (mirrorOf *, the
                         read-only login); the GitLab mirror settings are kept as maven-settings-gitlab. Creates the
                         build namespace when it is not there yet, so it can run before bin/deploy-fleet-readiness.py
                         (which then turns on the chart's Maven egress lock, mavenMirror.enforce)
  verify-build           reads the newest maven-build TaskRun log and lists where each Maven download came from;
                         fails when any came from somewhere other than Nexus

Passwords go straight into Secrets and are never printed. Hosts come from the cluster at run time.

Usage: bin/nexus-repo.py install|check|build-settings|verify-build --lab <name>  |  bin/nexus-repo.py seed <g:a:v> --lab <name>
"""
import argparse
import base64
import importlib.util
import pathlib
import re
import secrets
import sys
import time
import urllib.request
import uuid
from xml.sax.saxutils import escape

REPO = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("deploy", REPO / "bin" / "deploy-fleet-readiness.py")
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)
labcore = deploy.labcore

NS = "nexus"
PACKAGE = "nexus-repository-ha-operator-certified"
SERVICE = "nxrm-ha-nexus-repo-service"   # the operator names what it creates nxrm-ha-<name>, from service.nexus.name below
HOSTED = "lightwell-remediated"
GROUP_REPO = "maven-public"
READER = "build-reader"
MAVEN_IMAGE = "registry.access.redhat.com/ubi9/openjdk-21:1.20"


def secret_value(lab, name, key):
    r = lab.oc("get", "secret", name, "-n", NS, "-o", f"jsonpath={{.data.{key}}}", json_out=False, check=False)
    return base64.b64decode(r.stdout).decode() if r.returncode == 0 and r.stdout else None


def ensure_secret(lab, name, values):
    if lab.oc("get", "secret", name, "-n", NS, "-o", "name", json_out=False, check=False).returncode == 0:
        return
    lab.oc_apply({"apiVersion": "v1", "kind": "Secret", "metadata": {"name": name, "namespace": NS},
                  "type": "Opaque", "stringData": values})


def install_operator(lab):
    lab.oc_apply({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NS}})
    lab.oc_apply({"apiVersion": "operators.coreos.com/v1", "kind": "OperatorGroup",
                  "metadata": {"name": "nexus", "namespace": NS}, "spec": {"targetNamespaces": [NS]}})
    lab.oc_apply({"apiVersion": "operators.coreos.com/v1alpha1", "kind": "Subscription",
                  "metadata": {"name": PACKAGE, "namespace": NS},
                  "spec": {"channel": "stable", "name": PACKAGE, "source": "certified-operators",
                           "sourceNamespace": "openshift-marketplace", "installPlanApproval": "Automatic"}})
    for _ in range(60):
        csvs = lab.oc("get", "csv", "-n", NS, "-o", "json")["items"]
        ok = [c for c in csvs if c["metadata"]["name"].startswith(PACKAGE) and c.get("status", {}).get("phase") == "Succeeded"]
        if ok:
            print(f"  operator: {ok[0]['metadata']['name']} Succeeded")
            return
        time.sleep(10)
    raise SystemExit("operator CSV did not reach Succeeded in 10 minutes: oc get csv,installplan -n nexus")


def install_instance(lab, initial):
    lab.oc_apply({"apiVersion": "sonatype.com/v1alpha1", "kind": "NexusRepo", "metadata": {"name": "nexus", "namespace": NS},
                  "spec": {
                      # no license: Community Edition. The operator's sample carries this placeholder and starts non-Pro.
                      "license": {"fileContentsBase64": "your_license_file_contents_in_base_64", "secretName": "nexus-repo-license"},
                      "ingress": {"enabled": False, "defaultRule": False, "dockerSubdomain": False,
                                  "dockerIngress": {"enabled": False}, "tls": {"enabled": False}},
                      "nexusData": {"pvc": {"accessMode": "ReadWriteOnce", "size": "20Gi"},
                                    "storageClass": {"enabled": False}, "volumeClaimTemplate": {"enabled": False}},
                      "secret": {"nexusSecret": {"enabled": False}},
                      "service": {"nexus": {"enabled": True, "name": "nexus-repo-service","port": 80, "protocol": "TCP",
                                            "targetPort": 8081, "type": "ClusterIP"},
                                  "docker": {"enabled": False}},
                      "statefulset": {
                          "name": "nexusrepo-statefulset", "replicaCount": 1,
                          "container": {"containerPort": 8081, "pullPolicy": "IfNotPresent", "terminationGracePeriod": 120,
                                        "env": {"clustered": False, "zeroDowntimeEnabled": False, "jdbcUrl": None,
                                                "install4jAddVmParams": "-Xms2703m -Xmx2703m",
                                                "nexusInitialPassword": initial, "user": "nexus", "password": "nexus"},
                                        "resources": {"requests": {"cpu": 2, "memory": "4Gi"}, "limits": {"cpu": 4, "memory": "6Gi"}}},
                          "livenessProbe": {"failureThreshold": 6, "initialDelaySeconds": 240, "path": "/", "periodSeconds": 60},
                          "readinessProbe": {"failureThreshold": 6, "initialDelaySeconds": 240, "path": "/", "periodSeconds": 60}}}})
    lab.oc_apply({"apiVersion": "route.openshift.io/v1", "kind": "Route", "metadata": {"name": "nexus", "namespace": NS},
                  "spec": {"to": {"kind": "Service", "name": SERVICE}, "port": {"targetPort": 8081},
                           "tls": {"termination": "edge", "insecureEdgeTerminationPolicy": "Redirect"}}})
    host = lab.oc("get", "route", "nexus", "-n", NS, "-o", "jsonpath={.spec.host}", json_out=False)
    base = f"https://{host}"
    for _ in range(90):
        s, _ = labcore.call("GET", f"{base}/service/rest/v1/status/writable")
        if s == 200:
            print("  instance: writable")
            return base
        time.sleep(10)
    raise SystemExit("Nexus did not answer /service/rest/v1/status/writable in 15 minutes: oc get pods -n nexus")


class Nexus:
    def __init__(self, base, user, password):
        self.base = base
        self.h = {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}

    def call(self, method, path, body=None, ok=(200, 201, 204)):
        s, r = labcore.call(method, f"{self.base}/service/rest{path}", self.h, body=body)
        if s not in ok:
            raise SystemExit(f"Nexus {method} {path}: HTTP {s} {str(r)[:300]}")
        return r

    def text(self, method, path, data):
        req = urllib.request.Request(f"{self.base}/service/rest{path}", data=data.encode(), method=method,
                                     headers={**self.h, "Content-Type": "text/plain"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status


def admin_login(lab, base, initial):
    """The admin password lives in Secret nexus-admin; the first run moves admin off the initial password."""
    password = secret_value(lab, "nexus-admin", "password")
    if password is None:
        password = secrets.token_urlsafe(24)
        Nexus(base, "admin", initial).text("PUT", "/v1/security/users/admin/change-password", password)
        ensure_secret(lab, "nexus-admin", {"username": "admin", "password": password})
        print("  admin: password set (Secret nexus/nexus-admin)")
    return Nexus(base, "admin", password)


def configure(nx, lab):
    eula = nx.call("GET", "/v1/system/eula")
    if not eula["accepted"]:
        nx.call("POST", "/v1/system/eula", {"accepted": True, "disclaimer": eula["disclaimer"]})
        print("  EULA: accepted (Community Edition)")
    nx.call("PUT", "/v1/security/anonymous", {"enabled": False, "userId": "anonymous", "realmName": "NexusAuthorizingRealm"})
    names = {r["name"] for r in nx.call("GET", "/v1/repositories")}
    if HOSTED not in names:
        nx.call("POST", "/v1/repositories/maven/hosted", {
            "name": HOSTED, "online": True,
            "storage": {"blobStoreName": "default", "strictContentTypeValidation": True, "writePolicy": "allow_once"},
            "maven": {"versionPolicy": "RELEASE", "layoutPolicy": "STRICT", "contentDisposition": "INLINE"}})
        print(f"  {HOSTED}: created (hosted, release)")
    grp = nx.call("GET", f"/v1/repositories/maven/group/{GROUP_REPO}")
    members = grp["group"]["memberNames"]
    if members[:1] != [HOSTED]:
        nx.call("PUT", f"/v1/repositories/maven/group/{GROUP_REPO}", {
            "name": GROUP_REPO, "online": True, "storage": grp["storage"],
            "group": {"memberNames": [HOSTED] + [m for m in members if m != HOSTED]}})
        print(f"  {GROUP_REPO}: {HOSTED} first")
    if not any(r["id"] == "maven-read" for r in nx.call("GET", "/v1/security/roles")):
        nx.call("POST", "/v1/security/roles", {
            "id": "maven-read", "name": "maven-read", "description": "Read the Maven group (builds)", "roles": [],
            "privileges": [f"nx-repository-view-maven2-{GROUP_REPO}-read", f"nx-repository-view-maven2-{GROUP_REPO}-browse"]})
    if not nx.call("GET", f"/v1/security/users?userId={READER}"):
        password = secrets.token_urlsafe(24)
        nx.call("POST", "/v1/security/users", {
            "userId": READER, "firstName": "Build", "lastName": "Reader", "emailAddress": f"{READER}@example.com",
            "password": password, "status": "active", "roles": ["maven-read"]})
        ensure_secret(lab, "nexus-build-reader", {"username": READER, "password": password})
        print(f"  {READER}: created, read-only on {GROUP_REPO} (Secret nexus/nexus-build-reader)")


def seed(nx, lab, gav):
    g, a, v = gav.split(":")
    f = deploy.facts(lab)
    gl = deploy.GitLab(f["gitlab_host"], lab.secret("gitlab", "root-user-personal-token", "token"))
    s, proj = labcore.call("GET", f"{gl.api}/projects/{gl.pid('maven-mirror')}", gl.h)
    if s != 200:
        raise SystemExit(f"GitLab fleet/maven-mirror: HTTP {s}; run bin/maven-mirror.py upload first")
    src = f"{gl.api}/projects/{proj['id']}/packages/maven/{g.replace('.', '/')}/{a}/{v}"
    files = {}
    for ext in ("jar", "pom"):
        with urllib.request.urlopen(urllib.request.Request(f"{src}/{a}-{v}.{ext}", headers=gl.h), timeout=120) as r:
            files[ext] = r.read()
    s, found = labcore.call("GET", f"{nx.base}/service/rest/v1/search?repository={HOSTED}&group={g}&name={a}&version={v}", nx.h)
    if s == 200 and found["items"]:
        print(f"  {g}:{a}:{v}: already in {HOSTED}")
        return
    boundary = uuid.uuid4().hex
    parts = []
    for i, ext in enumerate(("jar", "pom"), 1):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="maven2.asset{i}"; filename="{a}-{v}.{ext}"\r\n'
                     f"Content-Type: application/octet-stream\r\n\r\n".encode() + files[ext] + b"\r\n")
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="maven2.asset{i}.extension"\r\n\r\n{ext}\r\n'.encode())
    body = b"".join(parts) + f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{nx.base}/service/rest/v1/components?repository={HOSTED}", data=body, method="POST",
                                 headers={**nx.h, "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        print(f"  {g}:{a}:{v}: uploaded to {HOSTED} (HTTP {r.status}, jar {len(files['jar'])} bytes)")


CHECK_SCRIPT = """set -e
cat > /tmp/settings.xml <<EOF
<settings><servers><server><id>nexus</id><username>${NX_USER}</username><password>${NX_PASS}</password></server></servers>
<mirrors><mirror><id>nexus</id><mirrorOf>*</mirrorOf><url>http://%s.%s.svc/repository/%s/</url></mirror></mirrors></settings>
EOF
for v in 42.3.3.rhlw-00006 42.3.3; do
  mvn -B -q -s /tmp/settings.xml -Dmaven.repo.local=/tmp/m2 dependency:get -Dartifact=org.postgresql:postgresql:$v -Dtransitive=false
  echo "resolved org.postgresql:postgresql:$v through %s"
done
""" % (SERVICE, NS, GROUP_REPO, GROUP_REPO)


def check(lab):
    name = f"maven-check-{secrets.token_hex(3)}"
    env = [{"name": n, "valueFrom": {"secretKeyRef": {"name": "nexus-build-reader", "key": k}}}
           for n, k in (("NX_USER", "username"), ("NX_PASS", "password"))]
    lab.oc_apply({"apiVersion": "v1", "kind": "Pod", "metadata": {"name": name, "namespace": NS},
                  "spec": {"restartPolicy": "Never",
                           "containers": [{"name": "mvn", "image": MAVEN_IMAGE, "command": ["bash", "-c", CHECK_SCRIPT], "env": env}]}})
    for _ in range(60):
        phase = lab.oc("get", "pod", name, "-n", NS, "-o", "jsonpath={.status.phase}", json_out=False)
        if phase in ("Succeeded", "Failed"):
            break
        time.sleep(10)
    logs = lab.oc("logs", name, "-n", NS, json_out=False, check=False).stdout
    lab.oc("delete", "pod", name, "-n", NS, "--wait=false", json_out=False)
    print("\n".join(line for line in logs.splitlines() if line.startswith(("resolved", "[ERROR]")))[-2000:])
    if phase != "Succeeded":
        raise SystemExit(f"check pod ended {phase}")


BUILD_NS = "fleet-readiness-build"


def build_settings(lab):
    """Point the build's Secret maven-settings at maven-public (mirrorOf *), keeping the earlier one as maven-settings-gitlab."""
    # The build chart's Argo CD Application creates this namespace too (CreateNamespace=true and a Namespace in the
    # chart); creating it first lets the Secret exist before the first push pipeline runs.
    lab.oc_apply({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": BUILD_NS}})
    have = lab.oc("get", "secret", "-n", BUILD_NS, "--ignore-not-found", "-o", "name", json_out=False)
    if "secret/maven-settings-gitlab" not in have and "secret/maven-settings" in have:
        old = lab.oc("get", "secret", "maven-settings", "-n", BUILD_NS, "-o", "json")
        lab.oc_apply({"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "data": old["data"],
                      "metadata": {"name": "maven-settings-gitlab", "namespace": BUILD_NS}})
        print(f"  secret {BUILD_NS}/maven-settings-gitlab: the GitLab mirror settings, kept")
    user, password = secret_value(lab, "nexus-build-reader", "username"), secret_value(lab, "nexus-build-reader", "password")
    xml = ("<settings>\n  <servers>\n    <server><id>nexus</id><username>{u}</username><password>{p}</password></server>\n"
           "  </servers>\n  <mirrors>\n    <mirror><id>nexus</id><mirrorOf>*</mirrorOf>"
           "<url>http://{svc}.{ns}.svc/repository/{grp}/</url></mirror>\n  </mirrors>\n</settings>\n"
           ).format(u=escape(user), p=escape(password), svc=SERVICE, ns=NS, grp=GROUP_REPO)
    lab.oc_apply({"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "stringData": {"settings.xml": xml},
                  "metadata": {"name": "maven-settings", "namespace": BUILD_NS, "labels": {"app.kubernetes.io/part-of": "fleet-readiness"}}})
    print(f"  secret {BUILD_NS}/maven-settings: every Maven request goes to {GROUP_REPO} as {READER}")


BUILD_TASK = "maven-build-secured"
DOWNLOADED = re.compile(r"Downloaded from ([^:\s]+): (\S+)")


def download_sources(log):
    """Repository id to download count, from the "Downloaded from <id>: <url>" lines of a Maven log."""
    counts = {}
    for repo_id, _ in DOWNLOADED.findall(log):
        counts[repo_id] = counts.get(repo_id, 0) + 1
    return counts


def verify_build(lab):
    """Every maven-build TaskRun whose pod is still there read the Maven artifacts it downloaded through Nexus.

    The build keeps a Maven cache on a volume, so on a fresh lab the first build downloads everything and later ones
    download little or nothing: every run is read, not only the newest."""
    runs = lab.oc("get", "taskrun", "-n", BUILD_NS, "-l", f"tekton.dev/task={BUILD_TASK}", "-o", "json")["items"]
    total, others = {}, {}
    for run in sorted(runs, key=lambda r: r["metadata"]["creationTimestamp"]):
        name, pod = run["metadata"]["name"], run.get("status", {}).get("podName")
        r = lab.oc("logs", pod, "-n", BUILD_NS, "--all-containers", json_out=False, check=False, timeout=300) if pod else None
        if r is None or r.returncode != 0:
            print(f"  TaskRun {name}: no log (pod gone)")
            continue
        counts = download_sources(r.stdout)
        print(f"  TaskRun {name}: " +
              (", ".join(f"{n} from {k}" for k, n in sorted(counts.items())) or "no downloads (all from the Maven cache)"))
        for k, n in counts.items():
            total[k] = total.get(k, 0) + n
            if k != "nexus":
                others[k] = others.get(k, 0) + n
    if not runs:
        raise SystemExit(f"no {BUILD_TASK} TaskRun in {BUILD_NS} yet: run a release first")
    if others:
        raise SystemExit(f"downloads that did not come through Nexus: {others}")
    if total.get("nexus"):
        print(f"  every one of {total['nexus']} Maven downloads came through Nexus")
    else:
        print("  no log shows a download, so none proves the route (the Maven cache had everything); to prove it,"
              f" empty the maven-cache volume in {BUILD_NS} and run a release")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("install", "seed", "check", "build-settings", "verify-build"))
    ap.add_argument("gav", nargs="?")
    ap.add_argument("--lab", required=True, help="lab name: ~/.kube/lab-<name>.config")
    args = ap.parse_args()
    if (args.command == "seed") != bool(args.gav):
        raise SystemExit(__doc__)
    lab = labcore.Lab(args.lab, str(REPO))
    if args.command == "check":
        check(lab)
        return
    if args.command == "build-settings":
        build_settings(lab)
        return
    if args.command == "verify-build":
        verify_build(lab)
        return
    install_operator(lab)
    ensure_secret(lab, "nexus-initial", {"password": secrets.token_urlsafe(24)})
    initial = secret_value(lab, "nexus-initial", "password")
    base = install_instance(lab, initial)
    nx = admin_login(lab, base, initial)
    if args.command == "install":
        configure(nx, lab)
    else:
        seed(nx, lab, args.gav)


if __name__ == "__main__":
    sys.exit(main())
