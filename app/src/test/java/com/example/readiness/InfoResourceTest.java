package com.example.readiness;

import static io.restassured.RestAssured.given;
import static org.hamcrest.Matchers.equalTo;

import org.junit.jupiter.api.Test;

import io.quarkus.test.junit.QuarkusTest;

@QuarkusTest
class InfoResourceTest {

    @Test
    void reportsVersionClockAndLink() {
        given().when().get("/api/info")
                .then().statusCode(200)
                .body("version", equalTo("1.0.4"))
                .body("maintainingUnit", equalTo("D Co (AMC), 9-99 AVN (NOTIONAL)"))
                .body("localTime", equalTo("2026-11-29T07:00:00"))
                .body("link.up", equalTo(false))
                .body("lastSync", equalTo("2026-11-29T05:00:00"))
                .body("link.downSince", equalTo("2026-11-29T05:20:00"));
    }
}
