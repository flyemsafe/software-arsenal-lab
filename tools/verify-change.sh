#!/usr/bin/env bash
# Prove the demo's quality-gate story against a local SonarQube:
#   base app            -> tests pass, gate PASSED, 0 issues
#   + 01 (the change)   -> tests pass, gate FAILED on java:S6813, java:S106, java:S108 only
#   + 02 (the fix)      -> tests pass, gate PASSED, 0 issues
# Usage: SONAR_PASSWORD=... tools/verify-change.sh   (SONAR_HOST_URL defaults to localhost:9000)
# Run tools/sonar-lab-gate.sh first so the default gate matches the lab (see tools/README.md).
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HOST="${SONAR_HOST_URL:-http://localhost:9000}"
AUTH="admin:${SONAR_PASSWORD:?set SONAR_PASSWORD}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
KEY="fleet-readiness-verify"

issues() {
  # Wait for the background task to settle, then list the rules with open issues, sorted, once each.
  sleep 2
  curl -s -u "$AUTH" "$HOST/api/issues/search?componentKeys=$KEY&resolved=false&ps=100" |
    python3 -I -c 'import sys,json; print(" ".join(sorted({i["rule"] for i in json.load(sys.stdin)["issues"]})))'
}

issue_lines() {
  # One line per open issue: rule, file, line.
  curl -s -u "$AUTH" "$HOST/api/issues/search?componentKeys=$KEY&resolved=false&ps=100" |
    python3 -I -c 'import sys,json
for i in sorted(json.load(sys.stdin)["issues"], key=lambda i: (i["component"], i.get("line", 0))):
    print("    " + i["rule"] + " " + i["component"].split("/")[-1] + ":" + str(i.get("line", "")))'
}

run() {
  local label="$1" want_gate="$2" want_rules="$3"
  "$ROOT/tools/sonar-scan.sh" "$WORK/app" "$KEY" > "$WORK/$label.log" 2>&1
  local code=$?
  local gate="PASSED"; [ $code -ne 0 ] && gate="FAILED"
  if grep -q "QUALITY GATE STATUS" "$WORK/$label.log"; then :; else
    echo "[$label] scan did not reach the quality gate (exit $code); see log:"; tail -30 "$WORK/$label.log"; exit 1
  fi
  local tests; tests=$(cat "$WORK"/app/target/surefire-reports/*.txt | grep -o 'Tests run: [0-9]*, Failures: [0-9]*, Errors: [0-9]*' | awk -F'[:,]' '{r+=$2; f+=$4; e+=$6} END {print r" run, "f" failures, "e" errors"}')
  local rules; rules="$(issues)"
  echo "[$label] tests: $tests | gate: $gate | rules: ${rules:-none}"
  [ -n "$rules" ] && issue_lines
  [ "$gate" = "$want_gate" ] || { echo "  expected gate $want_gate"; exit 1; }
  [ "$rules" = "$want_rules" ] || { echo "  expected issues: ${want_rules:-none}"; exit 1; }
}

curl -s -u "$AUTH" -X POST "$HOST/api/projects/delete?project=$KEY" > /dev/null
tar -C "$ROOT" --exclude=app/target -cf - app | tar -C "$WORK" -xf -
cd "$WORK/app" && git init -q && git add -A && git -c user.email=v@example.com -c user.name=v commit -qm base

run base PASSED ""
git -C "$WORK/app" apply --index "$ROOT/change/01-controlled-exchange.patch" || exit 1
run change FAILED "java:S106 java:S108 java:S6813"
git -C "$WORK/app" apply --index "$ROOT/change/02-fix-quality-gate.patch" || exit 1
run fixed PASSED ""
echo "OK: base passes, the change fails on the three lab rules, the fix passes."
