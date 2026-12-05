"""Choose capital-plan projects that need a building program, and bind each to a building."""

from __future__ import annotations

import csv
import math
from pathlib import Path

from architect.standards import SELECTION_RULE

# Bindings are the join from a capital-plan project_number to a BPS building and,
# where the operating school is not the building the pin sits on, to the DESE org
# that actually holds the students. Each note is the evidence for that join.
BINDINGS = {
    "CPS25087": {
        "school_name": "Allston Elementary School",
        "building_id": "BPS-081B",
        "org_codes": ["00350013"],
        "mode": "historical_pk6",
        "level": "elementary",
        "notes": [
            "The FY27 capital plan has no design enrollment and no map pin. The description places a new preK-6 school on the Jackson/Mann site, which is BPS-081B in DERIVED_school_buildings.",
            "Jackson-Mann (DESE 00350013) last appears in PUBLIC_enrollment_history in SY2022 and has no row in SIMULATED_enrollment_projection. Design enrollment is the SY2022 count in PK through grade 6 only, because the new school is preK-6 and grades 7-8 are outside that program.",
            "BPS-081A Horace Mann (still enrolled) and BPS-081B are published with the same site acreage. The concept uses that shared site rectangle. It does not relocate Horace Mann.",
        ],
    },
    "CPS24887": {
        "school_name": "Blackstone Elementary School",
        "building_id": "BPS-079",
        "org_codes": ["00350390"],
        "mode": "projection_2032",
        "level": "elementary",
        "notes": [
            "Blackstone Elementary (DESE 00350390) is the school on BPS-079. The capital-plan pin (42.340829, -71.07208) sits on that building.",
            "SY2026 enrollment is PK through grade 6. The simulated G6_8 band tracks grade 6; grades 7 and 8 are not added, because the school does not enroll them.",
        ],
    },
    "CPS25051": {
        "school_name": "Madison Park Technical Vocational High School",
        "building_id": "BPS-116",
        "org_codes": ["00350537"],
        "mode": "projection_2032",
        "level": "vocational",
        "notes": [
            "Madison Park (DESE 00350537) occupies BPS-116. The capital-plan pin (42.33178, -71.0908) matches that building. MSBA project 202500350537 is the Core Program entry.",
            "The published site acreage matches O'Bryant (BPS-101). The site rectangle is the shared campus, not a lot assigned only to Madison Park.",
            "Chapter 74 shop names are the programs BPS lists for Madison Park. Shop areas are planning allowances; 963 CMR 2.09 reviews vocational space case by case.",
        ],
    },
    "CPS25090": {
        "school_name": "Roxbury Elementary School",
        "building_id": None,
        "org_codes": [],
        "mode": "roxbury_median",
        "level": "elementary",
        "notes": [
            "The capital plan names a new preK-6 school and names no site, no building, and no enrollment. building_id is null.",
            "Design enrollment is the median SY2026 enrollment of Roxbury elementary and K-8 schools that enroll at least through grade 3, one count per DESE org. It is a real-data prototype for a school the plan does not size, not a forecast and not a simulated figure.",
        ],
    },
    "CPS25252": {
        "school_name": "Ruth Batson Academy",
        "building_id": "BPS-068",
        "org_codes": ["00350558"],
        "mode": "projection_2032",
        "level": "secondary",
        "notes": [
            "The capital-plan pin (42.31768, -71.04364) is about 40 meters from BPS-068, the McCormack building at 315 Mt Vernon Street. PUBLIC_schools_directory lists Ruth Batson Academy (DESE 00350558) at that same address.",
            "DERIVED_school_buildings currently joins the Ruth Batson DESE name to BPS-110A in Hyde Park and leaves BPS-068 on the retired McCormack org (00350179). This program follows the directory address and the capital-plan pin, not that join. MSBA id 202400350179 encodes school 0179, the McCormack code.",
            "Enrollment and the simulated projection use DESE 00350558, the operating 7-12 school.",
        ],
    },
    "CPS25255": {
        "school_name": "Shaw-Taylor Elementary School",
        "building_id": "BPS-088",
        "org_codes": ["00350014"],
        "mode": "projection_2032",
        "level": "elementary",
        "notes": [
            "Shaw-Taylor (DESE 00350014) is published in PUBLIC_schools_directory at 429 Norfolk Street, which is BPS-088. DERIVED_school_buildings joins the SY2026 enrollment to that building.",
            "The capital-plan pin (42.2779, -71.07752) falls on the Taylor building, BPS-006 at 1060 Morton Street, which has no SY2026 school enrollment. The study title names both schools. The program is sized to the Shaw-Taylor student body. BPS-006 is the second building in the study, not a second enrollment.",
        ],
    },
    "CPS25367": {
        "school_name": "Brighton High School",
        "building_id": "BPS-060",
        "org_codes": ["00350505"],
        "mode": "projection_2032",
        "level": "secondary",
        "notes": [
            "Brighton High (DESE 00350505) is BPS-060. The capital-plan pin matches that building.",
            "The FY27 line is $10 million for auditorium, bathroom, HVAC, and roof work tied to enrollment from other school closings. That budget will not build this program. The program is the educational target if the work becomes a whole-school renovation.",
        ],
    },
    "CPS25369": {
        "school_name": "South Boston Education Complex",
        "building_id": "BPS-129",
        "org_codes": ["00350522"],
        "mode": "projection_2032",
        "level": "secondary",
        "notes": [
            "The FY27 description is blank. The title is a renovation of the South Boston Education Complex, which is Excel High (BPS-129, DESE 00350522) in the building file. The capital-plan pin matches that building.",
            "SY2026 enrollment is about 90 students, mostly in grade 12, in a building of roughly 160,000 gross square feet. The program follows that enrollment. It does not invent a larger school the capital plan does not describe.",
        ],
    },
    "CPS25370": {
        "school_name": "Frederick School",
        "building_id": "BPS-062",
        "org_codes": ["00350180", "00350298"],
        "mode": "sum_orgs_2032",
        "level": "elementary",
        "notes": [
            "The project renovates the Lilla Frederick building (BPS-062), which has no SY2026 school, for the merger of Winthrop (DESE 00350180, BPS-073) and Clap (DESE 00350298, BPS-075).",
            "Design enrollment is the sum of those two schools. The Frederick building is not given its old middle-school enrollment.",
            "The published budget is $5.28 million, which is a fit-out and schoolyard, not a full reconstruction of the 144,008 square foot building. The program is the educational target for the merged school.",
        ],
    },
    "CPS25132": {
        "school_name": "West Roxbury Education Complex",
        "building_id": "BPS-011A",
        "org_codes": [],
        "mode": "west_roxbury_7_12",
        "level": "secondary",
        "notes": [
            "The capital-plan pin matches the West Roxbury Education Complex (BPS-011A and BPS-011B, same address and the same published site acreage). building_id is BPS-011A; BPS-011B is the other building on the site.",
            "Both schools that last occupied the complex are closed, and neither has a simulated projection. Design enrollment is not the simulated design capacity.",
            "Grades 7-8 are the SY2026 grade 7 and 8 students in West Roxbury K-8 schools (Kilmer, Lyndon, and Ohrenberger), counted once per DESE org. Grades 9-12 are that grade 7-8 count times the SY2026 district ratio of grades 9-12 to grades 7-8. The high-school grades are a planning ratio, not a simulated projection and not the 2015 enrollment of the closed academies.",
        ],
    },
}


def _read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _qualifies(row: dict) -> tuple[bool, str]:
    if row.get("department") != "Boston Public Schools":
        return False, "not a Boston Public Schools project"
    sub = (row.get("sub_category") or "").strip()
    desc = (row.get("project_description") or "").lower()
    if sub == "MSBA Core":
        return True, "sub_category is MSBA Core (major renovation, addition/renovation, or new construction)"
    if "construction of a new" in desc:
        return True, "description calls for construction of a new school"
    if "demolish and rebuild" in desc:
        return True, "description calls for demolish and rebuild"
    if "major renovation" in desc or "major redesign" in desc:
        return True, "description calls for a major renovation or major redesign"
    number = (row.get("project_number") or "").strip()
    # These three reconfigure a whole school. The published dollars are not a full replacement;
    # the program is the educational target, and each note says so.
    if number == "CPS25367":
        return True, "renovation to house higher enrollment at Brighton High"
    if number == "CPS25369":
        return True, "renovation of the South Boston Education Complex (description blank; building is Excel High)"
    if number == "CPS25370":
        return True, "renovation of the Frederick building for the Winthrop and Clap merger"
    return False, "scope is not new construction, replacement, or a major school redesign"


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    # Equirectangular, accurate enough for a few hundred meters in Boston.
    r = 6371000
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    y = math.radians(lat2 - lat1)
    return r * math.hypot(x, y)


def load_buildings(data: Path) -> dict[str, dict]:
    rows = _read_csv(data / "DERIVED_school_buildings.csv")
    return {row["BUILDING_ID"]: row for row in rows}


def select_projects(data: Path) -> list[dict]:
    """Return one record per qualifying project_number, in plan order."""
    rows = _read_csv(data / "PUBLIC_capital_plan_fy27.csv")
    buildings = load_buildings(data)
    chosen: dict[str, dict] = {}
    order: list[str] = []
    for row in rows:
        ok, reason = _qualifies(row)
        if not ok:
            continue
        pid = row["project_number"].strip()
        if pid not in BINDINGS:
            raise SystemExit(f"Qualifying project {pid} has no building binding. Update architect/select.py.")
        if pid in chosen:
            continue
        binding = BINDINGS[pid]
        building = buildings.get(binding["building_id"]) if binding["building_id"] else None
        pin = _pin_check(row, building)
        record = {
            "project_id": pid,
            "project_name": row["project_title"].strip(),
            "project_description": (row.get("project_description") or "").strip(),
            "sub_category": row.get("sub_category") or "",
            "capital_plan_usd": _money(row.get("total_budget")),
            "publish_status": row.get("publish_status") or "",
            "school_name": binding["school_name"],
            "building_id": binding["building_id"],
            "org_codes": list(binding["org_codes"]),
            "mode": binding["mode"],
            "level": binding["level"],
            "selection_reason": reason,
            "binding_notes": list(binding["notes"]),
            "neighborhood": building["NEIGHBORHOOD"] if building else ("Roxbury" if pid == "CPS25090" else None),
            "address": building["ADDRESS"] if building else None,
            "site_acres": _float(building["SITE_ACRES"]) if building else None,
            "existing_gsf": _int(building["TOTAL_GSF"]) if building else None,
            "year_built": building["YEAR_BUILT"] if building else None,
            "condition_2015": building["OVERALL_BUILDING_CONDITION_2015"] if building else None,
            "building_name": building["SCHOOL_NAME_BUILDBPS"] if building else None,
            "pin_note": pin,
            "shared_site_note": _shared_site_note(binding["building_id"], buildings),
        }
        chosen[pid] = record
        order.append(pid)
    missing = [pid for pid in BINDINGS if pid not in chosen]
    if missing:
        raise SystemExit(f"Expected projects were not selected: {missing}")
    return [chosen[pid] for pid in order]


def _pin_check(row: dict, building: dict | None) -> str | None:
    if not building:
        return None
    try:
        lat = float(row["latitude"])
        lon = float(row["longitude"])
        blat = float(building["LAT"])
        blon = float(building["LON"])
    except (TypeError, ValueError):
        return None
    meters = _distance_m(lat, lon, blat, blon)
    return (
        f"Capital-plan coordinate ({lat:.5f}, {lon:.5f}) is {meters:.0f} m from "
        f"{building['BUILDING_ID']} ({building['ADDRESS']})."
    )


def _shared_site_note(building_id: str | None, buildings: dict[str, dict]) -> str | None:
    if not building_id or building_id not in buildings:
        return None
    acres = _float(buildings[building_id]["SITE_ACRES"])
    if acres is None:
        return None
    others = []
    for bid, row in buildings.items():
        if bid == building_id:
            continue
        other = _float(row["SITE_ACRES"])
        if other is None or abs(other - acres) > 0.001:
            continue
        enrolled = (row.get("ENROLLMENT_SY2026") or "").strip()
        if enrolled:
            others.append(f"{bid} {row['SCHOOL_NAME_BUILDBPS']} (SY2026 enrollment {enrolled})")
        else:
            others.append(f"{bid} {row['SCHOOL_NAME_BUILDBPS']}")
    if not others:
        return None
    return (
        f"Published site acreage {acres:.2f} is identical on {building_id} and "
        + "; ".join(others)
        + ". The site diagram uses one rectangle for that published area."
    )


def _money(value: str | None) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    return int(round(float(value)))


def _float(value: str | None) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    return float(value)


def _int(value: str | None) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    return int(float(value))


def selection_assumptions(project: dict) -> list[str]:
    notes = [SELECTION_RULE, project["selection_reason"] + ".", *project["binding_notes"]]
    if project.get("pin_note"):
        notes.append(project["pin_note"])
    if project.get("shared_site_note"):
        notes.append(project["shared_site_note"])
    return notes
