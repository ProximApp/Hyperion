from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import (
    OTLPMetricExporter,
)
from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
    OTLPSpanExporter,
)
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.core.utils.config import ProfilingSettings


def configure_telemetry(
    settings: ProfilingSettings | None,
) -> tuple[TracerProvider | None, MeterProvider | None]:
    """Build OpenTelemetry providers for FastAPI."""

    if settings is None or not settings.profiling_enabled:
        return None, None

    endpoint = settings.otel_exporter_otlp_endpoint.rstrip("/")

    resource = Resource.create(
        {
            SERVICE_NAME: settings.otel_service_name,
        },
    )

    # Tracing
    tracer_provider = TracerProvider(resource=resource)

    span_exporter = OTLPSpanExporter(
        endpoint=f"{endpoint}/v1/traces",
    )

    tracer_provider.add_span_processor(BatchSpanProcessor(span_exporter))

    # Metrics
    metric_exporter = OTLPMetricExporter(
        endpoint=f"{endpoint}/v1/metrics",
    )

    metric_reader = PeriodicExportingMetricReader(
        metric_exporter,
    )

    meter_provider = MeterProvider(
        resource=resource,
        metric_readers=[metric_reader],
    )

    metrics.set_meter_provider(meter_provider)
    trace.set_tracer_provider(tracer_provider)

    return tracer_provider, meter_provider
