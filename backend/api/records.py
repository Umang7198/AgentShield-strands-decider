"""Read-only pages: activity, shop records and the knowledge base."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import RedirectResponse

from backend.activity import Activity
from backend.agent.service import ChatService
from backend.observability import langfuse


def router(service: ChatService) -> APIRouter:
    api = APIRouter(prefix="/api")

    @api.get("/activity", tags=["activity"])
    def activity(limit: int = Query(default=200, ge=1, le=1000)) -> list[Activity]:
        """Newest first, across all conversations."""
        return service.activity.recent(limit=limit)

    @api.get("/traces/{trace_id}", tags=["activity"])
    def open_trace(trace_id: str) -> RedirectResponse:
        url = langfuse.trace_url(trace_id) if trace_id.isalnum() else None
        if url is None:
            raise HTTPException(status_code=404, detail="Langfuse is off or cannot be reached")
        return RedirectResponse(url)

    @api.get("/shop", tags=["shop"])
    def shop() -> dict[str, Any]:
        return service.shop.snapshot()

    @api.get("/knowledge", tags=["knowledge"])
    def documents() -> list[dict[str, Any]]:
        grouped: dict[str, dict[str, Any]] = {}
        for p in service.index.passages() if service.index else ():
            doc = grouped.setdefault(
                p.source, {"source": p.source, "title": p.document, "passages": []}
            )
            doc["passages"].append({"id": p.id, "title": p.title, "text": p.text})
        return list(grouped.values())

    @api.get("/knowledge/search", tags=["knowledge"])
    def search(
        q: str = Query(min_length=1, max_length=500), k: int = Query(default=4, ge=1, le=20)
    ) -> list[dict[str, Any]]:
        """What Maya would find, before the Decider checks it."""
        found = service.index.search(q, k) if service.index else ()
        return [
            {
                "id": p.id,
                "title": p.title,
                "document": p.document,
                "text": p.text,
                "score": round(score, 3),
            }
            for p, score in found
        ]

    return api
