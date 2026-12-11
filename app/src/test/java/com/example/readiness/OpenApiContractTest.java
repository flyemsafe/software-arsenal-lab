package com.example.readiness;

import static io.restassured.RestAssured.given;
import static org.junit.jupiter.api.Assertions.assertFalse;

import java.io.IOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

import org.junit.jupiter.api.Test;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.dataformat.yaml.YAMLFactory;

import io.quarkus.test.junit.QuarkusTest;

/**
 * Every path in openapi.yaml with a GET operation (the spec the Developer Hub API entity publishes) must answer 200
 * with the example values. Keeps the catalog's API tab honest.
 */
@QuarkusTest
class OpenApiContractTest {

    @Test
    void everyPublishedPathAnswers() throws IOException {
        JsonNode spec = new ObjectMapper(new YAMLFactory()).readTree(Path.of("openapi.yaml").toFile());
        List<String> paths = new ArrayList<>();
        for (var entry : spec.get("paths").properties()) {
            if (entry.getValue().has("get")) {
                paths.add(entry.getKey());
            }
        }
        assertFalse(paths.isEmpty(), "openapi.yaml lists no paths");

        for (String path : paths) {
            String concrete = path
                    .replace("{tailNumber}", "NX-104")
                    .replace("{workOrderNumber}", "WO-DEMO-0142");
            given().when().get(concrete).then().statusCode(200);
        }
    }
}
