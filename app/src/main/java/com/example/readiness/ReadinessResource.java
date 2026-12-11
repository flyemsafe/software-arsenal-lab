package com.example.readiness;

import java.util.EnumMap;
import java.util.List;
import java.util.Map;

import com.example.readiness.model.Aircraft;
import com.example.readiness.model.AircraftStatus;
import com.example.readiness.repository.AircraftRepository;

import jakarta.ws.rs.GET;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.MediaType;

/** Fleet readiness at a glance: aircraft by status and the mission capable rate. */
@Path("/api/readiness")
@Produces(MediaType.APPLICATION_JSON)
public class ReadinessResource {

    private final AircraftRepository aircraft;

    public ReadinessResource(AircraftRepository aircraft) {
        this.aircraft = aircraft;
    }

    public record ReadinessSummary(int aircraft, Map<AircraftStatus, Long> byStatus, double missionCapableRate) {
    }

    @GET
    public ReadinessSummary summary() {
        List<Aircraft> fleet = aircraft.listAllByTail();
        Map<AircraftStatus, Long> byStatus = new EnumMap<>(AircraftStatus.class);
        for (AircraftStatus status : AircraftStatus.values()) {
            byStatus.put(status, 0L);
        }
        long missionCapable = 0;
        for (Aircraft a : fleet) {
            byStatus.merge(a.getStatus(), 1L, Long::sum);
            if (a.getStatus().isMissionCapable()) {
                missionCapable++;
            }
        }
        double rate = fleet.isEmpty() ? 0.0 : Math.round(1000.0 * missionCapable / fleet.size()) / 1000.0;
        return new ReadinessSummary(fleet.size(), byStatus, rate);
    }
}
