package com.example.readiness;

import java.util.List;

import com.example.readiness.model.Aircraft;
import com.example.readiness.model.AircraftStatus;
import com.example.readiness.model.InstalledComponent;
import com.example.readiness.model.WorkOrder;
import com.example.readiness.repository.AircraftRepository;
import com.example.readiness.repository.InstalledComponentRepository;
import com.example.readiness.repository.WorkOrderRepository;

import jakarta.ws.rs.GET;
import jakarta.ws.rs.NotFoundException;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.PathParam;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.QueryParam;
import jakarta.ws.rs.core.MediaType;

@Path("/api/aircraft")
@Produces(MediaType.APPLICATION_JSON)
public class AircraftResource {

    private final AircraftRepository aircraft;
    private final WorkOrderRepository workOrders;
    private final InstalledComponentRepository components;

    public AircraftResource(AircraftRepository aircraft, WorkOrderRepository workOrders,
            InstalledComponentRepository components) {
        this.aircraft = aircraft;
        this.workOrders = workOrders;
        this.components = components;
    }

    @GET
    public List<Aircraft> list(@QueryParam("status") AircraftStatus status) {
        if (status != null) {
            return aircraft.listByStatus(status);
        }
        return aircraft.listAllByTail();
    }

    @GET
    @Path("/{tailNumber}")
    public Aircraft get(@PathParam("tailNumber") String tailNumber) {
        return aircraft.findByTailNumber(tailNumber)
                .orElseThrow(() -> new NotFoundException("No aircraft with tail number " + tailNumber));
    }

    @GET
    @Path("/{tailNumber}/work-orders")
    public List<WorkOrder> workOrders(@PathParam("tailNumber") String tailNumber) {
        get(tailNumber);
        return workOrders.listByTailNumber(tailNumber);
    }

    @GET
    @Path("/{tailNumber}/components")
    public List<InstalledComponent> components(@PathParam("tailNumber") String tailNumber) {
        get(tailNumber);
        return components.listByTailNumber(tailNumber);
    }
}
