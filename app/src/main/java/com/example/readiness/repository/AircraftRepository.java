package com.example.readiness.repository;

import java.util.List;
import java.util.Optional;

import com.example.readiness.model.Aircraft;
import com.example.readiness.model.AircraftStatus;

import io.quarkus.hibernate.orm.panache.PanacheRepository;
import io.quarkus.panache.common.Sort;
import jakarta.enterprise.context.ApplicationScoped;

@ApplicationScoped
public class AircraftRepository implements PanacheRepository<Aircraft> {

    private static final String TAIL_NUMBER = "tailNumber";

    public List<Aircraft> listAllByTail() {
        return listAll(Sort.by(TAIL_NUMBER));
    }

    public List<Aircraft> listByStatus(AircraftStatus status) {
        return list("status", Sort.by(TAIL_NUMBER), status);
    }

    public Optional<Aircraft> findByTailNumber(String tailNumber) {
        return find(TAIL_NUMBER, tailNumber).firstResultOptional();
    }
}
