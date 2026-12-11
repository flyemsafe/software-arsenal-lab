# depot.edge

One Event-Driven Ansible event source, `depot.edge.em_events`. It polls the Red Hat Edge Manager
device list for one fleet with a read-only token and puts one event on the queue each time a
device's update state changes. Edge Manager 1.4 raises no alert for a rollback, so the rulebook
watches the device status instead: when greenboot fails a boot, the agent reports the `Updating`
condition with reason `RollingBack`, then `Error` (flightctl v1.4.1,
`docs/user/references/device-api-statuses.md`).

| Argument | Meaning |
|---|---|
| `url` | Edge Manager base URL, `https://<base domain>` |
| `token` | Bearer token of a user with the `flightctl-viewer` role |
| `fleet` | Fleet to watch |
| `ca_pem` | PEM of the CA that signs Edge Manager's certificate |
| `interval` | Seconds between polls (default 10) |

Event fields: `fleet`, `device`, `alias`, `site`, `updated_status`, `updating_reason`,
`updating_message`, `os_image`, `spec_image`. The first poll only records the current state, so
an activation that starts on a device already in `Error` does not fire.
