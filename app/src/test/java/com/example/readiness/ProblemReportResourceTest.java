package com.example.readiness;

import static io.restassured.RestAssured.given;
import static org.hamcrest.Matchers.equalTo;
import static org.hamcrest.Matchers.greaterThanOrEqualTo;
import static org.hamcrest.Matchers.notNullValue;

import org.junit.jupiter.api.Test;

import io.quarkus.test.junit.QuarkusTest;
import io.restassured.http.ContentType;

@QuarkusTest
class ProblemReportResourceTest {

    @Test
    void savesAReportOnTheServer() {
        given().contentType(ContentType.JSON)
                .body("""
                        {"tryingTo": "Find a serviceable pump for NX-104",
                         "whatHappened": "The board cannot show which down aircraft carry parts other aircraft need.",
                         "screen": "Fleet status board", "section": "Production control"}
                        """)
                .when().post("/api/problem-reports")
                .then().statusCode(201)
                .body("id", notNullValue())
                .body("submittedAt", equalTo("2026-11-29T07:00:00"))
                .body("section", equalTo("Production control"));

        given().when().get("/api/problem-reports")
                .then().statusCode(200)
                .body("size()", greaterThanOrEqualTo(1));
    }

    @Test
    void refusesAReportWithoutWhatHappened() {
        given().contentType(ContentType.JSON).body("{\"tryingTo\": \"x\"}")
                .when().post("/api/problem-reports")
                .then().statusCode(400);
    }
}
