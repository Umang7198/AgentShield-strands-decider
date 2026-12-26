from __future__ import annotations

import secrets
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException

from backend.agent.service import ChatService
from backend.approvals import (
    Approval,
    ApprovalNotFound,
    ApprovalNotPending,
    ApprovalStatus,
    ResolveRequest,
)


def router(service: ChatService, token: str) -> APIRouter:
    """The only way to answer an approval. Every route checks the token when one is set."""

    def check_token(authorization: str = Header(default="")) -> None:
        if token and not secrets.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
            raise HTTPException(status_code=401, detail="Wrong or missing approval token")

    api = APIRouter(
        prefix="/api/approvals", tags=["approvals"], dependencies=[Depends(check_token)]
    )

    @api.get("")
    def list_approvals(status: ApprovalStatus | None = None, limit: int = 200) -> list[Approval]:
        return service.approvals.query(status=status, limit=limit)

    @api.post("/{approval_id}/{action}")
    def answer(
        approval_id: str, action: Literal["approve", "deny"], body: ResolveRequest
    ) -> Approval:
        try:
            return service.resolve(approval_id, action, by=body.approver, note=body.note)
        except ApprovalNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ApprovalNotPending as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    return api
