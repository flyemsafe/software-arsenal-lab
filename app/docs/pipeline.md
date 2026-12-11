# Build and release

Developer Hub shows every run on the component's **CI** tab and every deployment on its **CD**
tab.

## Every push

OpenShift Pipelines runs `fleet-readiness-push`:

1. `clone-source`: check out the pushed commit.
2. `maven-build`: `mvn package`, which compiles and runs the tests.
3. `sonar-scan`: SonarQube analysis with `sonar.qualitygate.wait=true`. If the quality gate
   fails, the run stops here. No image is built and nothing is deployed.
4. `build-and-push`: build the image from `Containerfile` and push it with the `latest` tag
   (feature environments use their own image name).
5. `rollout-restart`: restart the deployment in the dev namespace and wait for it to be ready.

## Release to production

1. Merge to `main` and create a tag such as `1.1`.
2. The tag starts `fleet-readiness-tag-promote`: clone, `mvn package`, build the image tagged
   `1.1`, then `open-prod-pr`.
3. `open-prod-pr` changes one line in `{{ tenant }}/fleet-readiness-manifests`,
   `app/values/values-prod.yaml`, from the old tag to `1.1`, and opens a merge request. If
   production already runs that tag (the first tag, `1.0`), it changes nothing and stops.
4. A reviewer with release authority merges it. OpenShift GitOps (Argo CD) syncs
   `{{ tenant }}-fleet-readiness-prod` to the new tag.

Nothing deploys to production except a merged change to the manifests repository, so every
production change has a reviewer, a commit and a revert path.
