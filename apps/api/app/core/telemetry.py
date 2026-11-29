import json
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from time import perf_counter, time_ns

from opentelemetry.trace import StatusCode, Tracer

LOGGER = logging.getLogger("uvicorn.error")


@cache
def tracer() -> Tracer:
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

    provider = TracerProvider(resource=Resource.create({"service.name": "examiner-ai"}))
    if os.environ.get("EXAMINER_TRACE_CONSOLE") == "1":
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    return provider.get_tracer(__name__)


def sample(name: str, elapsed_ms: float) -> None:
    LOGGER.info(json.dumps({"event": "latency", "stage": name, "latency_ms": elapsed_ms}))


@contextmanager
def timed(name: str) -> Iterator[None]:
    start = perf_counter()
    with tracer().start_as_current_span(
        name, record_exception=False, set_status_on_exception=False
    ) as span:
        try:
            yield
        except Exception:
            span.set_status(StatusCode.ERROR)
            raise
        finally:
            sample(name, round((perf_counter() - start) * 1000, 2))


def completed(name: str, started: float) -> None:
    end = time_ns()
    elapsed = perf_counter() - started
    span = tracer().start_span(name, start_time=end - int(elapsed * 1_000_000_000))
    span.end(end_time=end)
    sample(name, round(elapsed * 1000, 2))
