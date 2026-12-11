package com.example.readiness;

import java.time.LocalDateTime;

import jakarta.enterprise.context.ApplicationScoped;

/** "Now" for the app: the sample data's clock when one is set, otherwise the real local time. */
@ApplicationScoped
public class AppClock {

    private final FleetSettings settings;

    public AppClock(FleetSettings settings) {
        this.settings = settings;
    }

    public LocalDateTime now() {
        return settings.clock().orElseGet(LocalDateTime::now);
    }
}
