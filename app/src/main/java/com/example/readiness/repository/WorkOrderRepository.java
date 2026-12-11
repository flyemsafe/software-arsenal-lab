package com.example.readiness.repository;

import java.util.List;
import java.util.Optional;

import com.example.readiness.model.WorkOrder;
import com.example.readiness.model.WorkOrderStatus;

import io.quarkus.hibernate.orm.panache.PanacheRepository;
import io.quarkus.panache.common.Sort;
import jakarta.enterprise.context.ApplicationScoped;

@ApplicationScoped
public class WorkOrderRepository implements PanacheRepository<WorkOrder> {

    private static final Sort NEWEST_FIRST = Sort.by("openedOn", Sort.Direction.Descending).and("workOrderNumber");

    public List<WorkOrder> listNewestFirst() {
        return listAll(NEWEST_FIRST);
    }

    public List<WorkOrder> listByStatus(WorkOrderStatus status) {
        return list("status", NEWEST_FIRST, status);
    }

    public List<WorkOrder> listByTailNumber(String tailNumber) {
        return list("tailNumber", NEWEST_FIRST, tailNumber);
    }

    public Optional<WorkOrder> findByWorkOrderNumber(String workOrderNumber) {
        return find("workOrderNumber", workOrderNumber).firstResultOptional();
    }
}
