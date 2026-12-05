"""Run the Relance stages in order. Missing optional inputs are skipped, not fatal."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from relance.config import ROOT, load_config, resolve, schools_dir
from relance.validate import validate_config

STAGES = (
    "analysis",
    "cost_model",
    "uncertainty",
    "enrichment",
    "equity",
    "plans",
    "architecture",
    "sequencing",
    "agent_briefs",
)


def _python() -> str:
    return sys.executable


def _run(cmd: list[str], env: dict[str, str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True)


def _base_env(config: dict, out: Path) -> dict[str, str]:
    env = os.environ.copy()
    schools = schools_dir(config)
    if schools is not None:
        env["RELANCE_SCHOOLS_DATA"] = str(schools)
    env["RELANCE_OUT"] = str(out)
    env["RELANCE_DEPARTMENT"] = str(config.get("department") or "")
    crosswalk = resolve(config, config.get("crosswalk"))
    if crosswalk is not None:
        env["RELANCE_CROSSWALK"] = str(crosswalk)
    cost_model = resolve(config, (config.get("inputs") or {}).get("cost_model"))
    if cost_model is not None and cost_model.exists():
        env["RELANCE_COST_MODEL"] = str(cost_model)
    enrichment = resolve(config, (config.get("inputs") or {}).get("enrichment"))
    if enrichment is not None and enrichment.exists():
        env["RELANCE_ENRICHMENT"] = str(enrichment)
    # Do not copy secrets into logs. The child process inherits the environment as-is.
    return env


def _skip(log: list[dict], stage: str, reason: str) -> None:
    print(f"skip {stage}: {reason}")
    log.append({"stage": stage, "status": "skipped", "reason": reason})


def _record(log: list[dict], stage: str, result: subprocess.CompletedProcess[str]) -> bool:
    tail = (result.stderr or result.stdout or "").strip().splitlines()
    summary = tail[-8:]
    if result.returncode == 0:
        print(f"ok   {stage}")
        log.append({"stage": stage, "status": "ok"})
        return True
    print(f"fail {stage} (continuing)")
    for line in summary:
        print(f"     {line}")
    log.append({"stage": stage, "status": "failed", "detail": summary})
    return False


def run_pipeline(config_path: Path, out: Path, stages: list[str] | None = None) -> int:
    problems = [message for message in validate_config(config_path) if not message.startswith("Note:")]
    if problems:
        print(f"{config_path} is not ready. Fix these before running:")
        for message in problems:
            print(f"- {message}")
        return 1
    for message in validate_config(config_path):
        if message.startswith("Note:"):
            print(message)

    config = load_config(config_path)
    out.mkdir(parents=True, exist_ok=True)
    selected = stages or list(STAGES)
    env = _base_env(config, out)
    log: list[dict] = []
    schools = schools_dir(config)
    inputs = config.get("inputs") or {}

    if "analysis" in selected:
        result = _run([_python(), str(ROOT / "analysis" / "run.py")], env, ROOT)
        if not _record(log, "analysis", result):
            _write_log(out, log)
            return 1
    else:
        _skip(log, "analysis", "not selected")

    energy = None
    if schools is not None:
        energy = schools / "PUBLIC_energy_monthly_bps.csv"
    if "cost_model" in selected:
        if energy is None or not energy.exists():
            _skip(log, "cost_model", "optional energy file is missing, so net city cost and escalation were not built")
        elif out.resolve() != (ROOT / "output").resolve():
            _skip(
                log,
                "cost_model",
                "the cost model still writes the repo output/ folder; skipped so a side run does not replace the Boston file",
            )
        else:
            result = _run([_python(), str(ROOT / "costmodel" / "run.py")], env, ROOT)
            _record(log, "cost_model", result)
    if "uncertainty" in selected:
        if any(item["stage"] == "cost_model" and item["status"] == "ok" for item in log):
            log.append({
                "stage": "uncertainty",
                "status": "ok",
                "reason": "Cost ranges are written by the cost model (costmodel/uncertainty.py) in the same run.",
            })
            print("ok   uncertainty (inside the cost model)")
        else:
            _skip(log, "uncertainty", "no cost model was produced in this run")

    if "enrichment" in selected:
        enrichment = resolve(config, inputs.get("enrichment"))
        if enrichment is not None and enrichment.exists():
            print("ok   enrichment (using the file named in the config; not refetching)")
            log.append({"stage": "enrichment", "status": "ok", "reason": f"used {enrichment}"})
        else:
            _skip(log, "enrichment", "no enrichment file is configured; BERDO, flood, and high-needs stay off")

    if "equity" in selected:
        projects_path = out / "projects.json"
        allocation_path = out / "allocation.json"
        enrich_path = out / "enrichment" / "buildings_enrichment.json"
        if not projects_path.exists() or not allocation_path.exists():
            _skip(log, "equity", "projects.json or allocation.json is missing, so the equity distribution was not rebuilt")
        elif not enrich_path.exists():
            _skip(log, "equity", "buildings_enrichment.json is missing, so the equity distribution was not rebuilt")
        else:
            result = _run([_python(), str(ROOT / "enrichment" / "equity_report.py")], env, ROOT)
            _record(log, "equity", result)

    if "plans" in selected:
        if schools is None or not (schools / "DERIVED_school_buildings.csv").exists():
            _skip(log, "plans", "buildings file is missing, so 2D scope sheets were not drawn")
        else:
            result = _run(
                [_python(), str(ROOT / "plans" / "run.py"), "--data", str(schools), "--out", str(out / "plans")],
                env,
                ROOT,
            )
            if result.returncode != 0:
                _skip(log, "plans", "2D scope drawings could not be built from these inputs; see the log")
                log[-1]["detail"] = (result.stderr or result.stdout or "").strip().splitlines()[-6:]
            else:
                _record(log, "plans", result)

    if "architecture" in selected:
        if schools is None or not (schools / "DERIVED_school_buildings.csv").exists():
            _skip(log, "architecture", "buildings file is missing, so programs and plans were not drawn")
        else:
            result = _run(
                [
                    _python(),
                    str(ROOT / "architect" / "run.py"),
                    "--data",
                    str(schools),
                    "--out",
                    str(out / "architecture"),
                ],
                env,
                ROOT,
            )
            if result.returncode != 0:
                _skip(log, "architecture", "2D programs could not be built from these inputs")
                log[-1]["detail"] = (result.stderr or result.stdout or "").strip().splitlines()[-6:]
            else:
                _record(log, "architecture", result)
        if shutil.which("blender"):
            print("note architecture: Blender is installed; 3D was not launched automatically")
        else:
            _skip(log, "architecture_3d", "Blender is not installed, so 3D models were not built")

    if "sequencing" in selected:
        cost_path = out / "cost_model.json"
        repo_cost = ROOT / "output" / "cost_model.json"
        if not cost_path.exists() and not repo_cost.exists():
            _skip(log, "sequencing", "no cost model file, so the five-year schedule was not built")
        else:
            horizon = ((config.get("sequencing") or {}).get("horizon")) or []
            if horizon and horizon != ["FY27", "FY28", "FY29", "FY30", "FY31"]:
                print(
                    "note sequencing: this sequencer uses FY27–FY31. "
                    f"The config horizon is {', '.join(horizon)}."
                )
            risk = str((config.get("sequencing") or {}).get("risk_rate", 0.02))
            result = _run(
                [
                    _python(),
                    str(ROOT / "sequencing" / "run.py"),
                    "--risk-rate",
                    risk,
                    "--out",
                    str(out / "sequencing.json"),
                    "--charts",
                    str(out / "sequencing"),
                ],
                env,
                ROOT,
            )
            if result.returncode != 0:
                _skip(log, "sequencing", "the scheduler could not read these outputs")
                log[-1]["detail"] = (result.stderr or result.stdout or "").strip().splitlines()[-6:]
            else:
                _record(log, "sequencing", result)

    if "agent_briefs" in selected:
        _write_brief_index(out)
        print("ok   agent_briefs (index of analysis briefs; no model call and no secrets)")
        log.append({
            "stage": "agent_briefs",
            "status": "ok",
            "reason": "Wrote agent_briefs/index.md from the analysis briefs. Did not call an API.",
        })

    _write_log(out, log)
    print(f"Wrote {out / 'run_report.json'}")
    return 0


def _write_brief_index(out: Path) -> None:
    folder = out / "agent_briefs"
    folder.mkdir(parents=True, exist_ok=True)
    briefs = sorted((out / "briefs").glob("*.md")) if (out / "briefs").exists() else []
    lines = [
        "# Brief index",
        "",
        "These pages were written by the analysis stage. This index does not call a model.",
        "",
    ]
    for path in briefs:
        lines.append(f"- {path.name}")
    if not briefs:
        lines.append("No briefs were written.")
    (folder / "index.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_log(out: Path, log: list[dict]) -> None:
    (out / "run_report.json").write_text(json.dumps({"stages": log}, indent=2) + "\n", encoding="utf-8")
