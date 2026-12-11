# Aircraft Status Board (Fleet Readiness): Agent Guide

Shared repository rules for human engineers and AI coding agents contributing to this application. Under DoWI 8430.01 (Accelerated Mission Software), AI-generated code is unverified input; a human engineer reviews and owns every saved change.

## Progressive Disclosure Map

Read only the guide needed for the active task instead of loading the entire documentation tree into context:

- **Code style & quality gate**: `docs/contributing.md` (SonarQube fails on any open issue).
- **Telemetry & sync encoding**: `docs/specs/maintenance-feed-icd.md` (unit encodings, `remaining_life_tenths`, and offline sync staleness rules).
- **Controlled exchange domain rules**: `docs/specs/controlled-exchange-spec.md` (AR 750-1 para 4-11 and DA PAM 750-1 eligibility constraints).
- **REST API contract**: `openapi.yaml` and `docs/api.md`.
- **Task skill (new or modified REST endpoint)**: `skills/add-readiness-endpoint/SKILL.md`.
- **Task skill (controlled exchange logic & spec tests)**: `skills/verify-exchange-rules/SKILL.md`.

## Non-Negotiable Constraints

1. **Data boundary**: Sample application only. Every unit, tail number, part number, serial number, document number, and work order is fictional (`NOTIONAL` units, `DEMO-*` identifiers). Never add real unit identifiers, hostnames, credentials, or external network calls.
2. **Domain units**: Read `docs/specs/maintenance-feed-icd.md` before touching component life or sync timestamps. `remainingLifeTenths` is integer tenths of a flight hour (`150` equals `15.0` hours, never `150` hours).
3. **Toolchain & dependency boundary**: Resolve dependencies only from the approved **private Maven mirror** configured in the build workspace. Never add unapproved public Maven repositories or unvetted external jars to `pom.xml`.
4. **Deterministic clock**: Read current time from `AppClock` (`fleet.clock`), never `LocalDate.now()` or `Instant.now()`.
5. **Human authority**: Agents may draft code, OpenAPI updates, and tests inside the workspace. A human engineer approves every workspace diff (`Save` / `Deny`) and a second human approves every production GitOps promotion merge request.

## Local Verification

Run `./mvnw test` (or `./mvnw package`) before proposing a commit. Every published `GET` path in `openapi.yaml` is checked by `OpenApiContractTest`, and controlled-exchange invariants are checked by `ControlledExchangeSpecTest`.
