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

    resource = Resource.create(
        {
            SERVICE_NAME: settings.otel_service_name,
        },
    )

    tracer_provider = None
    meter_provider = None

    # Tracing
    if not settings.otel_tracer_otlp_endpoint:
        tracer_provider = TracerProvider(resource=resource)

        span_exporter = OTLPSpanExporter(
            endpoint=settings.otel_tracer_otlp_endpoint,
        )

        tracer_provider.add_span_processor(BatchSpanProcessor(span_exporter))
        trace.set_tracer_provider(tracer_provider)

    # Metrics
    if not settings.otel_meter_otlp_endpoint:
        metric_exporter = OTLPMetricExporter(
            endpoint=settings.otel_meter_otlp_endpoint,
        )

        metric_reader = PeriodicExportingMetricReader(
            metric_exporter,
        )

        meter_provider = MeterProvider(
            resource=resource,
            metric_readers=[metric_reader],
        )
        metrics.set_meter_provider(meter_provider)

    return tracer_provider, meter_provider
