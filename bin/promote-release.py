#!/usr/bin/env python3
"""Release a version of Fleet Readiness and promote it to production, end to end.

Run after bin/deploy-fleet-readiness.py has set the lab up. Each step skips what is already done, so a re-run
resumes where the last one stopped (or only checks a release that is already in prod):

  1. Release: commits <version> to fleet/fleet-readiness main (the same change as deploy --release) and waits
     for the push run on that commit.
  2. Tag: creates tag <version> and waits for the tag-promote run and the validate run it starts.
  3. Evidence: prints each run's result, Chains signing and Rekor log index, the ACS counts, the SBOM upload
     and the Conforma result.
  4. Merge: as the dev1 persona, approves and merges the "Promote <version> to production" merge request in
     fleet/fleet-readiness-manifests. dev1's token is a two-hour OAuth token from the persona password in the
     KeycloakRealmImport backstage (ns keycloak), held in memory; nothing is stored in GitLab.
  5. Prod: asks Argo CD to refresh fleet-readiness-prod, waits for it to be Synced and Healthy on the
     <version> image and for prod /api/info to report <version>, then sets that tag in this repo's values-prod.yaml so a re-run of the
     deploy script keeps prod on it. Commit that change.

Prints run names, numbers and statuses only; hosts are masked and tokens never printed.

Usage: bin/promote-release.py <version>
"""
import importlib.util
import json
import pathlib
import re
import sys
import time
import urllib.parse

REPO = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("deploy", REPO / "bin" / "deploy-fleet-readiness.py")
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)
labcore = deploy.labcore

NS = "fleet-readiness-build"
VALUES_PROD = REPO / "fleet-readiness" / "manifests" / "app" / "values" / "values-prod.yaml"
TERMINAL_OK = {"Succeeded", "Completed"}
ALLOWED_MAVEN_PURL_PREFIXES = (
    "pkg:maven/com.redhat",
    "pkg:maven/io.quarkus",
    "pkg:maven/jakarta",
    "pkg:maven/org.jboss",
    "pkg:maven/io.smallrye",
    "pkg:maven/org.eclipse",
    "pkg:maven/com.fasterxml.jackson",
    "pkg:maven/org.postgresql",
    "pkg:maven/io.agroal",
    "pkg:maven/io.netty",
    "pkg:maven/io.vertx",
    "pkg:maven/org.hibernate",
    "pkg:maven/org.apache.maven",
    "pkg:maven/com.example.readiness",
)
mask = lambda s: re.sub(r"[a-z0-9-]+\.apps\.cluster-[a-z0-9]+\.[a-z0-9.]+", "<host>", str(s))  # noqa: E731


def validate_release_evidence(tp_taskruns, va_taskruns, sbom_doc=None, allowed_purl_prefixes=ALLOWED_MAVEN_PURL_PREFIXES):
    """Offline-testable DoWI 8430.01 release gate checking Chains signatures, spec-tests, Conforma, and SBOM purls."""
    findings = []
    tp_by_task = {
        (tr.get("metadata", {}).get("labels") or {}).get("tekton.dev/pipelineTask"): tr
        for tr in tp_taskruns
    }
    va_by_task = {
        (tr.get("metadata", {}).get("labels") or {}).get("tekton.dev/pipelineTask"): tr
        for tr in va_taskruns
    }

    spec_tr = tp_by_task.get("spec-tests")
    if not spec_tr:
        findings.append("missing spec-tests TaskRun in tag-promote pipeline")
    else:
        cond = ((spec_tr.get("status") or {}).get("conditions") or [{}])[0]
        an = (spec_tr.get("metadata") or {}).get("annotations") or {}
        results = {x["name"]: x["value"] for x in (spec_tr.get("status") or {}).get("results", [])}
        if cond.get("reason") not in TERMINAL_OK:
            findings.append(f"spec-tests TaskRun ended with {cond.get('reason')}")
        if an.get("chains.tekton.dev/signed") != "true":
            findings.append("spec-tests TaskRun is not signed by Tekton Chains")
        if results.get("SPEC_TESTS_RESULT", "").strip() != "PASSED":
            findings.append(f"spec-tests SPEC_TESTS_RESULT is {results.get('SPEC_TESTS_RESULT')!r}, expected 'PASSED'")

    sbom_tr = tp_by_task.get("upload-sbom-to-tpa")
    if not sbom_tr:
        findings.append("missing upload-sbom-to-tpa TaskRun in tag-promote pipeline")
    else:
        an = (sbom_tr.get("metadata") or {}).get("annotations") or {}
        results = {x["name"]: x["value"] for x in (sbom_tr.get("status") or {}).get("results", [])}
        if an.get("chains.tekton.dev/signed") != "true":
            findings.append("upload-sbom-to-tpa TaskRun is not signed by Tekton Chains")
        if not results.get("LINK_TO_SBOM"):
            findings.append("upload-sbom-to-tpa TaskRun missing LINK_TO_SBOM result")

    conf_tr = va_by_task.get("conforma-validate")
    if not conf_tr:
        findings.append("missing conforma-validate TaskRun in validate pipeline")
    else:
        an = (conf_tr.get("metadata") or {}).get("annotations") or {}
        results = {x["name"]: x["value"] for x in (conf_tr.get("status") or {}).get("results", [])}
        if an.get("chains.tekton.dev/signed") != "true":
            findings.append("conforma-validate TaskRun is not signed by Tekton Chains")
        raw_out = results.get("CONFORMA_OUTPUT", "").strip()
        try:
            parsed = json.loads(raw_out) if raw_out else {}
        except json.JSONDecodeError:
            parsed = {}
        if not parsed.get("success") or int(parsed.get("violations", 1)) != 0:
            findings.append(f"conforma-validate did not pass cleanly: {raw_out}")

    if sbom_doc is not None:
        for comp in sbom_doc.get("components", []):
            purl = comp.get("purl") or ""
            if purl.startswith("pkg:maven/") and not any(purl.startswith(p) for p in allowed_purl_prefixes):
                findings.append(f"unapproved Maven dependency purl in SBOM: {purl}")

    return findings


def runs(lab, pipeline):
    items = lab.oc("get", "pipelineruns", "-n", NS, "-l", f"tekton.dev/pipeline={pipeline}", "-o", "json")["items"]
    return sorted(items, key=lambda r: r["metadata"]["creationTimestamp"])


def param(run, name):
    return next((p["value"] for p in run["spec"].get("params", []) if p["name"] == name), None)


def wait_run(lab, pipeline, match, what, timeout=1800):
    """Wait for the newest run of pipeline that match() accepts to end. Returns it; exits if it failed."""
    t0, last = time.time(), ""
    while time.time() - t0 < timeout:
        found = [r for r in runs(lab, pipeline) if match(r)]
        if found:
            run = found[-1]
            cond = (run.get("status", {}).get("conditions") or [{}])[0]
            reason, name = cond.get("reason", "Pending"), run["metadata"]["name"]
            if cond.get("status") in ("True", "False"):
                print(f"  {name}: {reason} ({what})")
                if reason not in TERMINAL_OK:
                    raise SystemExit(f"{name} ended {reason}. Check: tkn pipelinerun logs {name} -n {NS}")
                return run
            state = f"{name} {reason}"
        else:
            state = f"waiting for the {pipeline} run ({what})"
        if state != last:
            print(f"  {int(time.time() - t0)}s {state}")
            last = state
        time.sleep(15)
    raise SystemExit(f"Timed out after {timeout}s waiting for {pipeline} ({what})")


def evidence(lab, run):
    an = run["metadata"]["annotations"]
    print(f"  == {run['metadata']['name']}: signed={an.get('chains.tekton.dev/signed')} "
          f"rekor {an.get('chains.tekton.dev/transparency', '').rpartition('=')[2] or '-'}")
    trs = lab.oc("get", "taskruns", "-n", NS, "-l", f"tekton.dev/pipelineRun={run['metadata']['name']}", "-o", "json")["items"]
    for tr in sorted(trs, key=lambda t: t["metadata"]["creationTimestamp"]):
        task = tr["metadata"]["labels"]["tekton.dev/pipelineTask"]
        res = {x["name"]: x["value"] for x in tr["status"].get("results", [])}
        tan = tr["metadata"]["annotations"]
        line = (f"     {task}: {tr['status']['conditions'][0]['reason']} signed={tan.get('chains.tekton.dev/signed')} "
                f"rekor {tan.get('chains.tekton.dev/transparency', '').rpartition('=')[2] or '-'}")
        if "SCAN_OUTPUT" in res:
            line += " " + json.dumps(json.loads(res["SCAN_OUTPUT"])["vulnerabilities"])
        if "CONFORMA_OUTPUT" in res:
            line += " " + res["CONFORMA_OUTPUT"].strip()
        if "LINK_TO_SBOM" in res:
            line += " sbom " + mask(res["LINK_TO_SBOM"]).rpartition("/")[2]
        if "IMAGE_URL" in res:
            line += " " + mask(res["IMAGE_URL"])
        print(line)


def persona_gitlab(lab, host, user):
    ri = lab.oc("get", "keycloakrealmimports.k8s.keycloak.org", "backstage", "-n", "keycloak", "-o", "json")
    u = next(x for x in ri["spec"]["realm"]["users"] if x["username"] == user)
    pw = next(c["value"] for c in u["credentials"] if c.get("type") == "password")
    s, r = labcore.call("POST", f"https://{host}/oauth/token", {}, body={"grant_type": "password", "username": user, "password": pw})
    if s != 200:
        raise SystemExit(f"GitLab OAuth token for {user}: HTTP {s} {r.get('error') if isinstance(r, dict) else ''}")
    gl = deploy.GitLab(host, "unused")
    gl.h = {"Authorization": "Bearer " + r["access_token"]}
    return gl


def merge(lab, f, root, version):
    title = f"Promote {version} to production"
    pid = root.pid("fleet-readiness-manifests")
    mrs = root.call("GET", f"/projects/{pid}/merge_requests?search={urllib.parse.quote(title)}&in=title&per_page=20")
    mrs = [m for m in mrs if m["title"] == title and m["state"] in ("opened", "merged")]
    if not mrs:
        # The validate run's open-prod-pr task opens no MR when prod's values already carry this tag
        # (a fresh lab, where the deploy script pushed values-prod.yaml at the release).
        s, values = labcore.call("GET", f"{root.api}/projects/{pid}/repository/files/"
                                 f"{urllib.parse.quote('app/values/values-prod.yaml', safe='')}/raw?ref=main", root.h)
        if s == 200 and isinstance(values, str) and re.search(rf'(?m)^\s*tag:\s*"{re.escape(version)}"', values):
            print(f"  prod values on main already at {version}: no MR needed")
            return
        raise SystemExit(f"No open or merged MR titled '{title}' in {deploy.GROUP}/fleet-readiness-manifests")
    mr = mrs[0]
    if mr["state"] == "merged":
        print(f"  !{mr['iid']} already merged by {(mr.get('merged_by') or {}).get('username')} at {mr['merge_commit_sha'][:8]}")
        return
    gl = persona_gitlab(lab, f["gitlab_host"], deploy.OWNER)
    approvals = gl.call("GET", f"/projects/{pid}/merge_requests/{mr['iid']}/approvals")
    if deploy.OWNER not in [a["user"]["username"] for a in approvals.get("approved_by", [])]:
        gl.call("POST", f"/projects/{pid}/merge_requests/{mr['iid']}/approve")
        print(f"  !{mr['iid']} approved by {deploy.OWNER}")
    r = gl.call("PUT", f"/projects/{pid}/merge_requests/{mr['iid']}/merge")
    print(f"  !{mr['iid']} merged by {r['merged_by']['username']} at {r['merge_commit_sha'][:8]}")


def prod(lab, version, timeout=900):
    lab.oc("annotate", "applications.argoproj.io", "fleet-readiness-prod", "-n", "rhdh-gitops",
           "argocd.argoproj.io/refresh=normal", "--overwrite", json_out=False)
    host = lab.oc("get", "route", "fleet-readiness", "-n", "fleet-readiness-prod", "-o", "json")["spec"]["host"]
    t0, last = time.time(), ""
    while time.time() - t0 < timeout:
        st = lab.oc("get", "applications.argoproj.io", "fleet-readiness-prod", "-n", "rhdh-gitops", "-o", "json").get("status", {})
        sync, health = st.get("sync", {}), st.get("health", {}).get("status")
        s, info = labcore.call("GET", f"https://{host}/api/info", verify=False)
        got = info.get("version") if isinstance(info, dict) else None
        state = f"argo {sync.get('status')}/{health} at {str(sync.get('revision'))[:8]}, /api/info {s} {got}"
        if state != last:
            print(f"  {int(time.time() - t0)}s {state}")
            last = state
        images = st.get("summary", {}).get("images", [])
        if (f"{deploy.GROUP}/fleet-readiness:{version}" in " ".join(images) and sync.get("status") == "Synced"
                and health == "Healthy" and got == version):
            break
        time.sleep(15)
    else:
        raise SystemExit(f"Timed out: prod did not report {version}. Check: oc get applications -n rhdh-gitops fleet-readiness-prod")
    text = VALUES_PROD.read_text()
    new = re.sub(r'(?m)^(\s*tag:\s*)"[^"]*"', rf'\g<1>"{version}"', text, count=1)
    if new != text:
        VALUES_PROD.write_text(new)
        print(f"  {VALUES_PROD.relative_to(REPO)} set to {version}: commit it")


def main():
    args = [a for a in sys.argv[1:] if a != "--check"]
    check_only = "--check" in sys.argv[1:]
    name = "adv-app-platform"
    if len(args) == 3 and args[1] == "--lab":
        name, args = args[2], args[:1]
    if len(args) != 1 or not re.fullmatch(r"\d+\.\d+\.\d+", args[0]):
        raise SystemExit("usage: bin/promote-release.py [--check] <version, e.g. 1.1.0> [--lab <name>]")
    version = args[0]
    lab = labcore.Lab(name, str(REPO))
    f = deploy.facts(lab)
    root = deploy.GitLab(f["gitlab_host"], lab.secret("gitlab", "root-user-personal-token", "token"))

    print("1. Release")
    deploy.release(root, version)
    head = root.call("GET", f"/projects/{root.pid('fleet-readiness')}/repository/branches/main")["commit"]["id"]
    tags = root.call("GET", f"/projects/{root.pid('fleet-readiness')}/repository/tags?search={urllib.parse.quote(f"^{version}$")}")
    tagged = any(t["name"] == version for t in tags)
    if not tagged:
        wait_run(lab, "fleet-readiness-push", lambda r: param(r, "git-revision") == head, f"main at {head[:8]}")

    print("2. Tag")
    if tagged:
        print(f"  tag {version} exists")
    else:
        r = root.call("POST", f"/projects/{root.pid('fleet-readiness')}/repository/tags?tag_name={version}&ref={head}")
        print(f"  tag {version} created at {r['commit']['short_id']}")
    tp = wait_run(lab, "fleet-readiness-tag-promote", lambda r: param(r, "git-tag") == version, f"tag {version}")
    va = wait_run(lab, "fleet-readiness-validate", lambda r: param(r, "git-tag") == version, f"tag {version}")

    print("3. Evidence")
    evidence(lab, tp)
    evidence(lab, va)
    tp_trs = lab.oc("get", "taskruns", "-n", NS, "-l", f"tekton.dev/pipelineRun={tp['metadata']['name']}", "-o", "json")["items"]
    va_trs = lab.oc("get", "taskruns", "-n", NS, "-l", f"tekton.dev/pipelineRun={va['metadata']['name']}", "-o", "json")["items"]
    gate_findings = validate_release_evidence(tp_trs, va_trs)
    if gate_findings:
        raise SystemExit("Release evidence gate failed:\n  - " + "\n  - ".join(gate_findings))
    if check_only:
        print(f"check ok: release evidence verified for {version}")
        return

    print("4. Merge")
    merge(lab, f, root, version)

    print("5. Prod")
    prod(lab, version)
    print(f"done: prod reports {version}")


if __name__ == "__main__":
    main()
