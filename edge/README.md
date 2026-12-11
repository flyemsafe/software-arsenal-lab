# Edge lab: a patch to a site with no link, on real products

Ansible playbooks that build the edge act of the guided demo (a patch to a site with no link) and the
guided fleet demo's beats on real software, on any OpenShift cluster with OpenShift
Virtualization and cluster admin. Fleet Readiness OS, the kits' image mode image, ships in four
releases: 1.0.4 is what a kit is installed with, 1.1.0 the last good release both fleets start on,
1.2.0 fails its health check, 1.2.1 is the fix. Edge Manager rolls a release to the canary kit
first, then the field kits one per site, and a site takes it when its link comes back. The bad
release boots the previous image on its own, and Event-Driven Ansible holds the field fleet.

Nothing here names a lab. The playbooks read the cluster's apps domain when they run, and secrets
come from a file outside the repo.

## What it builds

| Piece | Where | Version |
|---|---|---|
| Red Hat Edge Manager, from the RPMs, AAP as its login provider | VM `rhem`, Route on 443 | 1.4 |
| Ansible Automation Platform, containerized growth (gateway, controller, EDA) | VM `aap`, Route on 443 | 2.7 |
| AAP organization `Fleet Readiness`, which Edge Manager mirrors; every persona and fleet lives in it | AAP gateway, Edge Manager | |
| `fleet-readiness-os`: image mode RHEL, Edge Manager agent, greenboot, Fleet Readiness as quadlets, signed at publish | internal registry, tags 1.0.4, 1.1.0, 1.2.0, 1.2.1 | RHEL 9.6 |
| Four kit VMs installed with Fleet Readiness OS 1.0.4 | kit-04 the canary at the hub; kit-01 and kit-02 at site A, kit-03 at site B | |
| Fleets `unit-canary` and `unit-field` (disruption budget: one kit per site at a time) | Edge Manager | |
| Job templates Hold fleet, Promote canary, Promote field; workflow Promote patch (approval, canary, field) | AAP controller | |
| Rulebook activation Canary watch, with an event source that polls Edge Manager devices | AAP EDA, `extensions/eda/rulebooks/canary-watch.yml` | |

Edge Manager 1.4 raises no alert when a device rolls back (flightctl v1.4.1
`docs/user/references/alerts.md`). The rollback shows in the device status as the `Updating`
condition with reason `RollingBack`, then `Error` (`device-api-statuses.md`). So the event source in
`aap/collection` polls the device list with a read-only AAP user's token, and runs in its own
decision environment.

## The OS part number

The session "Give the OS a part number" runs on this image. Each tag of `fleet-readiness-os` is one
exact build of RHEL plus one release of Fleet Readiness, and its digest is the part number.

- The tag and the `org.opencontainers.image.version` label carry the app release, so `bootc status`
  on a kit shows the release next to the booted digest, and `/etc/os-release` carries `IMAGE_ID`
  and `IMAGE_VERSION`.
- `40-images.yml` signs each OS image with a sigstore key as it pushes it. The key stays on the
  Edge Manager VM; the public half is kept as `~/.config/edge-lab/os-signing.pub`. The run fails if
  any OS image lacks a valid signature from that key.
- `80-airgap.yml` carries an image and its signature across in one archive, loads both into a
  second repository, verifies the signature there against the public key, and compares digests.

## Subscriptions

| Needed for | Subscription |
|---|---|
| RHEL on the two server VMs | any RHEL entitlement on the account (for example RHEL Server, or an employee SKU) |
| Edge Manager repository `edge-manager-1.4-for-rhel-9-x86_64-rpms` | Red Hat Device Edge (Standard includes Edge Manager) |
| AAP 2.7 | an AAP subscription in the manifest |
| Images from `registry.redhat.io` | a registry service account |

## Before the first run

On the laptop:

- `oc`, logged in through a kubeconfig file for the lab, with `KUBECONFIG` pointing at it
- `virtctl` from the cluster console's Command Line Tools page. Every SSH connection to a VM goes
  through `virtctl port-forward --stdio`, so the laptop needs only the cluster API.
- `ansible-core` 2.15 or newer and `ssh`

By hand, once:

1. An activation key on console.redhat.com that attaches RHEL and Red Hat Device Edge.
2. A registry service account (access.redhat.com/terms-based-registry).
3. The AAP 2.7 containerized setup tarball (access.redhat.com > Downloads), and a subscription
   manifest zip with AAP on it (console.redhat.com > Subscriptions > Manifests).
4. AAP and EDA clone this repo anonymously from `repo_git_url` (a fork sets its own); the branch in
   `repo_git_branch` must be pushed. After pushing a change to the rulebook, run
   `bin/lab run 70-eda` again: EDA keeps the rulebook from the commit an activation was made from,
   so 70-eda syncs the EDA project and makes Canary watch again from the new commit.
5. Copy `secrets.yml.example` to `~/.config/edge-lab/secrets.yml`, `chmod 600`, and fill it in.

## Run

From this directory:

```
export KUBECONFIG=~/.kube/<lab kubeconfig>
ansible-playbook playbooks/site.yml -e @~/.config/edge-lab/secrets.yml
```

`site.yml` runs these in order; each can also run on its own:

| Playbook | Does | Time |
|---|---|---|
| `00-cluster.yml` | namespaces, internal registry (turned on if removed), the two server VMs, Services, Routes, SSH key | 10 to 20 min |
| `10-subscribe.yml` | registers both VMs with the activation key, Edge Manager repository, registry logins | 5 min |
| `20-aap.yml` | AAP 2.7 install with the manifest | 30 to 45 min |
| `30-rhem.yml` | the AAP organization, Edge Manager install, base domain, AAP login, CLI login in that organization | 10 min |
| `40-images.yml` | Fleet Readiness builds, PostgreSQL mirror, the four signed OS releases, the kit disk, the decision environment | 30 to 60 min |
| `50-kits.yml` | four kit VMs, enrollment through cloud-init, approval with site and fleet labels | 15 min |
| `60-fleets.yml` | the two fleets on 1.1.0 | 2 min |
| `70-eda.yml` | AAP users and roles, Edge Manager roles, job templates, workflow, EDA project and activation | 5 min |

State that must not go in the repo goes to `~/.config/edge-lab/` (mode 700): the SSH key, the
lab's domain and CAs, AAP tokens, and generated passwords.

## During the demo

| Beat | How |
|---|---|
| Bad patch: canary rolls back, EDA holds the field fleet | as `ghost1-operator`, launch Promote patch with `new_tag: 1.2.0`, approve as `edge-approver` (AAP would also let the operator approve: workflow execute includes approve); the canary fails its health check and boots 1.1.0, Canary watch runs Hold fleet |
| Fixed patch: approval, canary, then the field one site at a time | launch Promote patch with `new_tag: 1.2.1`, approve |
| Site B waits on its link | `edge/bin/lab link down` before the field promotion, `edge/bin/lab link up` to open the window |
| Air gap: one archive, signature verified on the far side, same digest | `ansible-playbook playbooks/80-airgap.yml` |
| `bootc status` (digest and release), `bootc rollback`, a hand edit to `/usr` refused | `ssh` to a kit through the inventory: `ansible kit-04 -m shell -a 'bootc status' -b` |
| Another take | `ansible-playbook playbooks/85-reset.yml` |

## Teardown

```
ansible-playbook playbooks/90-teardown.yml -e @~/.config/edge-lab/secrets.yml -e confirm=edge-lab
```

Unregisters both server VMs so their entitlements return to the account, and deletes the edge
namespaces. It never touches the lab itself.

## Known product issues worked around

A kit disk built with bootc-image-builder (bootc 1.1.6, container-selinux 2.237) leaves the
logically bound image storage, `/sysroot/ostree/bootc/storage`, labelled `unlabeled_t`, and the
policy has no rule for that path. With SELinux enforcing, the PostgreSQL container cannot load its
libraries ("cannot apply additional memory protection after relocation"), Fleet Readiness never
reports ready, and greenboot fails the first boots. Once greenboot's boot counter runs out, GRUB
sends every new deployment straight to the fallback entry, so every update "fails to boot" and
Edge Manager shows the device in `Error`. `50-kits.yml` gives the storage the labels of podman's own
store (`files/bootc-storage-labels.sh`), starts Fleet Readiness, and marks the boot good.

A kit that failed an update ignores that release until its agent restarts. The Edge Manager 1.4.1
agent remembers, in memory, a rendered version it failed: told it again, even with the fleet applied
unchanged or with the same image under a new version, it logs "New spec version received" and does
nothing. In the field fleet, a kit left in `Error` also counts against its site's disruption budget,
so the rollout stops at that batch. `systemctl restart flightctl-agent` on the kit clears it;
`85-reset.yml` does this on every kit once they are back on `os_good`, so the next take's canary
takes the bad release again.

Edge Manager 1.4.1 on RHEL fails every AAP token check when TLS verification to AAP is on: the
service templates set `auth.caCert` to a file path, the services read it as PEM text, and the
quadlets never mount the path. `30-rhem.yml` mounts the AAP CA into each affected service with a
quadlet drop-in and adds it to Go's trust through `SSL_CERT_DIR`.

## Proven on a lab

Every playbook has run end to end on a lab: `site.yml` (00 through 70), `80-airgap.yml` (including
the signature check refusing an unsigned image), `81-link.yml`, `85-reset.yml`, and `bin/lab
rehearse` with the approvals made in the browser. A rehearsal writes its timings to
`$EDGE_STATE_DIR/rehearsal-<UTC time>.yml`. One full rehearsal (7 December 2026, after the shorter health
check) measured:

| From | To | Time |
|---|---|---|
| Approval of `1.2.0` | the canary rolled back | 9:57 |
| Rollback | Canary watch held the field fleet | 0:24 |
| Approval of `1.2.1` | the canary `UpToDate` | 2:58 |
| Approval of `1.2.1` | all four kits `UpToDate`, Site B's link cut for 6:12 | 12:32 |
| Site B's link up | its kit caught up | 2:35 |

Most of the rollback time is greenboot. The canary boots the bad release twice before falling back
(with one boot attempt greenboot still reboots once more at `boot_counter=0`), and each failed boot
spends about a minute in the Edge Manager agent check and 90 seconds in the Fleet Readiness check:
8:14 from the first boot of `1.2.0` to healthy on `1.1.0`. The check used to run 36 tries with no
time cap per try, which took up to 5:20 a boot and 15:43 from release to rollback.

A change to the OS image reaches a built lab with `bin/lab run 40-images -e '{"os_rebuild": ["1.2.0"]}'`
(only tags no kit is booted on). The next `bin/lab reset` drops any kit's cached copy of a release
whose digest the registry no longer has, since the agent installs from the kit's podman storage and
never pulls a tag it already holds.

## Runbook

Every step is one command, with no one deciding anything mid-run. `bin/lab` starts the playbook
detached, writes its output to `$EDGE_STATE_DIR/run-<UTC time>.log` (default `~/.config/edge-lab`),
keeps its pid in `run.pid`, and refuses to start a second run while one is alive. It passes the
secrets and generated variable files from the state directory, and `KUBECONFIG` must be set.

```
export KUBECONFIG=~/.kube/<lab kubeconfig>
bin/lab up && bin/lab wait
```

| Command | Does | Changes the lab? |
|---|---|---|
| `bin/lab up` | `site.yml`: builds everything, 00 through 70 | yes |
| `bin/lab verify` | `95-verify.yml`: kit images and `os-release`, Edge Manager's view of each kit, labels, the personas' organization, every OS tag's signature, and a negative control; fails on any mismatch. `-e expect_tag=<release>` checks another release | no |
| `bin/lab airgap` | `80-airgap.yml`: archive, carry, load, verify signature and digest | yes (second repository) |
| `bin/lab rehearse` | `86-rehearse.yml`: both demo beats through the AAP API, timed, written to `rehearsal-<UTC time>.yml` in the state directory; `-e cut_link=false` skips the link cut | yes |
| `bin/lab link down` / `bin/lab link up` | `81-link.yml`: cut or restore the `link_site` link | yes |
| `bin/lab reset` | `85-reset.yml`: both fleets back to the opening state, link up | yes |
| `bin/lab run <playbook> [args]` | any playbook in `playbooks/`, with or without `.yml` | depends on the playbook |
| `bin/lab status` | whether a run is going, and the tail of its log | no |
| `bin/lab wait` | blocks until the run ends, prints its `PLAY RECAP`, exits non-zero if any host failed or no recap was written | no |
