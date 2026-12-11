"""Shared by the scripts in bin/: where a lab's files live, `oc` against that lab, HTTP calls and the
token file. Standard library only.

A lab has a short name (lowercase letters, digits, dashes) and a cluster-admin login in
~/.kube/lab-<name>.config (mode 600; KUBECONFIG=~/.kube/lab-<name>.config oc login ...). Hosts and
tokens come from that cluster at run time; nothing about a lab is stored in this repo.
"""
import base64
import json
import os
import pathlib
import re
import ssl
import subprocess
import urllib.error
import urllib.parse
import urllib.request

import labyaml

NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


class Lab:
    def __init__(self, name, repo):
        if not NAME.fullmatch(name or ""):
            raise SystemExit("--name: lowercase letters, digits and dashes only")
        self.name = name
        self.repo = pathlib.Path(repo).resolve()
        self.catalog = self.repo / "lab" / "catalog" / f"{name}.yaml"
        self.profile = self.repo / "lab" / "profiles" / f"{name}.yaml"
        self.env = pathlib.Path.home() / ".config" / "lab-tokens" / f"{name}.env"
        self.kubeconfig = pathlib.Path.home() / ".kube" / f"lab-{name}.config"

    def rel(self, path):
        return path.relative_to(self.repo) if path.is_relative_to(self.repo) else path

    def read_profile(self):
        if not self.profile.exists():
            raise SystemExit(f"No {self.rel(self.profile)}: run bin/lab-profile.py --write first.")
        return labyaml.load(self.profile.read_text())

    def oc_env(self):
        if not self.kubeconfig.exists():
            raise SystemExit(f"No {self.kubeconfig}: run bin/lab-login.py for this lab first.")
        return {**os.environ, "KUBECONFIG": str(self.kubeconfig)}

    def oc(self, *args, json_out=True, stdin=None, check=True, timeout=120):
        try:
            r = subprocess.run(["oc", *args], capture_output=True, text=True, timeout=timeout,
                               input=stdin, env=self.oc_env())
        except FileNotFoundError:
            raise SystemExit("oc is not on PATH. Install the OpenShift client.")
        if check and r.returncode != 0:
            raise SystemExit(f"oc {' '.join(args[:3])} failed: {r.stderr.strip()[:300]}")
        if not check:
            return r
        return json.loads(r.stdout) if json_out else r.stdout.strip()

    def oc_apply(self, obj):
        """Apply an object from stdin, so no value reaches a command line."""
        self.oc("apply", "-f", "-", stdin=json.dumps(obj), json_out=False)

    def oc_patch(self, kind, name, ns, patch):
        self.oc("patch", kind, name, "-n", ns, "--type", "merge", "-p", json.dumps(patch), json_out=False)

    def secret(self, ns, name, key):
        """One Secret value, into memory only."""
        r = self.oc("get", "secret", name, "-n", ns, "-o", "jsonpath={.data." + key.replace(".", "\\.") + "}",
                    check=False)
        if r.returncode != 0 or not r.stdout:
            raise SystemExit(f"Could not read Secret {ns}/{name} key {key}. Is the oc login the lab admin?")
        return base64.b64decode(r.stdout).decode().strip()


def call(method, url, headers=None, form=None, body=None, verify=True, timeout=30):
    """(status, parsed JSON or text). form is URL-encoded, body is JSON."""
    headers = dict(headers or {})
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form, doseq=True).encode()
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    ctx = ssl.create_default_context()
    if not verify:
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return r.status, parse(r.read())
    except urllib.error.HTTPError as e:
        return e.code, parse(e.read())


def parse(raw):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode(errors="replace")[:300]


class Env:
    """The token file: one KEY=value line per token, mode 600. Values are never printed."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.lines = self.path.read_text().splitlines() if self.path.exists() else []

    def has(self, key):
        return any(l.startswith(f"{key}=") and len(l) > len(key) + 1 for l in self.lines)

    def line_of(self, key):
        return next((i + 1 for i, l in enumerate(self.lines) if l.startswith(f"{key}=")), None)

    def set(self, key, value):
        for i, l in enumerate(self.lines):
            if l.startswith(f"{key}="):
                self.lines[i] = f"{key}={value}"
                break
        else:
            self.lines.append(f"{key}={value}")
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(self.lines) + "\n")
        os.chmod(self.path, 0o600)


def write_profile(lab, profile, header):
    text = header + "\n".join(labyaml.dump(profile)) + "\n"
    if labyaml.load(text) != profile:
        raise SystemExit("internal error: the profile does not read back as written")
    lab.profile.parent.mkdir(parents=True, exist_ok=True)
    lab.profile.write_text(text)
