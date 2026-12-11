# Aircraft Status Board

Aircraft Status Board is the app an aviation maintenance company runs on its unit server. Production
control, the platoons and the shops use it to see which aircraft are down, why, what each one is
waiting on, and which serial-numbered components are installed on each aircraft. It keeps working
when the link to the supply system is down: changes are saved on the unit server and sync when
the link returns.

!!! note "Sample application"
    Every unit, tail number, part number, serial number, document number and work order in this
    app is fictional. Units are marked NOTIONAL; numbers carry a `DEMO` prefix.

## At a glance

| | |
|---|---|
| Owner | `user:default/{{ tenant }}` |
| System | `fleet-readiness` (domain `sustainment`) |
| Runtime | Quarkus on Java 17, PostgreSQL |
| API | `fleet-readiness-api-{{ tenant }}` (OpenAPI 3) |
| Source | GitLab `{{ tenant }}/fleet-readiness` |
| Deployment config | GitLab `{{ tenant }}/fleet-readiness-manifests` (Helm values per environment) |
| Environments | `{{ tenant }}-fleet-readiness-dev` (every push to main), `{{ tenant }}-fleet-readiness-prod` (release tags, by merge request) |

## Terms

| Term | Meaning |
|---|---|
| FMC | Fully mission capable |
| PMC | Partially mission capable |
| NMCM | Not mission capable, maintenance: the aircraft is down while a job is worked |
| NMCS | Not mission capable, supply: the aircraft is down waiting on a part |
| MC rate | FMC plus PMC aircraft, divided by all assigned aircraft |
| Production control | The section that plans the company's maintenance and decides which aircraft are worked first |
| Document number | The number of the open requisition for a part |
| Installed component | A serial-numbered part on one aircraft, such as an engine-driven hydraulic pump |
| Controlled exchange | Moving a serviceable part from one down aircraft to another, under the conditions in AR 750-1 and DA PAM 750-1, with the battalion commander's approval |

## What the app does today

- **Fleet board.** Every aircraft with its status, how long it has been in that status, the
  reason, and its open work orders. The mission capable rate at the top.
- **Aircraft record.** One aircraft: its maintenance zones with the open faults marked, its work
  orders, and the parts it is waiting on.
- **Work orders.** Every open work order, and one work order with its part, document number,
  estimated delivery and activity log.
- **Waiting on parts.** Work orders holding for parts, grouped by part number, with how many
  aircraft each part grounds.
- **Reports.** The down and degraded aircraft for the maintenance meeting, ready to print.
- **Report a problem.** Saved on the unit server and sent to the software team when the link
  returns.

The API also returns the installed components of each aircraft
(`GET /api/aircraft/{tailNumber}/components`). The pages do not show them yet.

## Open requests

- **FR-118, controlled exchange candidates.** Filed by production control on 29 NOV: "Show which
  down aircraft carry serviceable parts that other down aircraft need, check the controlled
  exchange conditions, and prepare the request and the records." First step, planned path
  `GET /api/controlled-exchange/candidates?needBy=<date>`: for each NMCS aircraft waiting on a
  part with an open requisition that will not arrive by the need-by date, the serviceable
  components with the same part number on other aircraft that are NMCS, NMCM or PMC (AR 750-1,
  para 4-11). FMC aircraft never donate. The app lists the choices; production control plans the
  exchange and the battalion commander approves it.
