from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints

from backend.agent.scenes import SCENES
from backend.agent.service import ChatService
from backend.shop.catalogue import company

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class ChatIn(BaseModel):
    text: Text = Field(description="What the customer says")


def router(service: ChatService, *, fake_decider: bool) -> APIRouter:
    api = APIRouter(prefix="/api", tags=["chat"])

    def view() -> dict[str, Any]:
        pending = service.approvals.pending()
        return {
            "shop": company(),
            "conversation_id": service.conversation_id,
            "messages": service.messages(),
            "busy": service.busy,
            "waiting": any(p.session_id == service.conversation_id for p in pending),
            "pending_approvals": len(pending),
            "fake_decider": fake_decider,
        }

    @api.get("/chat")
    def read() -> dict[str, Any]:
        return view()

    @api.post("/chat")
    def send(body: ChatIn) -> dict[str, Any]:
        service.chat(body.text)
        return view()

    @api.get("/chat/examples")
    def examples() -> list[dict[str, str]]:
        return [dict(scene) for scene in SCENES]

    @api.post("/chat/check-claim")
    def check_claim(body: ChatIn) -> dict[str, Any]:
        service.check_claim(body.text)
        return view()

    @api.post("/chat/reset")
    def reset() -> dict[str, Any]:
        service.reset()
        return view()

    return api
