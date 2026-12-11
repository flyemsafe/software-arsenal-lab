package com.example.readiness.model;

/**
 * Administrative shop hold on an aircraft record, distinct from FMC, PMC, NMCM, or NMCS status.
 * Aircraft in PHASE or ENGINE_TEARDOWN are excluded from automated donor candidate lists.
 */
public enum MaintenanceLock {
    NONE,
    PHASE,
    ENGINE_TEARDOWN
}
