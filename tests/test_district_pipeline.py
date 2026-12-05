"""The sample district must finish, and Boston must still match main's allocation."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_bps_crosswalk_matches_embedded_catalog():
    sys.path.insert(0, str(ROOT / "analysis"))
    from catalog import CATALOG

    loaded = yaml.safe_load((ROOT / "config" / "bps_crosswalk.yaml").read_text(encoding="utf-8"))
    assert loaded["projects"] == CATALOG


def test_sample_district_runs_end_to_end(tmp_path: Path):
    out = tmp_path / "out"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "relance",
            "run",
            "--config",
            str(ROOT / "examples" / "sample_district" / "district.yaml"),
            "--out",
            str(out),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    allocation = json.loads((out / "allocation.json").read_text(encoding="utf-8"))
    projects = json.loads((out / "projects.json").read_text(encoding="utf-8"))
    ids = {project["project_id"] for project in projects["projects"]}
    assert ids == {f"SYN-0{i}" for i in range(1, 7)}
    assert len(allocation["funded"]) + len(allocation["deferred"]) == 6
    report = json.loads((out / "run_report.json").read_text(encoding="utf-8"))
    skipped = {item["stage"] for item in report["stages"] if item["status"] == "skipped"}
    assert "enrichment" in skipped or any(
        item["stage"] == "enrichment" and "not" in item.get("reason", "").lower()
        for item in report["stages"]
    )
    assert (out / "briefs" / "SYN-01.md").exists()
    assert "SYNTHETIC" in (out / "briefs" / "SYN-01.md").read_text(encoding="utf-8")


def test_bps_allocation_matches_main_when_data_is_present(tmp_path: Path):
    schools = ROOT / "data" / "grokathon" / "data" / "schools" / "PUBLIC_capital_plan_fy27.csv"
    reference = ROOT / "output" / "allocation.json"
    if not schools.exists() or not reference.exists():
        return
    out = tmp_path / "bps"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "relance",
            "run",
            "--config",
            str(ROOT / "config" / "bps.yaml"),
            "--out",
            str(out),
            "--stages",
            "analysis",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    fresh = json.loads((out / "allocation.json").read_text(encoding="utf-8"))
    current = json.loads(reference.read_text(encoding="utf-8"))
    assert fresh["budget_total_usd"] == current["budget_total_usd"]
    assert fresh["funded"] == current["funded"]
    assert [(row["project_id"], row["amount_usd"], row["rank"]) for row in fresh["deferred"]] == [
        (row["project_id"], row["amount_usd"], row["rank"]) for row in current["deferred"]
    ]
    assert fresh["unallocated_usd"] == current["unallocated_usd"]
    assert fresh["cut_line_rank"] == current["cut_line_rank"]
