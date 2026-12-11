package com.example.readiness.model;

import java.time.LocalDate;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/**
 * A maintenance work order against one aircraft. When the status is AWAITING_PARTS, the part
 * and requisition fields say what the job is waiting on. All numbers are made up.
 */
@Entity
@Table(name = "work_order")
public class WorkOrder {

    @Id
    private Long id;

    @Column(name = "work_order_number", unique = true, nullable = false)
    private String workOrderNumber;

    @Column(name = "tail_number", nullable = false)
    private String tailNumber;

    @Column(name = "aircraft_system")
    private String aircraftSystem;

    @Column(length = 1000)
    private String discrepancy;

    private String shop;

    private int priority;

    @Enumerated(EnumType.STRING)
    private WorkOrderStatus status;

    @Column(name = "opened_on")
    private LocalDate openedOn;

    @Column(name = "part_number")
    private String partNumber;

    @Column(name = "part_nomenclature")
    private String partNomenclature;

    @Column(name = "requisition_number")
    private String requisitionNumber;

    @Column(name = "parts_expected_on")
    private LocalDate partsExpectedOn;

    /** Where on the aircraft the fault is, for the aircraft diagram: "No. 1 engine", "Tail rotor" and so on. */
    private String zone;

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public String getWorkOrderNumber() {
        return workOrderNumber;
    }

    public void setWorkOrderNumber(String workOrderNumber) {
        this.workOrderNumber = workOrderNumber;
    }

    public String getTailNumber() {
        return tailNumber;
    }

    public void setTailNumber(String tailNumber) {
        this.tailNumber = tailNumber;
    }

    public String getAircraftSystem() {
        return aircraftSystem;
    }

    public void setAircraftSystem(String aircraftSystem) {
        this.aircraftSystem = aircraftSystem;
    }

    public String getDiscrepancy() {
        return discrepancy;
    }

    public void setDiscrepancy(String discrepancy) {
        this.discrepancy = discrepancy;
    }

    public String getShop() {
        return shop;
    }

    public void setShop(String shop) {
        this.shop = shop;
    }

    public int getPriority() {
        return priority;
    }

    public void setPriority(int priority) {
        this.priority = priority;
    }

    public WorkOrderStatus getStatus() {
        return status;
    }

    public void setStatus(WorkOrderStatus status) {
        this.status = status;
    }

    public LocalDate getOpenedOn() {
        return openedOn;
    }

    public void setOpenedOn(LocalDate openedOn) {
        this.openedOn = openedOn;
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

    public String getRequisitionNumber() {
        return requisitionNumber;
    }

    public void setRequisitionNumber(String requisitionNumber) {
        this.requisitionNumber = requisitionNumber;
    }

    public LocalDate getPartsExpectedOn() {
        return partsExpectedOn;
    }

    public void setPartsExpectedOn(LocalDate partsExpectedOn) {
        this.partsExpectedOn = partsExpectedOn;
    }

    public String getZone() {
        return zone;
    }

    public void setZone(String zone) {
        this.zone = zone;
    }
}
