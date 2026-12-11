#!/usr/bin/env bash
# Run the same SonarQube analysis the build pipeline's sonar-scan task runs, against a local
# SonarQube. Usage: tools/sonar-scan.sh <app dir> [project key]
# Needs SONAR_HOST_URL (default http://localhost:9000) and SONAR_PASSWORD for the admin user.
# Exit code is the quality gate result: 0 passed, non-zero failed.
set -u
APP_DIR="${1:?app dir}"
KEY="${2:-fleet-readiness}"
SONAR_HOST_URL="${SONAR_HOST_URL:-http://localhost:9000}"
cd "$APP_DIR" || exit 2
mvn -B -q package || exit 3
mvn -B org.sonarsource.scanner.maven:sonar-maven-plugin:sonar \
  -Dsonar.host.url="${SONAR_HOST_URL}" \
  -Dsonar.projectKey="${KEY}" \
  -Dsonar.login=admin \
  -Dsonar.password="${SONAR_PASSWORD:?set SONAR_PASSWORD}" \
  -Dsonar.qualitygate.wait=true
