package com.example.readiness;

import static io.restassured.RestAssured.given;
import static org.hamcrest.Matchers.contains;
import static org.hamcrest.Matchers.equalTo;
import static org.hamcrest.Matchers.everyItem;
import static org.hamcrest.Matchers.hasSize;

import org.junit.jupiter.api.Test;

import io.quarkus.test.junit.QuarkusTest;

@QuarkusTest
class AircraftResourceTest {

    @Test
    void listsTheWholeFleetSortedByTail() {
        given().when().get("/api/aircraft")
                .then().statusCode(200)
                .body("$", hasSize(12))
                .body("[0].tailNumber", equalTo("NX-101"));
    }

    @Test
    void filtersByStatus() {
        given().queryParam("status", "NMCS").when().get("/api/aircraft")
                .then().statusCode(200)
                .body("$", hasSize(3))
                .body("status", everyItem(equalTo("NMCS")));
    }

    @Test
    void getsOneAircraft() {
        given().when().get("/api/aircraft/NX-104")
                .then().statusCode(200)
                .body("status", equalTo("NMCS"))
                .body("unit", equalTo("A Co, 9-99 AVN (NOTIONAL)"))
                .body("remarks", equalTo("No. 1 hydraulic pump"));
    }

    @Test
    void unknownTailIsNotFound() {
        given().when().get("/api/aircraft/NX-999").then().statusCode(404);
        given().when().get("/api/aircraft/NX-999/work-orders").then().statusCode(404);
        given().when().get("/api/aircraft/NX-999/components").then().statusCode(404);
    }

    @Test
    void listsWorkOrdersForOneAircraft() {
        given().when().get("/api/aircraft/NX-105/work-orders")
                .then().statusCode(200)
                .body("$", hasSize(1))
                .body("tailNumber", everyItem(equalTo("NX-105")));
    }

    @Test
    void listsInstalledComponentsWithSerialsAndCondition() {
        given().when().get("/api/aircraft/NX-107/components")
                .then().statusCode(200)
                .body("$", hasSize(2))
                .body("serialNumber", contains("DEMO-SN-0071", "DEMO-SN-0119"))
                .body("serviceable", everyItem(equalTo(true)));
        given().when().get("/api/aircraft/NX-104/components")
                .then().statusCode(200)
                .body("find { it.partNumber == 'DEMO-PN-2041' }.serviceable", equalTo(false));
    }
}
