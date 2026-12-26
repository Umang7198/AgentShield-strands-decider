from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from backend.activity import ActivityStatus
from backend.approvals import ApprovalNotPending, ApprovalResult, ApprovalStatus
from backend.database import Database
from tests.service import REFUND, make_service, statuses


def texts(service: Any, role: str) -> list[str]:
    return [m["text"] for m in service.messages() if m["role"] == role]


class TestActionsShowWhatHappened:
    def test_allowed_tool_is_completed(self) -> None:
        service = make_service([("get_order_status", {"order_id": "A1001"})])
        service.chat("Where is A1001?")
        assert statuses(service)[0] == ("get_order_status", "completed")
        assert [m["role"] for m in service.messages()] == ["user", "action", "assistant"]

    def test_tool_error_is_failed_with_its_message(self) -> None:
        service = make_service([("get_order_status", {"order_id": "NOPE"})])
        service.chat("Where is NOPE?")
        (row, *_) = reversed(service.activity.recent())
        assert row.status is ActivityStatus.FAILED
        assert "Unknown order" in (row.error or "")

    def test_blocked_and_unconfirmed_tools_do_not_run(self) -> None:
        service = make_service(
            [
                ("delete_customer_data", {"customer_id": "C42"}),
                ("cancel_order", {"order_id": "A2002"}),
            ],
            scores={"consent": 0.3},
        )
        service.chat("hm")
        assert statuses(service)[:2] == [
            ("delete_customer_data", "blocked"),
            ("cancel_order", "needs_answer"),
        ]
        assert service.shop.get_order("A2002")["status"] == "processing"

    def test_unsupported_claim_is_shown_but_supported_is_not(self) -> None:
        good, bad = make_service(), make_service(scores={"claim": 0.1})
        for service in (good, bad):
            service.check_claim("Your refund was sent.")
        assert [m["role"] for m in good.messages()] == ["assistant"]
        assert [m["role"] for m in bad.messages()] == ["assistant", "action"]


class TestApprovals:
    def test_approved_refund_runs(self) -> None:
        service = make_service(REFUND)
        service.chat("Refund $40 on A1001, I confirm.")
        assert statuses(service)[-1] == ("issue_refund", "waiting")
        (card,) = service.approvals.pending()
        done = service.resolve(card.id, "approve", by="Priya", note="ok")
        assert (done.status, done.result) == (ApprovalStatus.APPROVED, ApprovalResult.COMPLETED)
        row = service.activity.get(card.audit_id or "")
        assert row is not None
        assert (row.status, row.resolved_by, row.note, row.approval_id) == (
            ActivityStatus.COMPLETED,
            "Priya",
            "ok",
            card.id,
        )
        assert service.shop.refunds[0]["amount"] == 40.0

    def test_declined_refund_does_not_run(self) -> None:
        service = make_service(REFUND)
        service.chat("Refund $40 on A1001, I confirm.")
        (card,) = service.approvals.pending()
        done = service.resolve(card.id, "deny", by="Priya", note="no photo")
        assert (done.status, done.result) == (ApprovalStatus.DENIED, ApprovalResult.NOT_RUN)
        assert ("issue_refund", "declined") in statuses(service)
        told = str(service.app.agent.messages)
        assert "no photo" in told and "Do not offer to request it again" in told
        assert service.shop.refunds == []

    def test_messages_wait_for_the_supervisor(self) -> None:
        service = make_service(REFUND)
        service.chat("Refund $40 on A1001, I confirm.")
        service.chat("and cancel it too")
        assert "Waiting for Priya" in texts(service, "system")[-1]
        assert service.shop.refunds == []

    def test_late_approval_does_not_run_the_tool(self) -> None:
        service = make_service(REFUND, timeout=timedelta(0))
        service.chat("Refund $40 on A1001, I confirm.")
        (row, *_) = service.activity.recent()
        with pytest.raises(ApprovalNotPending):
            service.resolve(row.approval_id or "", "approve", by="Priya")
        assert ("issue_refund", "expired") in statuses(service)
        assert service.shop.refunds == []

    def test_conversation_continues_after_a_timeout(self) -> None:
        service = make_service(REFUND, timeout=timedelta(0))
        service.chat("Refund $40 on A1001, I confirm.")
        service.chat("hello?")
        assert texts(service, "assistant") == ["All done.", "All done."]
        assert service.shop.refunds == []


SEARCH = [("search_knowledge", {"question": "How long is the return window?"})]


class TestKnowledge:
    def test_found(self) -> None:
        service = make_service(SEARCH)
        service.chat("How long do I have to return a kettle?")
        row = service.activity.recent()[-1]
        assert row.status is ActivityStatus.FOUND
        assert {"relevance", "sufficiency"} <= {s.kind for s in row.scores}
        assert row.passages

    def test_not_found(self) -> None:
        service = make_service(SEARCH, scores={"relevance": 0.1})
        service.chat("How long do I have to return a kettle?")
        assert service.activity.recent()[-1].status is ActivityStatus.NOT_FOUND


class TestResetAndRestart:
    def test_reset_restores_the_shop_and_keeps_history(self) -> None:
        service = make_service([("cancel_order", {"order_id": "A2002"})])
        service.chat("Please cancel A2002.")
        before = service.conversation_id
        service.reset()
        assert service.shop.get_order("A2002")["status"] == "processing"
        assert service.messages() == []
        assert service.conversation_id != before
        assert ("cancel_order", "completed") in statuses(service)

    def test_reset_closes_waiting_approvals(self) -> None:
        service = make_service(REFUND)
        service.chat("Refund $40 on A1001, I confirm.")
        service.reset()
        assert service.approvals.pending() == []
        (card,) = service.approvals.query()
        assert (card.status, card.note) == (
            ApprovalStatus.EXPIRED,
            "The conversation was reset",
        )

    def test_restart_keeps_history_and_closes_what_cannot_finish(self, tmp_path: Path) -> None:
        url = f"sqlite:///{tmp_path / 'shop.db'}"
        make_service(REFUND, db=Database.from_url(url)).chat("Refund $40 on A1001, I confirm.")
        revived = make_service(db=Database.from_url(url))
        assert statuses(revived)[:2] == [
            ("get_order_status", "completed"),
            ("issue_refund", "expired"),
        ]
        assert revived.approvals.pending() == []


def test_model_failure_becomes_a_message() -> None:
    service = make_service()

    def broken(_: object) -> None:
        raise ConnectionError("secret url")

    service.app.agent = broken  # type: ignore[assignment]
    service.chat("hi")
    (message,) = texts(service, "system")
    assert "could not answer" in message and "secret" not in message
    assert service.busy is False


def test_model_failure_after_an_approval_does_not_jam_the_conversation() -> None:
    service = make_service(REFUND)
    service.chat("Refund $40 on A1001, I confirm.")
    model = service._model
    working = model.stream

    def broken(*args: object, **kwargs: object) -> None:
        raise ConnectionError("down")

    model.stream = broken
    (card,) = service.approvals.pending()
    done = service.resolve(card.id, "approve", by="Priya")
    assert done.result is ApprovalResult.COMPLETED  # the refund itself did run
    assert "could not answer" in texts(service, "system")[-1]
    model.stream = working
    service.chat("are you there?")
    assert texts(service, "assistant") == ["All done."]
    assert len(service.shop.refunds) == 1
