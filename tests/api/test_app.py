from pathlib import Path

from fastapi.testclient import TestClient

from backend.api import create_app
from tests.service import REFUND, make_service


def test_chat_pauses_for_approval_and_resets() -> None:
    client = TestClient(create_app(make_service(REFUND), fake_decider=True))
    start = client.get("/api/chat").json()
    assert (start["shop"]["supervisor"], start["fake_decider"]) == ("Priya", True)
    paused = client.post("/api/chat", json={"text": "Refund $40 on A1001, I confirm."}).json()
    assert (paused["waiting"], paused["pending_approvals"], paused["busy"]) == (True, 1, False)
    assert paused["messages"][-1]["activity"]["status"] == "waiting"
    reset = client.post("/api/chat/reset").json()
    assert (reset["messages"], reset["waiting"]) == ([], False)
    assert client.get("/api/activity").json()[0]["status"] == "expired"


def test_empty_message_is_refused() -> None:
    client = TestClient(create_app(make_service()))
    assert client.post("/api/chat", json={"text": "   "}).status_code == 422


def test_records() -> None:
    client = TestClient(create_app(make_service()))
    assert len(client.get("/api/chat/examples").json()) == 11
    assert len(client.get("/api/shop").json()["orders"]) == 80
    documents = client.get("/api/knowledge").json()
    assert {"returns.md", "shipping.md"} <= {d["source"] for d in documents}
    found = client.get("/api/knowledge/search?q=return window 14 days&k=3").json()
    assert len(found) == 3 and found[0]["score"] >= found[-1]["score"]


def test_frontend_pages(tmp_path: Path) -> None:
    missing = TestClient(create_app(make_service(), frontend=tmp_path))
    assert missing.get("/").status_code == 503
    assert "make build" in missing.get("/").json()["detail"]

    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<title>ui</title>")
    client = TestClient(create_app(make_service(), frontend=tmp_path))
    assert client.get("/approvals").text == "<title>ui</title>"
    assert client.get("/api/typo").status_code == 404
    assert client.get("/health").json() == {"status": "ok"}
