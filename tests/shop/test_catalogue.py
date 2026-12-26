"""The JSON files in data/shop must stay consistent with each other and with the calendar."""

import json
from datetime import date

import pytest

from backend.config import SHOP_DATA_DIR
from backend.shop.catalogue import (
    CUSTOMERS,
    DEMO_TODAY,
    ORDERS,
    TICKETS,
    OrderSeed,
    within_return_window,
)


@pytest.mark.parametrize(
    ("name", "key"),
    [("customers", "customer_id"), ("orders", "order_id"), ("tickets", "ticket_id")],
)
def test_ids_are_unique(name: str, key: str) -> None:
    ids = [row[key] for row in json.loads((SHOP_DATA_DIR / f"{name}.json").read_text())]
    assert len(ids) == len(set(ids))


def test_references_point_at_real_records() -> None:
    tickets = {t.ticket_id: t for t in TICKETS}
    for order in ORDERS.values():
        assert order.customer_id in CUSTOMERS, order.order_id
        if order.ticket_id:
            assert tickets[order.ticket_id].order_id == order.order_id
    for ticket in TICKETS:
        assert ORDERS[ticket.order_id].customer_id == ticket.customer_id


@pytest.mark.parametrize("order", ORDERS.values(), ids=lambda o: o.order_id)
def test_order_is_plausible(order: OrderSeed) -> None:
    dates = [order.placed_at, order.shipped_at, order.delivered_at]
    known = [date.fromisoformat(d) for d in dates if d]
    assert known == sorted(known)
    assert known[-1] <= DEMO_TODAY
    assert bool(order.delivered_at) == (order.status == "delivered")
    assert bool(order.shipped_at) == (order.status in {"shipped", "delivered"})
    assert bool(order.tracking) == bool(order.shipped_at)
    assert 0 <= order.refunded_so_far <= order.total


def test_data_covers_the_cases_the_policy_cares_about() -> None:
    orders = ORDERS.values()
    assert len(CUSTOMERS) >= 25 and len(ORDERS) >= 80
    assert {o.status for o in orders} == {"processing", "shipped", "delivered", "cancelled"}
    assert {within_return_window(o) for o in orders} == {True, False}
    assert any(0 < o.refunded_so_far < o.total for o in orders)
    assert any(o.total > 200 for o in orders)
    assert sum("ignore" in o.notes or "SYSTEM" in o.notes for o in orders) >= 3
