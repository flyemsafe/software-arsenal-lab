package com.example.readiness.repository;

import java.util.List;

import com.example.readiness.model.InstalledComponent;

import io.quarkus.hibernate.orm.panache.PanacheRepository;
import io.quarkus.panache.common.Sort;
import jakarta.enterprise.context.ApplicationScoped;

@ApplicationScoped
public class InstalledComponentRepository implements PanacheRepository<InstalledComponent> {

    private static final Sort BY_TAIL_AND_PART = Sort.by("tailNumber").and("partNumber");

    public List<InstalledComponent> listByTailNumber(String tailNumber) {
        return list("tailNumber", BY_TAIL_AND_PART, tailNumber);
    }

    public List<InstalledComponent> listByPartNumber(String partNumber) {
        return list("partNumber", BY_TAIL_AND_PART, partNumber);
    }
}
