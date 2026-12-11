package com.example.readiness.model;

import java.time.LocalDateTime;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/**
 * A problem report or change request a user files from the app. It is saved on the unit server.
 * Sending it on to the software team is not part of this sample app.
 */
@Entity
@Table(name = "problem_report")
public class ProblemReport {

    @Id
    @GeneratedValue
    private Long id;

    @Column(name = "submitted_at", nullable = false)
    private LocalDateTime submittedAt;

    @Column(name = "trying_to", length = 1000)
    private String tryingTo;

    @Column(name = "what_happened", length = 2000, nullable = false)
    private String whatHappened;

    private String screen;

    private String section;

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public LocalDateTime getSubmittedAt() {
        return submittedAt;
    }

    public void setSubmittedAt(LocalDateTime submittedAt) {
        this.submittedAt = submittedAt;
    }

    public String getTryingTo() {
        return tryingTo;
    }

    public void setTryingTo(String tryingTo) {
        this.tryingTo = tryingTo;
    }

    public String getWhatHappened() {
        return whatHappened;
    }

    public void setWhatHappened(String whatHappened) {
        this.whatHappened = whatHappened;
    }

    public String getScreen() {
        return screen;
    }

    public void setScreen(String screen) {
        this.screen = screen;
    }

    public String getSection() {
        return section;
    }

    public void setSection(String section) {
        this.section = section;
    }
}
