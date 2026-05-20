from __future__ import annotations

import os
from pathlib import Path

import streamlit as st

API_PREFIX = "/api/v1"
DEFAULT_API_KEY = "dev-api-key-change-in-production"


def _configured_api_key() -> str:
    api_key = os.getenv("API_KEY")
    if api_key:
        return api_key

    env_path = Path(__file__).resolve().parents[2] / ".env"
    if not env_path.exists():
        return DEFAULT_API_KEY

    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("API_KEY="):
            return line.split("=", 1)[1].strip().strip("\"'")

    return DEFAULT_API_KEY


def init_session_state() -> None:
    if "api_key" not in st.session_state:
        st.session_state.api_key = _configured_api_key()
    if "backend_url" not in st.session_state:
        st.session_state.backend_url = "http://127.0.0.1:8001"


def api_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {st.session_state.api_key}",
        "Content-Type": "application/json",
    }


def api_url(path: str) -> str:
    return f"{st.session_state.backend_url}{API_PREFIX}{path}"


def beijing_time(utc_str: str | None) -> str:
    """Convert UTC ISO string to Beijing time YYYY-MM-DD HH:mm:ss."""
    if not utc_str:
        return ""
    try:
        from datetime import datetime, timedelta

        dt_str = utc_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(dt_str)
        bj = dt + timedelta(hours=8)
        return bj.strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, AttributeError):
        return utc_str[:16]
