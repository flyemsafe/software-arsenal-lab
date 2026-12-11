package com.example.readiness.model;

/**
 * Mission capable status of one aircraft.
 * FMC: fully mission capable. PMC: partially mission capable.
 * NMCM: not mission capable, maintenance. NMCS: not mission capable, supply (waiting on a part).
 */
public enum AircraftStatus {
    FMC,
    PMC,
    NMCM,
    NMCS;

    /** FMC and PMC aircraft count toward the mission capable rate. */
    public boolean isMissionCapable() {
        return this == FMC || this == PMC;
    }
}
