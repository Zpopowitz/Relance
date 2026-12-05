"""Keep unit tests off the network and off any real key."""

import pytest


@pytest.fixture(autouse=True)
def _offline_env(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setattr("agent.config._env_loaded", False)
    monkeypatch.setattr(
        "agent.config.ENV_FILE",
        __import__("pathlib").Path("/nonexistent/relance-agent.env"),
    )
