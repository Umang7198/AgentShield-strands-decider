"""Find a running Decider model server, or start one alongside the app."""

from __future__ import annotations

import atexit
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

from backend.config import ROOT, Settings

START_TIMEOUT_S = 180.0

_process: subprocess.Popen[bytes] | None = None


def is_ready(url: str, timeout_s: float = 2.0) -> bool:
    try:
        return httpx.get(f"{url}/health", timeout=timeout_s).status_code == 200
    except httpx.HTTPError:
        return False


def ensure_running(cfg: Settings) -> None:
    """Use the Decider at ``cfg.decider_url``, or start one and stop it when the app exits."""
    global _process
    url = cfg.decider_url
    if is_ready(url):
        print(f"Decider already running at {url}", flush=True)
        return
    binary = _binary()
    if binary is None:
        raise SystemExit(
            "The Decider is not installed. Run `make setup`, or start with --fake-decider."
        )
    port = urlparse(url).port or 80
    print(f"Starting the Decider on :{port}. The first load can take a minute...", flush=True)
    _process = subprocess.Popen(
        [binary, "serve", cfg.decider_model, "--device", cfg.decider_device, "--port", str(port)],
        cwd=ROOT,
        start_new_session=True,
    )
    atexit.register(_stop)
    deadline = time.monotonic() + START_TIMEOUT_S
    while time.monotonic() < deadline:
        if _process.poll() is not None:
            raise SystemExit(f"Decider exited early with code {_process.returncode}")
        if is_ready(url, timeout_s=1.0):
            print(f"Decider ready at {url}", flush=True)
            return
        time.sleep(1.0)
    _stop()
    raise SystemExit(f"Decider did not become ready at {url} within {START_TIMEOUT_S:.0f}s")


def _binary() -> str | None:
    beside_python = Path(sys.executable).parent / "strands-decider"
    return str(beside_python) if beside_python.exists() else shutil.which("strands-decider")


def _stop() -> None:
    global _process
    proc, _process = _process, None
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()
