"""Sends traces to Langfuse when its keys are in .env. Without keys every function does nothing.

One trace per customer message, grouped into a session per conversation. Text is included, with
email addresses masked. Nothing here may break or slow the chat: spans and scores are sent in the
background, and problems are only logged.
"""

from __future__ import annotations

import logging
import os
import re
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, Literal

from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan, SpanLimits, SpanProcessor, TracerProvider
from opentelemetry.trace import Status

from backend.config import Settings
from backend.observability import TRACER_NAME

if TYPE_CHECKING:
    import httpx
    from langfuse import Langfuse
    from langfuse.types import MaskOtelSpansParams, MaskOtelSpansResult
    from opentelemetry.sdk.trace.export import SpanExporter

log = logging.getLogger(__name__)

SpanType = Literal["span", "guardrail", "retriever", "evaluator"]

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_STRANDS_OPTIONS = (
    "gen_ai_latest_experimental",
    "gen_ai_span_attributes_only",  # text as attributes: masking cannot reach span events
    "gen_ai_usage_on_model_spans_only",  # count each token once
)

_STOP_SECONDS = 5

_client: Langfuse | None = None


def start(
    cfg: Settings,
    *,
    environment: str = "default",
    exporter: SpanExporter | None = None,
    http: httpx.Client | None = None,
) -> bool:
    """Connect. Call before the agent is built. ``exporter`` and ``http`` are for tests."""
    global _client
    if not (cfg.langfuse_public_key and cfg.langfuse_secret_key):
        return False
    from langfuse import Langfuse

    current = os.environ.get("OTEL_SEMCONV_STABILITY_OPT_IN", "").split(",")
    options = dict.fromkeys([*filter(None, current), *_STRANDS_OPTIONS])
    os.environ["OTEL_SEMCONV_STABILITY_OPT_IN"] = ",".join(options)

    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        provider = TracerProvider(span_limits=SpanLimits(max_events=0))
        provider.add_span_processor(_MaskStatus())  # must come before Langfuse's own processor
        trace.set_tracer_provider(provider)
    _client = Langfuse(
        public_key=cfg.langfuse_public_key,
        secret_key=cfg.langfuse_secret_key,
        base_url=cfg.langfuse_base_url,
        timeout=5,
        environment=environment,
        tracer_provider=provider,
        should_export_span=_is_ours,
        mask_otel_spans=_mask_spans,
        span_exporter=exporter,
        httpx_client=http,
    )
    return True


def check_connection() -> None:
    """Warn in the background if the keys or the address are wrong."""
    client = _client
    if client is None:
        return

    def check() -> None:
        try:
            if client.auth_check():
                return
            reason = "the keys were not accepted"
        except Exception as exc:
            reason = type(exc).__name__
        log.warning("Langfuse is not receiving traces (%s). Check LANGFUSE_* in .env", reason)

    threading.Thread(target=check, daemon=True).start()


def stop() -> None:
    """Send what is left and disconnect. Gives up after a few seconds if Langfuse hangs."""
    global _client
    client, _client = _client, None
    if client is None:
        return
    sender = threading.Thread(target=client.shutdown, daemon=True)
    sender.start()
    sender.join(_STOP_SECONDS)
    if sender.is_alive():
        log.warning("Langfuse did not answer; the last traces were not sent")


def enabled() -> bool:
    return _client is not None


def client() -> Langfuse | None:
    """The SDK client, for the evals (datasets and experiments)."""
    return _client


@contextmanager
def turn(name: str, session_id: str, input: Any, metadata: Mapping[str, str]) -> Iterator[Turn]:
    """One trace: everything that happens because of one message or decision."""
    result = Turn()
    if _client is None:
        yield result
        return
    from langfuse import propagate_attributes

    with (
        _client.start_as_current_observation(
            name=name, input=input, metadata=dict(metadata)
        ) as root,
        propagate_attributes(session_id=session_id, trace_name=name),
    ):
        try:
            yield result
        finally:
            root.update(output=result.output)
            for score_name, value in result.scores.items():
                score(score_name, value)


class Turn:
    """Collects the reply and scores of one trace. A repeated score keeps its lowest value."""

    def __init__(self) -> None:
        self.output: str | None = None
        self.scores: dict[str, float | str] = {}

    def lowest(self, name: str, value: float) -> None:
        self.scores[name] = min(value, float(self.scores.get(name, 1.0)))


@contextmanager
def span(name: str, kind: SpanType, input: Any = None) -> Iterator[Any]:
    """A step inside a turn. Yields an object with ``update(output=...)``."""
    if _client is None:
        yield _Nothing()
        return
    with _client.start_as_current_observation(name=name, as_type=kind, input=input) as step:
        yield step


class _Nothing:
    def update(self, **_: Any) -> None: ...


def describe(
    otel_span: trace.Span, *, name: str, kind: SpanType, input: Any = None, output: Any = None
) -> None:
    """Add a readable name and content to one of our own spans, only when Langfuse is on."""
    if _client is None:
        return
    from langfuse._client.attributes import create_span_attributes

    otel_span.update_name(name)
    otel_span.set_attributes(
        create_span_attributes(observation_type=kind, input=input, output=output)
    )


def current_trace_id() -> str | None:
    return _client.get_current_trace_id() if _client is not None else None


def score(
    name: str,
    value: float | str,
    *,
    trace_id: str | None = None,
    comment: str | None = None,
) -> None:
    """Attach a score to a trace, by default the current one."""
    if _client is None or (target := trace_id or current_trace_id()) is None:
        return
    text = _EMAIL.sub("[email]", comment) if comment else None
    if isinstance(value, str):
        _client.create_score(
            name=name, value=value, trace_id=target, data_type="CATEGORICAL", comment=text
        )
    else:
        _client.create_score(
            name=name, value=value, trace_id=target, data_type="NUMERIC", comment=text
        )


def trace_url(trace_id: str) -> str | None:
    """The page of a trace. Asks Langfuse for the project id the first time."""
    try:
        return _client.get_trace_url(trace_id=trace_id) if _client is not None else None
    except Exception:
        log.warning("Could not reach Langfuse for a trace link")
        return None


def _is_ours(otel_span: ReadableSpan) -> bool:
    from langfuse.span_filter import is_default_export_span

    scope = otel_span.instrumentation_scope
    return is_default_export_span(otel_span) or (scope is not None and scope.name == TRACER_NAME)


class _MaskStatus(SpanProcessor):
    """Error messages end up in the span status, which ``mask_otel_spans`` cannot change."""

    def on_end(self, span: ReadableSpan) -> None:
        if span.status.description:
            span._status = Status(span.status.status_code, mask(span.status.description))


def _mask_spans(*, params: MaskOtelSpansParams) -> MaskOtelSpansResult:
    from langfuse.types import MaskOtelSpansResult, OtelSpanPatch

    patches = {}
    for key, data in params.spans.items():
        masked = {name: mask(value) for name, value in data.attributes.items()}
        changed = {n: v for n, v in masked.items() if v != data.attributes[n]}
        if changed:
            patches[key] = OtelSpanPatch(set_attributes=changed)
    return MaskOtelSpansResult(span_patches=patches)


def mask(value: Any) -> Any:
    """Hide email addresses in text, lists and dictionaries."""
    if isinstance(value, str):
        return _EMAIL.sub("[email]", value)
    if isinstance(value, (list, tuple)):
        return [mask(v) for v in value]
    if isinstance(value, dict):
        return {k: mask(v) for k, v in value.items()}
    return value
