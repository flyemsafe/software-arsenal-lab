#!/usr/bin/env python3
"""Offline check of the quality-gate story in change/, without SonarQube or a cluster.

  python3 -I tools/test-change-patches.py [--skip-mvn]

tools/verify-change.sh proves the story against a live SonarQube. This script checks the
parts that need no server, so CI can run it on every pull request:
  - base app: no field @Inject, no System.out/err, no empty catch (java:S6813, S106, S108);
  - + 01-controlled-exchange.patch: applies, trips all three patterns, Maven tests pass;
  - + 02-fix-quality-gate.patch (on top of 01): applies, trips none, Maven tests pass.
Maven runs through local mvn, as in tools/test-agentic-patches.py.
"""
import argparse
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = ROOT / "app"
P1 = ROOT / "change/01-controlled-exchange.patch"
P2 = ROOT / "change/02-fix-quality-gate.patch"
errors = []


def smells(app_dir):
    """Which of the three lab rules any main Java source trips."""
    found = set()
    for f in (app_dir / "src/main/java").rglob("*.java"):
        text = f.read_text(encoding="utf-8")
        if re.search(r"@Inject\s+(?:private\s+|protected\s+|public\s+)?\w+(?:<[^>]*>)?\s+\w+\s*;", text):
            found.add("java:S6813")
        if "System.out." in text or "System.err." in text:
            found.add("java:S106")
        if re.search(r"catch\s*\([^)]+\)\s*\{\s*\}", text):
            found.add("java:S108")
    return found


def apply(app_dir, patch):
    r = subprocess.run(["git", "apply", str(patch)], cwd=app_dir, capture_output=True, text=True)
    if r.returncode != 0:
        errors.append(f"{patch.name} failed to apply: {r.stderr.strip()}")
    return r.returncode == 0


def mvn_test(app_dir, label):
    if not shutil.which("mvn"):
        errors.append("mvn not found (pass --skip-mvn to run the static checks only)")
        return
    print(f"Running Maven tests: {label}...")
    r = subprocess.run(["mvn", "-B", "-q", "test"], cwd=app_dir, capture_output=True, text=True)
    if r.returncode != 0:
        errors.append(f"{label}: mvn test failed:\n{r.stdout[-4000:]}\n{r.stderr[-2000:]}")


def stage(app_dir, label, want, run_mvn):
    got = smells(app_dir)
    if got != want:
        errors.append(f"{label}: expected rules {sorted(want) or 'none'}, got {sorted(got) or 'none'}")
    if run_mvn:
        mvn_test(app_dir, label)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-mvn", action="store_true")
    args = ap.parse_args()
    run_mvn = not args.skip_mvn

    for p in (P1, P2):
        if not p.is_file():
            errors.append(f"missing patch: {p.relative_to(ROOT)}")

    if not errors:
        with tempfile.TemporaryDirectory() as tmp:
            work = pathlib.Path(tmp) / "app"
            shutil.copytree(APP, work, ignore=shutil.ignore_patterns("target", ".DS_Store"))
            subprocess.run(["git", "init", "-q"], cwd=work, check=True)
            # Base runs Maven in tools/test-agentic-patches.py already; only the static check here.
            stage(work, "base", set(), False)
            if apply(work, P1):
                stage(work, "+01 change", {"java:S6813", "java:S106", "java:S108"}, run_mvn)
                if apply(work, P2):
                    stage(work, "+02 fix", set(), run_mvn)

    if errors:
        print("FAILED:")
        for e in errors:
            print("  -", e)
        return 1
    print("OK: base is clean, the change trips the three lab rules, the fix clears them"
          + ("" if args.skip_mvn else ", tests pass at each stage"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
