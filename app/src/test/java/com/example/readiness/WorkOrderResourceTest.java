package com.example.readiness;

import static io.restassured.RestAssured.given;
import static org.hamcrest.Matchers.equalTo;
import static org.hamcrest.Matchers.everyItem;
import static org.hamcrest.Matchers.hasSize;

import org.junit.jupiter.api.Test;

import io.quarkus.test.junit.QuarkusTest;

@QuarkusTest
class WorkOrderResourceTest {

    @Test
    void listsAllWorkOrdersNewestFirst() {
        given().when().get("/api/work-orders")
                .then().statusCode(200)
                .body("$", hasSize(8))
                .body("[0].workOrderNumber", equalTo("WO-DEMO-0147"));
    }

    @Test
    void filtersByStatus() {
        given().queryParam("status", "AWAITING_PARTS").when().get("/api/work-orders")
                .then().statusCode(200)
                .body("$", hasSize(4))
                .body("status", everyItem(equalTo("AWAITING_PARTS")));
    }

    @Test
    void getsOneWorkOrderWithItsPart() {
        given().when().get("/api/work-orders/WO-DEMO-0142")
                .then().statusCode(200)
                .body("tailNumber", equalTo("NX-104"))
                .body("partNumber", equalTo("DEMO-PN-2041"))
                .body("requisitionNumber", equalTo("DEMO-DOC-0401"))
                .body("partsExpectedOn", equalTo("2026-12-18"))
                .body("openedOn", equalTo("2026-11-21"));
    }

    @Test
    void unknownWorkOrderIsNotFound() {
        given().when().get("/api/work-orders/WO-DEMO-9999").then().statusCode(404);
    }
}
