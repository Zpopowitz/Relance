"""Load a district YAML config. Paths are relative to the repo root."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_config(path: Path) -> dict:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise SystemExit(f"{path} is not a YAML mapping.")
    raw["_path"] = str(path)
    return raw


def resolve(config: dict, value: str | None) -> Path | None:
    if value is None or value == "":
        return None
    path = Path(value)
    if not path.is_absolute():
        path = ROOT / path
    return path


def schools_dir(config: dict) -> Path | None:
    inputs = config.get("inputs") or {}
    return resolve(config, inputs.get("schools_dir"))
