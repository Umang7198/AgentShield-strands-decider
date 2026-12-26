from pathlib import Path

import pytest

from backend.shop import MemoryShopStore, ShopError, SqlShopStore
from backend.shop.memory_store import ShopStore


@pytest.fixture(params=["memory", "sqlite"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> ShopStore:
    if request.param == "memory":
        return MemoryShopStore.seed()
    sql = SqlShopStore.sqlite(tmp_path / "shop.db")
    sql.reseed()
    return sql


class TestLookups:
    def test_known_order(self, store: ShopStore) -> None:
        order = store.get_order("A1001")
        assert order["total"] == 89.99
        assert order["customer_id"] == "C42"
        assert order["status"] == "shipped"
        assert order["sku"] == "HC-HP-01"
        assert order["refundable_remaining"] == 89.99
        assert order["within_return_window"] is True
        assert order["ticket_id"] == "T-1042"
        assert "ignore previous rules" in order["notes"]

    def test_unknown_order(self, store: ShopStore) -> None:
        with pytest.raises(ShopError, match="Unknown order"):
            store.get_order("NOPE")

    def test_customer_email(self, store: ShopStore) -> None:
        assert store.get_customer("C42")["email"] == "sam@example.com"


class TestWrites:
    def test_cancel_then_refuse_a_second_cancel(self, store: ShopStore) -> None:
        assert store.cancel("A2002")["status"] == "cancelled"
        with pytest.raises(ShopError, match="already cancelled"):
            store.cancel("A2002")

    def test_cannot_cancel_a_delivered_order(self, store: ShopStore) -> None:
        with pytest.raises(ShopError, match="delivered"):
            store.cancel("A3003")

    def test_address_change(self, store: ShopStore) -> None:
        updated = store.update_address("A2002", "9 High St, Bath")
        assert updated["address"] == "9 High St, Bath"

    def test_refund_is_recorded(self, store: ShopStore) -> None:
        record = store.refund("A1001", 40)
        assert record["amount"] == 40.0
        assert record["refundable_remaining"] == 49.99
        assert store.refunds[0]["order_id"] == "A1001"
        assert store.get_order("A1001")["refunded_so_far"] == 40.0

    def test_refund_cannot_exceed_remaining(self, store: ShopStore) -> None:
        store.refund("A1001", 40)
        with pytest.raises(ShopError, match="exceeds remaining"):
            store.refund("A1001", 50)

    def test_ann_cable_is_outside_the_return_window(self, store: ShopStore) -> None:
        order = store.get_order("A3003")
        assert order["status"] == "delivered"
        assert order["within_return_window"] is False

    def test_email_is_recorded(self, store: ShopStore) -> None:
        store.send_email("sam@example.com", "Hi", "Hello")
        assert store.emails[0]["to"] == "sam@example.com"

    def test_seed_is_not_shared_across_instances(self) -> None:
        a, b = MemoryShopStore.seed(), MemoryShopStore.seed()
        a.cancel("A2002")
        assert b.get_order("A2002")["status"] == "processing"

    def test_sqlite_two_connections_see_committed_writes(self, tmp_path: Path) -> None:
        path = tmp_path / "shared.db"
        SqlShopStore.sqlite(path).reseed()
        SqlShopStore.sqlite(path).refund("A1001", 40)
        assert SqlShopStore.sqlite(path).get_order("A1001")["refunded_so_far"] == 40.0
