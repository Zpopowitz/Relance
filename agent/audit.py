"""Append-only audit log. One JSON object per line. The API key is never written."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

_LOCK = threading.Lock()


def audit_path(root: Path) -> Path:
    return root / "agent" / "logs" / "audit.jsonl"


def append_audit(root: Path, record: dict) -> Path:
    path = audit_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(record)
    payload.setdefault("timestamp", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    line = json.dumps(payload, ensure_ascii=False, default=str)
    with _LOCK:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    return path
