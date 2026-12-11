#!/usr/bin/env python3
"""Read-only: the SBOM a tag-promote run uploaded to TPA, its matching packages, and the advisories TPA links.

Finds the SBOM from the run's LINK_TO_SBOM task result, signs in as the fleet build's tpa-cli client (secret in
memory), and prints the packages whose name or purl matches the pattern, then every linked advisory, flagging
those that name a matching package. Hosts and secrets are not printed.

Usage: bin/tpa-sbom.py <tag-promote PipelineRun> [package regex] [--lab <name>]
"""
import importlib.util
import json
import pathlib
import re
import ssl
import sys
import urllib.parse
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("deploy", REPO / "bin" / "deploy-fleet-readiness.py")
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)
NS = "fleet-readiness-build"

args, name = sys.argv[1:], "adv-app-platform"
if "--lab" in args:
    i = args.index("--lab")
    name, args = args[i + 1], args[:i] + args[i + 2:]
if len(args) not in (1, 2):
    raise SystemExit(__doc__)
run, rx = args[0], re.compile(args[1] if len(args) == 2 else ".", re.I)
lab = deploy.labcore.Lab(name, str(REPO))
ctx = ssl._create_unverified_context()

trs = lab.oc("get", "taskruns", "-n", NS, "-l", f"tekton.dev/pipelineRun={run}", "-o", "json")["items"]
link = next((x["value"] for t in trs for x in t["status"].get("results", []) if x["name"] == "LINK_TO_SBOM"), None)
if not link:
    raise SystemExit(f"{run}: no LINK_TO_SBOM result (not a tag-promote run, or the SBOM upload has not finished)")
sbom_id = urllib.parse.urlparse(link).path.rstrip("/").rpartition("/")[2]
sub = urllib.parse.urlparse(link).netloc.split(".", 1)[1]
form = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": "tpa-cli",
                               "client_secret": lab.secret(NS, "tpa-cli-secret", "client_secret")}).encode()
with urllib.request.urlopen(f"https://sso.{sub}/realms/backstage/protocol/openid-connect/token", form, timeout=30, context=ctx) as r:
    token = json.loads(r.read())["access_token"]  # leak-scan: allow-secret (read from the response)


def get(path):
    req = urllib.request.Request(f"https://server-trusted-profile-analyzer.{sub}{path}", headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
        return json.loads(r.read())


def purls(p):
    return [x.get("purl", "") for x in p.get("purl", [])]


print("sbom", sbom_id)
for p in get(f"/api/v2/sbom/{sbom_id}/packages?limit=1000").get("items", []):
    if rx.search(p.get("name", "")) or any(rx.search(u) for u in purls(p)):
        print("package", p.get("name"), p.get("version"), purls(p))
adv = get(f"/api/v2/sbom/{sbom_id}/advisory")
print("advisories linked:", len(adv))
for a in adv:
    for st in a.get("status", []):
        pk = [u for p in st.get("packages", []) for u in purls(p)] or [p.get("name", "") for p in st.get("packages", [])]
        print(" *" if any(rx.search(u) for u in pk) else "  ", a.get("identifier"), st.get("identifier"),
              st.get("status"), st.get("average_severity"), pk[:2])
