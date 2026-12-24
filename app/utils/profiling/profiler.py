from contextvars import ContextVar
from functools import wraps
from inspect import iscoroutinefunction

from opentelemetry import trace

# Context variable to control whether profiling is enabled for the current execution context.
profiling_enabled: ContextVar[bool] = ContextVar(
    "profiling_enabled",
    default=False,
)


def profile(name: str | None = None):
    """
    Decorator to profile a function using OpenTelemetry.
    It checks if profiling is enabled via the `profiling_enabled` context variable.
    The `name` parameter allows specifying a custom span name; if not provided, the function's qualified name is used.
    Usage:
        @profile("custom_span_name")
        def my_function():
            ...
    Result:
        The function will be executed within an OpenTelemetry span if profiling is enabled.
        A span is a unit of work in OpenTelemetry that represents the execution of the function.
    """

    def decorator(func):
        tracer = trace.get_tracer("hyperion")
        span_name = name or func.__qualname__

        if iscoroutinefunction(func):

            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                if not profiling_enabled.get():
                    return await func(*args, **kwargs)

                with tracer.start_as_current_span(
                    span_name,
                    record_exception=True,
                    set_status_on_exception=True,
                ):
                    return await func(*args, **kwargs)

            return async_wrapper

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            if not profiling_enabled.get():
                return func(*args, **kwargs)

            with tracer.start_as_current_span(
                span_name,
                record_exception=True,
                set_status_on_exception=True,
            ):
                return func(*args, **kwargs)

        return sync_wrapper

    return decorator
