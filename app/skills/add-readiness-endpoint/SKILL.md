---
name: add-readiness-endpoint
description: Add or modify a Quarkus REST endpoint in com.example.readiness while satisfying the SonarQube zero-issue quality gate and OpenAPI contract test.
---

# Add or Update a Readiness REST Endpoint

Follow these steps whenever adding or editing a JAX-RS resource under `src/main/java/com/example/readiness/`.

## Workflow

1. **Read the team coding rules** in `docs/contributing.md` and the current schema in `openapi.yaml`.
2. **Constructor injection only (`java:S6813`)**:
   - Declare dependencies as `private final` fields and inject them through a single public constructor.
   - Never put `@Inject` on fields.
3. **Structured logging only (`java:S106`)**:
   - Log with `org.jboss.logging.Logger` (`private static final Logger LOG = Logger.getLogger(...);`).
   - Never call `System.out.println` or `System.err.println`.
4. **Explicit error handling (`java:S108`)**:
   - Never leave an empty `catch` block. Parse query inputs explicitly and throw `jakarta.ws.rs.BadRequestException` (HTTP 400) on malformed dates or parameters.
5. **Fixed clock (`AppClock`)**:
   - Inject `AppClock` for date/time defaults so tests and screens remain deterministic against `fleet.clock`.
6. **Contract & tests**:
   - Document every path, query parameter, and response schema in `openapi.yaml` (`OpenApiContractTest` calls every `GET` path automatically).
   - Add `@QuarkusTest` coverage under `src/test/java/com/example/readiness/` and run `./mvnw package`.
