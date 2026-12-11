#!/usr/bin/env python3
"""Guest logins on the unified booth lab, so people other than the presenter can look around without the
admin logins and without changing the demo state.

Creates guest1..guestN, all with one password generated once into the Secret guest-accounts in
openshift-gitops (reused on every rerun, never printed):
  - OpenShift (Keycloak realm sso, the cluster's identity provider): group guests, bound cluster-wide to
    view and cluster-reader, so the console shows VMs, pipelines and workloads but no secrets
  - Dev Spaces: a workspace namespace per guest (wksp-guestN, labelled like the lab's wksp-userN) with admin
    for that guest only; rerun devspaces/10-model-env.sh and egress/egress-firewall.sh afterwards
  - Keycloak realm backstage (Trusted Profile Analyzer): group developers, role tpa-user
  - GitLab: a user per guest with Reporter on the group fleet, its password not expired
  - ACS: an OpenShift sign-in that gives the OpenShift group guests the Analyst role
  - AAP and Edge Manager: Platform Auditor (read-only across AAP), member of the Fleet Readiness
    organization with flightctl-viewer (read-only in Edge Manager)
Developer Hub signs in as guest already, and the Quay repository is public, so neither needs an account.

  KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/guests/10-guest-accounts.py [--count N]
AAP is read from the edge lab's state directory (EDGE_STATE_DIR, default ~/.config/edge-lab).
"""
import argparse
import base64
import json
import os
import pathlib
import secrets
import ssl
import string
import subprocess
import urllib.error
import urllib.parse
import urllib.request

import yaml

NS = "openshift-gitops"
SECRET = "guest-accounts"
STATE = pathlib.Path(os.environ.get("EDGE_STATE_DIR", pathlib.Path.home() / ".config" / "edge-lab"))


def oc(*args, stdin=None):
    return subprocess.run(["oc", *args], input=stdin, check=True, capture_output=True, text=True).stdout


def apply(obj):
    oc("apply", "-f", "-", stdin=json.dumps(obj))


def call(method, url, headers=None, body=None, form=None, ctx=None, ok=(200, 201, 204)):
    data, headers = None, dict(headers or {})
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
    elif body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    if status not in ok:
        raise SystemExit(f"{method} {url.split('?')[0]}: HTTP {status} {raw[:200]!r}")
    return status, json.loads(raw) if raw.strip().startswith((b"{", b"[")) else raw.decode()


def secret_values(ns, name):
    return {k: base64.b64decode(v).decode() for k, v in json.loads(oc("get", "secret", name, "-n", ns, "-o", "json"))["data"].items()}


def guest_password():
    if subprocess.run(["oc", "get", "secret", SECRET, "-n", NS], capture_output=True).returncode != 0:
        alnum = string.ascii_letters + string.digits
        apply({"apiVersion": "v1", "kind": "Secret", "metadata": {"name": SECRET, "namespace": NS},
               "type": "Opaque", "stringData": {"password": "".join(secrets.choice(alnum) for _ in range(16))}})
        print(f"secret {SECRET}: created")
    return secret_values(NS, SECRET)["password"]


def keycloak(apps, guests, pw):
    admin = secret_values("keycloak", "keycloak-initial-admin")
    base = f"https://sso.{apps}"
    _, t = call("POST", base + "/realms/master/protocol/openid-connect/token",
                form={"grant_type": "password", "client_id": "admin-cli", "username": admin["username"], "password": admin["password"]})
    h = {"Authorization": "Bearer " + t["access_token"]}
    for realm, group, role in (("sso", "users", "user"), ("backstage", "developers", "tpa-user")):
        _, groups = call("GET", f"{base}/admin/realms/{realm}/groups?search={group}", h)
        gid = next(g["id"] for g in groups if g["name"] == group)
        _, rrole = call("GET", f"{base}/admin/realms/{realm}/roles/{role}", h)
        for i, g in enumerate(guests, 1):
            _, found = call("GET", f"{base}/admin/realms/{realm}/users?username={g}&exact=true", h)
            if not found:
                call("POST", f"{base}/admin/realms/{realm}/users", h, {
                    "username": g, "enabled": True, "emailVerified": True, "email": f"{g}@guests.lab",
                    "firstName": "Guest", "lastName": str(i)})
                _, found = call("GET", f"{base}/admin/realms/{realm}/users?username={g}&exact=true", h)
            uid = found[0]["id"]
            call("PUT", f"{base}/admin/realms/{realm}/users/{uid}/reset-password", h,
                 {"type": "password", "value": pw, "temporary": False})
            call("PUT", f"{base}/admin/realms/{realm}/users/{uid}/groups/{gid}", h)
            call("POST", f"{base}/admin/realms/{realm}/users/{uid}/role-mappings/realm", h, [rrole])
        print(f"keycloak realm {realm}: {len(guests)} guests, group {group}, role {role}")


def openshift(guests):
    apply({"apiVersion": "user.openshift.io/v1", "kind": "Group", "metadata": {"name": "guests"}, "users": guests})
    for role in ("view", "cluster-reader"):
        apply({"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "ClusterRoleBinding",
               "metadata": {"name": f"guests-{role}"},
               "roleRef": {"apiGroup": "rbac.authorization.k8s.io", "kind": "ClusterRole", "name": role},
               "subjects": [{"apiGroup": "rbac.authorization.k8s.io", "kind": "Group", "name": "guests"}]})
    for g in guests:
        ns = f"wksp-{g}"
        apply({"apiVersion": "v1", "kind": "Namespace", "metadata": {
            "name": ns, "annotations": {"che.eclipse.org/username": g},
            "labels": {"app.kubernetes.io/part-of": "che.eclipse.org", "app.kubernetes.io/component": "workspaces-namespace"}}})
        apply({"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "RoleBinding",
               "metadata": {"name": f"{g}-admin", "namespace": ns},
               "roleRef": {"apiGroup": "rbac.authorization.k8s.io", "kind": "ClusterRole", "name": "admin"},
               "subjects": [{"apiGroup": "rbac.authorization.k8s.io", "kind": "User", "name": g}]})
    print(f"openshift: group guests ({len(guests)}), view and cluster-reader, Dev Spaces namespaces wksp-guestN")


def gitlab(apps, guests, pw):
    base = f"https://gitlab-gitlab.{apps}/api/v4"
    h = {"PRIVATE-TOKEN": secret_values("gitlab", "root-user-personal-token")["token"]}
    _, grp = call("GET", f"{base}/groups/fleet", h)
    for g in guests:
        _, found = call("GET", f"{base}/users?username={g}", h)
        if found:
            uid = found[0]["id"]
            call("PUT", f"{base}/users/{uid}", h, {"password": pw})
        else:
            _, u = call("POST", f"{base}/users", h, {"username": g, "name": g, "email": f"{g}@guests.lab",
                                                       "password": pw, "skip_confirmation": True})
            uid = u["id"]
        call("POST", f"{base}/groups/{grp['id']}/members", h, {"user_id": uid, "access_level": 20}, ok=(201, 409))
    # A password an admin sets through the API is expired at once, so the first sign-in demands a new one and
    # the OAuth password grant fails. Guests share the password on the access page: clear the expiry.
    oc("exec", "-n", "gitlab", "deploy/gitlab", "--", "bash", "-c",
       "cd /home/git/gitlab && sudo -u git -H RAILS_ENV=production bin/rails runner "
       f"'User.where(username: {json.dumps(guests)}).update_all(password_expires_at: nil)'")
    print(f"gitlab: {len(guests)} guests, Reporter on group fleet, password not expired")


def acs(apps):
    pw = secret_values(NS, "platform-passwords")["common"]
    base, ctx = f"https://central-stackrox.{apps}", ssl._create_unverified_context()
    h = {"Authorization": "Basic " + base64.b64encode(f"admin:{pw}".encode()).decode()}
    _, providers = call("GET", base + "/v1/authProviders", h, ctx=ctx)
    p = next((x for x in providers["authProviders"] if x["type"] == "openshift"), None)
    if not p:
        _, p = call("POST", base + "/v1/authProviders", h, {"name": "OpenShift", "type": "openshift", "enabled": True,
                                                              "config": {}}, ctx=ctx)
    _, groups = call("GET", base + "/v1/groups", h, ctx=ctx)
    mine = [x for x in groups["groups"] if x["props"]["authProviderId"] == p["id"]]
    want = [{"props": {"authProviderId": p["id"]}, "roleName": "None"},
            {"props": {"authProviderId": p["id"], "key": "groups", "value": "guests"}, "roleName": "Analyst"}]
    have = {(x["props"].get("key", ""), x["props"].get("value", ""), x["roleName"]) for x in mine}
    if have != {(w["props"].get("key", ""), w["props"].get("value", ""), w["roleName"]) for w in want}:
        call("POST", base + "/v1/groupsbatch", h, {"previousGroups": mine, "requiredGroups": want}, ctx=ctx)
    print("acs: OpenShift sign-in, group guests -> Analyst, everyone else None")


def aap(guests, pw):
    cl = yaml.safe_load((STATE / "cluster.yml").read_text())
    gen = yaml.safe_load((STATE / "generated.yml").read_text())
    base, ctx = f"https://{cl['aap_host']}/api/gateway/v1", ssl.create_default_context(cafile=str(STATE / "aap-ca.pem"))
    h = {"Authorization": "Basic " + base64.b64encode(f"admin:{gen['aap_admin_password']}".encode()).decode()}
    get = lambda path: call("GET", base + path, h, ctx=ctx)[1]
    org = next(o for o in get("/organizations/?page_size=200")["results"] if o["name"] == "Fleet Readiness")
    roles = {r["name"]: r["id"] for r in get("/role_definitions/?page_size=200")["results"]}
    for g in guests:
        found = get(f"/users/?username={g}")["results"]
        body = {"username": g, "password": pw, "first_name": "Guest", "last_name": g[len("guest"):],
                "email": f"{g}@guests.lab"}
        if found:
            call("PATCH", f"{base}/users/{found[0]['id']}/", h, body, ctx=ctx)
            user = found[0]
        else:
            user = call("POST", base + "/users/", h, body, ctx=ctx)[1]
        aid = user["summary_fields"]["resource"]["ansible_id"]
        for role, obj in (("Platform Auditor", None), ("Organization Member", org["id"]), ("flightctl-viewer", org["id"])):
            q = f"/role_user_assignments/?role_definition={roles[role]}&user__resource__ansible_id={aid}"
            if obj is not None:
                q += f"&object_id={obj}"
            if not get(q)["count"]:
                call("POST", base + "/role_user_assignments/", h,
                     {"role_definition": roles[role], "user_ansible_id": aid, **({"object_id": str(obj)} if obj else {})}, ctx=ctx)
    print(f"aap: {len(guests)} guests, Platform Auditor, Fleet Readiness member with flightctl-viewer")


def main():
    ap = argparse.ArgumentParser(description="Guest logins on the unified booth lab.")
    ap.add_argument("--count", type=int, default=10)
    a = ap.parse_args()
    guests = [f"guest{i}" for i in range(1, a.count + 1)]
    apps = oc("get", "ingresses.config.openshift.io", "cluster", "-o", "jsonpath={.spec.domain}")
    pw = guest_password()
    keycloak(apps, guests, pw)
    openshift(guests)
    gitlab(apps, guests, pw)
    acs(apps)
    aap(guests, pw)


if __name__ == "__main__":
    main()
