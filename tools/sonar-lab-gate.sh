#!/usr/bin/env bash
# Create the quality gate the lab capture shows (one condition on Overall Code: Issues > 0),
# make it the default, and strip the new-code conditions SonarQube 10.x adds to any gate
# created through the API (new coverage >= 80% would fail a project that has no coverage
# report, and the lab's own fixed run passed at 0% coverage, so the lab gate does not have it).
# Usage: SONAR_PASSWORD=... tools/sonar-lab-gate.sh   (SONAR_HOST_URL defaults to localhost:9000)
set -eu
HOST="${SONAR_HOST_URL:-http://localhost:9000}"
AUTH="admin:${SONAR_PASSWORD:?set SONAR_PASSWORD}"
GATE="lab-any-issue"
curl -s -u "$AUTH" -X POST "$HOST/api/qualitygates/create?name=$GATE" > /dev/null || true
for id in $(curl -s -u "$AUTH" "$HOST/api/qualitygates/show?name=$GATE" |
            python3 -I -c 'import sys,json; print(" ".join(c["id"] for c in json.load(sys.stdin)["conditions"]))'); do
  curl -s -u "$AUTH" -X POST "$HOST/api/qualitygates/delete_condition?id=$id" > /dev/null
done
curl -s -u "$AUTH" -X POST "$HOST/api/qualitygates/create_condition?gateName=$GATE&metric=violations&op=GT&error=0" > /dev/null
curl -s -u "$AUTH" -X POST "$HOST/api/qualitygates/set_as_default?name=$GATE" > /dev/null
curl -s -u "$AUTH" "$HOST/api/qualitygates/show?name=$GATE" |
  python3 -I -c 'import sys,json; d=json.load(sys.stdin); print(d["name"], "default" if d.get("isDefault") else "", [(c["metric"], c["op"], c["error"]) for c in d["conditions"]])'
