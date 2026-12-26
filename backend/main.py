"""Start the whole app: API, web UI and (if it is not already running) the Decider.

make run
poetry run python -m backend.main --fake-decider --port 8090
"""

from __future__ import annotations

import argparse
import socket
import threading
import time
import webbrowser
from typing import Any

import uvicorn

from backend.config import Settings, load_env, settings


def build_model(cfg: Settings) -> Any:
    """The LLM behind Maya: any OpenAI-compatible endpoint."""
    from strands.models.openai import OpenAIModel

    missing = cfg.missing_llm_keys()
    if missing:
        raise SystemExit(f"Missing in .env: {', '.join(missing)}")
    return OpenAIModel(
        client_args={
            "api_key": cfg.openai_api_key,
            "base_url": cfg.openai_base_url,
            "timeout": 60.0,
        },
        model_id=cfg.model_id,
        params={"max_tokens": 1024},
    )


def build_checker(cfg: Settings, *, fake: bool) -> Any:
    from backend.decider import DeciderChecker, FakeDeciderClient, HttpDeciderClient

    if fake:
        return DeciderChecker(FakeDeciderClient({"*": 0.95}))
    return DeciderChecker(HttpDeciderClient(cfg.decider_url, timeout_s=20.0))


def print_verdict(verdict: Any) -> None:
    d = verdict.decision
    print(
        f"  [guard] {d.outcome.value:17} {verdict.call.name:<24} "
        f"{d.source.value:8} {verdict.total_ms:6.0f}ms  {d.reason}",
        flush=True,
    )


def pick_port(wanted: int) -> int:
    """The wanted port, or the first free one from 8080. Never shares a port with another program."""

    def busy(port: int) -> bool:
        with socket.socket() as probe:
            probe.settimeout(0.5)
            return probe.connect_ex(("127.0.0.1", port)) == 0

    if wanted:
        if busy(wanted):
            raise SystemExit(
                f"Port {wanted} is in use. Choose another: APP_PORT in .env, or --port"
            )
        return wanted
    for port in range(8080, 8099):
        if not busy(port):
            return port
    raise SystemExit("Ports 8080-8098 are all in use. Set APP_PORT in .env")


def main() -> int:
    load_env()
    cfg = settings()
    parser = argparse.ArgumentParser(description="Run AgentShield: API and web UI in one process")
    parser.add_argument("--host", default=cfg.host, help="bind address (0.0.0.0 inside Docker)")
    parser.add_argument("--port", type=int, default=cfg.port)
    parser.add_argument(
        "--fake-decider",
        action="store_true",
        help="skip the Decider model; only fixed rules and risk levels protect the tools",
    )
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args()
    args.port = pick_port(args.port)

    from backend.agent.service import ChatService
    from backend.api import create_app
    from backend.approvals import ApprovalDesk
    from backend.database import Database, describe_url
    from backend.decider.server import ensure_running
    from backend.observability import langfuse
    from backend.rag import ChromaIndex, KnowledgeNotLoaded

    tracing = langfuse.start(cfg)  # before the agent is built
    langfuse.check_connection()
    fake = args.fake_decider or cfg.fake_decider
    model = build_model(cfg)
    try:
        index = ChromaIndex()
    except KnowledgeNotLoaded as exc:
        raise SystemExit(str(exc)) from exc
    if not fake:
        ensure_running(cfg)

    db = Database.from_url(cfg.database_url)
    desk = ApprovalDesk(db.approvals)
    service = ChatService(
        model,
        build_checker(cfg, fake=fake),
        approvals=desk,
        on_verdict=print_verdict,
        persist=db,
        index=index,
    )
    app = create_app(service, approval_token=cfg.approval_token, fake_decider=fake)

    url = f"http://127.0.0.1:{args.port}/"
    print(f"Database: {describe_url(cfg.database_url)}")
    print(f"Decider:  {'FAKE (evidence checks are off)' if fake else cfg.decider_url}")
    print(f"Tracing:  {f'Langfuse, {cfg.langfuse_base_url}' if tracing else 'off'}")
    print(f"Open:     {url}   (Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        threading.Thread(target=_open_soon, args=(url,), daemon=True).start()
    try:
        uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    finally:
        langfuse.stop()
    return 0


def _open_soon(url: str) -> None:
    time.sleep(0.8)
    webbrowser.open(url)


if __name__ == "__main__":
    raise SystemExit(main())
