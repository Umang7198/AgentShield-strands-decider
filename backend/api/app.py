"""The HTTP API."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query

from backend.approvals.desk import ApprovalDesk
from backend.approvals.errors import ApprovalError, ApprovalNotFound, ApprovalNotPending
from backend.approvals.models import Approval, ApprovalStatus, ResolveRequest
from backend.config import settings


def create_app(
    desk: ApprovalDesk,
    *,
    token: str | None = None,
    runtime: Any | None = None,
) -> FastAPI:
    """``token`` is the shared secret. If omitted, ``APPROVAL_TOKEN`` is read; if still empty,
    the API is open (dev) but every decision still records an approver id.

    Pass a :class:`~backend.agent.service.ChatService` to serve the Hearth & Cable
    desk at ``/`` and ``/review``.
    """
    expected = token if token is not None else settings().approval_token
    app = FastAPI(title="AgentShield", version="0.1.0")

    def auth(authorization: str | None = Header(default=None)) -> None:
        if not expected:
            return
        if authorization != f"Bearer {expected}":
            raise HTTPException(status_code=401, detail="invalid approval token")

    def parse_status(value: str | None) -> ApprovalStatus | None:
        if value is None:
            return None
        try:
            return ApprovalStatus(value)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"unknown status {value!r}") from exc

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/approvals", response_model=list[Approval], dependencies=[Depends(auth)])
    def list_approvals(
        status: str | None = Query(default="pending"),
        session_id: str | None = None,
    ) -> list[Approval]:
        return desk.query(status=parse_status(status), session_id=session_id)

    @app.get("/approvals/{approval_id}", response_model=Approval, dependencies=[Depends(auth)])
    def get_approval(approval_id: str) -> Approval:
        try:
            return desk.get(approval_id)
        except ApprovalNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/approvals/{approval_id}/approve", dependencies=[Depends(auth)])
    def approve(approval_id: str, body: ResolveRequest) -> dict[str, Any]:
        return _resolve(desk.approve, approval_id, body)

    @app.post("/approvals/{approval_id}/deny", dependencies=[Depends(auth)])
    def deny(approval_id: str, body: ResolveRequest) -> dict[str, Any]:
        return _resolve(desk.deny, approval_id, body)

    if runtime is not None:
        from backend.api.desk import mount_demo

        mount_demo(app, runtime)

    return app


def _resolve(fn: Any, approval_id: str, body: ResolveRequest) -> dict[str, Any]:
    try:
        rec, _result = fn(approval_id, by=body.approver, note=body.note)
    except ApprovalNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ApprovalNotPending as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ApprovalError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    dumped: dict[str, Any] = rec.model_dump(mode="json")
    return dumped
