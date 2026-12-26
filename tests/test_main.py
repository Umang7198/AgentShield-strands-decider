import socket
import subprocess
import sys

import pytest

from backend.config import ROOT
from backend.main import pick_port


def test_app_help() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "backend.main", "--help"],
        check=False,
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "web ui" in result.stdout.lower()
    assert "--fake-decider" in result.stdout
    assert "--host" in result.stdout


def test_a_port_in_use_is_refused_or_skipped() -> None:
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        taken = other.getsockname()[1]
        with pytest.raises(SystemExit, match="in use"):
            pick_port(taken)
    assert 8080 <= pick_port(0) < 8099
