<<<<<<< HEAD
=======
[README.md](https://github.com/user-attachments/files/35900031/README.md)
>>>>>>> 9225c784d84ae3095e170aece7d212c2cf17c21f
# Observability Home Lab

A Flask + Redis app running in Docker, monitored two ways:

- **Datadog** (`compose.datadog.yaml`): Datadog Agent container, APM with `ddtrace`, container logs, Unified Service Tagging, OpenMetrics scraping of `/metrics`, and SNMP Network Device Monitoring.
- **Open source** (`compose.oss.yaml`): OpenTelemetry auto-instrumentation -> OpenTelemetry Collector -> Jaeger (traces) + span metrics; Prometheus scraping the app, the host (node-exporter), containers (cAdvisor), uptime (blackbox-exporter) and network gear (snmp-exporter); alert rules in Prometheus, routing in Alertmanager; dashboards in Grafana.

<!-- Add your architecture diagram here: docs/architecture.png -->

## Run it

```bash
cp .env.example .env          # add your keys and a Grafana password
# Datadog
docker compose -f compose.yaml -f compose.datadog.yaml up -d --build
# or open source
docker compose -f compose.yaml -f compose.oss.yaml up -d --build
```

| What | Where |
|---|---|
| App | http://SERVER:5000 |
| Grafana | http://SERVER:3000 |
| Prometheus | http://SERVER:9090 |
| Alertmanager | http://SERVER:9093 |
| Jaeger | http://SERVER:16686 |

## Endpoints

`/` (Redis-backed counter), `/health`, `/slow` (latency), `/error` (500s), `/cpu` (saturation), `/metrics` (Prometheus).

## Incident drills

`./scripts/break-things.sh errors|latency|cpu|redis|app` then watch the dashboards and alerts fire. Postmortems are in `docs/postmortems/`.

## What I learned

(Write 3-5 bullets in your own words after you finish the labs.)
