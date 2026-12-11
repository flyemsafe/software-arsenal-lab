package com.example.readiness;

import java.time.Instant;
import java.time.LocalDateTime;
import java.util.Optional;

import io.smallrye.config.ConfigMapping;

/** The app's settings, from application.properties (prefix "fleet"). */
@ConfigMapping(prefix = "fleet")
public interface FleetSettings {

    /** The version shown in the footer and in About. */
    String version();

    /** When this version was built. */
    Instant builtOn();

    /** When this version was installed on the unit server. */
    Instant installedOn();

    /** The server's name, shown in the footer. */
    String serverName();

    /** The unit that maintains the aircraft. */
    String maintainingUnit();

    /**
     * The local time the sample data is set at. The app uses it as "now" so that days in status and
     * overdue deliveries match the story. Leave it out to use the real clock.
     */
    Optional<LocalDateTime> clock();

    /** The last sync with the system of record, in the server's local time. */
    LocalDateTime lastSync();

    /** The link to the system of record. */
    Link link();

    interface Link {

        /** Whether the link is up. */
        boolean up();

        /** Local time the link went down, when it is down. */
        Optional<LocalDateTime> downSince();
    }
}
