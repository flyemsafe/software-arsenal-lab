import importlib.util
import pathlib
import re
import types
import unittest

import yaml

REPO = pathlib.Path(__file__).resolve().parents[1]


def load_module_with_stub_labcore(name: str, path: pathlib.Path):
    import sys

    if "labcore" not in sys.modules:
        stub = types.ModuleType("labcore")
        stub.Lab = object
        stub.call = lambda *a, **kw: (200, {})
        sys.modules["labcore"] = stub
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def strip_helm_placeholders(yaml_text: str) -> str:
    rendered = re.sub(r"\{\{-?\s*if\b.*?\}\}", "", yaml_text)
    rendered = re.sub(r"\{\{-?\s*end\s*-?\}\}", "", rendered)
    rendered = re.sub(r"\{\{\s*\.Values\.([a-zA-Z0-9_.-]+)\s*\}\}", "sample-val", rendered)
    rendered = re.sub(r"\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}", "sample.example.lab", rendered)
    return rendered


class SupplyChainManifestsAndPromoteTests(unittest.TestCase):

    def test_aircraft_status_board_naming_support(self):
        deploy = load_module_with_stub_labcore("deploy", REPO / "bin" / "deploy-fleet-readiness.py")
        self.assertIn("aircraft-status-board", deploy.DESCRIPTIONS)
        self.assertIn("aircraft-status-board-manifests", deploy.DESCRIPTIONS)
        catalog_text = (REPO / "fleet-readiness" / "catalog-info.yaml").read_text(encoding="utf-8")
        self.assertIn("Aircraft Status Board", catalog_text)

    def test_spec_tests_tekton_task_wired_into_push_and_promote_pipelines(self):
        build_tpl = REPO / "fleet-readiness" / "manifests" / "build" / "templates"
        spec_task_file = build_tpl / "tekton-task-spec-tests.yaml"
        self.assertTrue(spec_task_file.is_file(), "missing tekton-task-spec-tests.yaml")

        spec_task = yaml.safe_load(strip_helm_placeholders(spec_task_file.read_text(encoding="utf-8")))
        self.assertEqual(spec_task["kind"], "Task")
        self.assertEqual(spec_task["metadata"]["name"], "spec-tests-secured")
        script = spec_task["spec"]["steps"][0]["script"]
        self.assertIn("ControlledExchangeSpecTest", script)
        result_names = {r["name"] for r in spec_task["spec"].get("results", [])}
        self.assertIn("SPEC_TESTS_RESULT", result_names)

        push_pipe = yaml.safe_load(strip_helm_placeholders((build_tpl / "tekton-pipeline-push.yaml").read_text(encoding="utf-8")))
        push_tasks = {t["name"]: t for t in push_pipe["spec"]["tasks"]}
        self.assertIn("spec-tests", push_tasks)
        self.assertEqual(push_tasks["spec-tests"]["taskRef"]["name"], "spec-tests-secured")

        tag_pipe = yaml.safe_load(strip_helm_placeholders((build_tpl / "tekton-pipeline.yaml").read_text(encoding="utf-8")))
        tag_tasks = {t["name"]: t for t in tag_pipe["spec"]["tasks"]}
        self.assertIn("spec-tests", tag_tasks)
        self.assertEqual(tag_tasks["spec-tests"]["taskRef"]["name"], "spec-tests-secured")

    def test_private_maven_mirror_lock_and_network_policy(self):
        mirror = load_module_with_stub_labcore("maven_mirror", REPO / "bin" / "maven-mirror.py")
        self.assertTrue(hasattr(mirror, "render_settings_xml"), "maven-mirror.py must expose render_settings_xml()")
        locked_xml = mirror.render_settings_xml("https://gitlab.example.lab/api/v4/projects/9/packages/maven", "tok-123", mirror_all=True)
        self.assertIn("<mirrorOf>*</mirrorOf>", locked_xml)
        self.assertIn("<mirrors>", locked_xml)

        build_tpl = REPO / "fleet-readiness" / "manifests" / "build" / "templates"
        netpol_file = build_tpl / "networkpolicy-maven-lock.yaml"
        self.assertTrue(netpol_file.is_file(), "missing networkpolicy-maven-lock.yaml")
        netpol = yaml.safe_load(strip_helm_placeholders(netpol_file.read_text(encoding="utf-8")))
        self.assertEqual(netpol["kind"], "NetworkPolicy")
        self.assertIn("Egress", netpol["spec"]["policyTypes"])

        mvn_task = (build_tpl / "tekton-task-maven-build.yaml").read_text(encoding="utf-8")
        self.assertIn("REQUIRE_MIRROR_SETTINGS", mvn_task)
        sonar_task = (build_tpl / "tekton-task-sonar-scan.yaml").read_text(encoding="utf-8")
        self.assertIn("REQUIRE_MIRROR_SETTINGS", sonar_task)

    def test_conforma_policy_and_promote_release_evidence_checks(self):
        build_tpl = REPO / "fleet-readiness" / "manifests" / "build" / "templates"
        conforma_text = (build_tpl / "tekton-task-conforma-validate.yaml").read_text(encoding="utf-8")
        self.assertIn("ALLOWED_MAVEN_PURL_PREFIXES", conforma_text)
        self.assertIn("spec-tests", conforma_text)

        promote = load_module_with_stub_labcore("promote", REPO / "bin" / "promote-release.py")
        self.assertTrue(hasattr(promote, "validate_release_evidence"),
                        "promote-release.py must expose validate_release_evidence()")

        good_tp = [
            {
                "metadata": {
                    "labels": {"tekton.dev/pipelineTask": "spec-tests"},
                    "annotations": {"chains.tekton.dev/signed": "true", "chains.tekton.dev/transparency": "rekor?logIndex=101"},
                },
                "status": {
                    "conditions": [{"status": "True", "reason": "Succeeded"}],
                    "results": [{"name": "SPEC_TESTS_RESULT", "value": "PASSED"}],
                },
            },
            {
                "metadata": {
                    "labels": {"tekton.dev/pipelineTask": "upload-sbom-to-tpa"},
                    "annotations": {"chains.tekton.dev/signed": "true", "chains.tekton.dev/transparency": "rekor?logIndex=104"},
                },
                "status": {
                    "conditions": [{"status": "True", "reason": "Succeeded"}],
                    "results": [{"name": "LINK_TO_SBOM", "value": "https://tpa.example.lab/sbom/urn:uuid:1111"}],
                },
            },
        ]
        good_va = [
            {
                "metadata": {
                    "labels": {"tekton.dev/pipelineTask": "conforma-validate"},
                    "annotations": {"chains.tekton.dev/signed": "true", "chains.tekton.dev/transparency": "rekor?logIndex=109"},
                },
                "status": {
                    "conditions": [{"status": "True", "reason": "Succeeded"}],
                    "results": [{"name": "CONFORMA_OUTPUT", "value": '{"success": true, "violations": 0}'}],
                },
            }
        ]
        good_sbom = {
            "bomFormat": "CycloneDX",
            "components": [
                {"name": "quarkus-rest", "purl": "pkg:maven/io.quarkus/quarkus-rest@3.40.0.redhat-00001"},
                {"name": "quarkus-bom", "purl": "pkg:maven/com.redhat.quarkus.platform/quarkus-bom@3.40.0.redhat-00001"},
            ],
        }
        findings = promote.validate_release_evidence(good_tp, good_va, sbom_doc=good_sbom)
        self.assertEqual(findings, [])

        bad_sbom = {
            "bomFormat": "CycloneDX",
            "components": [
                {"name": "commons-io", "purl": "pkg:maven/commons-io/commons-io@2.6"},
            ],
        }
        bad_findings = promote.validate_release_evidence(good_tp, good_va, sbom_doc=bad_sbom)
        self.assertTrue(any("commons-io" in f for f in bad_findings), f"expected commons-io rejection, got {bad_findings}")

        missing_spec_findings = promote.validate_release_evidence(good_tp[1:], good_va, sbom_doc=good_sbom)
        self.assertTrue(any("spec-tests" in f for f in missing_spec_findings))

    def test_all_helm_templates_render_valid_yaml_without_hardcoded_lab_hosts_or_em_dashes(self):
        for root_dir in (
            REPO / "fleet-readiness" / "manifests" / "app",
            REPO / "fleet-readiness" / "manifests" / "build",
            REPO / "fleet-readiness" / "argocd",
        ):
            for path in sorted(root_dir.rglob("*.yaml")):
                raw = path.read_text(encoding="utf-8")
                self.assertNotIn("\u2014", raw, f"em dash found in {path.relative_to(REPO)}")
                self.assertNotIn("redhatworkshops.io", raw, f"hardcoded lab domain in {path.relative_to(REPO)}")
                docs = list(yaml.safe_load_all(strip_helm_placeholders(raw)))
                self.assertTrue(any(d is not None for d in docs), f"empty YAML in {path.relative_to(REPO)}")


    def test_techdocs_have_no_template_placeholders(self):
        # bin/deploy-fleet-readiness.py pushes app/ to GitLab as is, so TechDocs publishes these
        # pages without rendering. They must name the lab's real entities, not {{ placeholders }}.
        catalog = list(yaml.safe_load_all(strip_helm_placeholders(
            (REPO / "fleet-readiness" / "catalog-info.yaml").read_text(encoding="utf-8"))))
        names = {d["metadata"]["name"] for d in catalog}
        for path in sorted((REPO / "app" / "docs").rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("{{", text, f"unrendered placeholder in {path.relative_to(REPO)}")
        index = (REPO / "app" / "docs" / "index.md").read_text(encoding="utf-8")
        owner = next(d for d in catalog if d["kind"] == "Component")["spec"]["owner"]
        self.assertIn(f"`{owner}`", index)
        self.assertIn("fleet-readiness-api", names)
        self.assertIn("`fleet-readiness-api`", index)
        self.assertIn("gitlab.com/project-slug: fleet/fleet-readiness",
                      (REPO / "fleet-readiness" / "catalog-info.yaml").read_text(encoding="utf-8"))
        self.assertIn("GitLab `fleet/fleet-readiness`", index)

        argocd = (REPO / "fleet-readiness" / "argocd")
        for env in ("dev", "prod"):
            self.assertIn(f"namespace: fleet-readiness-{env}", (argocd / f"{env}.yaml").read_text(encoding="utf-8"))
            self.assertIn(f"`fleet-readiness-{env}`", index)

    def test_containerized_maven_runs_as_root(self):
        # The ubi9 OpenJDK image runs as a non-root user that cannot write the mounted /work and /m2.
        mod = load_module_with_stub_labcore("tap", REPO / "tools" / "test-agentic-patches.py")
        seen = {}

        def fake_run(cmd, **kw):
            seen["cmd"] = cmd
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")

        orig_which, orig_run = mod.shutil.which, mod.subprocess.run
        mod.shutil.which = lambda name: None
        mod.subprocess.run = fake_run
        try:
            mod.run_mvn(pathlib.Path("/tmp/app"), ["test"])
        finally:
            mod.shutil.which, mod.subprocess.run = orig_which, orig_run
        cmd = seen["cmd"]
        self.assertEqual(cmd[:2], ["podman", "run"])
        self.assertIn("--user", cmd)
        self.assertEqual(cmd[cmd.index("--user") + 1], "0")
        self.assertLess(cmd.index("--user"), cmd.index(mod.JDK_IMAGE))

if __name__ == "__main__":
    unittest.main()
