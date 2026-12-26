"""Every file path and environment setting in one place.

Settings are read from the environment when :func:`settings` is called. ``load_env`` copies
``.env`` into the environment first; values that are already set win.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]

# Edited by people
POLICY_PATH = ROOT / "config" / "policy.yaml"
THRESHOLDS_PATH = ROOT / "config" / "thresholds.yaml"
KNOWLEDGE_DIR = ROOT / "data" / "knowledge"
SHOP_DATA_DIR = ROOT / "data" / "shop"

# Generated
STATE_DIR = ROOT / ".data"
FRONTEND_DIST = ROOT / "frontend" / "dist"
CHROMA_DIR = STATE_DIR / "chroma"

DEFAULT_DECIDER_MODEL = "StrandsAgents/strands-decider-2B-qwen3.5-v1-2610"


@dataclass(frozen=True)
class Settings:
    # Host LLM (Maya)
    openai_api_key: str
    openai_base_url: str
    model_id: str
    # Decider
    decider_url: str
    decider_model: str
    decider_device: str
    fake_decider: bool
    # App
    host: str
    port: int  # 0 = first free port from 8080
    database_url: str
    approval_token: str
    # Tracing (off without keys)
    langfuse_public_key: str
    langfuse_secret_key: str
    langfuse_base_url: str

    def missing_llm_keys(self) -> list[str]:
        wanted = {
            "OPENAI_API_KEY": self.openai_api_key,
            "OPENAI_BASE_URL": self.openai_base_url,
            "MODEL_ID": self.model_id,
        }
        return [name for name, value in wanted.items() if not value]


def load_env() -> None:
    load_dotenv(ROOT / ".env")


def settings() -> Settings:
    return Settings(
        openai_api_key=_text("OPENAI_API_KEY"),
        openai_base_url=_text("OPENAI_BASE_URL"),
        model_id=_text("MODEL_ID"),
        decider_url=_text("DECIDER_URL", "http://127.0.0.1:8099").rstrip("/"),
        decider_model=_text("DECIDER_MODEL", DEFAULT_DECIDER_MODEL),
        decider_device=_text("DECIDER_DEVICE", "mlx"),
        fake_decider=flag("FAKE_DECIDER") is True,
        host=_text("APP_HOST", "127.0.0.1"),
        port=int(_text("APP_PORT", "0")),
        database_url=_text("DATABASE_URL", f"sqlite:///{STATE_DIR / 'agentshield.db'}"),
        approval_token=_text("APPROVAL_TOKEN"),
        langfuse_public_key=_text("LANGFUSE_PUBLIC_KEY"),
        langfuse_secret_key=_text("LANGFUSE_SECRET_KEY"),
        langfuse_base_url=_text("LANGFUSE_BASE_URL", "https://cloud.langfuse.com").rstrip("/"),
    )


def flag(name: str) -> bool | None:
    """True / False when the variable is clearly set, otherwise None."""
    raw = _text(name).lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    return None


def _text(name: str, default: str = "") -> str:
    return os.environ.get(name, "").strip() or default
