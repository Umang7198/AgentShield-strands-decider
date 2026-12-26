"""Puts the routes together and serves the built frontend.

/api/chat        talk to Maya, reset, example prompts
/api/approvals   the supervisor's queue and history (needs APPROVAL_TOKEN if it is set)
/api/activity    every guarded action and what became of it
/api/shop        orders, customers, refunds, emails
/api/knowledge   loaded documents and search
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend import __version__
from backend.agent.service import ChatService
from backend.api import approvals, chat, records
from backend.config import FRONTEND_DIST


def create_app(
    service: ChatService,
    *,
    approval_token: str = "",
    fake_decider: bool = False,
    frontend: Path = FRONTEND_DIST,
) -> FastAPI:
    app = FastAPI(title="AgentShield", version=__version__)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(chat.router(service, fake_decider=fake_decider))
    app.include_router(approvals.router(service, approval_token))
    app.include_router(records.router(service))

    @app.get("/api/{path:path}", include_in_schema=False)
    def unknown_api(path: str) -> None:
        raise HTTPException(status_code=404, detail=f"no such API route: /api/{path}")

    _serve_frontend(app, frontend)
    return app


def _serve_frontend(app: FastAPI, folder: Path) -> None:
    index = folder / "index.html"
    if (folder / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=folder / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str) -> FileResponse:
        """Every page is the same file; the browser picks the page from the address."""
        if not index.is_file():
            raise HTTPException(status_code=503, detail="The UI is not built. Run: make build")
        return FileResponse(index)
