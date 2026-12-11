package com.example.readiness.model;

import java.time.LocalDate;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/**
 * A serial-numbered component installed on one aircraft, and whether it is serviceable.
 * The app tracks the components the unit swaps most: engine-driven hydraulic pumps and starter generators.
 * All part and serial numbers are made up.
 */
@Entity
@Table(name = "installed_component")
public class InstalledComponent {

    @Id
    private Long id;

    @Column(name = "tail_number", nullable = false)
    private String tailNumber;

    @Column(name = "part_number", nullable = false)
    private String partNumber;

    @Column(name = "part_nomenclature")
    private String partNomenclature;

    @Column(name = "serial_number", unique = true, nullable = false)
    private String serialNumber;

    private boolean serviceable;

    @Column(name = "installed_on")
    private LocalDate installedOn;

    /** Remaining flight hours before scheduled overhaul, encoded in tenths of an hour (10 = 1.0 hr). */
    @Column(name = "remaining_life_tenths", nullable = false)
    private int remainingLifeTenths;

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

    public String getPartNumber() {
        return partNumber;
    }

    public void setPartNumber(String partNumber) {
        this.partNumber = partNumber;
    }

    public String getPartNomenclature() {
        return partNomenclature;
    }

    public void setPartNomenclature(String partNomenclature) {
        this.partNomenclature = partNomenclature;
    }

    public String getSerialNumber() {
        return serialNumber;
    }

    public void setSerialNumber(String serialNumber) {
        this.serialNumber = serialNumber;
    }

    public boolean isServiceable() {
        return serviceable;
    }

    public void setServiceable(boolean serviceable) {
        this.serviceable = serviceable;
    }

    public LocalDate getInstalledOn() {
        return installedOn;
    }

    public void setInstalledOn(LocalDate installedOn) {
        this.installedOn = installedOn;
    }

    public int getRemainingLifeTenths() {
        return remainingLifeTenths;
    }

    public void setRemainingLifeTenths(int remainingLifeTenths) {
        this.remainingLifeTenths = remainingLifeTenths;
    }
}
