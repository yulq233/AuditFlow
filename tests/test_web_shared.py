from __future__ import annotations

import subprocess
import sys

from app.web import shared


def test_init_session_state_uses_configured_api_key_from_env(monkeypatch):
    class FakeSessionState(dict):
        def __getattr__(self, name):
            return self[name]

        def __setattr__(self, name, value):
            self[name] = value

    session_state = FakeSessionState()
    monkeypatch.setattr(shared.st, "session_state", session_state)
    monkeypatch.setenv("API_KEY", "configured-api-key")

    shared.init_session_state()

    assert session_state.api_key == "configured-api-key"


def test_shared_imports_from_streamlit_working_directory():
    result = subprocess.run(
        [sys.executable, "-c", "import shared; print(shared.API_PREFIX)"],
        cwd="app/web",
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "/api/v1" in result.stdout
