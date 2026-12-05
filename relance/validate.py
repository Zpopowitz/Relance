"""Report missing or invalid district inputs in plain language."""

from __future__ import annotations

import csv
from pathlib import Path

from relance.config import load_config, resolve
from relance.schemas import FILE_SCHEMAS

OPTIONAL_INPUTS = (
    "cost_options",
    "systems",
    "work_orders",
    "enrollment_history",
    "cost_model",
    "enrichment",
)


def _columns(path: Path) -> list[str]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or [])


def validate_config(path: Path) -> list[str]:
    """Return human-readable problems. An empty list means the config can run."""
    problems: list[str] = []
    notes: list[str] = []
    try:
        config = load_config(path)
    except Exception as exc:
        return [f"Could not read {path}: {exc}"]

    if not config.get("district"):
        problems.append("Add a district name.")
    if not config.get("department"):
        problems.append("Add a department. Capital-plan rows are kept when department matches this text.")
    if not config.get("fiscal_year"):
        problems.append("Add fiscal_year, for example FY27.")

    weights = config.get("weights") or {}
    if weights:
        total = sum(float(value) for value in weights.values())
        if abs(total - 1.0) > 0.001:
            problems.append(f"Base weights sum to {total:.4f}. They need to sum to 1.")
    external = config.get("external_weights") or {}
    if external:
        total = sum(float(value) for value in external.values())
        if abs(total - 0.32) > 0.001:
            notes.append(
                f"Enrichment weights sum to {total:.4f}. The current scorer expects 0.32 "
                "(BERDO 0.12, flood 0.10, high-needs 0.10) so the facility block can stay at 0.68."
            )

    crosswalk = resolve(config, config.get("crosswalk"))
    if crosswalk is None:
        problems.append("Point crosswalk at a YAML file of project-to-building matches.")
    elif not crosswalk.exists():
        problems.append(f"Crosswalk file was not found: {crosswalk}")

    inputs = config.get("inputs") or {}
    schools = resolve(config, inputs.get("schools_dir"))
    capital = resolve(config, inputs.get("capital_projects"))
    if capital is None and schools is not None:
        capital = schools / "PUBLIC_capital_plan_fy27.csv"
    if capital is None:
        problems.append("Set inputs.capital_projects or inputs.schools_dir. The capital plan is required.")
    elif not capital.exists():
        problems.append(f"Required capital plan file was not found: {capital}")
    else:
        problems.extend(_check_columns("capital plan", capital, FILE_SCHEMAS["capital_projects"]))

    buildings = resolve(config, inputs.get("buildings"))
    if buildings is None and schools is not None:
        buildings = schools / "DERIVED_school_buildings.csv"
    if buildings is None or not buildings.exists():
        notes.append(
            "Buildings file is missing. Facility scores will have nothing to join. "
            "Add inputs.buildings before you rely on condition, age, or equity."
        )
    elif buildings.exists():
        problems.extend(_check_columns("buildings", buildings, FILE_SCHEMAS["buildings"]))

    for key, schema_name in (
        ("cost_options", "cost_options"),
        ("systems", "systems"),
        ("work_orders", "work_orders"),
        ("enrollment_history", "enrollment_history"),
    ):
        target = resolve(config, inputs.get(key))
        if target is None:
            notes.append(f"Optional input '{key}' is not set. That part of the score will be skipped or use medians.")
            continue
        if not target.exists():
            notes.append(f"Optional input '{key}' was not found at {target}. The run will continue without it.")
            continue
        problems.extend(_check_columns(key, target, FILE_SCHEMAS[schema_name]))

    for key in ("cost_model", "enrichment"):
        target = resolve(config, inputs.get(key))
        if target is None or not target.exists():
            notes.append(
                f"Optional '{key}' is not available. "
                + (
                    "Cost-of-waiting and net city cost will be left off."
                    if key == "cost_model"
                    else "BERDO, flood, and high-needs will be left off and the other weights renormalized."
                )
            )

    return problems + [f"Note: {note}" for note in notes]


def _check_columns(label: str, path: Path, schema: dict) -> list[str]:
    found = set(_columns(path))
    missing = [name for name in schema["required"] if name not in found]
    if not missing:
        return []
    return [
        f"{label} file {path.name} is missing required column(s): {', '.join(missing)}. "
        f"It has: {', '.join(sorted(found)) or '(no header)'}."
    ]


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="python -m relance.validate")
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args(argv)
    messages = validate_config(args.config)
    problems = [message for message in messages if not message.startswith("Note:")]
    notes = [message for message in messages if message.startswith("Note:")]
    if problems:
        print(f"{args.config} is not ready:")
        for message in problems:
            print(f"- {message}")
    else:
        print(f"{args.config} has the required inputs.")
    for message in notes:
        print(f"- {message}")
    return 1 if problems else 0
