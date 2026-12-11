package com.example.readiness;

import java.util.List;

import com.example.readiness.model.WorkOrder;
import com.example.readiness.model.WorkOrderStatus;
import com.example.readiness.repository.WorkOrderRepository;

import jakarta.ws.rs.GET;
import jakarta.ws.rs.NotFoundException;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.PathParam;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.QueryParam;
import jakarta.ws.rs.core.MediaType;

@Path("/api/work-orders")
@Produces(MediaType.APPLICATION_JSON)
public class WorkOrderResource {

    private final WorkOrderRepository workOrders;

    public WorkOrderResource(WorkOrderRepository workOrders) {
        this.workOrders = workOrders;
    }

    @GET
    public List<WorkOrder> list(@QueryParam("status") WorkOrderStatus status) {
        if (status != null) {
            return workOrders.listByStatus(status);
        }
        return workOrders.listNewestFirst();
    }

    @GET
    @Path("/{workOrderNumber}")
    public WorkOrder get(@PathParam("workOrderNumber") String workOrderNumber) {
        return workOrders.findByWorkOrderNumber(workOrderNumber)
                .orElseThrow(() -> new NotFoundException("No work order " + workOrderNumber));
    }
}
