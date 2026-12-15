#!/usr/bin/env python3
"""Deploy Fleet Readiness on this lab through the lab's secured supply chain.

Each step is idempotent, so the script can be re-run after a fix:

  1. GitLab: creates the public group fleet with the dev1 persona as Owner, then
     fleet/fleet-readiness-manifests and fleet/fleet-readiness (public, CI and Auto DevOps off), and
     syncs fleet-readiness/manifests into the manifests project (create, update and delete in one
     commit when anything changed).
  2. Quay: creates the organization fleet and its public repository fleet/fleet-readiness (the dev
     and prod namespaces pull without a secret).
  3. Vault: creates kv/secrets/fleet-readiness/webhook-secret (the GitLab webhook secret the build chart's
     ExternalSecret reads) inside the vault pod when it is missing, so the value never leaves the cluster.
     Argo CD: applies the three Applications in fleet-readiness/argocd to the rhdh-gitops instance. The build's
     Maven egress lock (mavenMirror.enforce) is on when Secret maven-settings already mirrors every Maven
     request (bin/nexus-repo.py build-settings), off otherwise.
  4. Waits for the build Application to sync and its job to register the GitLab webhook.
  5. Pushes the app (this repo's app/, tracked files only, with this lab's catalog-info.yaml)
     to fleet/fleet-readiness when that project is empty; otherwise brings its catalog-info.yaml up
     to date. Either commit starts the push pipeline.

  --release <version> instead commits that version to main (fleet.version in application.properties
  and the version the info test expects, which must move together or the push pipeline's maven test
  fails). The commit starts the push pipeline. Tag the same version once that run succeeds.

  --tag <name> instead creates that tag on main, which starts the tag-promote pipeline (image
  build, ACS scan and check, SBOM to TPA, then validate: Chains attestation, Conforma, prod MR).

Hosts come from the cluster at run time; the script prints project paths and statuses only.
Tokens (the GitLab root token, the Quay admin token) stay in memory.

Usage: bin/deploy-fleet-readiness.py --lab <name> [--release <version> | --tag <name>]
"""
import argparse
import base64
import pathlib
import re
import subprocess
import sys
import time
import urllib.parse

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.append(str(REPO / "lib"))
import labcore  # noqa: E402

# The GitLab group and the Quay organization.
GROUP = "fleet"
OWNER = "dev1"
VERSION_FILE = "src/main/resources/application.properties"
VERSION_TEST = "src/test/java/com/example/readiness/InfoResourceTest.java"
DESCRIPTIONS = {
    "fleet-readiness": "Aircraft Status Board sample app (Quarkus, fictional maintenance data)",
    "fleet-readiness-manifests": "Helm charts for Aircraft Status Board (dev, prod) and its secured build pipelines",
    "aircraft-status-board": "Aircraft Status Board sample app (Quarkus, fictional maintenance data)",
    "aircraft-status-board-manifests": "Helm charts for Aircraft Status Board (dev, prod) and its secured build pipelines",
}


def facts(lab):
    route = lambda ns, name: lab.oc("get", "route", name, "-n", ns, "-o", "json")["spec"]["host"]  # noqa: E731
    return {
        "gitlab_host": route("gitlab", "gitlab"),
        "quay_host": route("quay-registry", "quay-quay"),
        "sonarqube_host": route("sonarqube", "sonarqube"),
        "cluster_subdomain": lab.oc("get", "ingresses.config.openshift.io", "cluster", "-o", "json")["spec"]["domain"],
    }


def maven_mirror_all(lab):
    """Secret maven-settings in the build namespace sends every Maven request to one mirror (mirrorOf *)."""
    r = lab.oc("get", "secret", "maven-settings", "-n", "fleet-readiness-build", "-o", "jsonpath={.data.settings\\.xml}",
               check=False)
    if r.returncode != 0 or not r.stdout:
        return False
    return "<mirrorOf>*</mirrorOf>" in base64.b64decode(r.stdout).decode()


def render(text, f):
    for k, v in f.items():
        text = text.replace("{{ " + k + " }}", v)
    return text


class GitLab:
    def __init__(self, host, token):
        self.api, self.h = f"https://{host}/api/v4", {"PRIVATE-TOKEN": token}

    def call(self, method, path, body=None, ok=(200, 201)):
        s, r = labcore.call(method, self.api + path, self.h, body=body)
        if s not in ok:
            raise SystemExit(f"GitLab {method} {path.split('?')[0]}: HTTP {s} {str(r)[:300]}")
        return r

    def pid(self, repo):
        return urllib.parse.quote(f"{GROUP}/{repo}", safe="")

    def ensure_group(self):
        s, r = labcore.call("GET", f"{self.api}/groups/{GROUP}", self.h)
        if s == 200:
            print(f"  group {GROUP}: exists")
        else:
            r = self.call("POST", "/groups", {"name": GROUP, "path": GROUP, "visibility": "public",
                                              "description": "Fleet Readiness app and its manifests"})
            print(f"  group {GROUP}: created")
        uid = self.call("GET", f"/users?username={OWNER}")[0]["id"]
        s, m = labcore.call("GET", f"{self.api}/groups/{r['id']}/members/{uid}", self.h)
        if s == 200 and m["access_level"] == 50:
            print(f"  group {GROUP}: {OWNER} is Owner")
            return
        if s == 200:
            self.call("PUT", f"/groups/{r['id']}/members/{uid}?access_level=50")
        else:
            self.call("POST", f"/groups/{r['id']}/members", {"user_id": uid, "access_level": 50})
        print(f"  group {GROUP}: {OWNER} made Owner")

    def ensure_project(self, repo):
        s, r = labcore.call("GET", f"{self.api}/projects/{self.pid(repo)}", self.h)
        if s == 200:
            print(f"  {GROUP}/{repo}: exists")
            return
        gid = self.call("GET", f"/groups/{GROUP}")["id"]
        self.call("POST", "/projects", {"name": repo, "path": repo, "namespace_id": gid, "visibility": "public",
                                        "description": DESCRIPTIONS[repo], "jobs_enabled": False,
                                        "auto_devops_enabled": False, "initialize_with_readme": False})
        print(f"  {GROUP}/{repo}: created")

    def tree(self, repo):
        files, page = {}, 1
        while True:
            s, r = labcore.call("GET", f"{self.api}/projects/{self.pid(repo)}/repository/tree?recursive=true"
                                       f"&per_page=100&page={page}&ref=main", self.h)
            if s != 200 or not r:
                return files
            for x in r:
                if x["type"] == "blob":
                    files[x["path"]] = x["id"]
            page += 1

    def file(self, repo, path):
        r = self.call("GET", f"/projects/{self.pid(repo)}/repository/files/{urllib.parse.quote(path, safe='')}?ref=main")
        return base64.b64decode(r["content"]).decode()

    def commit(self, repo, actions, message):
        self.call("POST", f"/projects/{self.pid(repo)}/repository/commits",
                  {"branch": "main", "commit_message": message, "actions": actions})


def blob_sha(data):
    return subprocess.run(["git", "hash-object", "--stdin"], input=data, capture_output=True, check=True).stdout.decode().strip()


def sync(gl, repo, files, message):
    """files: {path: (bytes, executable)}. One commit that makes main match files."""
    have = gl.tree(repo)
    actions = []
    for path, (data, exe) in sorted(files.items()):
        if have.get(path) == blob_sha(data):
            continue
        actions.append({"action": "update" if path in have else "create", "file_path": path, "encoding": "base64",
                        "content": base64.b64encode(data).decode(), "execute_filemode": exe})
    actions += [{"action": "delete", "file_path": p} for p in sorted(set(have) - set(files))]
    if actions:
        gl.commit(repo, actions, message)
    print(f"  {GROUP}/{repo}: {len(actions)} file changes" + (" committed" if actions else ", already in sync"))


def release(gl, version):
    props, test = gl.file("fleet-readiness", VERSION_FILE), gl.file("fleet-readiness", VERSION_TEST)
    current = next(x for x in props.splitlines() if x.startswith("fleet.version=")).split("=", 1)[1]
    actions = [{"action": "update", "file_path": path, "content": new} for path, old, new in (
        (VERSION_FILE, props, props.replace(f"fleet.version={current}", f"fleet.version={version}")),
        (VERSION_TEST, test, re.sub(r'equalTo\("\d+\.\d+\.\d+"\)', f'equalTo("{version}")', test, count=1)),
    ) if new != old]
    if not actions:
        print(f"  already at {version}")
        return
    gl.commit("fleet-readiness", actions, f"Release {version}")
    print(f"  {current} -> {version}: {len(actions)} files committed; tag {version} after the push run succeeds")


def ensure_quay_repo(lab, host):
    h = {"Authorization": "Bearer " + lab.secret("quay-registry", "quay-admin-token", "token")}
    s, _ = labcore.call("GET", f"https://{host}/api/v1/organization/{GROUP}", h, verify=False)
    if s == 404:
        s, r = labcore.call("POST", f"https://{host}/api/v1/organization/", h, body={"name": GROUP}, verify=False)
        print(f"  quay organization {GROUP}: create HTTP {s}")
        if s != 201:
            raise SystemExit(f"Quay organization step failed: {str(r)[:300]}")
    else:
        print(f"  quay organization {GROUP}: HTTP {s}")
    api = f"https://{host}/api/v1/repository"
    s, r = labcore.call("GET", f"{api}/{GROUP}/fleet-readiness", h, verify=False)
    if s == 404:
        s, r = labcore.call("POST", api, h, body={"namespace": GROUP, "repository": "fleet-readiness", "visibility": "public",
                                                   "description": DESCRIPTIONS["fleet-readiness"], "repo_kind": "image"}, verify=False)
        print(f"  quay {GROUP}/fleet-readiness: create HTTP {s}")
    elif s == 200 and not r.get("is_public"):
        s, _ = labcore.call("POST", f"{api}/{GROUP}/fleet-readiness/changevisibility", h, body={"visibility": "public"}, verify=False)
        print(f"  quay {GROUP}/fleet-readiness: made public HTTP {s}")
    else:
        print(f"  quay {GROUP}/fleet-readiness: HTTP {s}, public {r.get('is_public') if isinstance(r, dict) else '?'}")
    if s not in (200, 201):
        raise SystemExit("Quay repository step failed")


WEBHOOK_KEY = "kv/secrets/fleet-readiness/webhook-secret"


def ensure_webhook_secret(lab):
    out = lab.oc("exec", "-n", "vault", "vault-0", "--", "sh", "-c",
                 f"vault kv get -field=value {WEBHOOK_KEY} >/dev/null 2>&1 && echo exists || "
                 f"{{ vault kv put {WEBHOOK_KEY} value=$(tr -dc a-z0-9 </dev/urandom | head -c 24) >/dev/null && echo created; }}",
                 json_out=False)
    print(f"  vault {WEBHOOK_KEY}: {out.strip()}")


def wait_webhook(lab, gl, timeout=900):
    t0 = time.time()
    while time.time() - t0 < timeout:
        a = lab.oc("get", "applications.argoproj.io", "fleet-readiness-build", "-n", "rhdh-gitops", "-o", "json")
        st = a.get("status") or {}
        sync_s, health = (st.get("sync") or {}).get("status"), (st.get("health") or {}).get("status")
        hooks = gl.call("GET", f"/projects/{gl.pid('fleet-readiness')}/hooks")
        n = sum(1 for x in hooks if "el-fleet-readiness-build" in x["url"])
        print(f"  {int(time.time() - t0)}s build app {sync_s}/{health}, webhooks {n}")
        if n:
            return
        time.sleep(30)
    raise SystemExit("Timed out waiting for the webhook. Check: oc get applications -n rhdh-gitops fleet-readiness-build")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-slug", default="fleet-readiness", choices=("fleet-readiness", "aircraft-status-board"))
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--release")
    mode.add_argument("--tag")
    ap.add_argument("--lab", required=True, help="lab name: ~/.kube/lab-<name>.config")
    args = ap.parse_args()
    lab = labcore.Lab(args.lab, str(REPO))
    f = facts(lab)
    gl = GitLab(f["gitlab_host"], lab.secret("gitlab", "root-user-personal-token", "token"))

    if args.release:
        release(gl, args.release)
        return
    if args.tag:
        r = gl.call("POST", f"/projects/{gl.pid('fleet-readiness')}/repository/tags?tag_name={urllib.parse.quote(args.tag)}&ref=main")
        print(f"  tag {args.tag} created at {r['commit']['short_id']}")
        return

    print("1. GitLab")
    gl.ensure_group()
    for repo in ("fleet-readiness-manifests", "fleet-readiness"):
        gl.ensure_project(repo)
    man = REPO / "fleet-readiness" / "manifests"
    sync(gl, "fleet-readiness-manifests",
         {str(p.relative_to(man)): (p.read_bytes(), False) for p in man.rglob("*") if p.is_file()},
         "Fleet Readiness charts (app with PostgreSQL; secured build, tag-promote and validate pipelines)")

    print("2. Quay")
    ensure_quay_repo(lab, f["quay_host"])

    print("3. Vault and Argo CD")
    ensure_webhook_secret(lab)
    f = {**f, "maven_lock": "true" if maven_mirror_all(lab) else "false"}
    print(f"  Maven egress lock: {'on (every Maven request goes to one mirror)' if f['maven_lock'] == 'true' else 'off'}")
    for name in ("build", "dev", "prod"):
        out = lab.oc("apply", "-f", "-", stdin=render((REPO / "fleet-readiness" / "argocd" / f"{name}.yaml").read_text(), f),
                     json_out=False)
        print("  " + out.strip().split("/")[-1])

    print("4. Webhook")
    wait_webhook(lab, gl)

    print("5. App source")
    catalog = render((REPO / "fleet-readiness" / "catalog-info.yaml").read_text(), f)
    have = gl.tree("fleet-readiness")
    if have:
        if gl.file("fleet-readiness", "catalog-info.yaml") == catalog:
            print(f"  {GROUP}/fleet-readiness: has commits, catalog-info.yaml up to date")
        else:
            gl.commit("fleet-readiness", [{"action": "update", "file_path": "catalog-info.yaml", "content": catalog}],
                      "Developer Hub entities: fleet group and Quay organization")
            print(f"  {GROUP}/fleet-readiness: catalog-info.yaml updated")
        return
    tracked = subprocess.run(["git", "-C", str(REPO), "ls-files", "-s", "app"], capture_output=True, text=True,
                             check=True).stdout.splitlines()
    files = {}
    for line in tracked:
        meta, path = line.split("\t", 1)
        rel = path[len("app/"):]
        if rel == "catalog-info.yaml":
            continue
        files[rel] = ((REPO / path).read_bytes(), meta.startswith("100755"))
    files["catalog-info.yaml"] = (catalog.encode(), False)
    sync(gl, "fleet-readiness", files, "Fleet Readiness 1.0.4")


if __name__ == "__main__":
    main()
