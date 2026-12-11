# How we write code

These rules match the quality profile SonarQube applies in the build pipeline. The pipeline's
quality gate fails on **any** open issue, so code that breaks one of these rules does not ship.

## Adding a REST endpoint

1. Put the resource class next to the others in `com.example.readiness`. Use a literal path
   under `/api/...`.
2. Read data through a repository (`AircraftRepository`, `WorkOrderRepository`,
   `InstalledComponentRepository`). Add a query method to the repository rather than querying
   from the resource.
3. For today's date, use `AppClock`, not `LocalDate.now()`. The sample data runs on a fixed
   clock (`fleet.clock`), so every screen and test reads the same day.
4. Add the path to `openapi.yaml`, so the API tab in Developer Hub shows it.
5. Add a `@QuarkusTest` that calls the endpoint against the seeded data: one test per rule the
   endpoint applies.
6. Run `./mvnw package` before you push. It runs the tests.

## Rules the quality gate enforces

| Do | Do not | SonarQube rule |
|---|---|---|
| Inject dependencies through the constructor into a `private final` field | Put `@Inject` on a field | java:S6813 |
| Log with `org.jboss.logging.Logger` (`private static final Logger LOG = Logger.getLogger(X.class);`) | Call `System.out.println` or `System.err` | java:S106 |
| Let an exception propagate, or catch a specific exception and handle it | Leave a `catch` block empty | java:S108 |

Example of the house style:

```java
@Path("/api/work-orders")
@Produces(MediaType.APPLICATION_JSON)
public class WorkOrderResource {

    private final WorkOrderRepository workOrders;

    public WorkOrderResource(WorkOrderRepository workOrders) {
        this.workOrders = workOrders;
    }
    ...
}
```

## Using an AI coding assistant

The assistant in Dev Spaces is allowed. Paste the SonarQube findings into it, ask it to follow
this page, and review every edit before you save it. You own the change, not the assistant.
