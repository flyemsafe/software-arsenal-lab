package com.example.readiness.model;

import java.time.LocalDate;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;

/** One aircraft the maintenance company keeps. All tail numbers are made up. */
@Entity
public class Aircraft {

    @Id
    private Long id;

    @Column(name = "tail_number", unique = true, nullable = false)
    private String tailNumber;

    @Column(name = "aircraft_type")
    private String aircraftType;

    private String unit;

    @Enumerated(EnumType.STRING)
    private AircraftStatus status;

    @Column(name = "status_since")
    private LocalDate statusSince;

    /** Why the aircraft has this status, in production control's words. Empty when there is nothing to say. */
    @Column(length = 500)
    private String remarks;

    @Enumerated(EnumType.STRING)
    @Column(name = "maintenance_lock", nullable = false)
    private MaintenanceLock maintenanceLock = MaintenanceLock.NONE;

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public String getTailNumber() {
        return tailNumber;
    }

    public void setTailNumber(String tailNumber) {
        this.tailNumber = tailNumber;
    }

    public String getAircraftType() {
        return aircraftType;
    }

    public void setAircraftType(String aircraftType) {
        this.aircraftType = aircraftType;
    }

    public String getUnit() {
        return unit;
    }

    public void setUnit(String unit) {
        this.unit = unit;
    }

    public AircraftStatus getStatus() {
        return status;
    }

    public void setStatus(AircraftStatus status) {
        this.status = status;
    }

    public LocalDate getStatusSince() {
        return statusSince;
    }

    public void setStatusSince(LocalDate statusSince) {
        this.statusSince = statusSince;
    }

    public String getRemarks() {
        return remarks;
    }

    public void setRemarks(String remarks) {
        this.remarks = remarks;
    }

    public MaintenanceLock getMaintenanceLock() {
        return maintenanceLock;
    }

    public void setMaintenanceLock(MaintenanceLock maintenanceLock) {
        this.maintenanceLock = maintenanceLock;
    }
}
