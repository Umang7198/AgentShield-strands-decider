"""Hearth & Cable, the demo shop: customers, orders, refunds and emails."""

from backend.shop.catalogue import (
    AGENT_NAME,
    STORE_NAME,
    SUPERVISOR_NAME,
    company,
)
from backend.shop.memory_store import (
    Customer,
    MemoryShopStore,
    Order,
    ShopError,
    ShopStore,
    Ticket,
)
from backend.shop.sql_store import SqlShopStore

__all__ = [
    "AGENT_NAME",
    "STORE_NAME",
    "SUPERVISOR_NAME",
    "Customer",
    "MemoryShopStore",
    "Order",
    "ShopError",
    "ShopStore",
    "SqlShopStore",
    "Ticket",
    "company",
]
