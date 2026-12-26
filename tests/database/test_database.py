from pathlib import Path

from backend.activity import ActivityStatus
from backend.database import Database, describe_url, normalize_url
from tests.audit.test_record import _record
from tests.service import make_service


def test_normalize_and_describe_hide_password() -> None:
    url = "postgresql://agentshield:secret@127.0.0.1:5432/agentshield"
    assert normalize_url(url).startswith("postgresql+psycopg://")
    summary = describe_url(url)
    assert "secret" not in summary
    assert "agentshield" in summary


def test_seeds_dummy_orders(tmp_path: Path) -> None:
    db = Database.from_url(f"sqlite:///{tmp_path / 'shop.db'}")
    order = db.shop.get_order("A1001")
    assert order["status"] == "shipped"
    assert order["customer_id"] == "C42"
    assert db.shop.get_customer("C99")["email"] == "ann@example.com"


def test_reset_reseeds_but_keeps_audit_and_activity(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'shop.db'}"
    db = Database.from_url(url)
    service = make_service(db=db, scores={"claim": 0.1})
    db.shop.refund("A1001", 40)
    service.check_claim("Your refund has been processed.")
    service.reset()
    assert db.shop.get_order("A1001")["refunded_so_far"] == 0.0

    reopened = Database.from_url(url)
    assert len(reopened.audit.query()) == 1
    assert reopened.activity.recent()[0].status is ActivityStatus.UNSUPPORTED


def test_audit_sql_roundtrip_on_the_bundle(tmp_path: Path) -> None:
    db = Database.from_url(f"sqlite:///{tmp_path / 'shop.db'}")
    rec = _record({"order_id": "A1001"})
    db.audit.record(rec)
    assert db.audit.get(rec.id) == rec
