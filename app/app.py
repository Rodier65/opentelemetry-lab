from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter


resource = Resource.create({
    "service.name": "otel-demo-app"
})

provider = TracerProvider(resource=resource)

otlp_exporter = OTLPSpanExporter(
    endpoint="http://otel-collector:4317",
    insecure=True,
)

processor = BatchSpanProcessor(otlp_exporter)

provider.add_span_processor(processor)

trace.set_tracer_provider(provider)

tracer = trace.get_tracer(__name__)


def main():
    with tracer.start_as_current_span("demo-operation") as span:
        span.set_attribute("app.environment", "lab")
        span.set_attribute("app.message", "Hello OpenTelemetry")
        trace_id = format(span.get_span_context().trace_id, "032x")

    provider.shutdown()   # force l'envoi des spans en attente avant de quitter
    print(f"Trace envoyée : {trace_id}")


if __name__ == "__main__":
    main()