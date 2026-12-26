import subprocess
import sys

from backend.config import ROOT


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
