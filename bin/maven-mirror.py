#!/usr/bin/env python3
"""A private Maven mirror for pinned artifacts the build cannot get from Maven Central.

The mirror is GitLab's built-in Maven package registry in a private project, fleet/maven-mirror, so the
artifacts are readable only with a token. The lab's public projects can be read without signing in, so
anything that must not be public does not go in them.

  upload <group:artifact:version> <dir>   puts <artifact>-<version>.jar and .pom from <dir> into the mirror
                                          (as root; skips files already there)
  settings                                creates a read-only deploy token and the Secret maven-settings
                                          (settings.xml) in fleet-readiness-build; the build tasks pass it
                                          to mvn -s when it exists. Leaves an existing Secret alone.

The deploy token goes straight into the Secret and is never printed. Hosts come from the cluster at run time.

Usage: bin/maven-mirror.py upload <g:a:v> <dir> | settings [--lock]   [--lab <name>, default adv-app-platform]
"""
import importlib.util
import json
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request
from xml.sax.saxutils import escape

REPO = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("deploy", REPO / "bin" / "deploy-fleet-readiness.py")
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)
labcore = deploy.labcore

PROJECT = "maven-mirror"
NS = "fleet-readiness-build"
SECRET = "maven-settings"
TOKEN_NAME = "fleet-build-read"
REPO_ID = "fleet-mirror"


def ensure_project(gl):
    s, r = labcore.call("GET", f"{gl.api}/projects/{gl.pid(PROJECT)}", gl.h)
    if s == 200:
        if r["visibility"] != "private":
            raise SystemExit(f"{deploy.GROUP}/{PROJECT} exists but is {r['visibility']}; it must be private")
        return r["id"]
    gid = gl.call("GET", f"/groups/{deploy.GROUP}")["id"]
    r = gl.call("POST", "/projects", {"name": PROJECT, "path": PROJECT, "namespace_id": gid, "visibility": "private",
                                      "description": "Private Maven mirror for pinned artifacts (read with a deploy token)",
                                      "jobs_enabled": False, "auto_devops_enabled": False, "packages_enabled": True,
                                      "initialize_with_readme": False})
    print(f"  {deploy.GROUP}/{PROJECT}: created (private)")
    return r["id"]


def upload(gl, pid, gav, src):
    g, a, v = gav.split(":")
    base = f"{gl.api}/projects/{pid}/packages/maven/{g.replace('.', '/')}/{a}/{v}"
    for ext in ("pom", "jar"):
        name = f"{a}-{v}.{ext}"
        s, _ = labcore.call("GET", f"{base}/{name}", gl.h)
        if s == 200:
            print(f"  {name}: already in the mirror")
            continue
        req = urllib.request.Request(f"{base}/{name}", data=(src / name).read_bytes(), method="PUT",
                                     headers={**gl.h, "Content-Type": "application/octet-stream"})
        with urllib.request.urlopen(req, timeout=120) as r:
            print(f"  {name}: uploaded (HTTP {r.status})")


def render_settings_xml(url: str, token: str, mirror_all: bool = False) -> str:
    mirrors_block = ""
    if mirror_all:
        mirrors_block = f"""  <mirrors>
    <mirror>
      <id>{REPO_ID}</id>
      <name>Private vetted Maven mirror</name>
      <url>{url}</url>
      <mirrorOf>*</mirrorOf>
    </mirror>
  </mirrors>
"""
    return f"""<settings>
  <servers>
    <server>
      <id>{REPO_ID}</id>
      <configuration>
        <httpHeaders>
          <property>
            <name>Deploy-Token</name>
            <value>{escape(token)}</value>
          </property>
        </httpHeaders>
      </configuration>
    </server>
  </servers>
{mirrors_block}  <profiles>
    <profile>
      <id>{REPO_ID}</id>
      <repositories>
        <repository>
          <id>{REPO_ID}</id>
          <url>{url}</url>
        </repository>
      </repositories>
    </profile>
  </profiles>
  <activeProfiles>
    <activeProfile>{REPO_ID}</activeProfile>
  </activeProfiles>
</settings>
"""


def settings(lab, gl, pid, gitlab_host, mirror_all=False):
    have = lab.oc("get", "secret", "-n", NS, "--ignore-not-found", "-o", "name", json_out=False)
    if f"secret/{SECRET}" in str(have):
        print(f"  secret {NS}/{SECRET}: exists, left alone")
        return
    tokens = gl.call("GET", f"/projects/{pid}/deploy_tokens")
    if any(t["name"] == TOKEN_NAME and not t.get("revoked") and not t.get("expired") for t in tokens):
        raise SystemExit(f"deploy token {TOKEN_NAME} exists but the Secret does not; revoke it in GitLab, then re-run")
    tok = gl.call("POST", f"/projects/{pid}/deploy_tokens", {"name": TOKEN_NAME, "scopes": ["read_package_registry"]})
    url = f"https://{gitlab_host}/api/v4/projects/{pid}/packages/maven"
    xml = render_settings_xml(url, tok["token"], mirror_all=mirror_all)
    manifest = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque",
                "metadata": {"name": SECRET, "namespace": NS, "labels": {"app.kubernetes.io/part-of": "fleet-readiness"}},
                "stringData": {"settings.xml": xml}}
    lab.oc("apply", "-f", "-", stdin=json.dumps(manifest), json_out=False)
    print(f"  secret {NS}/{SECRET}: created with deploy token {TOKEN_NAME} (read_package_registry)")


def main():
    argv = sys.argv[1:]
    lab_name = "adv-app-platform"
    if "--lab" in argv:
        i = argv.index("--lab")
        if i + 1 >= len(argv):
            raise SystemExit(__doc__)
        lab_name = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    args = [a for a in argv if a != "--lock"]
    mirror_all = "--lock" in argv
    if len(args) < 1 or args[0] not in ("upload", "settings") or (args[0] == "upload" and len(args) != 3):
        raise SystemExit(__doc__)
    lab = labcore.Lab(lab_name, str(REPO))
    f = deploy.facts(lab)
    gl = deploy.GitLab(f["gitlab_host"], lab.secret("gitlab", "root-user-personal-token", "token"))
    pid = ensure_project(gl)
    if args[0] == "upload":
        upload(gl, pid, args[1], pathlib.Path(args[2]))
    else:
        settings(lab, gl, pid, f["gitlab_host"], mirror_all=mirror_all)


if __name__ == "__main__":
    main()
