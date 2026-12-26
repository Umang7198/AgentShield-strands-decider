import pytest
from fastapi.testclient import TestClient

from backend.agent.service import ChatService
from backend.api import create_app
from tests.service import REFUND, make_service


@pytest.fixture
def waiting() -> ChatService:
    service = make_service(REFUND)
    service.chat("Refund $40 on A1001, I confirm.")
    return service


def test_list_answer_and_history(waiting: ChatService) -> None:
    client = TestClient(create_app(waiting))
    (card,) = client.get("/api/approvals?status=pending").json()
    done = client.post(f"/api/approvals/{card['id']}/deny", json={"approver": "bob", "note": "no"})
    assert done.status_code == 200
    assert (done.json()["status"], done.json()["resolved_by"]) == ("denied", "bob")
    again = client.post(f"/api/approvals/{card['id']}/approve", json={"approver": "bob"})
    assert again.status_code == 409
    assert waiting.shop.refunds == []
    assert client.get("/api/approvals?status=pending").json() == []
    assert len(client.get("/api/approvals?status=denied").json()) == 1


def test_bad_requests(waiting: ChatService) -> None:
    client = TestClient(create_app(waiting))
    assert client.post("/api/approvals/nope/approve", json={"approver": "b"}).status_code == 404
    assert client.post("/api/approvals/nope/explode", json={"approver": "b"}).status_code == 422
    assert client.get("/api/approvals?status=odd").status_code == 422


def test_every_approval_route_needs_the_token(waiting: ChatService) -> None:
    client = TestClient(create_app(waiting, approval_token="secret"))
    (card,) = waiting.approvals.pending()
    assert client.get("/api/approvals").status_code == 401
    for header in ({}, {"Authorization": "Bearer wrong"}):
        for path in (f"/api/approvals/{card.id}/approve", f"/demo/approve/{card.id}"):
            answer = client.post(path, json={"approver": "x"}, headers=header)
            assert answer.status_code in {401, 404, 405}
    assert waiting.shop.refunds == []
    ok = client.post(
        f"/api/approvals/{card.id}/approve",
        json={"approver": "Priya"},
        headers={"Authorization": "Bearer secret"},
    )
    assert ok.json()["result"] == "completed"
    assert waiting.shop.refunds[0]["amount"] == 40.0
