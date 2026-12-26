from __future__ import annotations

from datetime import datetime
from threading import Lock
from typing import Any, Protocol

from sqlalchemy import DateTime, String, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.types import JSON

from backend.activity.models import Activity


class ActivityStore(Protocol):
    def put(self, row: Activity) -> None: ...
    def get(self, activity_id: str) -> Activity | None: ...
    def recent(self, *, conversation_id: str | None = None, limit: int = 200) -> list[Activity]:
        """Newest first."""
        ...


class MemoryActivityStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self._rows: dict[str, Activity] = {}

    def put(self, row: Activity) -> None:
        with self._lock:
            self._rows[row.id] = row

    def get(self, activity_id: str) -> Activity | None:
        with self._lock:
            return self._rows.get(activity_id)

    def recent(self, *, conversation_id: str | None = None, limit: int = 200) -> list[Activity]:
        with self._lock:
            rows = list(self._rows.values())
        rows.reverse()
        return [r for r in rows if conversation_id in (None, r.conversation_id)][:limit]


class _Base(DeclarativeBase):
    pass


class _ActivityRow(_Base):
    __tablename__ = "activity"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    conversation_id: Mapped[str] = mapped_column(String(64), index=True)
    body: Mapped[dict[str, Any]] = mapped_column(JSON)


class SqlActivityStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        _Base.metadata.create_all(engine)

    def put(self, row: Activity) -> None:
        with Session(self._engine) as session:
            session.merge(
                _ActivityRow(
                    id=row.id,
                    at=row.at,
                    conversation_id=row.conversation_id,
                    body=row.model_dump(mode="json"),
                )
            )
            session.commit()

    def get(self, activity_id: str) -> Activity | None:
        with Session(self._engine) as session:
            row = session.get(_ActivityRow, activity_id)
            return Activity.model_validate(row.body) if row else None

    def recent(self, *, conversation_id: str | None = None, limit: int = 200) -> list[Activity]:
        stmt = select(_ActivityRow).order_by(_ActivityRow.at.desc()).limit(limit)
        if conversation_id is not None:
            stmt = stmt.where(_ActivityRow.conversation_id == conversation_id)
        with Session(self._engine) as session:
            return [Activity.model_validate(row.body) for row in session.scalars(stmt)]
