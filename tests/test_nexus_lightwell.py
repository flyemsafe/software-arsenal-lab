"""Offline checks for bin/nexus-repo.py's Lightwell proxy and SBOM link (issue #4). The live behaviour (the proxy
signing in to Lightwell, Nexus caching the provenance bundle) needs a lab; these pin what is sent to Nexus."""
import hashlib
import json
import unittest

from test_manifests_and_promote import REPO, load_module_with_stub_labcore

nexus = load_module_with_stub_labcore("nexus_repo", REPO / "bin" / "nexus-repo.py")

G, A, V = "org.postgresql", "postgresql", "42.3.3.rhlw-00006"
JAR = b"not a real jar, test bytes only"


class LightwellProxyTests(unittest.TestCase):

    def test_proxy_points_at_the_documented_java_remediated_tier_with_service_account_auth(self):
        self.assertEqual(nexus.LIGHTWELL_URL, "https://packages.redhat.com/lightwell/java/remediated/")
        body = nexus.proxy_body(nexus.LIGHTWELL_URL, "1234567|example-sa", "example-token")
        self.assertEqual(body["name"], "lightwell-remediated")
        self.assertEqual(body["proxy"]["remoteUrl"], nexus.LIGHTWELL_URL)
        self.assertEqual(body["proxy"]["contentMaxAge"], -1)
        self.assertEqual(body["maven"], {"versionPolicy": "RELEASE", "layoutPolicy": "STRICT", "contentDisposition": "ATTACHMENT"})
        self.assertEqual(body["httpClient"]["authentication"],
                         {"type": "username", "username": "1234567|example-sa", "password": "example-token"})

    def test_group_puts_the_lightwell_repositories_first_and_skips_missing_ones(self):
        members = ["maven-releases", "maven-snapshots", "maven-central", "lightwell-remediated"]
        everything = {"lightwell-remediated": "proxy", "lightwell-seeded": "hosted", "lightwell-sbom": "hosted"}
        self.assertEqual(nexus.group_order(members, everything),
                         ["lightwell-remediated", "lightwell-seeded", "lightwell-sbom",
                          "maven-releases", "maven-snapshots", "maven-central"])
        # no service account yet: no proxy, the hand-seeded copies lead
        no_proxy = {"lightwell-seeded": "hosted", "lightwell-sbom": "hosted"}
        self.assertEqual(nexus.group_order(["maven-central"], no_proxy)[:2], ["lightwell-seeded", "lightwell-sbom"])
        ordered = nexus.group_order(members, everything)
        self.assertEqual(nexus.group_order(ordered, everything), ordered)

    def test_check_script_resolves_the_driver_and_its_sbom_link(self):
        self.assertIn("org.postgresql:postgresql:42.3.3.rhlw-00006:json:cyclonedx", nexus.CHECK_SCRIPT)
        self.assertNotIn("%s", nexus.CHECK_SCRIPT)


class SbomLinkTests(unittest.TestCase):

    def test_maven_paths_for_jar_and_provenance_bundle(self):
        self.assertEqual(nexus.maven_path(G, A, V, ".jar"),
                         "org/postgresql/postgresql/42.3.3.rhlw-00006/postgresql-42.3.3.rhlw-00006.jar")
        self.assertTrue(nexus.maven_path(G, A, V, ".provenance.sigstore.json").endswith(
            "/postgresql-42.3.3.rhlw-00006.provenance.sigstore.json"))

    def test_link_document_names_the_jar_its_provenance_and_the_tpa_sbom(self):
        doc = nexus.link_bom(G, A, V, JAR, "https://nexus.example.lab/jar", "https://nexus.example.lab/prov",
                             "https://tpa.example.lab/sbom/1", "2026-12-15T00:00:00Z")
        json.dumps(doc)
        self.assertEqual((doc["bomFormat"], doc["specVersion"]), ("CycloneDX", "1.5"))
        comp = doc["metadata"]["component"]
        self.assertEqual(comp["purl"], "pkg:maven/org.postgresql/postgresql@42.3.3.rhlw-00006?type=jar")
        self.assertIn({"alg": "SHA-256", "content": hashlib.sha256(JAR).hexdigest()}, comp["hashes"])
        self.assertEqual([r["type"] for r in comp["externalReferences"]], ["distribution", "attestation", "bom"])
        self.assertEqual(comp["supplier"], {"name": "Red Hat Lightwell"})
        self.assertIn("not an SBOM published by Red Hat", json.dumps(doc["metadata"]["properties"]))

    def test_link_document_without_provenance_or_tpa_has_only_the_jar(self):
        doc = nexus.link_bom(G, A, "42.3.3", JAR, "https://nexus.example.lab/jar")
        comp = doc["metadata"]["component"]
        self.assertEqual([r["type"] for r in comp["externalReferences"]], ["distribution"])
        self.assertNotIn("supplier", comp)
        self.assertNotIn("timestamp", doc["metadata"])

    def test_multipart_carries_coordinates_classifier_and_file(self):
        body = nexus.multipart([("maven2.groupId", G), ("maven2.asset1", "x-cyclonedx.json", b"{}"),
                                ("maven2.asset1.classifier", "cyclonedx")], "b0undary")
        self.assertIn(b'name="maven2.groupId"\r\n\r\norg.postgresql\r\n', body)
        self.assertIn(b'name="maven2.asset1"; filename="x-cyclonedx.json"', body)
        self.assertTrue(body.endswith(b"--b0undary--\r\n"))


if __name__ == "__main__":
    unittest.main()
