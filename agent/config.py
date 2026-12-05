"""Paths, model id, and the xAI key.

The key is read from the environment or from ``agent/.env``.
A value already in the environment wins over the file.
Never log the key.
"""

from __future__ import annotations

import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent

# Verified on the demo key. OpenAI-style tool calling, fast.
DEFAULT_MODEL = "grok-4.7"
# Documented backup if grok-4.7 misbehaves. Not selected unless XAI_MODEL is set.
BACKUP_MODEL = "grok-4.20-0309-non-reasoning"
DEFAULT_BASE_URL = "https://api.x.ai/v1"
DEFAULT_PORT = 8787
ENV_FILE = PACKAGE_DIR / ".env"

_env_loaded = False


def load_env_file(path: Path | None = None) -> None:
    """Load KEY=VALUE lines. Existing environment variables are left alone."""
    global _env_loaded
    if path is None:
        if _env_loaded:
            return
        _env_loaded = True
        file = ENV_FILE
    else:
        file = path
    if not file.is_file():
        return
    for raw in file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def api_key() -> str | None:
    load_env_file()
    value = os.environ.get("XAI_API_KEY", "").strip()
    return value or None


def model_name() -> str:
    load_env_file()
    value = os.environ.get("XAI_MODEL", "").strip()
    return value or DEFAULT_MODEL


def base_url() -> str:
    load_env_file()
    value = os.environ.get("XAI_BASE_URL", "").strip().rstrip("/")
    return value or DEFAULT_BASE_URL


def port() -> int:
    load_env_file()
    raw = os.environ.get("RELANCE_AGENT_PORT", "").strip()
    if not raw:
        return DEFAULT_PORT
    try:
        parsed = int(raw)
    except ValueError:
        return DEFAULT_PORT
    if parsed <= 0:
        return DEFAULT_PORT
    return parsed


def live_mode_available() -> bool:
    return api_key() is not None
