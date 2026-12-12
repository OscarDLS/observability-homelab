"""Oscar's observability lab app.

A small Flask API backed by Redis. It exposes:
  /         -> counts visits in Redis (healthy traffic)
  /health   -> health check (used by monitors and probes)
  /slow     -> random 0.5-2.5 s delay (latency problems)
  /error    -> raises an exception (error problems)
  /cpu      -> burns CPU for ~200 ms (saturation problems)
  /metrics  -> Prometheus metrics (pull model)

Tracing comes from auto-instrumentation (ddtrace-run or opentelemetry-instrument),
so this file has no vendor code. The one manual span uses the OpenTelemetry API,
which works under both tracers.
"""
import json
import logging
import os
import random
import socket
import sys
import time

import redis
from flask import Flask, Response, g, jsonify, request
from opentelemetry import trace
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from werkzeug.exceptions import HTTPException

SERVICE = os.getenv("SERVICE_NAME", "flask-lab")
VERSION = os.getenv("APP_VERSION", "1.0.0")


# ---------- Logs: one JSON object per line on stdout ----------
class JsonFormatter(logging.Formatter):
    EXTRA = ("method", "route", "status", "duration_ms")

    def format(self, record):
        entry = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "service": SERVICE,
            "version": VERSION,
        }
        for key in self.EXTRA:
            if hasattr(record, key):
                entry[key] = getattr(record, key)
        # Trace IDs added by ddtrace (dd.*) or OpenTelemetry (otel*) so logs link to traces
        for key, value in record.__dict__.items():
            if key.startswith("dd.") or key in ("otelTraceID", "otelSpanID"):
                entry[key] = value
        if record.exc_info:
            entry["error.stack"] = self.formatException(record.exc_info)
        return json.dumps(entry)


handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
log = logging.getLogger("app")
log.setLevel(logging.INFO)
log.addHandler(handler)
log.propagate = False

# ---------- Metrics (Prometheus client) ----------
REQUESTS = Counter("app_http_requests_total", "HTTP requests", ["method", "route", "status"])
LATENCY = Histogram(
    "app_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
IN_PROGRESS = Gauge("app_http_requests_in_progress", "Requests being served right now")

app = Flask(__name__)
cache = redis.Redis(
    host=os.getenv("REDIS_HOST", "redis"), port=6379, socket_timeout=2, decode_responses=True
)
tracer = trace.get_tracer("flask-lab")


@app.before_request
def start_timer():
    g.start = time.perf_counter()
    IN_PROGRESS.inc()


@app.after_request
def record_request(response):
    IN_PROGRESS.dec()
    # Use the route template (/user/<id>), never the raw path, to keep label cardinality low
    route = request.url_rule.rule if request.url_rule else "unmatched"
    if route == "/metrics":
        return response
    elapsed = time.perf_counter() - g.get("start", time.perf_counter())
    REQUESTS.labels(request.method, route, str(response.status_code)).inc()
    LATENCY.labels(route).observe(elapsed)
    log.info(
        "request completed",
        extra={
            "method": request.method,
            "route": route,
            "status": response.status_code,
            "duration_ms": round(elapsed * 1000, 1),
        },
    )
    return response


@app.errorhandler(Exception)
def handle_error(err):
    if isinstance(err, HTTPException):
        return err
    span = trace.get_current_span()
    span.record_exception(err)
    span.set_status(trace.Status(trace.StatusCode.ERROR, str(err)))
    log.error("unhandled error: %s", err, exc_info=err)
    return jsonify(error=str(err)), 500


@app.get("/")
def index():
    hits = cache.incr("hits")
    # A manual span: shows up as a child of the request span in Datadog or Jaeger
    with tracer.start_as_current_span("build-greeting") as span:
        span.set_attribute("app.hits", hits)
        message = f"Hello from Oscar's observability lab! Visit number {hits}."
    return jsonify(message=message, hits=hits, host=socket.gethostname(), version=VERSION)


@app.get("/health")
def health():
    try:
        cache.ping()
        return jsonify(status="ok", redis="up")
    except redis.RedisError as exc:
        log.warning("health check failed: %s", exc)
        return jsonify(status="degraded", redis="down"), 503


@app.get("/slow")
def slow():
    delay = random.uniform(0.5, 2.5)
    time.sleep(delay)
    return jsonify(message="that took a while", seconds=round(delay, 2))


@app.get("/error")
def error():
    raise RuntimeError("Simulated failure for the observability lab")


@app.route("/version")
def version():
    return {"version": "1.0.0"} 


@app.get("/cpu")
def cpu():
    end = time.perf_counter() + 0.2
    count = 0
    while time.perf_counter() < end:
        count += 1
    return jsonify(message="burned some CPU", loops=count)


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)



if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
