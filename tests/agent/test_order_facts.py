"""Rules must check the order named in the call, not the one looked up last."""

from backend.guard import Outcome
from tests.service import Calls, make_service


def last_decision(*calls: tuple[str, dict[str, object]]) -> tuple[Outcome, str | None]:
    service = make_service(list(calls))
    service.chat("go")
    row = next(r for r in service.activity.recent() if r.tool == calls[-1][0])
    return row.outcome, row.rule_id


def look(order_id: str) -> tuple[str, dict[str, object]]:
    return "get_order_status", {"order_id": order_id}


def test_old_order_stays_blocked_after_looking_up_a_newer_one() -> None:
    refund = ("issue_refund", {"order_id": "A3003", "amount": 10})
    blocked = (Outcome.BLOCK, "refund-outside-return-window")
    assert last_decision(look("A3003"), refund) == blocked
    assert last_decision(look("A3003"), look("A1001"), refund) == blocked


def test_delivered_order_cannot_be_cancelled_after_looking_up_another() -> None:
    cancel = ("cancel_order", {"order_id": "A3003"})
    blocked = (Outcome.BLOCK, "no-cancel-if-closed")
    assert last_decision(look("A3003"), look("A2002"), cancel) == blocked
    assert last_decision(cancel) == blocked


def test_one_orders_balance_does_not_unlock_another() -> None:
    refund = ("issue_refund", {"order_id": "A1001", "amount": 10})
    assert last_decision(look("A2002"), refund) == (Outcome.BLOCK, "refund-exceeds-order-total")


def test_shipped_address_needs_approval_even_without_a_lookup() -> None:
    for order_id in ("A1001", " A1001 "):
        change = ("update_shipping_address", {"order_id": order_id, "address": "9 High St"})
        assert last_decision(change) == (
            Outcome.REQUIRE_APPROVAL,
            "shipped-address-needs-approval",
        )


def test_reused_tool_call_id_does_not_reuse_an_approval() -> None:
    """Some providers number calls from 1 every turn."""
    calls: Calls = [
        ("get_order_status", {"order_id": "A1001"}),
        ("issue_refund", {"order_id": "A1001", "amount": 10}),
    ]
    service = make_service(calls)
    service.chat("refund 10")
    service.resolve(service.approvals.pending()[0].id, "approve", by="Priya")
    model = service._model
    model._index = 1  # the next refund gets the same id and the same arguments
    service.chat("again")
    assert len(service.approvals.pending()) == 1
    assert len(service.shop.refunds) == 1
