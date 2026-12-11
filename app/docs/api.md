# API

The full contract is the OpenAPI file `openapi.yaml` at the root of the repository. Developer
Hub shows it on the **Definition** tab of the `fleet-readiness-api-{{ tenant }}` entity. A test
(`OpenApiContractTest`) calls every path in that file, so the published contract and the running
service cannot drift apart silently.

| Method and path | Returns |
|---|---|
| `GET /api/info` | The app version, the server's local time, the last sync and whether the link is up |
| `GET /api/readiness` | Aircraft count by status and the MC rate |
| `GET /api/aircraft` | All aircraft, sorted by tail number. `?status=NMCS` filters |
| `GET /api/aircraft/{tailNumber}` | One aircraft, or 404 |
| `GET /api/aircraft/{tailNumber}/work-orders` | That aircraft's work orders, newest first |
| `GET /api/aircraft/{tailNumber}/components` | The serial-numbered components installed on that aircraft, and whether each is serviceable |
| `GET /api/work-orders` | All work orders, newest first. `?status=AWAITING_PARTS` filters |
| `GET /api/work-orders/{workOrderNumber}` | One work order, or 404 |
| `GET /api/problem-reports` | Problem reports filed on this server, newest first |
| `POST /api/problem-reports` | File a problem report (`whatHappened` is required). Saved on this server only: sending it on to the software team is not part of the sample |
| `GET /q/health/ready`, `GET /q/health/live` | Probes used by OpenShift |

## Calling it

```bash
curl -s https://<route>/api/readiness
curl -s "https://<route>/api/work-orders?status=AWAITING_PARTS"
curl -s https://<route>/api/aircraft/NX-107/components
```

```java
// Java 17 or newer, no extra libraries
var client = java.net.http.HttpClient.newHttpClient();
var request = java.net.http.HttpRequest.newBuilder(
        java.net.URI.create(baseUrl + "/api/aircraft?status=NMCS")).GET().build();
String json = client.send(request, java.net.http.HttpResponse.BodyHandlers.ofString()).body();
```
