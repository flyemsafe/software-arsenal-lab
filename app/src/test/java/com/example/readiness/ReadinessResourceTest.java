package com.example.readiness;

import static io.restassured.RestAssured.given;
import static org.hamcrest.Matchers.equalTo;

import org.junit.jupiter.api.Test;

import io.quarkus.test.junit.QuarkusTest;

@QuarkusTest
class ReadinessResourceTest {

    @Test
    void countsAircraftByStatus() {
        given().when().get("/api/readiness")
                .then().statusCode(200)
                .body("aircraft", equalTo(12))
                .body("byStatus.FMC", equalTo(6))
                .body("byStatus.PMC", equalTo(1))
                .body("byStatus.NMCM", equalTo(2))
                .body("byStatus.NMCS", equalTo(3))
                .body("missionCapableRate", equalTo(0.583f));
    }

    @Test
    void healthEndpointsAnswer() {
        given().when().get("/q/health/ready").then().statusCode(200);
        given().when().get("/q/health/live").then().statusCode(200);
    }
}
