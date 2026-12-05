#!/usr/bin/env python3
"""Score, rank, and allocate the FY27 BPS capital plan.

Run from the repo root after scripts/fetch_data.sh:

    python analysis/run.py

Uses the Python standard library only. Reads CSVs under data/grokathon/
(gitignored) and writes output/projects.json, output/allocation.json,
output/methodology.md, output/briefs/, and docs/DEMO_SCRIPT.md.
"""

from __future__ import annotations

import csv
import json
import math
import os
import random
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from catalog import CATALOG
from write_outputs import write_documents

ROOT = Path(__file__).resolve().parents[1]
SCHOOLS = Path(os.environ["RELANCE_SCHOOLS_DATA"]) if os.environ.get("RELANCE_SCHOOLS_DATA") else (
    ROOT / "data" / "grokathon" / "data" / "schools"
)
OUT_DIR = Path(os.environ["RELANCE_OUT"]) if os.environ.get("RELANCE_OUT") else (ROOT / "output")


def department_name() -> str:
    return os.environ.get("RELANCE_DEPARTMENT", "Boston Public Schools")
SRC = "data/schools"
AS_OF_YEAR = 2026

WEIGHTS: dict[str, Decimal] = {
    "building_condition": Decimal("0.20"),
    "systems_health": Decimal("0.18"),
    "building_age": Decimal("0.10"),
    "work_order_pressure": Decimal("0.12"),
    "enrollment_mismatch": Decimal("0.12"),
    "energy_intensity": Decimal("0.08"),
    "cost_uncertainty": Decimal("0.10"),
    "equity_need": Decimal("0.10"),
}
LABELS = {
    "building_condition": "Building condition (BuildBPS 2015-16)",
    "systems_health": "Systems condition and remaining life",
    "building_age": "Building age",
    "work_order_pressure": "Work-order frequency and cost trend",
    "enrollment_mismatch": "Enrollment versus capacity",
    "energy_intensity": "Energy intensity",
    "cost_uncertainty": "Cost uncertainty in the capital plan",
    "equity_need": "Equity: share of low-income students",
    "cost_of_delay_3yr": "Cost of waiting 3 years",
    "berdo_emissions_gap": "BERDO emissions over the next standard",
    "flood_exposure": "Flood exposure at the building point",
    "deferral_equity": "High-needs share, cost of deferring this school",
}
FACTOR_SOURCE = {
    "building_condition": f"{SRC}/DERIVED_school_buildings.csv",
    "systems_health": f"{SRC}/SIMULATED_building_systems.csv",
    "building_age": f"{SRC}/DERIVED_school_buildings.csv",
    "work_order_pressure": f"{SRC}/SIMULATED_work_orders.csv",
    "enrollment_mismatch": f"{SRC}/SIMULATED_enrollment_projection.csv",
    "energy_intensity": f"{SRC}/DERIVED_school_buildings.csv",
    "cost_uncertainty": f"{SRC}/capital_plan_history/PUBLIC_capital_plan_fy24.csv",
    "equity_need": f"{SRC}/DERIVED_school_buildings.csv",
}
SIMULATED_FACTORS = {
    "systems_health",
    "work_order_pressure",
    "enrollment_mismatch",
}
PUBLIC_ENROLLMENT = f"{SRC}/PUBLIC_enrollment_history.csv"
FY27_SRC = f"{SRC}/PUBLIC_capital_plan_fy27.csv"
HISTORY_SRC = {
    2024: f"{SRC}/capital_plan_history/PUBLIC_capital_plan_fy24.csv",
    2025: f"{SRC}/capital_plan_history/PUBLIC_capital_plan_fy25.csv",
    2026: f"{SRC}/capital_plan_history/PUBLIC_capital_plan_fy26.csv",
}
COST_OPT_SRC = f"{SRC}/SIMULATED_cost_options.csv"
MSBA_SRC = f"{SRC}/DERIVED_msba_project_list.csv"
BUILDINGS_SRC = f"{SRC}/DERIVED_school_buildings.csv"

# Study-sized lines only. Annual programs and projects already in construction
# keep the FY27 number even if an older plan was higher.
SLIP_STATUSES = {"To Be Scheduled", "Study Underway", "In Design", "New Project"}
ACTIVE_MSBA = {
    "Eligibility Period",
    "Feasibility Study",
    "OPM Selection",
    "Designer Selection",
    "Schematic Design",
    "Design Development",
    "Construction",
    "Approved Project Vote Pending",
}
CONDITION_SCORE = {
    "Poor": 1.0,
    "Fair": 0.70,
    "Good": 0.35,
    "Excellent": 0.10,
    "Not Assessed": 0.55,
}
RECENT_START = "2024-12-01"
PRIOR_START = "2022-12-01"


def money(value) -> int:
    """Nearest dollar, half up."""
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def D(value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(f"{float(value):.6f}")


def q4(value) -> Decimal:
    return D(value).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def to_int(value: str | None) -> int | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if text == "" or text.upper() in {"N/A", "NA", "NONE"}:
        return None
    try:
        return int(Decimal(text).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except Exception:
        return None


def to_float(value: str | None) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if text == "" or text.upper() in {"N/A", "NA", "NONE"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        print(f"Input not found, continuing without it: {path}")
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def median(values: list[float]) -> float:
    if not values:
        raise ValueError("median of empty list")
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def usd(amount: int) -> str:
    return f"${amount:,.0f}"


def pct(value: float) -> str:
    return f"{value:.0%}"


def load_fy27() -> dict[str, dict]:
    path = SCHOOLS / "PUBLIC_capital_plan_fy27.csv"
    if not path.exists():
        raise SystemExit(f"Required capital plan file is missing: {path}")
    rows = read_csv(path)
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        if (row.get("department") or "").strip() != department_name():
            continue
        grouped[row["project_number"].strip()].append(row)
    projects = {}
    for project_id, items in grouped.items():
        budgets = {Decimal(item["total_budget"].strip()) for item in items}
        if len(budgets) != 1:
            raise SystemExit(f"{project_id} has conflicting FY27 budgets: {budgets}")
        statuses = {(item.get("publish_status") or "").strip() for item in items}
        titles = {(item.get("project_title") or "").strip() for item in items}
        locations = []
        for item in items:
            loc = (item.get("location") or "").strip()
            if loc and loc not in locations:
                locations.append(loc)
        description = " ".join((items[0].get("project_description") or "").split())
        expended_values = []
        for item in items:
            raw = (item.get("expended") or "").strip()
            if raw:
                expended_values.append(Decimal(raw))
        projects[project_id] = {
            "project_id": project_id,
            "project_name": next(iter(titles)),
            "locations": locations,
            "description": description,
            "status": next(iter(statuses)) if len(statuses) == 1 else sorted(statuses)[0],
            "sub_category": (items[0].get("sub_category") or "").strip(),
            "budget": money(budgets.pop()),
            "budget_exact": next(iter({Decimal(item["total_budget"].strip()) for item in items})),
            "location_rows": len(items),
            "expended": money(max(expended_values)) if expended_values else 0,
        }
    # budget_exact was consumed incorrectly above if set popped. Recompute safely.
    for project_id, items in grouped.items():
        projects[project_id]["budget_exact"] = Decimal(items[0]["total_budget"].strip())
    return projects


def load_history() -> dict[str, dict[int, int]]:
    """project_number -> {fiscal year: budget dollars} for BPS rows."""
    specs = [
        (2024, "PUBLIC_capital_plan_fy24.csv", "Department", "Project_Number", "Total_Budget"),
        (2025, "PUBLIC_capital_plan_fy25.csv", "department", "project_number", "total_budget"),
        (2026, "PUBLIC_capital_plan_fy26.csv", "department", "project_number", "total_budget"),
    ]
    history: dict[str, dict[int, int]] = defaultdict(dict)
    for year, filename, dept_key, num_key, bud_key in specs:
        path = SCHOOLS / "capital_plan_history" / filename
        grouped: dict[str, set[int]] = defaultdict(set)
        for row in read_csv(path):
            if (row.get(dept_key) or "").strip() != department_name():
                continue
            number = (row.get(num_key) or "").strip()
            if not number:
                continue
            amount = to_int(row.get(bud_key))
            if amount is None:
                continue
            grouped[number].add(amount)
        for number, amounts in grouped.items():
            # Location rows repeat the same project budget. If they disagree, keep the max.
            history[number][year] = max(amounts)
    return history


def load_buildings() -> dict[str, dict]:
    buildings = {}
    for row in read_csv(SCHOOLS / "DERIVED_school_buildings.csv"):
        bid = row["BUILDING_ID"].strip()
        buildings[bid] = {
            "building_id": bid,
            "name": (row.get("SCHOOL_NAME_BUILDBPS") or "").strip(),
            "dese_name": (row.get("DESE_SCHOOL_NAME_SY2026") or "").strip(),
            "neighborhood": (row.get("NEIGHBORHOOD") or "").strip() or None,
            "year_built": to_int(row.get("YEAR_BUILT")),
            "year_renovated": to_int(row.get("MSBA_YEAR_RENOVATED")),
            "condition": (row.get("OVERALL_BUILDING_CONDITION_2015") or "").strip() or None,
            "eui": to_float(row.get("SITE_EUI_KBTU_SF_2023")),
            "low_income": to_float(row.get("LOW_INCOME_PCT_SY2026")),
            "enrollment": to_int(row.get("ENROLLMENT_SY2026")),
            "dese_code": (row.get("DESE_SCHOOL_CODE") or "").strip() or None,
            "gsf": to_int(row.get("TOTAL_GSF")),
        }
    return buildings


def load_attributes() -> dict[str, dict]:
    out = {}
    for row in read_csv(SCHOOLS / "SIMULATED_building_attributes.csv"):
        out[row["BUILDING_ID"].strip()] = {
            "capacity": to_int(row.get("DESIGN_CAPACITY_SIM")),
            "fci": to_float(row.get("FCI_SIM")),
            "status": (row.get("BUILDING_STATUS_SIM") or "").strip(),
        }
    return out


def load_systems() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for row in read_csv(SCHOOLS / "SIMULATED_building_systems.csv"):
        out[row["BUILDING_ID"].strip()].append(
            {
                "system": row.get("SYSTEM") or "",
                "condition": to_int(row.get("CONDITION_1_TO_5")) or 0,
                "life": to_int(row.get("EXPECTED_LIFE_YRS")),
                "installed": to_int(row.get("INSTALL_OR_LAST_REPLACED")),
                "urgency": (row.get("URGENCY") or "").strip(),
            }
        )
    return out


def load_work_orders() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for row in read_csv(SCHOOLS / "SIMULATED_work_orders.csv"):
        out[row["BUILDING_ID"].strip()].append(
            {
                "opened": (row.get("DATE_OPENED") or "").strip(),
                "priority": (row.get("PRIORITY") or "").strip(),
                "material": to_float(row.get("MATERIAL_COST_USD")) or 0.0,
            }
        )
    return out


def load_enrollment_history() -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = defaultdict(dict)
    for row in read_csv(SCHOOLS / "PUBLIC_enrollment_history.csv"):
        if (row.get("dist_name") or "").strip() != "Boston":
            continue
        if (row.get("org_type") or "").strip() != "School":
            continue
        year = (row.get("sy") or "").strip()
        if year not in {"2016", "2026"}:
            continue
        code = (row.get("org_code") or "").strip().zfill(8)
        count = to_int(row.get("total_cnt"))
        if count is None:
            continue
        out[code][year] = count
    return out


def load_projections() -> dict[str, dict[str, int]]:
    """DESE code -> {year: summed projected enrollment across grade bands}."""
    out: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in read_csv(SCHOOLS / "SIMULATED_enrollment_projection.csv"):
        code = (row.get("DESE_SCHOOL_CODE") or "").strip().zfill(8)
        year = (row.get("SCHOOL_YEAR") or "").strip()
        count = to_int(row.get("PROJECTED_ENROLLMENT"))
        if count is None:
            continue
        out[code][year] += count
    return out


def load_cost_options() -> dict[str, dict[str, tuple[int, int]]]:
    out: dict[str, dict[str, tuple[int, int]]] = defaultdict(dict)
    for row in read_csv(SCHOOLS / "SIMULATED_cost_options.csv"):
        bid = row["BUILDING_ID"].strip()
        option = (row.get("OPTION") or "").strip()
        low = to_int(row.get("COST_LOW_USD"))
        high = to_int(row.get("COST_HIGH_USD"))
        if low is None or high is None:
            continue
        out[bid][option] = (low, high)
    return out


def load_msba() -> list[dict]:
    rows = []
    for row in read_csv(SCHOOLS / "DERIVED_msba_project_list.csv"):
        rows.append(
            {
                "name": (row.get("DISTRICT_AND_SCHOOL_AS_PRINTED") or "").strip(),
                "phase": (row.get("Project_Phase") or "").strip(),
                "scope": (row.get("Project_Scope") or "").strip(),
                "soi": (row.get("SOI") or "").strip(),
                "program": (row.get("Project_Type") or "").strip(),
            }
        )
    return rows


def condition_because(condition: str | None) -> str:
    condition = condition or "Not Assessed"
    phrases = {
        "Poor": "the 2015-16 BuildBPS assessment rated it Poor, the worst category in that public file",
        "Fair": "the 2015-16 BuildBPS assessment rated it Fair, a weak mid-scale rating",
        "Good": "the 2015-16 BuildBPS assessment rated it Good, so condition is not the main driver",
        "Excellent": "the 2015-16 BuildBPS assessment rated it Excellent, the best category in that public file",
        "Not Assessed": "the 2015-16 BuildBPS file does not assess it, which is scored as unknown rather than healthy",
    }
    return phrases.get(condition, phrases["Not Assessed"])


def score_condition(building: dict) -> dict:
    condition = building["condition"] or "Not Assessed"
    normalized = CONDITION_SCORE.get(condition, 0.55)
    return {
        "normalized": normalized,
        "raw_value": condition,
        "because": condition_because(building["condition"]),
        "source_is_simulated": False,
        "source_file": FACTOR_SOURCE["building_condition"],
    }


def score_systems(systems: list[dict]) -> dict | None:
    if not systems:
        return None
    scores = []
    poor = 0
    short_life = 0
    for system in systems:
        cond = system["condition"] if 1 <= system["condition"] <= 5 else 3
        cond_norm = (cond - 1) / 4
        if cond >= 4:
            poor += 1
        life_norm = cond_norm
        if system["life"] and system["installed"]:
            age = AS_OF_YEAR - system["installed"]
            remaining = system["life"] - age
            if remaining <= 0:
                life_norm = 1.0
                short_life += 1
            elif remaining <= 2:
                life_norm = 0.85
                short_life += 1
            elif remaining <= 5:
                life_norm = 0.60
            elif remaining <= 10:
                life_norm = 0.35
            else:
                life_norm = 0.10
        urgency = {
            "Immediate": 1.0,
            "Within 2 years": 0.80,
            "Within 5 years": 0.45,
        }.get(system["urgency"], 0.0)
        scores.append(max(cond_norm, life_norm, urgency))
    mean_cond = sum(s["condition"] for s in systems if s["condition"]) / len(systems)
    normalized = sum(scores) / len(scores)
    return {
        "normalized": clamp(normalized),
        "raw_value": f"{mean_cond:.1f} mean condition (1-5); {poor} of {len(systems)} poor or critical",
        "because": (
            f"the simulated systems file, aged forward from BuildBPS, puts mean condition at "
            f"{mean_cond:.1f} out of 5, with {poor} of {len(systems)} systems Poor or Critical "
            f"and {short_life} at or inside two years of expected life"
        ),
        "source_is_simulated": True,
        "source_file": FACTOR_SOURCE["systems_health"],
        "mean_cond": mean_cond,
    }


def score_age(building: dict) -> dict | None:
    year = building["year_built"]
    if not year:
        return None
    reno = building["year_renovated"]
    anchor = year
    if reno and reno >= year:
        anchor = reno
    effective = max(0, AS_OF_YEAR - anchor)
    normalized = clamp(effective / 110)
    if reno and reno >= year:
        because = (
            f"it was built in {year} and the MSBA renovation year on file is {reno}, "
            f"so the effective age used here is {effective} years (2026 minus the later year), "
            f"scaled against 110 years"
        )
    else:
        because = (
            f"it was built in {year} and no MSBA renovation year is on file, "
            f"so it is {effective} years old, scaled against 110 years"
        )
    return {
        "normalized": normalized,
        "raw_value": f"built {year}; effective age {effective}",
        "because": because,
        "source_is_simulated": False,
        "source_file": FACTOR_SOURCE["building_age"],
        "effective": effective,
    }


def score_work_orders(orders: list[dict], rate_cap: float) -> dict:
    recent = [o for o in orders if o["opened"] >= RECENT_START]
    prior = [o for o in orders if PRIOR_START <= o["opened"] < RECENT_START]
    rate = len(recent) / 2
    total = len(orders)
    high = sum(1 for o in orders if o["priority"] in {"Emergency", "High"})
    share = (high / total) if total else 0.0
    cost_recent = sum(o["material"] for o in recent)
    cost_prior = sum(o["material"] for o in prior)
    if total == 0:
        return {
            "normalized": 0.05,
            "raw_value": "no work orders on file",
            "because": "the simulated work-order file has no tickets for it",
            "source_is_simulated": True,
            "source_file": FACTOR_SOURCE["work_order_pressure"],
            "rate": 0.0,
        }
    if prior and len(recent) >= prior.__len__() * 1.25 and len(recent) >= 8:
        count_trend = 1.0
    elif len(recent) > len(prior):
        count_trend = 0.45
    else:
        count_trend = 0.15
    if cost_prior > 0 and cost_recent >= cost_prior * 1.25 and cost_recent >= 5000:
        cost_trend = 1.0
    elif cost_recent > cost_prior:
        cost_trend = 0.45
    else:
        cost_trend = 0.15
    trend = 0.5 * count_trend + 0.5 * cost_trend
    normalized = clamp(0.55 * min(1.0, rate / rate_cap) + 0.25 * share + 0.20 * trend)
    return {
        "normalized": normalized,
        "raw_value": f"{rate:.1f} orders/year; {share:.0%} emergency or high; materials {usd(money(cost_recent))} vs {usd(money(cost_prior))}",
        "because": (
            f"the simulated ticket file shows {rate:.0f} work orders a year over Dec 2024-Nov 2026, "
            f"{share:.0%} of all tickets emergency or high, and material cost {usd(money(cost_recent))} "
            f"against {usd(money(cost_prior))} in the prior two years, scaled against a "
            f"{rate_cap:.0f}-per-year cap (the 90th percentile of BPS buildings)"
        ),
        "source_is_simulated": True,
        "source_file": FACTOR_SOURCE["work_order_pressure"],
        "rate": rate,
    }


def _campus_stem(name: str) -> str:
    text = name.lower().replace("*", "")
    for token in (
        "(lower school)",
        "(upper school)",
        "(modulars)",
        "lower school",
        "upper school",
    ):
        text = text.replace(token, " ")
    return " ".join(text.replace(",", " ").split())


def prepare_enrollment(buildings: dict, attributes: dict, history: dict, projections: dict) -> tuple[dict, set]:
    """School-level enrollment that does not paste one headcount onto the wrong building.

    Buildings that share a DESE code and a name stem (lower/upper of one school) are one
    campus: enrollment is compared with the sum of their simulated capacities. Buildings
    that share a code but not a name are a bad join on the derived table and are skipped.
    """
    groups: dict[str, list[str]] = defaultdict(list)
    for building in buildings.values():
        if building["dese_code"]:
            groups[building["dese_code"]].append(building["building_id"])
    prepared: dict[str, dict] = {}
    ambiguous: set[str] = set()
    for code, ids in groups.items():
        members = [buildings[bid] for bid in ids]
        history_row = history.get(code, {})
        projected = projections.get(code, {}).get("2032")
        enroll_2016 = history_row.get("2016")
        if len(members) == 1:
            building = members[0]
            prepared[building["building_id"]] = {
                "enrollment": building["enrollment"] if building["enrollment"] is not None else history_row.get("2026"),
                "enroll_2016": enroll_2016,
                "projected": projected,
                "capacity": (attributes.get(building["building_id"]) or {}).get("capacity"),
                "reliable": True,
                "campus": False,
            }
            continue
        stems = {_campus_stem(building["name"]) for building in members}
        same_campus = len(stems) == 1 and len({building["enrollment"] for building in members}) == 1
        capacities = [(attributes.get(building["building_id"]) or {}).get("capacity") for building in members]
        if not same_campus or any(cap is None for cap in capacities):
            for building in members:
                ambiguous.add(building["building_id"])
                prepared[building["building_id"]] = {"reliable": False}
            continue
        prepared_row = {
            "enrollment": members[0]["enrollment"],
            "enroll_2016": enroll_2016,
            "projected": projected,
            "capacity": sum(capacities),
            "reliable": True,
            "campus": True,
            "campus_count": len(members),
        }
        for building in members:
            prepared[building["building_id"]] = prepared_row
    for building in buildings.values():
        if building["building_id"] not in prepared:
            prepared[building["building_id"]] = {"reliable": False}
    return prepared, ambiguous


def score_enrollment(record: dict | None) -> dict | None:
    if not record or not record.get("reliable"):
        return None
    actual = record.get("enrollment")
    enroll_2016 = record.get("enroll_2016")
    projected = record.get("projected")
    capacity = record.get("capacity")
    campus = ""
    if record.get("campus"):
        campus = f" across the {record['campus_count']} buildings that share this school"
    if capacity and (actual is not None or projected is not None):
        util_now = (actual / capacity) if actual is not None else None
        util_future = (projected / capacity) if projected is not None else None
        candidates = [u for u in (util_now, util_future) if u is not None]
        util = max(candidates)
        crowd = clamp((util - 0.90) / 0.40)
        empty = 0.0
        if util_future is not None and util_future < 0.65:
            decline = 0.0
            if actual and enroll_2016:
                decline = max(0.0, (enroll_2016 - actual) / enroll_2016)
            empty = clamp((0.75 - util_future) / 0.45) * (0.6 + 0.4 * min(1.0, decline))
        normalized = max(crowd, empty)
        now_txt = (
            f"it has {actual} students now ({util_now:.0%} of capacity)"
            if util_now is not None and actual is not None
            else "current enrollment is missing"
        )
        fut_txt = (
            f"a simulated 2032 projection of {projected} ({util_future:.0%} of capacity)"
            if util_future is not None
            else "no 2032 projection"
        )
        if empty > crowd and empty > 0:
            trend = ""
            if actual is not None and enroll_2016:
                trend = f", after DESE enrollment moved from {enroll_2016} in 2016 to {actual} in SY2026"
            because = (
                f"{fut_txt} against a simulated design capacity of {capacity}{campus}{trend}, "
                f"so the school is emptying relative to its size"
            )
        elif crowd > 0:
            because = (
                f"{now_txt} and {fut_txt}, against a simulated design capacity of {capacity}{campus}, "
                f"which is tight or over capacity on a scale that reaches maximum at 130 percent"
            )
        else:
            because = (
                f"{now_txt} and {fut_txt}, against a simulated design capacity of {capacity}{campus}, "
                f"so the school is near its intended size"
            )
        raw_bits = []
        if actual is not None:
            raw_bits.append(f"SY2026 enrollment {actual}")
        raw_bits.append(f"capacity {capacity}")
        if projected is not None:
            raw_bits.append(f"2032 projection {projected}")
        return {
            "normalized": normalized,
            "raw_value": "; ".join(raw_bits),
            "because": because,
            "source_is_simulated": True,
            "source_file": FACTOR_SOURCE["enrollment_mismatch"],
        }
    if actual is not None and enroll_2016:
        change = (actual - enroll_2016) / enroll_2016 if enroll_2016 else 0.0
        if change < -0.15:
            normalized = clamp(abs(change))
            because = (
                f"DESE enrollment fell from {enroll_2016} in 2016 to {actual} in SY2026 "
                f"({change:.0%}) and no simulated design capacity is on file"
            )
        elif change > 0.20:
            normalized = clamp(change * 0.6)
            because = (
                f"DESE enrollment rose from {enroll_2016} in 2016 to {actual} in SY2026 "
                f"({change:.0%}) and no simulated design capacity is on file"
            )
        else:
            normalized = 0.20
            because = (
                f"DESE enrollment moved from {enroll_2016} in 2016 to {actual} in SY2026, "
                f"a modest change, and no simulated design capacity is on file"
            )
        return {
            "normalized": normalized,
            "raw_value": f"SY2016 {enroll_2016}; SY2026 {actual}",
            "because": because,
            "source_is_simulated": False,
            "source_file": PUBLIC_ENROLLMENT,
        }
    return None


# Same BERDO site total copied onto two buildings (same EUI and same GHG).
BERDO_SHARED = {
    "BPS-116": "Madison Park and the O'Bryant share one copied BERDO total",
    "BPS-101": "the O'Bryant and Madison Park share one copied BERDO total",
    "BPS-040A": "Mission Hill and the Muñoz Academy share one copied BERDO total",
    "BPS-040B": "the Muñoz Academy and Mission Hill share one copied BERDO total",
    "BPS-011A": "the two West Roxbury complex records share one copied BERDO total",
    "BPS-011B": "the two West Roxbury complex records share one copied BERDO total",
}


def score_energy(building: dict) -> dict | None:
    eui = building["eui"]
    if eui is None:
        return None
    # 50 kBtu/sf sits at the low end of this school set; 120 is the top of the scale.
    normalized = clamp((eui - 50) / 70)
    shared = BERDO_SHARED.get(building["building_id"])
    shared_clause = f", and {shared}, so this intensity is not unique to one structure" if shared else ""
    return {
        "normalized": normalized,
        "raw_value": f"{eui:.1f} kBtu/sf",
        "because": (
            f"BERDO 2023 site energy use, as joined onto the building table, was {eui:.1f} "
            f"kBtu per square foot, on a scale where 50 is the bottom of this factor and 120 is the top"
            f"{shared_clause}"
        ),
        "source_is_simulated": False,
        "source_file": FACTOR_SOURCE["energy_intensity"],
        "eui": eui,
    }


def score_equity(building: dict) -> dict | None:
    share = building["low_income"]
    if share is None:
        return None
    normalized = clamp(share)
    return {
        "normalized": normalized,
        "raw_value": f"{share:.1%} low-income",
        "because": (
            f"DESE reported {share:.0%} of students as low-income in SY2026 on the building table, "
            f"and that share is the factor (higher share, higher priority if the project waits)"
        ),
        "source_is_simulated": False,
        "source_file": FACTOR_SOURCE["equity_need"],
        "share": share,
    }


def work_order_cap(orders_by_building: dict[str, list[dict]], building_ids: list[str]) -> float:
    rates = []
    for bid in building_ids:
        recent = [o for o in orders_by_building.get(bid, []) if o["opened"] >= RECENT_START]
        rates.append(len(recent) / 2)
    if not rates:
        return 30.0
    ordered = sorted(rates)
    # 90th percentile, linear.
    if len(ordered) == 1:
        cap = ordered[0]
    else:
        pos = 0.9 * (len(ordered) - 1)
        lo = math.floor(pos)
        hi = math.ceil(pos)
        cap = ordered[lo] if lo == hi else ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)
    return max(10.0, cap)


def score_cost_uncertainty(project_id: str, fy27: int, history: dict[int, int]) -> dict:
    series = dict(history)
    series[2027] = fy27
    present = {year: amount for year, amount in series.items() if amount is not None}
    parts = []
    for year in (2024, 2025, 2026, 2027):
        if year in present:
            parts.append(f"FY{str(year)[2:]} {usd(present[year])}")
        else:
            parts.append(f"FY{str(year)[2:]} not listed")
    raw = "; ".join(parts)
    if len(present) == 1:
        return {
            "normalized": 0.30,
            "raw_value": raw,
            "explanation": (
                f"This project number appears only in the FY27 capital plan, at {usd(fy27)}, "
                f"so there is no earlier published budget to compare and the factor stays at a moderate 0.30."
            ),
            "source_is_simulated": False,
            "source_file": FY27_SRC,
        }
    high = max(present.values())
    low = min(present.values())
    swing = 0.0 if high == 0 else (high - low) / high
    normalized = clamp(swing)
    years = ", ".join(f"FY{str(year)[2:]}" for year in sorted(present))
    if high == low:
        explanation = (
            f"The published budget stayed at {usd(high)} across {years}, "
            f"so this factor adds no cost-volatility risk."
        )
    else:
        explanation = (
            f"The published budget for this project number moved between {usd(low)} and {usd(high)} "
            f"across {years}, a swing of {swing:.0%} of the high value."
        )
    earliest = min(year for year in present if year < 2027) if any(year < 2027 for year in present) else 2027
    source = HISTORY_SRC.get(earliest, FY27_SRC)
    return {
        "normalized": normalized,
        "raw_value": raw,
        "explanation": explanation,
        "source_is_simulated": False,
        "source_file": source,
    }


def district_factor(key: str, pool: list[dict], extra: str) -> dict:
    norm = median([item["normalized"] for item in pool])
    closest = min(pool, key=lambda item: abs(item["normalized"] - norm))
    label = LABELS[key].split("(")[0].strip().lower()
    # extra is kept for the caller and folded into one sentence.
    clause = extra.rstrip(".")
    return {
        "normalized": norm,
        "raw_value": f"district median; nearest building {closest['raw_value']}",
        "explanation": (
            f"Because {clause[:1].lower() + clause[1:] if clause else 'this project is not tied to one building'}, "
            f"{label} uses the median of {len(pool)} buildings "
            f"(normalized {norm:.2f}, nearest reading {closest['raw_value']})."
        ),
        "source_is_simulated": key in SIMULATED_FACTORS or closest.get("source_is_simulated", False),
        "source_file": closest["source_file"],
        "fallback": True,
    }


def compose_building_explanation(name: str, bid: str, because: str, multi: bool) -> str:
    if multi:
        return (
            f"Among the buildings named in this project, {name} ({bid}) is the highest risk on this factor "
            f"because {because}."
        )
    return f"For {name} ({bid}), {because}."


def planning_cost(record: dict, history: dict[int, int]) -> dict:
    """Public planning cost charged to the allocation, plus the estimate band."""
    fy27 = record["budget"]
    prior = {year: amount for year, amount in history.items() if year < 2027}
    peak = max(prior.values()) if prior else fy27
    peak_year = max((year for year, amount in prior.items() if amount == peak), default=None)
    slip = (
        record["status"] in SLIP_STATUSES
        and prior
        and fy27 * 2 < peak
    )
    total = peak if slip else fy27
    published = list(prior.values()) + [fy27]
    low = min(published)
    high = max(published)
    return {
        "fy27": fy27,
        "total": total,
        "low": low,
        "high": high,
        "slip": slip,
        "peak": peak if prior else None,
        "peak_year": peak_year,
        "prior": prior,
    }


def simulated_band(option: str | None, building_ids: list[str], options: dict) -> tuple[int, int] | None:
    if not option or not building_ids:
        return None
    lows = []
    highs = []
    for bid in building_ids:
        pair = options.get(bid, {}).get(option)
        if not pair:
            return None
        lows.append(pair[0])
        highs.append(pair[1])
    return sum(lows), sum(highs)


def msba_flag(queries: list[str], msba_rows: list[dict]) -> str | None:
    """Match active MSBA rows for Boston only.

    The printed district-and-school column glues both names together. Requiring the
    word Boston avoids North Adams and other districts that share a school name.
    """
    hits = []
    seen = set()
    for query in queries:
        pattern = re.compile(rf"\b{re.escape(query)}\b", re.IGNORECASE)
        for row in msba_rows:
            name = row["name"]
            if "boston" not in name.lower() or "north adams" in name.lower():
                continue
            if not pattern.search(name):
                continue
            if row["phase"] not in ACTIVE_MSBA:
                continue
            key = (row["name"], row["phase"], row["scope"], row["soi"])
            if key in seen:
                continue
            seen.add(key)
            scope = row["scope"] or "scope not printed"
            program = row["program"] or "program not printed"
            hits.append(
                f"{row['name']} is in {row['phase']} ({program}, {scope}, SOI {row['soi']})"
            )
    if not hits:
        return None
    return "MSBA pipeline from DERIVED_msba_project_list.csv: " + "; ".join(hits) + "."


def cost_basis(record: dict, plan: dict, band: tuple[int, int] | None, option: str | None) -> tuple[str, list[str]]:
    sentences = [
        f"The FY27 capital plan lists {usd(plan['fy27'])} for {record['project_id']} ({record['project_name']})."
    ]
    sources = [FY27_SRC]
    if plan["prior"]:
        bits = ", ".join(f"FY{str(year)[2:]} {usd(amount)}" for year, amount in sorted(plan["prior"].items()))
        sentences.append(f"The same project number was {bits}.")
        for year in sorted(plan["prior"]):
            sources.append(HISTORY_SRC[year])
    else:
        sentences.append("It does not appear in the FY24, FY25, or FY26 BPS capital plans.")
    if plan["slip"]:
        sentences.append(
            f"FY27 status is {record['status']} and {usd(plan['fy27'])} is less than half of the "
            f"{usd(plan['peak'])} the city published in FY{str(plan['peak_year'])[2:]}, "
            f"so the planning cost charged here is that earlier published budget rather than the study-sized FY27 line."
        )
    else:
        sentences.append(
            f"The planning cost charged in the allocation is the FY27 published budget of {usd(plan['total'])}."
        )
    if record["expended"] > 0:
        sentences.append(
            f"The FY27 file shows {usd(record['expended'])} already expended; that amount is not subtracted, "
            f"because the plan total is the appropriation being ranked, not the unpaid balance."
        )
    if band and option:
        sentences.append(
            f"For scale only, SIMULATED_cost_options.csv prices '{option}' at {usd(band[0])} to {usd(band[1])} "
            f"for the matched buildings. That range is simulated, is not a bid, and is not the amount charged. "
            f"It does widen the low-high band."
        )
        sources.append(COST_OPT_SRC)
    sentences.append(f"Amount charged: {usd(plan['total'])}.")
    # de-dupe sources, keep order
    deduped = list(dict.fromkeys(sources))
    return " ".join(sentences), deduped


def neighborhood_for(catalog_row: dict, buildings: dict[str, dict]) -> str | None:
    if catalog_row.get("neighborhood"):
        return catalog_row["neighborhood"]
    names = []
    for bid in catalog_row["buildings"]:
        name = buildings[bid]["neighborhood"]
        if name and name not in names:
            names.append(name)
    if len(names) == 1:
        return names[0]
    if names:
        return " / ".join(names)
    return None


def building_id_for(catalog_row: dict, buildings: dict[str, dict]) -> str | None:
    """One pin per project. Several sites keep every id in building_ids.

    A catalog primary (Shaw-Taylor, West Roxbury) stays the pin. Otherwise the pin is
    the matched building with the most floor area. District-wide programs with no
    matched building stay null. Enrichment scores use the max across building_ids.
    """
    primary = catalog_row.get("primary_building_id")
    if primary:
        return primary
    bids = catalog_row["buildings"]
    if not bids:
        return None
    if len(bids) == 1:
        return bids[0]
    return max(bids, key=lambda bid: ((buildings[bid].get("gsf") or 0), bid))


def choose_factor(key: str, scored: list[tuple[dict, dict]], pools: dict, flags: list[str]) -> dict:
    """Average the named buildings, or use the district median if none can be scored.

    The sentence still names the weakest building so a bad school inside a package is visible.
    Averaging stops a six-school repair from inheriting the worst reading on every factor
    from six different buildings.
    """
    usable = [(building, score) for building, score in scored if score is not None]
    if not usable:
        extra = "No matched building had this measure on file."
        if not scored:
            extra = "No building was matched to this project."
        flags.append(
            f"{LABELS[key]} fell back to the district median because no matched building had a value."
            if scored
            else f"{LABELS[key]} uses the district median because this project is not tied to one building."
        )
        return district_factor(key, pools[key], extra)
    simulated = any(score["source_is_simulated"] for _, score in usable)
    source = FACTOR_SOURCE[key] if simulated else usable[0][1]["source_file"]
    if len(usable) == 1 and len(scored) == 1:
        building, score = usable[0]
        return {
            "normalized": score["normalized"],
            "raw_value": score["raw_value"],
            "explanation": compose_building_explanation(
                building["name"], building["building_id"], score["because"], False
            ),
            "source_is_simulated": score["source_is_simulated"],
            "source_file": score["source_file"],
            "fallback": False,
        }
    if len(usable) == 1:
        building, score = usable[0]
        explanation = (
            f"Only {building['name']} ({building['building_id']}) had a usable reading "
            f"among the buildings named in this project, and {score['because']}."
        )
        return {
            "normalized": score["normalized"],
            "raw_value": score["raw_value"],
            "explanation": explanation,
            "source_is_simulated": score["source_is_simulated"],
            "source_file": score["source_file"],
            "fallback": False,
        }
    average = sum(score["normalized"] for _, score in usable) / len(usable)
    worst_building, worst = max(usable, key=lambda pair: pair[1]["normalized"])
    skipped = len(scored) - len(usable)
    skipped_txt = (
        f", with {skipped} named building{'s' if skipped != 1 else ''} left out for lack of a reading"
        if skipped
        else ""
    )
    explanation = (
        f"Across the {len(usable)} buildings with a reading, the average on this factor is {average:.2f}, "
        f"and the weakest is {worst_building['name']} ({worst_building['building_id']}) "
        f"because {worst['because']}{skipped_txt}."
    )
    raw = f"average {average:.2f}; weakest {worst_building['building_id']} {worst['raw_value']}"
    return {
        "normalized": average,
        "raw_value": raw,
        "explanation": explanation,
        "source_is_simulated": simulated,
        "source_file": source,
        "fallback": False,
    }


def tier_for(score: Decimal) -> str:
    if score >= Decimal("60"):
        return "critical"
    if score >= Decimal("45"):
        return "high"
    if score >= Decimal("30"):
        return "medium"
    return "low"


EXTERNAL_WEIGHTS: dict[str, Decimal] = {
    "berdo_emissions_gap": Decimal("0.12"),
    "flood_exposure": Decimal("0.10"),
    "deferral_equity": Decimal("0.10"),
}
FACILITY_SHARE = Decimal("0.68")
ENRICH_SOURCE = "output/enrichment/buildings_enrichment.json"


def weights_for(include_delay: bool, include_enrichment: bool) -> dict[str, Decimal]:
    """Facility factors keep their relative size. Enrichment is a 0.32 block on top.

    With the cost model, the original eight are scaled by 0.9 and cost-of-waiting is 0.10,
    so that set sums to 1. Enrichment then multiplies that whole set by 0.68 and adds
    BERDO 0.12, flood 0.10, and high-needs 0.10. Building condition stays the largest
    single weight. A project that lacks an enrichment reading drops that factor and
    renormalizes only the 0.32 block. A project with no building drops all three and
    renormalizes the facility block to 1. Missing is never stored as zero.
    """
    if include_delay:
        scaled = {key: value * Decimal("0.9") for key, value in WEIGHTS.items()}
        scaled["cost_of_delay_3yr"] = Decimal("0.10")
    else:
        scaled = dict(WEIGHTS)
    if not include_enrichment:
        return scaled
    scaled = {key: value * FACILITY_SHARE for key, value in scaled.items()}
    scaled.update(EXTERNAL_WEIGHTS)
    return scaled


def load_cost_model() -> dict | None:
    env = os.environ.get("RELANCE_COST_MODEL", "").strip()
    path = Path(env) if env else (OUT_DIR / "cost_model.json")
    if not path.exists() and not env and department_name() == "Boston Public Schools":
        fallback = ROOT / "output" / "cost_model.json"
        path = fallback if fallback.exists() else path
    if not path.exists():
        print(
            "output/cost_model.json is not in the tree yet "
            "(cost-model PR). Cost-of-waiting factor and net city cost are omitted."
        )
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    by_id = {row["project_id"]: row for row in payload["projects"]}
    return {"by_id": by_id, "generated_at": payload.get("generated_at"), "path": str(path)}


def load_enrichment() -> dict | None:
    env = os.environ.get("RELANCE_ENRICHMENT", "").strip()
    path = Path(env) if env else (OUT_DIR / "enrichment" / "buildings_enrichment.json")
    if not path.exists() and not env and department_name() == "Boston Public Schools":
        fallback = ROOT / "output" / "enrichment" / "buildings_enrichment.json"
        path = fallback if fallback.exists() else path
    if not path.exists():
        print("output/enrichment/buildings_enrichment.json is missing. Enrichment factors are omitted.")
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    urls = {item["key"]: item.get("source_url") or "" for item in payload.get("indicators", [])}
    by_id = {row["building_id"]: row for row in payload["buildings"]}
    return {"by_id": by_id, "urls": urls}


def _shared_berdo(flags: list) -> bool:
    return any("berdo_record_shared_with" in str(flag) for flag in flags)


def _berdo_sentence(name: str, bid: str, values: dict, flags: list, url: str) -> str:
    dollars = values.get("berdo_acp_usd_annual_first_standard")
    period = values.get("berdo_first_standard_period") or "next"
    amount = f"${int(dollars):,}" if dollars is not None else "an unpriced amount"
    campus = ", and that dollar figure is the whole campus payment rather than this building alone" if _shared_berdo(flags) else ""
    return (
        f"At its 2023 emissions, {name} ({bid}) would owe about {amount} a year in BERDO alternative "
        f"compliance payments once the {period} Education standard applies, if the building and the "
        f"emissions factors stay as they are{campus}, from {url}."
    )


def _flood_sentence(name: str, bid: str, values: dict, url: str) -> str:
    ordinal = values.get("flood_exposure_ordinal")
    earliest = values.get("crb_earliest_1pct_flood")
    scenario = {
        "2030s_9in_1pct": "Climate Ready Boston 9-inch (2030s) 1% flood",
        "2050s_21in_1pct": "Climate Ready Boston 21-inch (2050s) 1% flood",
        "2070s_36in_1pct": "Climate Ready Boston 36-inch (2070s) 1% flood",
    }.get(earliest, earliest or "a published city flood layer")
    if values.get("fema_in_sfha") == 1:
        scenario = f"FEMA special flood hazard area ({values.get('fema_flood_zone') or 'SFHA'})"
    if ordinal == 0:
        return (
            f"For {name} ({bid}), this building point is outside the FEMA special flood hazard area and "
            f"outside the Climate Ready Boston 2030s, 2050s, and 2070s flood layers, from {url}."
        )
    return (
        f"For {name} ({bid}), this building point is inside the {scenario} published by the city, "
        f"so a long-lived renovation should show how flood risk is being designed for, from {url}."
    )


def _equity_sentence(name: str, bid: str, pct: float, url: str) -> str:
    return (
        f"For {name} ({bid}), {pct:.1f} percent of students are high-needs in the 2025-26 DESE count, "
        f"which is who bears a delay, not a defect in the building, from {url}."
    )


def _scale_factor_weights(project: dict, multiplier: Decimal) -> None:
    for factor in project["risk"]["factors"]:
        factor["weight"] = factor["weight"] * multiplier
        factor["contribution"] = (factor["weight"] * factor["normalized"] * Decimal(100)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )


def _append_enrichment_factor(project: dict, key: str, weight: Decimal, scored: dict) -> None:
    norm = q4(scored["normalized"])
    project["risk"]["factors"].append(
        {
            "key": key,
            "label": LABELS[key],
            "weight": weight,
            "raw_value": scored["raw_value"],
            "normalized": norm,
            "contribution": (weight * norm * Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            "source_file": ENRICH_SOURCE,
            "source_is_simulated": False,
            "explanation": scored["explanation"],
        }
    )


def _max_enrichment(key: str, bids: list[str], by_id: dict, urls: dict, buildings: dict) -> dict | None:
    best = None
    usable = 0
    for bid in bids:
        row = by_id.get(bid)
        if row is None:
            continue
        values = row["values"]
        name = buildings.get(bid, {}).get("name") or row.get("school_name") or bid
        flags = row.get("flags") or []
        if key == "berdo_emissions_gap":
            gap = values.get("berdo_gap_vs_first_standard_kgco2e_sf")
            if gap is None:
                continue
            normalized = clamp(float(gap) / 4.0)
            scored = {
                "normalized": normalized,
                "raw_value": f"{float(gap):.2f} kgCO2e/sf",
                "explanation": _berdo_sentence(name, bid, values, flags, urls.get("berdo_gap_vs_first_standard_kgco2e_sf", "")),
            }
        elif key == "flood_exposure":
            ordinal = values.get("flood_exposure_ordinal")
            if ordinal is None:
                continue
            normalized = clamp(float(ordinal) / 3.0)
            scored = {
                "normalized": normalized,
                "raw_value": int(ordinal),
                "explanation": _flood_sentence(name, bid, values, urls.get("flood_exposure_ordinal", "")),
            }
        elif key == "deferral_equity":
            pct = values.get("dese_high_needs_pct")
            if pct is None:
                continue
            normalized = clamp(float(pct) / 100.0)
            scored = {
                "normalized": normalized,
                "raw_value": f"{float(pct):.1f}% high-needs",
                "explanation": _equity_sentence(name, bid, float(pct), urls.get("dese_high_needs_pct", "")),
            }
        else:
            continue
        usable += 1
        scored["bid"] = bid
        scored["name"] = name
        if best is None or scored["normalized"] > best["normalized"] or (
            scored["normalized"] == best["normalized"] and bid > best["bid"]
        ):
            best = scored
    if best is None:
        return None
    if len(bids) > 1:
        best["explanation"] = (
            f"Among {len(bids)} matched buildings, the highest reading is {best['name']} ({best['bid']}): "
            + best["explanation"][0].lower()
            + best["explanation"][1:]
        )
    return best


def _berdo_dollars(bids: list[str], by_id: dict) -> tuple[int | None, bool, int]:
    seen: set[str] = set()
    total = 0
    shared = False
    found = False
    for bid in bids:
        row = by_id.get(bid)
        if row is None:
            continue
        values = row["values"]
        if _shared_berdo(row.get("flags") or []):
            shared = True
        amount = values.get("berdo_acp_usd_annual_first_standard")
        if amount is None:
            continue
        property_key = values.get("berdo_property_key") or bid
        if property_key in seen:
            continue
        seen.add(property_key)
        total += int(amount)
        found = True
    if not found:
        return None, shared, 0
    return total, shared, len(seen)


def _display_from_building(bid: str | None, by_id: dict) -> dict:
    empty = {
        "heat_afternoon_heat_index_f": None,
        "mbta_nearest_rapid_transit_m": None,
        "mbta_nearest_rapid_transit_stop": None,
        "mbta_nearest_rapid_transit_line": None,
        "scored": False,
    }
    if not bid or bid not in by_id:
        return empty
    values = by_id[bid]["values"]
    empty.update(
        {
            "heat_afternoon_heat_index_f": values.get("heat_afternoon_heat_index_f"),
            "mbta_nearest_rapid_transit_m": values.get("mbta_nearest_rapid_transit_m"),
            "mbta_nearest_rapid_transit_stop": values.get("mbta_nearest_rapid_transit_stop"),
            "mbta_nearest_rapid_transit_line": values.get("mbta_nearest_rapid_transit_line"),
        }
    )
    return empty


def attach_enrichment(projects: list[dict], enrichment: dict, buildings: dict[str, dict]) -> None:
    """Add BERDO, flood, and high-needs. Missing readings are dropped, not scored as zero."""
    by_id = enrichment["by_id"]
    urls = enrichment["urls"]
    for project in projects:
        bids = list(project.get("building_ids") or [])
        project["display"] = _display_from_building(project.get("building_id"), by_id)
        dollars, shared, properties = _berdo_dollars(bids, by_id)
        project["berdo_acp_usd_annual"] = dollars
        project["berdo_payment_is_campus"] = shared
        project["berdo_property_count"] = properties
        if len(bids) > 1:
            project["data_flags"].append(
                "building_id is one pin: the campus primary when one was already set, otherwise the "
                "largest matched building by floor area. BERDO, flood, and high-needs use the maximum "
                "across the matched buildings, not an average."
            )
        present: list[tuple[str, Decimal, dict]] = []
        for key, nominal in EXTERNAL_WEIGHTS.items():
            scored = _max_enrichment(key, bids, by_id, urls, buildings)
            if scored is not None:
                present.append((key, nominal, scored))
        if not present:
            _scale_factor_weights(project, Decimal("1") / FACILITY_SHARE)
            project["data_flags"].append(
                "BERDO, flood, and high-needs are left out of this score and the other weights are "
                "renormalized to 1. They are not entered as zero. This project has no matched building "
                "with those readings."
            )
            rescore(project)
            continue
        nominal_sum = sum((nominal for _, nominal, _ in present), Decimal("0"))
        for key, nominal, scored in present:
            weight = (nominal / nominal_sum) * (Decimal("1") - FACILITY_SHARE)
            _append_enrichment_factor(project, key, weight, scored)
        if len(present) < len(EXTERNAL_WEIGHTS):
            missing = [LABELS[key] for key in EXTERNAL_WEIGHTS if key not in {item[0] for item in present}]
            project["data_flags"].append(
                "Missing enrichment readings were left out and the BERDO, flood, and high-needs weights "
                "were renormalized across the readings that exist (" + "; ".join(missing) + " omitted). "
                "The facility-condition block stays at 68 percent. A missing reading is not a zero."
            )
        rescore(project)


def rescore(project: dict) -> None:
    exact = sum(
        (factor["weight"] * factor["normalized"] for factor in project["risk"]["factors"]),
        Decimal("0"),
    ) * 100
    score = exact.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    project["risk"]["score"] = score
    project["risk"]["tier"] = tier_for(score)
    project["_exact_score"] = exact


def attach_cost_model(projects: list[dict], model: dict, weights: dict[str, Decimal]) -> None:
    by_id = model["by_id"]
    ours = {project["project_id"] for project in projects}
    missing = sorted(ours - set(by_id))
    extra = sorted(set(by_id) - ours)
    if missing or extra:
        raise SystemExit(f"cost_model.json project ids do not match. Missing {missing}. Extra {extra}.")
    delays = [int(by_id[project["project_id"]]["cost_of_delay_usd"]["3yr"]) for project in projects]
    max_delay = max(delays) if delays else 1
    if max_delay <= 0:
        max_delay = 1
    weight = weights["cost_of_delay_3yr"]
    for project in projects:
        row = by_id[project["project_id"]]
        theirs = int(row["capital_plan_usd"])
        mine = int(project["cost"]["capital_plan_usd"])
        if abs(mine - theirs) > 1:
            project["data_flags"].append(
                f"FY27 capital_plan_usd {usd(mine)} differs from output/cost_model.json {usd(theirs)}."
            )
        delay = int(row["cost_of_delay_usd"]["3yr"])
        escalated = int(row["escalated_usd"])
        reimbursement = int(row["msba_reimbursement_usd"])
        net_city = int(row["net_city_cost_usd"])
        project["cost"]["escalated_usd"] = escalated
        project["cost"]["msba_reimbursement_usd"] = reimbursement
        project["cost"]["net_city_cost_usd"] = net_city
        project["cost"]["cost_of_delay_3yr_usd"] = delay
        project["cost_of_delay_3yr_rank"] = int(row["cost_of_delay_3yr_rank"])
        project["cost"]["basis"] += (
            f" From output/cost_model.json, the escalated gross is {usd(escalated)}, "
            f"expected MSBA reimbursement is {usd(reimbursement)}, and net cost to the city is {usd(net_city)}. "
            f"Waiting three years adds {usd(delay)}. "
            f"The allocation still charges the planning cost above, not the net."
        )
        if "output/cost_model.json" not in project["cost"]["sources"]:
            project["cost"]["sources"].append("output/cost_model.json")
        drivers = row.get("delay_drivers") or []
        simulated = any(bool(driver.get("is_simulated")) for driver in drivers)
        norm = q4(delay / max_delay)
        if simulated:
            sim_clause = ", and the repair-bill slice is simulated rather than a work-order history"
        else:
            sim_clause = ", with no simulated repair slice on this project"
        explanation = (
            f"Waiting three years adds {usd(delay)} in city escalation and, where the cost model counted them, "
            f"repair bills, energy, and BERDO payments, which is {float(norm):.0%} of the largest "
            f"three-year delay in this plan ({usd(max_delay)}){sim_clause}."
        )
        contribution = (weight * norm * Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        project["risk"]["factors"].append(
            {
                "key": "cost_of_delay_3yr",
                "label": LABELS["cost_of_delay_3yr"],
                "weight": weight,
                "raw_value": delay,
                "normalized": norm,
                "contribution": contribution,
                "source_file": "output/cost_model.json",
                "source_is_simulated": simulated,
                "explanation": explanation,
            }
        )
        rescore(project)


def build_projects() -> tuple[list[dict], dict]:
    fy27 = load_fy27()
    missing = sorted(set(fy27) - set(CATALOG))
    extra = sorted(set(CATALOG) - set(fy27))
    if missing or extra:
        raise SystemExit(
            "Project catalog does not match PUBLIC_capital_plan_fy27.csv BPS project numbers. "
            f"Missing from catalog: {missing}. Extra in catalog: {extra}."
        )
    history = load_history()
    buildings = load_buildings()
    attributes = load_attributes()
    systems = load_systems()
    work_orders = load_work_orders()
    enrollment_history = load_enrollment_history()
    projections = load_projections()
    cost_options = load_cost_options()
    msba_rows = load_msba()

    for row in CATALOG.values():
        for bid in row["buildings"]:
            if bid not in buildings:
                raise SystemExit(f"Unknown building id in catalog: {bid}")
        primary = row.get("primary_building_id")
        if primary and primary not in row["buildings"]:
            raise SystemExit(f"primary_building_id {primary} is not in buildings")

    rate_cap = work_order_cap(work_orders, list(buildings))
    enrollment_records, ambiguous_enrollment = prepare_enrollment(
        buildings, attributes, enrollment_history, projections
    )

    # Per-building factor scores, then medians for districtwide projects.
    per_building: dict[str, dict[str, dict | None]] = {}
    for bid, building in buildings.items():
        per_building[bid] = {
            "building_condition": score_condition(building),
            "systems_health": score_systems(systems.get(bid, [])),
            "building_age": score_age(building),
            "work_order_pressure": score_work_orders(work_orders.get(bid, []), rate_cap),
            "enrollment_mismatch": score_enrollment(enrollment_records.get(bid)),
            "energy_intensity": score_energy(building),
            "equity_need": score_equity(building),
        }

    pools: dict[str, list[dict]] = {}
    for key in (
        "building_condition",
        "systems_health",
        "building_age",
        "work_order_pressure",
        "enrollment_mismatch",
        "energy_intensity",
        "equity_need",
    ):
        pool = []
        for bid, scores in per_building.items():
            score = scores[key]
            if score is None:
                continue
            pool.append({**score, "building_id": bid, "name": buildings[bid]["name"]})
        if not pool:
            raise SystemExit(f"No buildings scored for {key}")
        pools[key] = pool

    condition_counts: dict[str, int] = defaultdict(int)
    for building in buildings.values():
        condition_counts[building["condition"] or "Not Assessed"] += 1

    projects = []
    cost_model = load_cost_model()
    enrichment = load_enrichment()
    weights = weights_for(cost_model is not None, enrichment is not None)
    unrounded_sum = Decimal("0")
    for project_id in sorted(fy27):
        record = fy27[project_id]
        unrounded_sum += record["budget_exact"]
        meta = CATALOG[project_id]
        plan = planning_cost(record, history.get(project_id, {}))
        band = simulated_band(meta["cost_option"], meta["buildings"], cost_options)
        estimate_low = plan["low"]
        estimate_high = plan["high"]
        if band:
            estimate_low = min(estimate_low, band[0])
            estimate_high = max(estimate_high, band[1])
        basis, sources = cost_basis(record, plan, band, meta["cost_option"])

        flags: list[str] = list(meta["notes"])
        if not meta["buildings"]:
            flags.append(
                "No building in the 141-building inventory is scored for this project. "
                "Building-level factors use the district median."
            )
        if record["location_rows"] > 1:
            flags.append(
                f"The FY27 file repeats this project on {record['location_rows']} location rows "
                f"with the same total budget. The budget is counted once."
            )
        if plan["slip"]:
            flags.append(
                f"Planning cost uses {usd(plan['total'])} from the FY{str(plan['peak_year'])[2:]} "
                f"capital plan because the FY27 line ({usd(plan['fy27'])}, status {record['status']}) "
                f"is less than half that earlier published budget."
            )
        if band:
            flags.append(
                f"Estimate band includes simulated '{meta['cost_option']}' costs. "
                f"Those figures are not city bids and are not the amount charged."
            )
        if not record["description"]:
            flags.append("The FY27 project description is blank.")
        ambiguous_here = [bid for bid in meta["buildings"] if bid in ambiguous_enrollment]
        if ambiguous_here:
            flags.append(
                "DESE enrollment on the derived building table is shared with a different school for "
                + ", ".join(ambiguous_here)
                + ". Those headcounts were not used in the enrollment factor. School labels use the BuildBPS name, not the DESE name."
            )
        if "BPS-037" in meta["buildings"] or "BPS-121" in meta["buildings"]:
            flags.append(
                "Labels use the BuildBPS building name. BPS-037 (Kenny) and BPS-121 (UP Academy Holland) "
                "share the DESE name Holland Elementary, which is not used."
            )
        shared_berdo = [bid for bid in meta["buildings"] if bid in BERDO_SHARED]
        if shared_berdo:
            flags.append(
                "BERDO 2023 energy and emissions are copied across two buildings for "
                + ", ".join(shared_berdo)
                + ". The energy factor uses that copied intensity and says so. "
                + "GHG_MTCO2E_2023 is kilograms despite the metric-ton name, and this score does not use it."
            )
        msba = msba_flag(meta["msba_queries"], msba_rows)
        if msba:
            flags.append(msba)

        factors = []
        for key in weights:
            if key == "cost_of_delay_3yr" or key in EXTERNAL_WEIGHTS:
                continue
            if key == "cost_uncertainty":
                chosen = score_cost_uncertainty(project_id, plan["fy27"], history.get(project_id, {}))
            else:
                scored_pairs = [
                    (buildings[bid], per_building[bid][key]) for bid in meta["buildings"]
                ]
                before = len(flags)
                chosen = choose_factor(key, scored_pairs, pools, flags)
                # Drop the generic median flag when the project already has the no-building flag.
                if not meta["buildings"] and len(flags) > before:
                    flags.pop()
            norm = q4(chosen["normalized"])
            weight = weights[key]
            contribution = (weight * norm * Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            factors.append(
                {
                    "key": key,
                    "label": LABELS[key],
                    "weight": weight,
                    "raw_value": chosen["raw_value"],
                    "normalized": norm,
                    "contribution": contribution,
                    "source_file": chosen["source_file"],
                    "source_is_simulated": bool(chosen["source_is_simulated"]),
                    "explanation": chosen["explanation"],
                }
            )

        exact = sum((factor["weight"] * factor["normalized"] for factor in factors), Decimal("0")) * 100
        score = exact.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        bids = meta["buildings"]
        if bids:
            named = ", ".join(f"{bid} ({buildings[bid]['name']})" for bid in bids)
            flags.append(f"Buildings scored: {named}.")
        # Stable, unique flags.
        deduped_flags = list(dict.fromkeys(flags))

        projects.append(
            {
                "project_id": project_id,
                "project_name": record["project_name"],
                "school_name": meta["school_name"],
                "building_id": building_id_for(meta, buildings),
                "building_ids": list(meta["buildings"]),
                "sites": list(record["locations"]),
                "neighborhood": neighborhood_for(meta, buildings),
                "project_type": meta["project_type"],
                "needs_building_program": meta["needs_building_program"],
                "description": record["description"],
                "status": record["status"],
                "sub_category": record["sub_category"],
                "locations": record["locations"],
                "cost": {
                    "total_usd": plan["total"],
                    "capital_plan_usd": plan["fy27"],
                    "estimate_low_usd": estimate_low,
                    "estimate_high_usd": estimate_high,
                    "basis": basis,
                    "sources": sources,
                },
                "risk": {
                    "score": score,
                    "rank": 0,
                    "tier": tier_for(score),
                    "factors": factors,
                },
                "data_flags": deduped_flags,
                "brief_path": f"output/briefs/{project_id}.md",
                "_exact_score": exact,
            }
        )

    if cost_model is not None:
        attach_cost_model(projects, cost_model, weights)
    if enrichment is not None:
        attach_enrichment(projects, enrichment, buildings)

    projects.sort(key=lambda item: (-item["risk"]["score"], item["project_id"]))
    for index, project in enumerate(projects, start=1):
        project["risk"]["rank"] = index
        project["risk"]["tier"] = tier_for(project["risk"]["score"])

    budget = sum(project["cost"]["capital_plan_usd"] for project in projects)
    meta_out = {
        "budget_total_usd": budget,
        "unrounded_bps_sum": unrounded_sum,
        "row_count_bps": sum(fy27[pid]["location_rows"] for pid in fy27),
        "rate_cap": rate_cap,
        "condition_counts": dict(condition_counts),
        "building_count": len(buildings),
        "weights": weights,
        "cost_model_joined": cost_model is not None,
        "enrichment_joined": enrichment is not None,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }
    return projects, meta_out


def allocate(projects: list[dict], budget: int) -> dict:
    remaining = budget
    cumulative = 0
    funded = []
    deferred = []
    for project in projects:
        amount = project["cost"]["total_usd"]
        rank = project["risk"]["rank"]
        if amount <= remaining:
            cumulative += amount
            remaining -= amount
            funded.append(
                {
                    "project_id": project["project_id"],
                    "amount_usd": amount,
                    "cumulative_usd": cumulative,
                    "rank": rank,
                }
            )
        else:
            if remaining == 0:
                reason = (
                    f"The FY27 BPS envelope of {usd(budget)} is fully allocated to higher-risk projects. "
                    f"This project's planning cost is {usd(amount)}."
                )
            else:
                reason = (
                    f"Planning cost of {usd(amount)} does not fit in the {usd(remaining)} still unallocated "
                    f"after higher-risk projects were funded from the {usd(budget)} FY27 BPS envelope. "
                    f"Skipped, not a judgment that the project is unworthy. The next project that fits is still considered."
                )
            deferred.append(
                {
                    "project_id": project["project_id"],
                    "amount_usd": amount,
                    "rank": rank,
                    "reason": reason,
                }
            )
    cut = min((item["rank"] for item in deferred), default=0)
    funded_sum = sum(item["amount_usd"] for item in funded)
    deferred_sum = sum(item["amount_usd"] for item in deferred)
    planning_total = funded_sum + deferred_sum
    restored = []
    for project in projects:
        added = project["cost"]["total_usd"] - project["cost"]["capital_plan_usd"]
        if added > 0:
            restored.append(
                {
                    "project_id": project["project_id"],
                    "capital_plan_usd": project["cost"]["capital_plan_usd"],
                    "planning_cost_usd": project["cost"]["total_usd"],
                    "added_usd": added,
                }
            )
    restored.sort(key=lambda item: item["project_id"])
    restored_sum = sum(item["added_usd"] for item in restored)
    names = ", ".join(
        f"{item['project_id']} (+{usd(item['added_usd'])})" for item in restored
    ) or "none"
    reconciliation = (
        f"No project is in both lists. Funded planning cost {usd(funded_sum)} plus what is left "
        f"unallocated {usd(remaining)} equals the FY27 envelope {usd(budget)}. "
        f"Funded planning cost plus deferred planning cost {usd(deferred_sum)} equals "
        f"{usd(planning_total)}, the sum of planning costs, not a second copy of the envelope. "
        f"Deferred amounts are not escalated construction costs and they are not the MSBA net. "
        f"The planning-cost total is {usd(restored_sum)} above the envelope because "
        f"{len(restored)} study or design lines are charged at a higher budget the city already published "
        f"in FY24, FY25, or FY26 ({names}). Those restored dollars are inside the funded list, "
        f"which is why other projects' planning costs do not fit. "
        f"Adding the {len(funded)} funded dollars to the {len(deferred)} deferred dollars and comparing the sum to the envelope "
        f"mixes the envelope with the larger planning-cost total."
    )
    return {
        "budget_total_usd": budget,
        "capital_plan_total_usd": budget,
        "planning_cost_total_usd": planning_total,
        "funded_planning_cost_usd": funded_sum,
        "deferred_planning_cost_usd": deferred_sum,
        "restored_above_fy27_usd": restored_sum,
        "restored_study_lines": restored,
        "reconciliation": reconciliation,
        "method": (
            "Rank the 39 BPS project numbers by risk score, highest first, breaking ties by project number. "
            "Walk down that list and fund a project when its planning cost fits in what remains of the "
            f"FY27 BPS envelope ({usd(budget)}). Planning cost is the FY27 published total_budget, counted once "
            "per project number, except when the FY27 status is still a study or design line and that amount "
            "is less than half the highest budget the city published for the same project number in FY24, FY25, "
            "or FY26. In that case the earlier published budget is charged, because the line was cut back toward "
            "a study and the building did not get cheaper in this file. If a project does not fit, skip it, "
            "record the remaining balance in the reason, and try the next project. Simulated repair, renovation, "
            "and replacement ranges are not charged. Escalated cost and net cost to the city are not charged either. "
            "This is a screen for the School Committee, not a vote. "
            "See reconciliation for why funded dollars plus deferred dollars exceed the envelope: "
            "those lists sum planning costs, and six study lines are charged above their FY27 appropriation."
        ),
        "funded": funded,
        "deferred": deferred,
        "cut_line_rank": cut,
        "unallocated_usd": remaining,
    }


def budget_source(meta: dict) -> str:
    rounded = meta["budget_total_usd"]
    exact = meta["unrounded_bps_sum"]
    return (
        "PUBLIC_capital_plan_fy27.csv, rows where department is Boston Public Schools, "
        f"one total_budget per project_number ({len(CATALOG)} projects). "
        f"The unrounded sum of those published totals is ${exact}. "
        f"Whole dollars rounded half-up sum to ${rounded:,}. "
        "The hackathon brief's $605,000,000 does not appear in this file. "
        f"The file has {meta['row_count_bps']} BPS location rows, not {len(CATALOG)} projects, "
        "because multi-site projects repeat the full total_budget on every row. "
        "Summing those rows double-counts and produces $659,927,256.10, which is the figure in "
        "SIMULATED_district_context.json (51 projects, $659,927,256). This pipeline does not use that double-counted total."
    )


def json_ready(value):
    if isinstance(value, Decimal):
        integral = value.to_integral()
        if value == integral:
            return int(integral)
        return float(value)
    if isinstance(value, dict):
        return {key: json_ready(item) for key, item in value.items() if not key.startswith("_")}
    if isinstance(value, list):
        return [json_ready(item) for item in value]
    return value


def sanity(projects: list[dict], allocation: dict, payload: dict) -> None:
    errors = []
    boston = department_name() == "Boston Public Schools"
    if boston and len(projects) != 39:
        errors.append(f"expected 39 projects, found {len(projects)}")
    if projects:
        weight_sum = sum((factor["weight"] for factor in projects[0]["risk"]["factors"]), Decimal("0"))
        if weight_sum != Decimal("1.00") and abs(weight_sum - Decimal("1")) > Decimal("0.0001"):
            errors.append(f"weights sum to {weight_sum}")
    ranks = [project["risk"]["rank"] for project in projects]
    if ranks != list(range(1, len(projects) + 1)):
        errors.append(f"ranks are not 1..n in order: {ranks}")
    funded_ids = [item["project_id"] for item in allocation["funded"]]
    deferred_ids = [item["project_id"] for item in allocation["deferred"]]
    if sorted(funded_ids + deferred_ids) != sorted(project["project_id"] for project in projects):
        errors.append("funded plus deferred does not cover every project exactly once")
    funded_sum = sum(item["amount_usd"] for item in allocation["funded"])
    deferred_sum = sum(item["amount_usd"] for item in allocation["deferred"])
    planning_total = sum(project["cost"]["total_usd"] for project in projects)
    capital_total = sum(project["cost"]["capital_plan_usd"] for project in projects)
    if funded_sum + allocation["unallocated_usd"] != allocation["budget_total_usd"]:
        errors.append(
            f"funded {funded_sum} + unallocated {allocation['unallocated_usd']} "
            f"!= budget {allocation['budget_total_usd']}"
        )
    if funded_sum + deferred_sum != planning_total:
        errors.append(f"funded + deferred {funded_sum + deferred_sum} != planning total {planning_total}")
    if capital_total != allocation["budget_total_usd"]:
        errors.append("capital plan lines do not sum to the envelope")
    if allocation.get("planning_cost_total_usd") != planning_total:
        errors.append("allocation planning_cost_total_usd does not match projects")
    if allocation.get("funded_planning_cost_usd") != funded_sum:
        errors.append("funded_planning_cost_usd mismatch")
    if allocation.get("deferred_planning_cost_usd") != deferred_sum:
        errors.append("deferred_planning_cost_usd mismatch")
    restored = sum(
        project["cost"]["total_usd"] - project["cost"]["capital_plan_usd"] for project in projects
    )
    if allocation.get("restored_above_fy27_usd") != restored:
        errors.append("restored_above_fy27_usd mismatch")
    if planning_total - capital_total != restored:
        errors.append("planning total minus envelope is not the restored study lines")
    if not allocation.get("reconciliation"):
        errors.append("allocation is missing the reconciliation note")
    if allocation["budget_total_usd"] != payload["budget_total_usd"]:
        errors.append("budget mismatch between projects and allocation")
    running = 0
    for item in allocation["funded"]:
        running += item["amount_usd"]
        if running != item["cumulative_usd"]:
            errors.append(f"cumulative mismatch at {item['project_id']}")
        if running > allocation["budget_total_usd"]:
            errors.append("cumulative exceeds budget")
    for project in projects:
        factors = project["risk"]["factors"]
        weight_sum = sum((factor["weight"] for factor in factors), Decimal("0"))
        if abs(weight_sum - Decimal("1")) > Decimal("0.0001"):
            errors.append(f"{project['project_id']} weights sum to {weight_sum}")
        if boston and not str(project["project_id"]).startswith("CPS"):
            errors.append(f"project_id is not a capital-plan number: {project['project_id']}")
        if not isinstance(project.get("sites"), list):
            errors.append(f"{project['project_id']} missing sites")
        stability = project.get("rank_stability") or {}
        for key in ("p10_rank", "median_rank", "p90_rank", "pct_in_top10", "pct_funded"):
            if key not in stability:
                errors.append(f"{project['project_id']} missing rank_stability.{key}")
        if stability and not (stability["p10_rank"] <= stability["median_rank"] <= stability["p90_rank"]):
            errors.append(f"{project['project_id']} rank percentiles are out of order")
        exact = Decimal("0")
        for factor in factors:
            source = factor["source_file"]
            if not (
                source.startswith("data/schools/")
                or source in {"output/cost_model.json", ENRICH_SOURCE}
            ):
                errors.append(f"{project['project_id']} {factor['key']} missing source")
            if not factor["explanation"] or not factor["explanation"].endswith("."):
                errors.append(f"{project['project_id']} {factor['key']} explanation")
            norm = factor["normalized"]
            if norm < 0 or norm > 1:
                errors.append(f"{project['project_id']} {factor['key']} normalized {norm}")
            if factor["source_is_simulated"] not in (True, False):
                errors.append("simulated flag type")
            if factor["key"] in SIMULATED_FACTORS and not factor["source_is_simulated"]:
                # Enrollment may fall back to the public history file for a building.
                if factor["key"] != "enrollment_mismatch":
                    errors.append(f"{project['project_id']} {factor['key']} should be simulated")
            exact += factor["weight"] * factor["normalized"]
            for field in ("weight", "normalized", "contribution"):
                if isinstance(factor[field], float) and not math.isfinite(factor[field]):
                    errors.append("NaN in factor")
        score = project["risk"]["score"]
        if score < 0 or score > 100:
            errors.append(f"score out of range {project['project_id']} {score}")
        recomputed = (exact * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if recomputed != score:
            errors.append(f"{project['project_id']} score {score} != {recomputed}")
        if project["cost"]["total_usd"] < 0:
            errors.append("negative cost")
        if not project["cost"]["basis"] or not project["cost"]["sources"]:
            errors.append("cost basis or sources empty")
        brief = OUT_DIR / "briefs" / f"{project['project_id']}.md"
        if not brief.exists():
            errors.append(f"missing brief {brief}")
        flag_text = " ".join(project["data_flags"])
        if "North Adams" in flag_text or "Greylock" in flag_text:
            errors.append(f"{project['project_id']} MSBA matcher included a non-Boston district")
    if "605" not in payload["budget_source"] or "PUBLIC_capital_plan_fy27.csv" not in payload["budget_source"]:
        errors.append("budget_source does not explain the $605M discrepancy")
    if errors:
        raise SystemExit("Sanity checks failed:\n- " + "\n- ".join(errors))


STABILITY_DRAWS = 2000
STABILITY_SEED = 20261205


def _nearest_rank(values: list[int], fraction: float) -> int:
    """Nearest-rank percentile. Rank 1 is the highest risk."""
    ordered = sorted(values)
    index = math.ceil(fraction * len(ordered)) - 1
    index = max(0, min(len(ordered) - 1, index))
    return ordered[index]


def apply_rank_stability(projects: list[dict], allocation: dict, budget: int) -> None:
    """2,000 seeded draws. Weights move ±25%, then renormalize. Simulated scores move ±10%."""
    rng = random.Random(STABILITY_SEED)
    snapshot = []
    for project in projects:
        factors = []
        for factor in project["risk"]["factors"]:
            factors.append(
                (
                    factor["weight"],
                    factor["normalized"],
                    bool(factor["source_is_simulated"]),
                )
            )
        snapshot.append((project["project_id"], int(project["cost"]["total_usd"]), factors))
    rank_draws: dict[str, list[int]] = {item[0]: [] for item in snapshot}
    funded_draws = {item[0]: 0 for item in snapshot}
    top10_draws = {item[0]: 0 for item in snapshot}
    for _ in range(STABILITY_DRAWS):
        scored = []
        for project_id, cost, factors in snapshot:
            weights = []
            norms = []
            for weight, normalized, simulated in factors:
                weights.append(weight * (Decimal("1") + Decimal(str(rng.uniform(-0.25, 0.25)))))
                if simulated:
                    moved = normalized * (Decimal("1") + Decimal(str(rng.uniform(-0.10, 0.10))))
                    if moved < 0:
                        moved = Decimal("0")
                    elif moved > 1:
                        moved = Decimal("1")
                    norms.append(moved)
                else:
                    norms.append(normalized)
            weight_sum = sum(weights, Decimal("0"))
            score = sum((weight / weight_sum) * norm for weight, norm in zip(weights, norms))
            scored.append((score, project_id, cost))
        scored.sort(key=lambda item: (-item[0], item[1]))
        remaining = budget
        for rank, (_score, project_id, cost) in enumerate(scored, start=1):
            rank_draws[project_id].append(rank)
            if rank <= 10:
                top10_draws[project_id] += 1
            if cost <= remaining:
                remaining -= cost
                funded_draws[project_id] += 1
    robust = []
    swing = []
    for project in projects:
        project_id = project["project_id"]
        draws = rank_draws[project_id]
        pct_top = (Decimal(top10_draws[project_id]) * Decimal(100) / Decimal(STABILITY_DRAWS)).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
        pct_funded = (Decimal(funded_draws[project_id]) * Decimal(100) / Decimal(STABILITY_DRAWS)).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
        project["rank_stability"] = {
            "p10_rank": _nearest_rank(draws, 0.10),
            "median_rank": _nearest_rank(draws, 0.50),
            "p90_rank": _nearest_rank(draws, 0.90),
            "pct_in_top10": pct_top,
            "pct_funded": pct_funded,
        }
        row = {
            "project_id": project_id,
            "pct_funded": pct_funded,
            "median_rank": project["rank_stability"]["median_rank"],
            "base_rank": project["risk"]["rank"],
        }
        if pct_funded >= Decimal("90"):
            robust.append(row)
        elif pct_funded >= Decimal("10"):
            swing.append(row)
    allocation["robust_funded"] = robust
    allocation["swing_projects"] = swing
    allocation["rank_stability_draws"] = STABILITY_DRAWS
    allocation["rank_stability_seed"] = STABILITY_SEED


def main() -> None:
    if not SCHOOLS.exists():
        raise SystemExit(
            f"Schools data not found at {SCHOOLS}. Run: bash scripts/fetch_data.sh"
        )
    projects, meta = build_projects()
    allocation = allocate(projects, meta["budget_total_usd"])
    apply_rank_stability(projects, allocation, meta["budget_total_usd"])
    source = budget_source(meta)
    weights_out = meta["weights"]
    payload = {
        "generated_at": meta["generated_at"],
        "budget_total_usd": meta["budget_total_usd"],
        "budget_source": source,
        "weights": weights_out,
        "projects": projects,
    }
    out_dir = OUT_DIR
    briefs = out_dir / "briefs"
    briefs.mkdir(parents=True, exist_ok=True)
    write_documents(ROOT, projects, allocation, meta, source, out_dir=out_dir)
    sanity(projects, allocation, payload)

    public_payload = json_ready(payload)
    public_allocation = json_ready(allocation)
    (out_dir / "projects.json").write_text(
        json.dumps(public_payload, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "allocation.json").write_text(
        json.dumps(public_allocation, indent=2) + "\n", encoding="utf-8"
    )
    # Re-check the on-disk JSON for NaN and weight sum.
    disk = json.loads((out_dir / "projects.json").read_text(encoding="utf-8"))
    if abs(sum(disk["weights"].values()) - 1) > 1e-9:
        raise SystemExit(f"on-disk weights sum to {sum(disk['weights'].values())}")
    text = (out_dir / "projects.json").read_text(encoding="utf-8")
    if "NaN" in text or "Infinity" in text:
        raise SystemExit("NaN in projects.json")

    funded_sum = sum(item["amount_usd"] for item in allocation["funded"])
    deferred_sum = sum(item["amount_usd"] for item in allocation["deferred"])
    print(f"projects {len(projects)}")
    print(f"budget_total_usd {meta['budget_total_usd']}")
    print(f"unrounded {meta['unrounded_bps_sum']}")
    print(f"bps location rows {meta['row_count_bps']}")
    print(f"work-order cap {meta['rate_cap']:.2f}/year")
    tiers: dict[str, int] = defaultdict(int)
    for project in projects:
        tiers[project["risk"]["tier"]] += 1
    print("tiers", dict(tiers))
    print(f"funded {len(allocation['funded'])} {usd(funded_sum)}")
    print(f"deferred {len(allocation['deferred'])} {usd(deferred_sum)}")
    print(f"unallocated {usd(allocation['unallocated_usd'])} cut_line_rank {allocation['cut_line_rank']}")
    print("top 10:")
    for project in projects[:10]:
        print(
            f"  {project['risk']['rank']:2} {project['project_id']} "
            f"{project['risk']['score']} {project['risk']['tier']:8} "
            f"{usd(project['cost']['total_usd']):>14} {project['project_name'][:48]}"
        )


if __name__ == "__main__":
    main()
