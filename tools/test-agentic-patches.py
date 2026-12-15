#!/usr/bin/env python3
"""Verify the domain fields, Red Hat build of Quarkus profile, and three staged patches (#45).

  python3 -I tools/test-agentic-patches.py [--skip-mvn]

Checks:
  1. Static domain & POM checks:
     - MaintenanceLock enum (NONE, PHASE, ENGINE_TEARDOWN), Aircraft.maintenanceLock,
       InstalledComponent.remainingLifeTenths, and import.sql seed values (PHASE on NX-109,
       ENGINE_TEARDOWN on NX-105, 150 tenths on DEMO-SN-0093);
     - app/pom.xml defines profile 'redhat-quarkus' targeting com.redhat.quarkus.platform
       3.40.0.redhat-00001;
     - All three staged patches exist under change/:
         01-vibe-conceptual-bug.patch
         02-unvetted-dep-and-rules.patch
         03-governed-agentic-fix.patch
  2. Real Maven + JUnit execution (via local mvn or containerized ubi9/openjdk-21:1.20):
     - Base app passes all unit and contract tests;
     - 01-vibe-conceptual-bug.patch has zero SonarQube style-violation patterns (@Inject field,
       System.out, empty catch), passes naive unit tests (!ControlledExchangeSpecTest), and
       FAILS ControlledExchangeSpecTest;
     - 02-unvetted-dep-and-rules.patch introduces unapproved commons-io:2.6 and the three
       SonarQube rule patterns (@Inject, System.out.println, empty catch);
     - 03-governed-agentic-fix.patch passes the full test suite including
       ControlledExchangeSpecTest and OpenApiContractTest with zero SonarQube style patterns.
"""
import argparse
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = ROOT / "app"
JDK_IMAGE = "registry.access.redhat.com/ubi9/openjdk-21:1.20"
M2_CACHE = pathlib.Path.home() / ".cache" / "depot-m2"
errors = []


def expect(cond, msg):
    if not cond:
        errors.append(msg)


def has_sonar_smells(java_text):
    field_inject = bool(re.search(r"@Inject\s+\w+", java_text))
    sysout = "System.out." in java_text or "System.err." in java_text
    empty_catch = bool(re.search(r"catch\s*\([^)]+\)\s*\{\s*\}", java_text))
    return field_inject, sysout, empty_catch


def run_mvn(app_dir, extra_args):
    if shutil.which("mvn"):
        cmd = ["mvn", "-B", "-q", *extra_args]
        return subprocess.run(cmd, cwd=app_dir, capture_output=True, text=True)
    M2_CACHE.mkdir(parents=True, exist_ok=True)
    cmd = [
        # The JDK image runs as a non-root user that cannot write the mounted /work and /m2.
        "podman", "run", "--rm", "--user", "0",
        "-v", f"{app_dir}:/work:Z",
        "-v", f"{M2_CACHE}:/m2:Z",
        "-w", "/work",
        JDK_IMAGE,
        "mvn", "-B", "-q", "-Dmaven.repo.local=/m2", *extra_args,
    ]
    return subprocess.run(cmd, capture_output=True, text=True)


def copy_app(dest):
    shutil.copytree(APP, dest, ignore=shutil.ignore_patterns("target", ".DS_Store"))
    subprocess.run(["git", "init", "-q"], cwd=dest, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-mvn", action="store_true")
    args = ap.parse_args()

    lock_file = APP / "src/main/java/com/example/readiness/model/MaintenanceLock.java"
    expect(lock_file.is_file(), "missing MaintenanceLock.java")
    if lock_file.is_file():
        lt = lock_file.read_text(encoding="utf-8")
        for val in ("NONE", "PHASE", "ENGINE_TEARDOWN"):
            expect(val in lt, f"MaintenanceLock.java missing {val}")

    aircraft_java = (APP / "src/main/java/com/example/readiness/model/Aircraft.java").read_text(encoding="utf-8")
    expect("maintenanceLock" in aircraft_java, "Aircraft.java missing maintenanceLock field")

    comp_java = (APP / "src/main/java/com/example/readiness/model/InstalledComponent.java").read_text(encoding="utf-8")
    expect("remainingLifeTenths" in comp_java, "InstalledComponent.java missing remainingLifeTenths field")

    sql = (APP / "src/main/resources/import.sql").read_text(encoding="utf-8")
    expect("'NX-109'" in sql and "'PHASE'" in sql, "import.sql must mark NX-109 PHASE")
    expect("'NX-105'" in sql and "'ENGINE_TEARDOWN'" in sql, "import.sql must mark NX-105 ENGINE_TEARDOWN")
    expect("'DEMO-SN-0093'" in sql and "150" in sql, "import.sql must seed 150 tenths on DEMO-SN-0093")

    pom = (APP / "pom.xml").read_text(encoding="utf-8")
    expect("<id>redhat-quarkus</id>" in pom and "com.redhat.quarkus.platform" in pom and "3.40" in pom,
           "app/pom.xml must declare profile redhat-quarkus for Red Hat build of Quarkus 3.40")

    p1 = ROOT / "change/01-vibe-conceptual-bug.patch"
    p2 = ROOT / "change/02-unvetted-dep-and-rules.patch"
    p3 = ROOT / "change/03-governed-agentic-fix.patch"
    for p in (p1, p2, p3):
        expect(p.is_file(), f"missing patch: {p.relative_to(ROOT)}")

    if errors:
        print("FAILED (static checks):")
        for e in errors:
            print("  -", e)
        return 1

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = pathlib.Path(tmp)

        # Check patch 01 applies and has 0 Sonar style smells
        d1 = tmp_path / "app-01"
        copy_app(d1)
        r = subprocess.run(["git", "apply", str(p1)], cwd=d1, capture_output=True, text=True)
        expect(r.returncode == 0, f"01-vibe-conceptual-bug.patch failed to apply: {r.stderr.strip()}")
        if r.returncode == 0:
            res_java = (d1 / "src/main/java/com/example/readiness/ControlledExchangeResource.java").read_text(encoding="utf-8")
            fi, so, ec = has_sonar_smells(res_java)
            expect(not (fi or so or ec), f"01-vibe-conceptual-bug.patch must have 0 Sonar style smells, got {(fi, so, ec)}")
            expect((d1 / "src/test/java/com/example/readiness/ControlledExchangeSpecTest.java").is_file(),
                   "01-vibe-conceptual-bug.patch must include ControlledExchangeSpecTest.java")

        # Check patch 02 applies and carries commons-io:2.6 + all 3 Sonar smells
        d2 = tmp_path / "app-02"
        copy_app(d2)
        r = subprocess.run(["git", "apply", str(p2)], cwd=d2, capture_output=True, text=True)
        expect(r.returncode == 0, f"02-unvetted-dep-and-rules.patch failed to apply: {r.stderr.strip()}")
        if r.returncode == 0:
            pom2 = (d2 / "pom.xml").read_text(encoding="utf-8")
            expect("commons-io" in pom2 and "2.6" in pom2, "02 patch must add unapproved commons-io:2.6")
            res2 = (d2 / "src/main/java/com/example/readiness/ControlledExchangeResource.java").read_text(encoding="utf-8")
            fi, so, ec = has_sonar_smells(res2)
            expect(fi and so and ec, f"02 patch must trip all 3 Sonar rules, got {(fi, so, ec)}")

        # Check patch 03 applies cleanly with 0 Sonar smells and no commons-io:2.6
        d3 = tmp_path / "app-03"
        copy_app(d3)
        r = subprocess.run(["git", "apply", str(p3)], cwd=d3, capture_output=True, text=True)
        expect(r.returncode == 0, f"03-governed-agentic-fix.patch failed to apply: {r.stderr.strip()}")
        if r.returncode == 0:
            pom3 = (d3 / "pom.xml").read_text(encoding="utf-8")
            expect("commons-io" not in pom3, "03 patch must not carry unapproved commons-io")
            res3 = (d3 / "src/main/java/com/example/readiness/ControlledExchangeResource.java").read_text(encoding="utf-8")
            fi, so, ec = has_sonar_smells(res3)
            expect(not (fi or so or ec), f"03 patch must have 0 Sonar smells, got {(fi, so, ec)}")

        if not errors and not args.skip_mvn:
            d0 = tmp_path / "app-base"
            copy_app(d0)
            print("Running Maven tests on base app...")
            r0 = run_mvn(d0, ["test"])
            expect(r0.returncode == 0, f"base app mvn test failed:\n{r0.stdout}\n{r0.stderr}")

            print("Running naive tests on patch 01 (expect PASS)...")
            r1_naive = run_mvn(d1, ["test", "-Dtest=!ControlledExchangeSpecTest"])
            expect(r1_naive.returncode == 0, f"patch 01 naive tests failed:\n{r1_naive.stdout}\n{r1_naive.stderr}")

            print("Running ControlledExchangeSpecTest on patch 01 (expect FAIL on 150 tenths / PHASE lock)...")
            r1_spec = run_mvn(d1, ["test", "-Dtest=ControlledExchangeSpecTest"])
            expect(r1_spec.returncode != 0, "patch 01 unexpectedly PASSED ControlledExchangeSpecTest!")

            print("Running full test suite including ControlledExchangeSpecTest on patch 03 (expect PASS)...")
            r3_all = run_mvn(d3, ["test"])
            expect(r3_all.returncode == 0, f"patch 03 full mvn test failed:\n{r3_all.stdout}\n{r3_all.stderr}")

    if errors:
        print("FAILED:")
        for e in errors:
            print("  -", e)
        return 1
    print("OK: domain model, Quarkus 3.40 profile, ControlledExchangeSpecTest, and all 3 patches verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
