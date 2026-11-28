import os

from flask import Flask, jsonify
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


# Configuration via variables d'environnement
SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "otel-demo-app")
OTLP_ENDPOINT = os.getenv(
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "http://otel-collector:4317"
)
ENVIRONMENT = os.getenv("APP_ENVIRONMENT", "lab")
PORT = int(os.getenv("PORT", "8080"))


# OpenTelemetry : identité du service
resource = Resource.create({
    "service.name": SERVICE_NAME,
    "deployment.environment": ENVIRONMENT,
})


# OpenTelemetry : envoi des spans vers le Collector (OTLP gRPC)
provider = TracerProvider(resource=resource)

provider.add_span_processor(
    BatchSpanProcessor(
        OTLPSpanExporter(
            endpoint=OTLP_ENDPOINT,
            insecure=True,
        )
    )
)

trace.set_tracer_provider(provider)

tracer = trace.get_tracer(__name__)


# Flask
app = Flask(__name__)


# Instrumentation automatique de Flask
# Les health checks ne sont pas tracés
FlaskInstrumentor().instrument_app(
    app,
    excluded_urls="health",
)


@app.route("/api")
def api():

    with tracer.start_as_current_span("validate-request") as span:
        span.set_attribute("validation.status", "success")

    with tracer.start_as_current_span("business-operation") as span:
        span.set_attribute("business.operation", "demo")

    return jsonify({
        "message": "Hello OpenTelemetry",
        "status": "success",
    })


@app.route("/error")
def error():

    # Route de test : génère une erreur volontaire
    # pour observer le comportement d'OpenTelemetry
    with tracer.start_as_current_span("failing-operation") as span:

        span.set_attribute(
            "business.operation",
            "demo-failure",
        )

        raise ValueError("Simulated failure")


@app.route("/health")
def health():

    return jsonify({
        "status": "healthy",
    })


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=PORT,
    )
