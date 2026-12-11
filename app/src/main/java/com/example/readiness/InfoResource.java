package com.example.readiness;

import java.time.Instant;
import java.time.LocalDateTime;

import jakarta.ws.rs.GET;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.MediaType;

/** What this server is running, what time it is here, and whether the link to the system of record is up. */
@Path("/api/info")
@Produces(MediaType.APPLICATION_JSON)
public class InfoResource {

    private final FleetSettings settings;
    private final AppClock clock;

    public InfoResource(FleetSettings settings, AppClock clock) {
        this.settings = settings;
        this.clock = clock;
    }

    public record Link(boolean up, LocalDateTime downSince) {
    }

    public record Info(String application, String version, Instant builtOn, Instant installedOn, String server,
            String maintainingUnit, LocalDateTime localTime, LocalDateTime lastSync, Link link) {
    }

    @GET
    public Info info() {
        Link link = new Link(settings.link().up(), settings.link().downSince().orElse(null));
        return new Info("Aircraft Status Board", settings.version(), settings.builtOn(), settings.installedOn(),
                settings.serverName(), settings.maintainingUnit(), clock.now(), settings.lastSync(), link);
    }
}
