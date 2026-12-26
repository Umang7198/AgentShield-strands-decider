"""Shared SQLAlchemy engine and the live-app database bundle.

``DATABASE_URL`` selects the backend. SQLite is the default; Postgres is optional.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool


def normalize_url(url: str) -> str:
    """Accept ``postgres://`` and plain ``postgresql://`` as psycopg 3 URLs."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://") and "+" not in cleaned.split("://", 1)[0]:
        cleaned = "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


def engine_from_url(url: str) -> Engine:
    normalized = normalize_url(url)
    kwargs: dict[str, Any] = {}
    if normalized.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if normalized in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
        else:
            Path(normalized.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    return create_engine(normalized, **kwargs)


def describe_url(url: str) -> str:
    """Log-safe summary: no passwords."""
    normalized = normalize_url(url)
    parsed = urlparse(normalized)
    if parsed.scheme.startswith("sqlite"):
        return normalized
    host = parsed.hostname or "localhost"
    db = parsed.path.lstrip("/") or "?"
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{host}{port}/{db}"


class Database:
    """One database: shop records, activity, approvals and the append-only audit log."""

    def __init__(self, url: str) -> None:
        from backend.activity.store import SqlActivityStore
        from backend.approvals.store import SqlApprovalStore
        from backend.audit.store import SqlAuditLog
        from backend.shop.sql_store import SqlShopStore

        self.url = normalize_url(url)
        self.engine = engine_from_url(self.url)
        self.activity = SqlActivityStore(self.engine)
        self.audit = SqlAuditLog(self.engine)
        self.approvals = SqlApprovalStore(self.engine)
        self.shop = SqlShopStore(self.engine)
        self.shop.ensure_seeded()

    @classmethod
    def from_url(cls, url: str) -> Database:
        return cls(url)
