#!/usr/bin/env python3
"""Fleet Readiness 1.0 and 1.1 side by side for guests, apart from the dev and prod the demo drives.

Builds the app from this depot's app/ on the cluster twice: as it is (1.0.4, the unit's version before FR-118)
and with change/01 and change/02 applied (1.1.0, the controlled exchange). Both carry the same UI, which shows
the controlled exchange only on 1.1. Each runs with its own PostgreSQL on an emptyDir, so a restart puts the
sample data back, in the namespace fleet-readiness-explore, behind edge Routes on the cluster's trusted
certificate. The guest page links 1.0; the presenter shares 1.1 when the demo reaches it.

  KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/guests/20-fleet-readiness-versions.py [--rebuild]
  Reset the sample data: oc rollout restart deployment -n fleet-readiness-explore
"""
import argparse
import json
import pathlib
import secrets
import shutil
import string
import subprocess
import tempfile

NS = "fleet-readiness-explore"
DEPOT = pathlib.Path(__file__).resolve().parents[3]
VERSIONS = {"v1-0": [], "v1-1": ["01-controlled-exchange.patch", "02-fix-quality-gate.patch"]}
DB_IMAGE = "registry.redhat.io/rhel9/postgresql-16:latest"
# The pipeline builds the jar and then the runtime image (app/Containerfile); one multi-stage build does both.
CONTAINERFILE = """FROM registry.access.redhat.com/ubi9/openjdk-21:1.20 AS build
COPY --chown=185 . /src
WORKDIR /src
RUN mvn -B -q package -DskipTests
FROM registry.access.redhat.com/ubi9/openjdk-21-runtime:1.20
ENV LANG='en_US.UTF-8' LANGUAGE='en_US:en'
COPY --from=build --chown=185 /src/target/quarkus-app/lib/ /deployments/lib/
COPY --from=build --chown=185 /src/target/quarkus-app/*.jar /deployments/
COPY --from=build --chown=185 /src/target/quarkus-app/app/ /deployments/app/
COPY --from=build --chown=185 /src/target/quarkus-app/quarkus/ /deployments/quarkus/
EXPOSE 8080
USER 185
ENV JAVA_OPTS_APPEND="-Dquarkus.http.host=0.0.0.0 -Djava.util.logging.manager=org.jboss.logmanager.LogManager"
ENV JAVA_APP_JAR="/deployments/quarkus-run.jar"
"""


def oc(*args, stdin=None):
    return subprocess.run(["oc", *args], input=stdin, check=True, capture_output=True, text=True).stdout


def apply(obj):
    oc("apply", "-f", "-", stdin=json.dumps(obj))


def exists(*args):
    return subprocess.run(["oc", "get", *args, "-n", NS], capture_output=True).returncode == 0


def build(v, patches, rebuild):
    apply({"apiVersion": "image.openshift.io/v1", "kind": "ImageStream", "metadata": {"name": "fleet-readiness", "namespace": NS}})
    if exists("istag", f"fleet-readiness:{v}") and not rebuild:
        print(f"fleet-readiness:{v}: built")
        return
    apply({"apiVersion": "build.openshift.io/v1", "kind": "BuildConfig", "metadata": {"name": f"fleet-readiness-{v}", "namespace": NS},
           "spec": {"source": {"type": "Binary"},
                    "strategy": {"type": "Docker", "dockerStrategy": {"dockerfilePath": "Containerfile.explore"}},
                    "output": {"to": {"kind": "ImageStreamTag", "name": f"fleet-readiness:{v}"}},
                    "resources": {"limits": {"memory": "2Gi"}}}})
    with tempfile.TemporaryDirectory() as tmp:
        src = pathlib.Path(tmp) / "app"
        shutil.copytree(DEPOT / "app", src, ignore=shutil.ignore_patterns("target", "node_modules"))
        for p in patches:
            subprocess.run(["git", "apply", str(DEPOT / "change" / p)], cwd=src, check=True)
        (src / "Containerfile.explore").write_text(CONTAINERFILE)
        # app/.dockerignore admits only the pipeline's target/ output; this build compiles the source itself.
        (src / ".dockerignore").write_text("target\n")
        subprocess.run(["oc", "start-build", f"fleet-readiness-{v}", "-n", NS, "--from-dir", str(src), "--wait"],
                       check=True, capture_output=True, text=True)
    print(f"fleet-readiness:{v}: built from app/" + (" with " + ", ".join(patches) if patches else ""))


def deployment(name, image, port, env, probe, volumes=(), mounts=(), trigger=None):
    labels = {"app": name, "app.kubernetes.io/part-of": NS}
    meta = {"name": name, "namespace": NS, "labels": labels}
    if trigger:
        # Rolls the app out again whenever its ImageStreamTag is rebuilt.
        meta["annotations"] = {"image.openshift.io/triggers": json.dumps(
            [{"from": {"kind": "ImageStreamTag", "name": trigger}, "fieldPath": f'spec.template.spec.containers[?(@.name=="{name}")].image'}])}
    return {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": meta,
            "spec": {"replicas": 1, "selector": {"matchLabels": {"app": name}}, "strategy": {"type": "Recreate"},
                     "template": {"metadata": {"labels": labels}, "spec": {
                         "containers": [{"name": name, "image": image, "ports": [{"containerPort": port}], "env": env,
                                         "readinessProbe": probe, "volumeMounts": list(mounts),
                                         "resources": {"requests": {"cpu": "100m", "memory": "256Mi"},
                                                       "limits": {"cpu": "500m", "memory": "512Mi"}}}],
                         "volumes": list(volumes)}}}}


def service(name, port):
    return {"apiVersion": "v1", "kind": "Service", "metadata": {"name": name, "namespace": NS},
            "spec": {"selector": {"app": name}, "ports": [{"port": port, "targetPort": port}]}}


def main():
    ap = argparse.ArgumentParser(description="Fleet Readiness 1.0 and 1.1 for guests.")
    ap.add_argument("--rebuild", action="store_true", help="build both images again from app/")
    a = ap.parse_args()
    apply({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NS}})
    if not exists("secret", "fleet-readiness-db"):
        alnum = string.ascii_letters + string.digits
        apply({"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "fleet-readiness-db", "namespace": NS},
               "type": "Opaque", "stringData": {"password": "".join(secrets.choice(alnum) for _ in range(20))}})
    pw = {"name": "POSTGRESQL_PASSWORD", "valueFrom": {"secretKeyRef": {"name": "fleet-readiness-db", "key": "password"}}}
    login = [{"name": "POSTGRESQL_USER", "value": "readiness"}, {"name": "POSTGRESQL_DATABASE", "value": "readiness"}, pw]
    for v, patches in VERSIONS.items():
        build(v, patches, a.rebuild)
        db, app = f"fleet-readiness-{v}-db", f"fleet-readiness-{v}"
        apply(deployment(db, DB_IMAGE, 5432, login, {"tcpSocket": {"port": 5432}, "periodSeconds": 5},
                         volumes=[{"name": "data", "emptyDir": {}}], mounts=[{"name": "data", "mountPath": "/var/lib/pgsql/data"}]))
        apply(service(db, 5432))
        image = oc("get", "istag", f"fleet-readiness:{v}", "-n", NS, "-o", "jsonpath={.image.dockerImageReference}")
        apply(deployment(app, image, 8080, login + [{"name": "POSTGRESQL_HOST", "value": db}],
                         {"httpGet": {"path": "/q/health/ready", "port": 8080}, "periodSeconds": 5}, trigger=f"fleet-readiness:{v}"))
        apply(service(app, 8080))
        apply({"apiVersion": "route.openshift.io/v1", "kind": "Route", "metadata": {"name": app, "namespace": NS},
               "spec": {"to": {"kind": "Service", "name": app}, "port": {"targetPort": 8080},
                        "tls": {"termination": "edge", "insecureEdgeTerminationPolicy": "Redirect"}}})
    for v in VERSIONS:
        for name in (f"fleet-readiness-{v}-db", f"fleet-readiness-{v}"):
            oc("rollout", "status", f"deployment/{name}", "-n", NS, "--timeout=10m")
    print(f"{NS}: Fleet Readiness 1.0 (v1-0) and 1.1 (v1-1) ready")


if __name__ == "__main__":
    main()
