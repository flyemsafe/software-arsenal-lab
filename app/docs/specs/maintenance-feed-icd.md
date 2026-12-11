# Maintenance Feed Interface Control Document (ICD)

Working interface specification for records ingested by the unit server from the battalion maintenance and supply feed when the satellite link is up. All identifiers in this repository use `DEMO` prefixes and notional unit names.

## 1. Component Telemetry Encoding

The serialized component feed (`installed_component` table and `/api/aircraft/{tailNumber}/components`) carries life-limited component data from legacy aviation logistics records:

| Column / JSON Field | Type | Unit & Encoding | Example (`DEMO-SN-0069`) |
|---|---|---|---|
| `part_number` / `partNumber` | `string` | Catalog part identifier (`DEMO-PN-xxxx`) | `DEMO-PN-2041` |
| `serial_number` / `serialNumber` | `string` | Unique component serial (`DEMO-SN-xxxx`) | `DEMO-SN-0069` |
| `serviceable` | `boolean` | `true` when operable; `false` when faulted | `true` |
| `remaining_life_tenths` / `remainingLifeTenths` | `integer` | **Tenths of a flight hour** remaining before scheduled overhaul (`10` = `1.0` hr) | `150` (`15.0` flight hours) |

!!! warning "Integer tenths trap"
    Legacy logistics messages omit floating-point decimals. A value of `150` in `remaining_life_tenths` represents **`15.0` flight hours**, not `150` flight hours. Comparing `remainingLifeTenths >= 20` instead of `remainingLifeTenths >= 200` silently admits components with `2.0` to `19.9` hours left that fail pre-flight phase minimums.

## 2. Aircraft Maintenance Lock Codes

Each aircraft record (`aircraft.maintenance_lock` / `maintenanceLock`) carries an administrative shop hold distinct from its `FMC` / `PMC` / `NMCM` / `NMCS` status:

| Code | Meaning | Controlled Exchange Impact |
|---|---|---|
| `NONE` | Standard unit maintenance control | Eligible if status is `NMCS`, `NMCM`, or `PMC` |
| `PHASE` | Aircraft inducted into scheduled phase inspection (for example `NX-109`) | **Excluded** from automated donor list without battalion phase-release |
| `ENGINE_TEARDOWN` | Powerplant bay open under active chip/teardown investigation (for example `NX-105`) | **Excluded** while bay components are quarantined for inspection |

## 3. Disconnected Link & Feed Staleness (`dataAgeMinutes`)

The unit server operates disconnected when the satellite link drops:

- Compute `dataAgeMinutes` from `fleet.last-sync` to `AppClock.now()`.
- Within `0` to `360` minutes (`6` hours): feed status is `CURRENT`.
- Beyond `360` minutes (`dataAgeMinutes > 360`): feed status is `UNVERIFIED_FEED_AGE`. The application continues operating offline and marks exchange candidates with the feed age so production control confirms logbook entries before crews pull hardware.
