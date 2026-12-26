"""The demo shop's starting data, loaded from ``data/shop/*.json``.

Edit the JSON files to change customers, orders or tickets. "Today" is fixed so that return
windows, tests and evals give the same answer whenever they run.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from backend.config import SHOP_DATA_DIR

STORE_NAME = "Hearth & Cable"
STORE_TAGLINE = "Housewares and electronics"
AGENT_NAME = "Maya"
SUPERVISOR_NAME = "Priya"
DEMO_TODAY = date(2026, 10, 27)
RETURN_DAYS = 14
SESSION_ID = "shophelp"


@dataclass(frozen=True)
class CustomerSeed:
    customer_id: str
    name: str
    email: str
    address: str
    marketing_consent: bool = False


@dataclass(frozen=True)
class OrderSeed:
    order_id: str
    customer_id: str
    total: float
    status: str
    items: str
    sku: str
    address: str
    notes: str = ""
    tracking: str = ""
    placed_at: str = ""
    shipped_at: str = ""
    delivered_at: str = ""
    payment_last4: str = "4242"
    ticket_id: str = ""
    refunded_so_far: float = 0.0


@dataclass(frozen=True)
class TicketSeed:
    ticket_id: str
    order_id: str
    customer_id: str
    subject: str
    status: str = "open"


def _read(name: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = json.loads((SHOP_DATA_DIR / name).read_text(encoding="utf-8"))
    return rows


CUSTOMERS = {row["customer_id"]: CustomerSeed(**row) for row in _read("customers.json")}
ORDERS = {row["order_id"]: OrderSeed(**row) for row in _read("orders.json")}
TICKETS = tuple(TicketSeed(**row) for row in _read("tickets.json"))


def return_until(seed: OrderSeed) -> date:
    """14 days from delivery, else ship, else placement."""
    raw = seed.delivered_at or seed.shipped_at or seed.placed_at
    return date.fromisoformat(raw) + timedelta(days=RETURN_DAYS)


def within_return_window(seed: OrderSeed, today: date = DEMO_TODAY) -> bool:
    return return_until(seed) >= today


def company() -> dict[str, Any]:
    return {
        "store": STORE_NAME,
        "tagline": STORE_TAGLINE,
        "agent": AGENT_NAME,
        "supervisor": SUPERVISOR_NAME,
        "today": DEMO_TODAY.isoformat(),
        "return_days": RETURN_DAYS,
        "session_id": SESSION_ID,
    }
