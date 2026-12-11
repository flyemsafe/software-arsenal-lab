---
name: verify-exchange-rules
description: Validate controlled-exchange candidate filtering against AR 750-1, DA PAM 750-1, the maintenance feed ICD, and ControlledExchangeSpecTest.
---

# Verify Controlled Exchange Rules

Use this task guide before changing `ControlledExchangeResource`, `InstalledComponent`, `Aircraft`, or controlled-exchange UI views.

## Required Reading

1. `docs/specs/maintenance-feed-icd.md` for field encodings and sync staleness thresholds.
2. `docs/specs/controlled-exchange-spec.md` for donor eligibility rules.

## Invariants Checked by `ControlledExchangeSpecTest`

1. **Recipient eligibility**: Only `NMCS` aircraft with an `AWAITING_PARTS` work order, a non-blank requisition document number, and `partsExpectedOn` null or after `needBy` qualify as recipients.
2. **Donor status (`AR 750-1`, para 4-11)**: Donor aircraft must be `NMCS`, `NMCM`, or `PMC`. `FMC` aircraft never donate.
3. **Maintenance lock exclusion**: Aircraft locked in `PHASE` inspection (`NX-109`) or `ENGINE_TEARDOWN` (`NX-105`) are excluded from automated donor nomination unless higher-headquarters release is recorded.
4. **Remaining component life (`remainingLifeTenths >= 200`)**: The logistics feed reports remaining life before overhaul in **integer tenths of a flight hour**. A reading of `150` means `15.0` hours and **must be rejected** because DA PAM 750-1 donor policy requires at least `20.0` flight hours remaining (`200` tenths).
5. **Feed age warning**: Compute `dataAgeMinutes` between `lastSync` and `AppClock.now()`. When `dataAgeMinutes > 360`, surface `UNVERIFIED_FEED_AGE` in the response metadata so planners verify paper logbooks before pulling parts.

## Verification Command

Run `./mvnw test -Dtest=ControlledExchangeSpecTest,ControlledExchangeResourceTest,OpenApiContractTest` and confirm zero failures before saving changes.
