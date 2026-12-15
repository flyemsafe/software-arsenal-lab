# Software is part of the arsenal: the lab

Everything behind the guided demo "Software is part of the arsenal", as code: the sample app, the secured supply
chain it ships through, the AI platform the developer tools use, and the edge fleet a patch reaches over a
disconnected link. One Ansible playbook builds it on an OpenShift cluster, and every product you see in the demo
is a real Red Hat product running in it.

The story: a notional aviation maintenance unit runs Fleet Readiness (the "Aircraft Status Board") on a server at
a forward site. Version 1.0 cannot help plan a controlled exchange, so planning takes nine hours. The fix, version
1.1, is found in a catalog, written in a governed workspace with an AI assistant, built and scanned and signed,
promoted through Git, and rolled out to kits at sites with no link. Every unit, aircraft, part and person is
fictional.

## The guided demo

Click through the demo in a browser: **https://flyemsafe.github.io/software-arsenal-lab/** (one offline-capable
page, `docs/index.html`; use the arrow keys).

## What is in this repo

| Path | What it is |
|---|---|
| `app/` | Fleet Readiness, a Quarkus app with PostgreSQL. Version 1.0 as shipped. |
| `change/` | The 1.1 change as patches: the controlled exchange, and the quality-gate fix |
| `fleet-readiness/` | The supply chain for the app: build, release and promotion charts, Argo CD Applications, Developer Hub catalog entries |
| `bin/` | Deploy the app through the supply chain, promote a release, check its SBOM in TPA |
| `lab/ai-lab/` | The lab: `site.yml` and the steps it runs, from an ordered cluster to every product |
| `edge/` | The edge lab: Ansible playbooks for AAP, Edge Manager, image mode RHEL kits, fleets and the rulebook |
| `extensions/eda/` | The Event-Driven Ansible rulebook that holds the fleet when a canary fails |
| `lib/` | Two standard-library helpers the scripts share (a lab's `oc` login, HTTP calls) |
| `tests/`, `tools/` | Offline tests for the supply-chain charts and release gate; the leak scan this repo runs on every commit |

## The products, and where each is deployed and configured

| Product | Role in the demo | Deployed and configured by |
|---|---|---|
| Red Hat OpenShift | The platform everything runs on | Ordered (see "Run it"); identity through the lab's Keycloak |
| OpenShift Virtualization | Runs the edge VMs: AAP, Edge Manager, four kits | `lab/ai-lab/virt/` (a bare-metal worker, the operator, HyperConverged) |
| Red Hat OpenShift AI 3.5 | Serves the models behind Developer Hub and Dev Spaces | `lab/ai-lab/rhoai/10-upgrade.sh` |
| Red Hat AI Inference Server (vLLM, llm-d), MaaS gateway | gpt-oss-20b and Granite 3.3 8B on one GPU, behind token access | `lab/ai-lab/models/` |
| Red Hat Developer Hub 2.1 | The catalog: Fleet Readiness, its owner, docs, API, quality gate | `lab/ai-lab/rhdh21/` (operator, instance, app-config, plugins, caches) |
| Developer Hub Intelligent Assistant (Developer Lightspeed) | Answers questions from the catalog and the lab's own model, with MCP tools | `lab/ai-lab/rhdh21/20-llm-secret.sh`, `22-`, `24-`, `25-`, `26-` |
| Red Hat OpenShift Dev Spaces | A browser workspace wired to the lab's model, with internet egress blocked | `lab/ai-lab/devspaces/`, `lab/ai-lab/egress/` |
| Red Hat OpenShift Pipelines, Tekton Chains, Tekton Results | Build, test, quality gate, image, SBOM, signed attestation | `lab/ai-lab/platform/10-supply-chain.sh`; the app's pipelines in `fleet-readiness/manifests/build/` |
| Red Hat OpenShift GitOps (Argo CD) | Deploys dev and prod from Git; prod moves only by merge request | `lab/ai-lab/platform/10-supply-chain.sh`; `fleet-readiness/argocd/` |
| Red Hat Quay | Holds the signed images and their attestations | `lab/ai-lab/platform/10-supply-chain.sh`; `bin/deploy-fleet-readiness.py` |
| Red Hat Advanced Cluster Security for Kubernetes | Scans each release and checks it against policy | `lab/ai-lab/platform/10-supply-chain.sh`; the tag-promote pipeline |
| Red Hat Trusted Artifact Signer | Keyless signing and the transparency log | `lab/ai-lab/platform/10-supply-chain.sh`; Tekton Chains |
| Red Hat Trusted Profile Analyzer | Keeps each release's SBOM and links advisories to it | `lab/ai-lab/platform/10-supply-chain.sh`, `30-tpa-database.sh`; `bin/tpa-sbom.py` |
| Conforma | Validates the release (signature, attestation, policy) before the prod merge request | The validate pipeline in `fleet-readiness/manifests/build/` |
| Red Hat build of Keycloak | Sign-in for OpenShift, TPA and Developer Hub; guest logins | Comes with the ordered lab; realms and guests in `lab/ai-lab/platform/` and `lab/ai-lab/guests/` |
| Streams for Apache Kafka, Multicloud Object Gateway | Services the supply-chain charts run on, including object storage for Quay and TPA | `lab/ai-lab/platform/10-supply-chain.sh` |
| Red Hat Ansible Automation Platform 2.7 with Event-Driven Ansible | The approval workflow (canary, then field) and the rulebook that holds the fleet | `edge/playbooks/20-aap.yml`, `70-eda.yml`; `edge/aap/`; `extensions/eda/` |
| Red Hat Edge Manager 1.4 | Fleets, devices, staged rollout, AAP as its login | `edge/playbooks/30-rhem.yml`, `60-fleets.yml` |
| Red Hat Enterprise Linux 9 image mode (bootc), greenboot | The kits' signed OS image with the app as quadlets; automatic rollback | `edge/playbooks/40-images.yml`, `50-kits.yml`; `edge/images/` |
| GitLab, SonarQube, HashiCorp Vault with External Secrets (not Red Hat) | Source and change record, quality gate, secrets | `lab/ai-lab/platform/10-supply-chain.sh` |
| Sonatype Nexus Repository Community Edition (not Red Hat; certified operator, no license) | The Maven repository manager: Red Hat Lightwell proxied (or hosted by hand), each Lightwell package with its provenance and a CycloneDX link to the TPA release SBOM, Maven Central proxied, one group the fleet-readiness build reads every Maven artifact through, with the build's Maven pods locked out of the internet | `bin/nexus-repo.py` (`install`, `lightwell-login`, `seed`, `sbom`, `check`, `build-settings`, `verify-build`), run by `lab/ai-lab/site.yml` step 5; the lock is `mavenMirror.enforce` in `fleet-readiness/manifests/build/` |

The supply-chain products come from the public Argo CD charts of the OpenShift Advanced App Platform demo
([redhat-ads-tech/ocp-app-platform-demo-helm](https://github.com/redhat-ads-tech/ocp-app-platform-demo-helm)),
synced onto this cluster by `lab/ai-lab/platform/10-supply-chain.sh`; its header lists what differs.

## Run it

You need `oc`, `virtctl`, `ansible-core` 2.15 or newer, Python 3 with PyYAML, and a cluster-admin login saved
as `~/.kube/lab-<name>.config`:

```bash
KUBECONFIG=~/.kube/lab-ai-lab.config oc login --server <api url> -u <admin>
```

Then, once, the edge prerequisites in [`edge/README.md`](edge/README.md) "Before the first run" (an activation
key, a registry service account, the AAP setup tarball and manifest, and a secrets file outside the repo).
Then the whole lab, idempotent, rerun after any failure:

```bash
KUBECONFIG=~/.kube/lab-ai-lab.config ansible-playbook lab/ai-lab/site.yml
```

It ends by checking what an invited colleague sees (`lab/ai-lab/guests/40-check-guest-logins.py`). To write the
guide page for guests (it carries the guest password, so it goes outside the repo and is shared privately):

```bash
KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/guests/30-guest-guide.py <folder> --retires '<when the lab retires>'
```

### Red Hat associates: on the Red Hat Demo Platform

1. Order **Private Model as a Service - A Practical Guide to Red Hat AI** from the Red Hat Demo Platform
   catalog. It comes with OpenShift, OpenShift AI with the MaaS gateway and a GPU worker, Keycloak, Dev Spaces
   and OpenShift GitOps, which this lab builds on.
2. Read the cluster-admin login from the service page and save it as `~/.kube/lab-ai-lab.config` (above).
3. Run `site.yml`. Step 1 adds an AWS bare-metal worker for the VMs.

### Everyone else: your own cluster, with trials and a free developer account

None of this needs a Red Hat employee account. Each product has a no-cost route for evaluation:

| Product | No-cost route |
|---|---|
| OpenShift, OpenShift Virtualization | [60-day self-managed trial](https://www.redhat.com/en/technologies/cloud-computing/openshift/ocp-self-managed-trial): you install the cluster |
| OpenShift AI | [60-day self-managed trial](https://www.redhat.com/en/technologies/cloud-computing/openshift/openshift-ai/trial) on your cluster; at least 2 workers with 8 CPUs and 32 GiB each, plus a GPU for the models |
| Developer Hub, Trusted Artifact Signer, Trusted Profile Analyzer | [Red Hat Advanced Developer Suite trial](https://www.redhat.com/en/products/advanced-developer-suite/trial) |
| Dev Spaces, Pipelines, GitOps | Included with OpenShift ([download page](https://developers.redhat.com/products/openshift/download)) |
| Quay, Advanced Cluster Security | 60-day trials ([all trials](https://www.redhat.com/en/products/trials)) |
| Ansible Automation Platform with EDA | 60-day trial ([all trials](https://www.redhat.com/en/products/trials)); its manifest goes in `edge/` |
| Edge Manager | [Red Hat Device Edge trial](https://www.redhat.com/en/technologies/device-edge/trial) |
| RHEL, including image mode | [No-cost Developer Subscription for Individuals](https://developers.redhat.com/articles/faqs-no-cost-red-hat-enterprise-linux): up to 16 systems, which covers the edge VMs |
| Images from registry.redhat.io | A free Red Hat developer account and a [registry service account](https://access.redhat.com/articles/RegistryAuthentication) |

Trials are self-supported and last 60 days, and a trial can be started again only 90 days after it ends. The
[Developer Sandbox](https://developers.redhat.com/developer-sandbox) is good for trying Dev Spaces, Pipelines
and OpenShift AI, but it cannot host this lab: it gives no cluster admin, and pods stop after 12 hours.

What the Demo Platform item provides and you add yourself on your own cluster: OpenShift AI with the MaaS
gateway and a GPU node; Red Hat build of Keycloak with a realm `sso` that is the cluster's identity provider
(IdP name `rhbk`); Dev Spaces; OpenShift GitOps. The bare-metal worker in `lab/ai-lab/virt/` is an AWS
MachineSet: on other infrastructure, give OpenShift Virtualization any node that can run VMs, and skip that
step. This lab is built and proven on the Demo Platform; expect to adjust those steps on other clusters, and
issues and pull requests are welcome.

## Conventions

- Nothing about a particular lab is stored here: hosts, domains and tokens come from the cluster at run time,
  and secrets stay in the cluster or in mode-600 files outside the repo.
- `tools/leak-scan.py` runs on every commit and in CI, and fails on a token, an internal link, a name from a
  local deny list, or an em dash.
- `python3 -m pytest tests` and `python3 tools/test-leak-scan.py` run offline.

## License

Apache License 2.0; see [LICENSE](LICENSE).
