package com.example.readiness.repository;

import java.util.List;

import com.example.readiness.model.ProblemReport;

import io.quarkus.hibernate.orm.panache.PanacheRepository;
import io.quarkus.panache.common.Sort;
import jakarta.enterprise.context.ApplicationScoped;

@ApplicationScoped
public class ProblemReportRepository implements PanacheRepository<ProblemReport> {

    public List<ProblemReport> listNewestFirst() {
        return listAll(Sort.by("submittedAt", Sort.Direction.Descending).and("id", Sort.Direction.Descending));
    }
}
