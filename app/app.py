import os
import time

from flask import Flask, Response, jsonify, request

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
    OTLPSpanExporter,
)
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from prometheus_client import CONTENT_TYPE_LATEST, generate_latest


# ============================================================
# Configuration via variables d'environnement
# ============================================================

SERVICE_NAME = os.getenv(
    "OTEL_SERVICE_NAME",
    "otel-demo-app",
)

OTLP_ENDPOINT = os.getenv(
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "http://otel-collector:4317",
)

ENVIRONMENT = os.getenv(
    "APP_ENVIRONMENT",
    "lab",
)

PORT = int(os.getenv("PORT", "8080"))


# ============================================================
# OpenTelemetry : identité du service
# ============================================================

resource = Resource.create(
    {
        "service.name": SERVICE_NAME,
        "deployment.environment": ENVIRONMENT,
    }
)


# ============================================================
# OpenTelemetry : TRACES
# OTLP gRPC -> OTel Collector -> Tempo
# ============================================================

tracer_provider = TracerProvider(
    resource=resource,
)

tracer_provider.add_span_processor(
    BatchSpanProcessor(
        OTLPSpanExporter(
            endpoint=OTLP_ENDPOINT,
            insecure=True,
        )
    )
)

trace.set_tracer_provider(tracer_provider)

tracer = trace.get_tracer(__name__)


# ============================================================
# OpenTelemetry : METRICS
# PrometheusMetricReader -> /metrics -> Prometheus
# ============================================================

metric_reader = PrometheusMetricReader()

meter_provider = MeterProvider(
    resource=resource,
    metric_readers=[metric_reader],
)

metrics.set_meter_provider(meter_provider)

meter = metrics.get_meter(__name__)


# ============================================================
# Métrique : compteur des requêtes HTTP
# ============================================================

request_counter = meter.create_counter(
    "app_http_requests",
    description="Total number of HTTP requests",
    unit="1",
)


# ============================================================
# Métrique : histogramme de latence HTTP
# Bornes exprimées en secondes
# ============================================================

request_duration = meter.create_histogram(
    "app_http_request_duration",
    description="HTTP request duration",
    unit="s",
    explicit_bucket_boundaries_advisory=[
        0.001,  # 1 ms
        0.005,  # 5 ms
        0.010,  # 10 ms
        0.025,  # 25 ms
        0.050,  # 50 ms
        0.100,  # 100 ms
        0.250,  # 250 ms
        0.500,  # 500 ms
        1.000,  # 1 second
    ],
)


# ============================================================
# Flask
# ============================================================

app = Flask(__name__)


# ============================================================
# Instrumentation automatique Flask
# ============================================================

FlaskInstrumentor().instrument_app(
    app,
    excluded_urls="health,metrics",
)


# ============================================================
# Démarrage du chronomètre HTTP
# ============================================================

@app.before_request
def start_request_timer():
    request.start_time = time.perf_counter()


# ============================================================
# Compteur et histogramme HTTP
# ============================================================

@app.after_request
def record_request_metrics(response):

    if request.path not in (
        "/health",
        "/metrics",
    ):
        duration = time.perf_counter() - request.start_time

        attributes = {
            "route": (
                request.url_rule.rule
                if request.url_rule
                else "unknown"
            ),
            "method": request.method,
            "status": str(response.status_code),
        }

        request_counter.add(
            1,
            attributes,
        )

        request_duration.record(
            duration,
            attributes,
        )

    return response


# ============================================================
# Route : /api
# ============================================================

@app.route("/api")
def api():

    with tracer.start_as_current_span(
        "validate-request"
    ) as span:

        span.set_attribute(
            "validation.status",
            "success",
        )

    with tracer.start_as_current_span(
        "business-operation"
    ) as span:

        span.set_attribute(
            "business.operation",
            "demo",
        )

    return jsonify(
        {
            "message": "Hello OpenTelemetry",
            "status": "success",
        }
    )


# ============================================================
# Route : /error
# ============================================================

@app.route("/error")
def error():

    with tracer.start_as_current_span(
        "failing-operation"
    ) as span:

        span.set_attribute(
            "business.operation",
            "demo-failure",
        )

        raise ValueError(
            "Simulated failure"
        )


# ============================================================
# Route : /health
# ============================================================

@app.route("/health")
def health():

    return jsonify(
        {
            "status": "healthy",
        }
    )


# ============================================================
# Route : /metrics
# ============================================================

@app.route("/metrics")
def metrics_endpoint():

    return Response(
        generate_latest(),
        content_type=CONTENT_TYPE_LATEST,
    )


# ============================================================
# Application
# ============================================================

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=PORT,
    )
