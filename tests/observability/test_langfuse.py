"""The Langfuse connection, with an in-memory exporter and a fake HTTP server. No network."""

import json
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from typing import Any

import httpx
import pytest
import strands.telemetry.tracer as strands_tracer
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from backend.api import create_app
from backend.config import settings
from backend.observability import langfuse
from tests.service import REFUND, Calls, make_service

ADDRESS = "sam@example.com"


@dataclass
class Sent:
    exporter: InMemorySpanExporter = field(default_factory=InMemorySpanExporter)
    bodies: list[str] = field(default_factory=list)

    def spans(self) -> list[ReadableSpan]:
        assert langfuse._client is not None
        langfuse._client.flush()
        return list(self.exporter.get_finished_spans())

    def scores(self) -> dict[str, tuple[Any, str]]:
        """name -> (value, trace id)"""
        self.spans()
        found = {}
        for body in self.bodies:
            for score in json.loads(body):
                found[score["name"]] = (score["value"], score["traceId"])
        return found


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> Iterator[Sent]:
    sent = Sent()

    def server(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/projects"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "p1",
                            "name": "demo",
                            "metadata": {},
                            "organization": {"id": "o", "name": "o"},
                        }
                    ]
                },
            )
        sent.bodies.append(request.read().decode())
        return httpx.Response(207, json={"successes": [], "errors": []})

    monkeypatch.setenv("OTEL_SEMCONV_STABILITY_OPT_IN", "")
    monkeypatch.setattr(strands_tracer, "_tracer_instance", None)
    cfg = replace(
        settings(),
        langfuse_public_key=f"pk-lf-{id(sent)}",
        langfuse_secret_key="sk-lf-test",
        langfuse_base_url="http://traces.test",
    )
    assert langfuse.start(
        cfg, exporter=sent.exporter, http=httpx.Client(transport=httpx.MockTransport(server))
    )
    yield sent
    langfuse.stop()
    strands_tracer._tracer_instance = None


def names(spans: list[ReadableSpan]) -> list[str]:
    return [s.name for s in spans]


def test_one_message_is_one_trace_with_the_steps_inside(sent: Sent) -> None:
    service = make_service([("search_knowledge", {"question": "How long is the return window?"})])
    service.chat("How long can I return a kettle?")
    spans = sent.spans()
    ids = {s.context.span_id: s for s in spans}
    (root,) = [s for s in spans if s.parent is None]
    assert root.name == "chat turn"
    assert len({s.context.trace_id for s in spans}) == 1
    assert all(s.parent is None or s.parent.span_id in ids for s in spans)
    assert {(s.attributes or {}).get("session.id") for s in spans} == {service.conversation_id}
    assert {
        "guard: search_knowledge",
        "guard: reply check",
        "policy",
        "decider",
        "retrieval",
        "execute_tool search_knowledge",
        "chat",
    } <= set(names(spans))

    parents = {s.name: ids[s.parent.span_id].name for s in spans if s.parent}
    assert parents["policy"] == "guard: search_knowledge"
    assert parents["retrieval"] == "execute_tool search_knowledge"
    assert parents["guard: reply check"] == "chat turn"
    attributes = root.attributes or {}
    assert attributes["langfuse.observation.input"] == "How long can I return a kettle?"
    assert attributes["langfuse.observation.output"] == "All done."


def test_scores_keep_the_strictest_decision_and_the_lowest_evidence(sent: Sent) -> None:
    service = make_service(
        [("get_order_status", {"order_id": "A1001"}), ("cancel_order", {"order_id": "A2002"})],
        scores={"consent": 0.3},
    )
    service.chat("Where is A1001?")
    scores = sent.scores()
    trace_id = service.activity.recent()[0].trace_id
    assert {t for _, t in scores.values()} == {trace_id}
    assert {n: v for n, (v, _) in scores.items()} == {
        "guard_outcome": "clarify",
        "argument_grounding": 0.95,
        "consent": 0.3,
        "reply_supported": 0.95,
    }


@pytest.mark.parametrize(("action", "want"), [("approve", "approved"), ("deny", "declined")])
def test_the_decision_is_scored_on_the_trace_that_asked(sent: Sent, action: str, want: str) -> None:
    service = make_service(REFUND)
    service.chat("Refund $40 on A1001, I confirm.")
    (card,) = service.approvals.pending()
    asked = service.activity.get(card.audit_id or "")
    service.resolve(card.id, action, by="Priya", note="ok")
    assert asked is not None
    assert sent.scores()["human_approval"] == (want, asked.trace_id)
    roots = [s for s in sent.spans() if s.parent is None]
    assert names(roots) == ["chat turn", "approval"]
    outputs = [(s.attributes or {})["langfuse.observation.output"] for s in roots]
    assert outputs == ["(waiting for Priya)", "All done."]
    assert len({(s.attributes or {})["session.id"] for s in roots}) == 1


def test_no_email_address_leaves(sent: Sent) -> None:
    calls: Calls = [
        ("get_customer_profile", {"customer_id": "C42"}),
        ("get_customer_profile", {"customer_id": ADDRESS}),  # an error that repeats it
        ("send_customer_email", {"to": ADDRESS, "subject": "Hi", "body": f"To {ADDRESS}"}),
        ("send_customer_email", {"to": "a.b+c@evil.co.uk", "subject": "Hi", "body": "x"}),
        ("issue_refund", {"order_id": "A1001", "amount": 1}),
    ]
    service = make_service(calls, final=f"Sent to {ADDRESS}.")
    service.chat(f"I am C42, write to {ADDRESS}")
    for card in service.approvals.pending():
        service.resolve(card.id, "deny", by="Priya", note=f"ask {ADDRESS}")
    blob = " ".join(s.to_json() for s in sent.spans()) + str(sent.scores()) + "".join(sent.bodies)
    assert "[email]" in blob
    assert ADDRESS not in blob
    assert "evil.co.uk" not in blob


def test_link_opens_the_trace(sent: Sent) -> None:
    client = TestClient(create_app(make_service()), follow_redirects=False)
    answer = client.get("/api/traces/abc123")
    assert answer.headers["location"] == "http://traces.test/project/p1/traces/abc123"


def test_nothing_happens_without_keys() -> None:
    cfg = replace(settings(), langfuse_public_key="", langfuse_secret_key="")
    assert langfuse.start(cfg) is False
    service = make_service([("get_order_status", {"order_id": "A1001"})])
    service.chat("Where is A1001?")
    assert service.activity.recent()[0].trace_id is None
    assert TestClient(create_app(service)).get("/api/traces/abc123").status_code == 404
