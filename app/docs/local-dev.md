# Run it locally

## In OpenShift Dev Spaces

Open the component in Developer Hub and choose **Open in Dev Spaces**. The workspace comes from
`devfile.yaml`. Run the task **2. Start Development mode**; Quarkus Dev Services starts a
PostgreSQL container and loads the sample data. The `quarkus-dev` endpoint opens the app.

## On a laptop

Needs Java 17 or newer and Podman or Docker.

```bash
./mvnw quarkus:dev        # app on http://localhost:8080
./mvnw package            # build and run the tests (tests use in-memory H2)
```

To run the container image the way OpenShift does:

```bash
./mvnw package
podman build -f Containerfile -t fleet-readiness:local .
```

Then start it with `POSTGRESQL_HOST`, `POSTGRESQL_USER`, `POSTGRESQL_PASSWORD` and
`POSTGRESQL_DATABASE` pointing at a PostgreSQL database.

## The sample clock

`application.properties` fixes the app's clock at 29 NOV 26 0700 (`fleet.clock`) and the link as
down since 0520 (`fleet.link.*`), so the sample data reads the same every day. Remove
`fleet.clock` to use the server's real clock.
