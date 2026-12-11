package com.example.readiness;

import java.util.List;

import com.example.readiness.model.ProblemReport;
import com.example.readiness.repository.ProblemReportRepository;

import jakarta.transaction.Transactional;
import jakarta.ws.rs.BadRequestException;
import jakarta.ws.rs.Consumes;
import jakarta.ws.rs.GET;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.Response;

/** Problem reports and change requests filed from the app, kept on the unit server. */
@Path("/api/problem-reports")
@Produces(MediaType.APPLICATION_JSON)
public class ProblemReportResource {

    private static final int MAX_TEXT = 1000;

    private final ProblemReportRepository reports;
    private final AppClock clock;

    public ProblemReportResource(ProblemReportRepository reports, AppClock clock) {
        this.reports = reports;
        this.clock = clock;
    }

    public record NewReport(String tryingTo, String whatHappened, String screen, String section) {
    }

    @GET
    public List<ProblemReport> list() {
        return reports.listNewestFirst();
    }

    @POST
    @Consumes(MediaType.APPLICATION_JSON)
    @Transactional
    public Response create(NewReport body) {
        if (body == null || isBlank(body.whatHappened())) {
            throw new BadRequestException("Say what happened.");
        }
        ProblemReport report = new ProblemReport();
        report.setSubmittedAt(clock.now());
        report.setTryingTo(trim(body.tryingTo()));
        report.setWhatHappened(trim(body.whatHappened()));
        report.setScreen(trim(body.screen()));
        report.setSection(trim(body.section()));
        reports.persist(report);
        return Response.status(Response.Status.CREATED).entity(report).build();
    }

    private static boolean isBlank(String text) {
        return text == null || text.isBlank();
    }

    private static String trim(String text) {
        if (text == null) {
            return null;
        }
        String trimmed = text.strip();
        return trimmed.length() > MAX_TEXT ? trimmed.substring(0, MAX_TEXT) : trimmed;
    }
}
