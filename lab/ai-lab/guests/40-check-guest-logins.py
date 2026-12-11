#!/usr/bin/env python3
"""Check what an invited colleague gets: every product on the guest page presents a certificate the system trust
store accepts, and the first guest login signs in to AAP, Edge Manager (through an AAP token) and GitLab, sees
the demo, and cannot change it. Exits 1 on any miss. Prints statuses and counts only, never a value.

  KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/guests/40-check-guest-logins.py

The AAP and Edge Manager hosts and CAs come from the edge lab state (EDGE_STATE_DIR, default ~/.config/edge-lab).
"""
import base64
import json
import os
import socket
import ssl
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

STATE = Path(os.environ.get("EDGE_STATE_DIR", Path.home() / ".config/edge-lab"))
misses = []


def oc(*args):
    return subprocess.run(["oc", *args], check=True, capture_output=True, text=True, timeout=60).stdout


def call(method, url, headers=None, body=None, form=None, ctx=None):
    data, headers = None, dict(headers or {})
    if form:
        data = urllib.parse.urlencode(form).encode()
    elif body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=headers),
                                    timeout=60, context=ctx) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw[:1] in (b"{", b"[") else {})
    except urllib.error.HTTPError as e:
        return e.code, {}


def check(name, ok, detail):
    print(f"{'ok  ' if ok else 'MISS'} {name}: {detail}")
    if not ok:
        misses.append(name)


def certificates(apps, cl):
    hosts = {"console": f"console-openshift-console.{apps}", "oauth": f"oauth-openshift.{apps}", "sso": f"sso.{apps}",
             "aap": cl["aap_host"], "edge-manager": cl["rhem_host"], "rhdh": f"backstage-developer-hub-rhdh21.{apps}",
             "openshift-ai": f"rh-ai.{apps}", "devspaces": f"devspaces.{apps}", "gitlab": f"gitlab-gitlab.{apps}",
             "quay": f"quay.{apps}", "acs": f"central-stackrox.{apps}", "tpa": f"server-trusted-profile-analyzer.{apps}"}
    ctx = ssl.create_default_context()
    for name, host in hosts.items():
        try:
            with socket.create_connection((host, 443), timeout=10) as s, ctx.wrap_socket(s, server_hostname=host):
                check(f"certificate {name}", True, "trusted")
        except ssl.SSLCertVerificationError as e:
            check(f"certificate {name}", False, e.verify_message)
        except OSError as e:
            check(f"certificate {name}", False, type(e).__name__)


def fleet_readiness():
    for v in ("v1-0", "v1-1"):
        host = oc("get", "route", f"fleet-readiness-{v}", "-n", "fleet-readiness-explore", "-o", "jsonpath={.spec.host}")
        s, _ = call("GET", f"https://{host}/q/health/ready", ctx=ssl.create_default_context())
        check(f"Fleet Readiness {v}", s == 200, s)


def aap_and_edge_manager(cl, guest, pw):
    aap, em = f"https://{cl['aap_host']}", f"https://{cl['rhem_host']}/api/v1"
    aapctx = ssl.create_default_context(cafile=str(STATE / "aap-ca.pem"))
    emctx = ssl.create_default_context(cafile=str(STATE / "rhem-ca.pem"))
    basic = {"Authorization": "Basic " + base64.b64encode(f"{guest}:{pw}".encode()).decode()}
    s, me = call("GET", f"{aap}/api/gateway/v1/me/", basic, ctx=aapctx)
    check("AAP sign-in", s == 200 and me["results"][0]["username"] == guest, s)
    s, jt = call("GET", f"{aap}/api/controller/v2/workflow_job_templates/", basic, ctx=aapctx)
    check("AAP workflow templates visible", s == 200 and jt["count"] > 0, jt.get("count", s))
    s, acts = call("GET", f"{aap}/api/eda/v1/activations/", basic, ctx=aapctx)
    check("EDA rulebook activations visible", s == 200 and acts["count"] > 0, acts.get("count", s))
    s, tok = call("POST", f"{aap}/api/gateway/v1/tokens/", basic, {"scope": "read", "description": "guest login check"}, ctx=aapctx)
    check("AAP token for Edge Manager", s in (200, 201), s)
    if s not in (200, 201):
        return
    bearer = {"Authorization": "Bearer " + tok["token"]}
    s, orgs = call("GET", f"{em}/organizations", bearer, ctx=emctx)
    names = {o["spec"]["displayName"]: o["metadata"]["name"] for o in orgs.get("items", [])}
    check("Edge Manager organization Fleet Readiness", "Fleet Readiness" in names, sorted(names) or s)
    oid = names.get("Fleet Readiness", "")
    s, devs = call("GET", f"{em}/devices?org_id={oid}", bearer, ctx=emctx)
    check("Edge Manager devices visible", s == 200 and len(devs["items"]) > 0, len(devs.get("items", [])) or s)
    s, _ = call("POST", f"{em}/fleets?org_id={oid}", bearer,
                {"apiVersion": "v1beta1", "kind": "Fleet", "metadata": {"name": "guest-write-probe"}, "spec": {}}, ctx=emctx)
    check("Edge Manager refuses a guest write", s == 403, s)
    call("DELETE", f"{aap}/api/gateway/v1/tokens/{tok['id']}/", basic, ctx=aapctx)


def gitlab(apps, guest, pw):
    gl = f"https://gitlab-gitlab.{apps}"
    s, tok = call("POST", f"{gl}/oauth/token", form={"grant_type": "password", "username": guest, "password": pw})
    check("GitLab sign-in (password not expired)", s == 200, s)
    if s == 200:
        s, projs = call("GET", f"{gl}/api/v4/groups/fleet/projects", {"Authorization": "Bearer " + tok["access_token"]})
        paths = [p["path"] for p in projs] if s == 200 else []
        check("GitLab fleet-readiness-manifests visible", "fleet-readiness-manifests" in paths, paths or s)


def main():
    apps = oc("get", "ingresses.config.openshift.io", "cluster", "-o", "jsonpath={.spec.domain}")
    cl = yaml.safe_load((STATE / "cluster.yml").read_text())
    pw = base64.b64decode(oc("get", "secret", "guest-accounts", "-n", "openshift-gitops", "-o", "jsonpath={.data.password}")).decode()
    guest = json.loads(oc("get", "group", "guests", "-o", "json"))["users"][0]
    certificates(apps, cl)
    fleet_readiness()
    aap_and_edge_manager(cl, guest, pw)
    gitlab(apps, guest, pw)
    if misses:
        raise SystemExit(f"{len(misses)} guest check(s) missed: {', '.join(misses)}")
    print(f"guest checks passed as {guest}")


if __name__ == "__main__":
    main()
