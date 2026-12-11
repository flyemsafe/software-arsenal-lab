# Controlled Exchange Specification

Working behavioral specification traced to **AR 750-1** (paragraph 4-11) and **DA PAM 750-1** (14 controlled-exchange conditions). Kept in Git alongside the code so human engineers, coding agents, and pipeline regression tests evaluate against one source of truth.

## Operational Purpose

A controlled exchange removes a serviceable component from one non-fully-mission-capable aircraft and installs it on another aircraft grounded for supply (`NMCS`) when the supply system cannot deliver the part before the mission need-by date. The software lists verified candidates and provenance; production control plans the exchange and the battalion commander approves it.

## Deterministic Eligibility Rules

Every change to `/api/controlled-exchange/candidates` must satisfy and test these rules in `ControlledExchangeSpecTest`:

1. **Recipient status**: Recipient aircraft status is `NMCS` with an open work order in `AWAITING_PARTS`.
2. **Valid requisition on file**: Recipient work order carries a non-empty `requisitionNumber` (`DEMO-DOC-xxxx`).
3. **Supply delivery misses mission cutoff**: `partsExpectedOn` is `null` (no estimated delivery) or strictly after `needBy` (defaults to `AppClock.now().toLocalDate().plusDays(1)`).
4. **Exact part match**: Donor component `partNumber` equals recipient work order `partNumber`, and donor `tailNumber` differs from recipient `tailNumber`.
5. **Serviceable donor part**: Donor component `serviceable` is `true`.
6. **Donor aircraft status (`AR 750-1`, para 4-11)**: Donor aircraft status is `NMCS`, `NMCM`, or `PMC`. **`FMC` aircraft never donate.**
7. **Maintenance shop lock (`DA PAM 750-1`)**: Donor aircraft `maintenanceLock` must be `NONE`. Aircraft in `PHASE` (`NX-109`) or `ENGINE_TEARDOWN` (`NX-105`) are excluded from candidate donor lists.
8. **Minimum remaining flight-hour life (`DA PAM 750-1`)**: Donor component must carry at least **`20.0` flight hours** remaining before scheduled overhaul, encoded as **`remainingLifeTenths >= 200`** per `maintenance-feed-icd.md`. A component reading `150` (`15.0` hours) is ineligible.
9. **Feed provenance & staleness**: Every candidate response includes `lastSync`, `dataAgeMinutes`, and `feedStatus` (`CURRENT` when `dataAgeMinutes <= 360`, `UNVERIFIED_FEED_AGE` when `dataAgeMinutes > 360`).
10. **Input validation**: A malformed `needBy` query string returns HTTP `400` (`BadRequestException`), never an empty `catch` fallback.

## Traceability to 14 DA PAM 750-1 Conditions

Rules 1 through 8 automate the technical screening conditions (requisition verification, delivery cutoff, non-FMC donor, phase/quarantine hold, and minimum remaining life). The remaining administrative conditions (commander signature authority, logbook DA Form 2408-13-1 entry, quality-control inspection assignment, and post-installation operational check) render in the v1.1 planning checklist for human sign-off.
