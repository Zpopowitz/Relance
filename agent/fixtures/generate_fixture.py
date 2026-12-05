"""Build the committed fixture catalog. Run from the repo root:

    python agent/fixtures/generate_fixture.py
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.scoring import (  # noqa: E402
    DEFAULT_WEIGHTS,
    allocate,
    formula_score,
    tier_for,
    weights_for_scoring,
)

OUT = Path(__file__).resolve().parent
GENERATED_AT = "2026-12-05T17:00:00Z"
BUDGET = 605_000_000

FACTORS = [
    ("building_condition", "Building condition", "data/schools/DERIVED_school_buildings.csv", False),
    ("system_condition", "System condition", "data/schools/SIMULATED_building_systems.csv", True),
    ("energy_use", "Energy use", "data/schools/DERIVED_school_buildings.csv", False),
    ("building_age", "Building age", "data/schools/DERIVED_school_buildings.csv", False),
    ("fci", "Facility condition index", "data/schools/SIMULATED_building_attributes.csv", True),
    ("educational_suitability", "Educational suitability", "data/schools/DERIVED_school_buildings.csv", False),
    ("enrollment_pressure", "Enrollment pressure", "data/schools/SIMULATED_enrollment_projection.csv", True),
]

# Norms are fixture indexes (0–1, higher = more risk). They are not live measurements.
# Costs in total_usd are illustrative so the $605M line has a cut. capital_plan_usd is the
# published FY27 amount for that project_number.
PROJECTS = [
    {
        "project_id": "CPS24970",
        "project_name": "Mattahunt School",
        "school_name": "Mattahunt Elementary",
        "building_id": "BPS-003",
        "neighborhood": "Mattapan",
        "project_type": "major_renovation",
        "needs_building_program": True,
        "capital_plan_usd": 16_000_000,
        "total_usd": 160_000_000,
        "norms": dict(building_condition=0.95, system_condition=0.92, energy_use=0.35, building_age=0.90, fci=0.88, educational_suitability=0.84, enrollment_pressure=0.70),
    },
    {
        "project_id": "CPS25051",
        "project_name": "Madison Park Technical Vocational High School Design",
        "school_name": "Madison Park Technical Vocational High School",
        "building_id": "BPS-116",
        "neighborhood": "Roxbury",
        "project_type": "new_construction",
        "needs_building_program": True,
        "capital_plan_usd": 100_000_000,
        "total_usd": 150_000_000,
        "norms": dict(building_condition=0.72, system_condition=0.70, energy_use=0.93, building_age=0.55, fci=0.66, educational_suitability=0.80, enrollment_pressure=0.60),
    },
    {
        "project_id": "CPS25367",
        "project_name": "Brighton High School",
        "school_name": "Brighton High",
        "building_id": "BPS-060",
        "neighborhood": "Brighton",
        "project_type": "major_renovation",
        "needs_building_program": True,
        "capital_plan_usd": 10_000_000,
        "total_usd": 140_000_000,
        "norms": dict(building_condition=0.78, system_condition=0.80, energy_use=0.25, building_age=0.85, fci=0.74, educational_suitability=0.77, enrollment_pressure=0.40),
    },
    {
        "project_id": "CPS24887",
        "project_name": "Blackstone School Renovation",
        "school_name": "Blackstone Elementary",
        "building_id": "BPS-079",
        "neighborhood": "South End",
        "project_type": "major_renovation",
        "needs_building_program": False,
        "capital_plan_usd": 500_000,
        "total_usd": 90_000_000,
        "norms": dict(building_condition=0.40, system_condition=0.45, energy_use=0.97, building_age=0.50, fci=0.42, educational_suitability=0.55, enrollment_pressure=0.65),
    },
    {
        "project_id": "CPS25369",
        "project_name": "South Boston Education Complex Renovation",
        "school_name": "South Boston Education Complex",
        "building_id": None,
        "neighborhood": "South Boston",
        "project_type": "major_renovation",
        "needs_building_program": False,
        "capital_plan_usd": 15_000_000,
        "total_usd": 80_000_000,
        "norms": dict(building_condition=0.62, system_condition=0.58, energy_use=0.48, building_age=0.55, fci=0.60, educational_suitability=0.50, enrollment_pressure=0.35),
    },
    {
        "project_id": "CPS25370",
        "project_name": "Frederick School Renovation",
        "school_name": "Lilla G. Frederick Middle",
        "building_id": "BPS-062",
        "neighborhood": "Dorchester",
        "project_type": "major_renovation",
        "needs_building_program": False,
        "capital_plan_usd": 5_280_000,
        "total_usd": 40_000_000,
        "norms": dict(building_condition=0.30, system_condition=0.35, energy_use=0.40, building_age=0.20, fci=0.28, educational_suitability=0.33, enrollment_pressure=0.25),
    },
    {
        "project_id": "CPS25395",
        "project_name": "ARP 2024: Adams School Improvements",
        "school_name": "Samuel Adams Elementary",
        "building_id": "BPS-031",
        "neighborhood": "East Boston",
        "project_type": "systems_repair",
        "needs_building_program": False,
        "capital_plan_usd": 19_996_706,
        "total_usd": 50_000_000,
        "norms": dict(building_condition=0.88, system_condition=0.75, energy_use=0.55, building_age=0.92, fci=0.70, educational_suitability=0.86, enrollment_pressure=0.45),
    },
    {
        "project_id": "CPS25043",
        "project_name": "Mather School Envelope",
        "school_name": "Mather Elementary",
        "building_id": "BPS-055",
        "neighborhood": "Dorchester",
        "project_type": "systems_repair",
        "needs_building_program": False,
        "capital_plan_usd": 4_420_000,
        "total_usd": 55_000_000,
        "norms": dict(building_condition=0.60, system_condition=0.55, energy_use=0.22, building_age=0.95, fci=0.50, educational_suitability=0.48, enrollment_pressure=0.30),
    },
    {
        "project_id": "CPS25399",
        "project_name": "ARP 2025: Roof and Heat Pumps at 3 Schools",
        "school_name": "Orchard Gardens K-8",
        "building_id": "BPS-127",
        "neighborhood": "Roxbury",
        "project_type": "systems_repair",
        "needs_building_program": False,
        "capital_plan_usd": 1_100_000,
        "total_usd": 30_000_000,
        "norms": dict(building_condition=0.20, system_condition=0.22, energy_use=0.60, building_age=0.25, fci=0.18, educational_suitability=0.30, enrollment_pressure=0.20),
    },
    {
        "project_id": "CPS25252",
        "project_name": "Ruth Batson Academy",
        "school_name": "Ruth Batson Academy",
        "building_id": "BPS-110A",
        "neighborhood": "Hyde Park",
        "project_type": "other",
        "needs_building_program": False,
        "capital_plan_usd": 2_500_000,
        "total_usd": 25_000_000,
        "norms": dict(building_condition=0.50, system_condition=0.48, energy_use=0.70, building_age=0.40, fci=0.45, educational_suitability=0.42, enrollment_pressure=0.55),
    },
    {
        "project_id": "CPS25056",
        "project_name": "Kennedy Academy Envelope",
        "school_name": "Edward M. Kennedy Academy for Health Careers",
        "building_id": "BPS-010",
        "neighborhood": "Fenway",
        "project_type": "systems_repair",
        "needs_building_program": False,
        "capital_plan_usd": 1_892_212,
        "total_usd": 20_000_000,
        "norms": dict(building_condition=0.35, system_condition=0.40, energy_use=0.15, building_age=0.70, fci=0.33, educational_suitability=0.36, enrollment_pressure=0.10),
    },
    {
        "project_id": "CPS25134",
        "project_name": "Mel King Academy Design",
        "school_name": "Melvin H. King South End Academy",
        "building_id": "BPS-097",
        "neighborhood": "South End",
        "project_type": "other",
        "needs_building_program": False,
        "capital_plan_usd": 500_000,
        "total_usd": 15_000_000,
        "norms": dict(building_condition=0.44, system_condition=0.38, energy_use=0.52, building_age=0.60, fci=0.36, educational_suitability=0.40, enrollment_pressure=0.28),
    },
]


def _explain(label: str, normalized: float, simulated: bool) -> str:
    text = (
        f"Fixture risk index {normalized:.2f} for {label.lower()} "
        "(higher means more risk). This is not a live measurement."
    )
    if simulated:
        text += " The source file is simulated data, not an inspection."
    return text


def _project_record(spec: dict, weights: dict) -> dict:
    factors = []
    for key, label, source, simulated in FACTORS:
        normalized = float(spec["norms"][key])
        factors.append(
            {
                "key": key,
                "label": label,
                "weight": weights[key],
                "raw_value": f"fixture index {normalized:.2f}",
                "normalized": normalized,
                "contribution": round(weights[key] * normalized, 6),
                "source_file": source,
                "source_is_simulated": simulated,
                "explanation": _explain(label, normalized, simulated),
            }
        )
    total = spec["total_usd"]
    capital = spec["capital_plan_usd"]
    return {
        "project_id": spec["project_id"],
        "project_name": spec["project_name"],
        "school_name": spec["school_name"],
        "building_id": spec["building_id"],
        "neighborhood": spec["neighborhood"],
        "project_type": spec["project_type"],
        "needs_building_program": spec["needs_building_program"],
        "cost": {
            "total_usd": total,
            "capital_plan_usd": capital,
            "estimate_low_usd": int(round(total * 0.85)),
            "estimate_high_usd": int(round(total * 1.15)),
            "basis": (
                f"capital_plan_usd {capital} is the published FY27 amount for {spec['project_id']} "
                "in PUBLIC_capital_plan_fy27.csv. total_usd is an illustrative planning total in this "
                "fixture so the $605 million allocation has a cut line. It is not the published budget."
            ),
            "sources": [
                "data/schools/PUBLIC_capital_plan_fy27.csv",
                "agent/fixtures/projects.json",
            ],
        },
        "risk": {"score": 0, "rank": 0, "tier": "low", "factors": factors},
        "data_flags": [
            "fixture",
            "illustrative_total_usd",
            "uses_simulated_inputs",
        ],
        "brief_path": f"agent/fixtures/briefs/{spec['project_id']}.md",
    }


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _briefs(projects: list[dict]) -> None:
    directory = OUT / "briefs"
    directory.mkdir(parents=True, exist_ok=True)
    for project in projects:
        cost = project["cost"]
        text = (
            f"# {project['project_name']}\n\n"
            "Fixture brief for tests and for running the assistant before output/briefs exists. "
            "This is not a staff memo.\n\n"
            f"Project {project['project_id']}. School: {project['school_name']}.\n\n"
            f"Published capital-plan amount: ${cost['capital_plan_usd']:,} "
            "(data/schools/PUBLIC_capital_plan_fy27.csv).\n\n"
            f"Illustrative planning total in this fixture: ${cost['total_usd']:,} "
            "(agent/fixtures/projects.json).\n\n"
            "Risk rank and score are fixture values. Simulated factors are marked in projects.json.\n"
        )
        (directory / f"{project['project_id']}.md").write_text(text, encoding="utf-8")


def _programs() -> None:
    madison = {
        "project_id": "CPS25051",
        "design_enrollment": 1350,
        "standard": "Fixture space summary shaped like an MSBA space summary. Not a submitted program.",
        "spaces": [
            {"category": "Academic", "name": "General classroom", "count": 40, "nsf_each": 850, "nsf_total": 34000, "notes": "Fixture count."},
            {"category": "Career", "name": "Career technical shop", "count": 12, "nsf_each": 1800, "nsf_total": 21600, "notes": "Fixture count for a vocational program."},
            {"category": "Core", "name": "Cafeteria", "count": 1, "nsf_each": 6000, "nsf_total": 6000, "notes": "Fixture."},
            {"category": "Core", "name": "Gymnasium", "count": 1, "nsf_each": 12000, "nsf_total": 12000, "notes": "Fixture."},
        ],
        "total_nsf": 73600,
        "grossing_factor": 1.5,
        "gross_sf": 110400,
        "assumptions": [
            "Design enrollment 1,350 is a fixture assumption for a vocational high school, not an MSBA agreed enrollment.",
        ],
        "sources": ["agent/fixtures/architecture/CPS25051/program.json"],
    }
    mattahunt = {
        "project_id": "CPS24970",
        "design_enrollment": 450,
        "standard": "Fixture space summary shaped like an MSBA space summary. Not a submitted program.",
        "spaces": [
            {"category": "Academic", "name": "General classroom", "count": 22, "nsf_each": 850, "nsf_total": 18700, "notes": "Fixture count."},
            {"category": "Core", "name": "Cafeteria", "count": 1, "nsf_each": 3000, "nsf_total": 3000, "notes": "Fixture."},
            {"category": "Core", "name": "Gymnasium", "count": 1, "nsf_each": 6000, "nsf_total": 6000, "notes": "Fixture."},
        ],
        "total_nsf": 27700,
        "grossing_factor": 1.45,
        "gross_sf": 40165,
        "assumptions": [
            "Design enrollment 450 and grades K-8 are fixture assumptions, not an agreed educational program.",
        ],
        "sources": ["agent/fixtures/architecture/CPS24970/program.json"],
    }
    entries = []
    for program, name, school, building, grades in (
        (madison, "Madison Park Technical Vocational High School Design", "Madison Park Technical Vocational High School", "BPS-116", "9-12"),
        (mattahunt, "Mattahunt School", "Mattahunt Elementary", "BPS-003", "K-8"),
    ):
        project_id = program["project_id"]
        folder = OUT / "architecture" / project_id
        folder.mkdir(parents=True, exist_ok=True)
        _write(folder / "program.json", program)
        (folder / "program.md").write_text(
            f"# {name}\n\nFixture program. Design enrollment {program['design_enrollment']}. "
            f"Gross SF {program['gross_sf']}. Not a construction document.\n",
            encoding="utf-8",
        )
        svg = folder / "A-101.svg"
        svg.write_text(
            "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"640\" height=\"360\">"
            "<rect width=\"640\" height=\"360\" fill=\"#fff\" stroke=\"#222\"/>"
            f"<text x=\"24\" y=\"48\">FIXTURE {project_id} Level 1. Not a construction document.</text>"
            "</svg>\n",
            encoding="utf-8",
        )
        entries.append(
            {
                "project_id": project_id,
                "project_name": name,
                "school_name": school,
                "building_id": building,
                "design_enrollment": program["design_enrollment"],
                "grades": grades,
                "gross_sf": program["gross_sf"],
                "program_path": f"agent/fixtures/architecture/{project_id}/program.json",
                "program_md_path": f"agent/fixtures/architecture/{project_id}/program.md",
                "sheets": [
                    {
                        "sheet_number": "A-101",
                        "title": "Level 1 Floor Plan",
                        "svg_path": f"agent/fixtures/architecture/{project_id}/A-101.svg",
                    }
                ],
                "planset_pdf_path": None,
                "sources": [f"agent/fixtures/architecture/{project_id}/program.json"],
                "assumptions": program["assumptions"],
            }
        )
    _write(
        OUT / "architecture" / "index.json",
        {"generated_at": GENERATED_AT, "dataset_label": "FIXTURE", "projects": entries},
    )


def _sqlite(projects: list[dict]) -> None:
    path = OUT / "schools.sqlite"
    if path.exists():
        path.unlink()
    connection = sqlite3.connect(path)
    connection.execute(
        """
        CREATE TABLE DERIVED_school_buildings (
            BUILDING_ID TEXT,
            SCHOOL_NAME_BUILDBPS TEXT,
            NEIGHBORHOOD TEXT,
            YEAR_BUILT INTEGER,
            OVERALL_BUILDING_CONDITION_2015 TEXT,
            ENROLLMENT_SY2026 INTEGER
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE PUBLIC_capital_plan_fy27 (
            project_number TEXT,
            department TEXT,
            project_title TEXT,
            location TEXT,
            total_budget INTEGER
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE buildbps_sample (
            SMMA_Identifier TEXT,
            BPS_School_Name TEXT,
            BPS_Principal TEXT
        )
        """
    )
    for project in projects:
        if not project["building_id"]:
            continue
        connection.execute(
            "INSERT INTO DERIVED_school_buildings VALUES (?, ?, ?, ?, ?, ?)",
            (
                project["building_id"],
                project["school_name"],
                project["neighborhood"],
                1920,
                "Fixture",
                300,
            ),
        )
        connection.execute(
            "INSERT INTO PUBLIC_capital_plan_fy27 VALUES (?, ?, ?, ?, ?)",
            (
                project["project_id"],
                "Boston Public Schools",
                project["project_name"],
                project["school_name"],
                project["cost"]["capital_plan_usd"],
            ),
        )
    connection.execute(
        "INSERT INTO buildbps_sample VALUES (?, ?, ?)",
        ("079", "Blackstone Elementary", "Example Person"),
    )
    connection.commit()
    connection.close()


def main() -> None:
    weights = weights_for_scoring(DEFAULT_WEIGHTS)
    projects = [_project_record(spec, weights) for spec in PROJECTS]
    for project in projects:
        score = formula_score(project, weights)
        project["risk"]["score"] = round(score, 4)
    projects.sort(key=lambda project: (-project["risk"]["score"], project["project_id"]))
    for rank, project in enumerate(projects, start=1):
        project["risk"]["rank"] = rank
        project["risk"]["tier"] = tier_for(project["risk"]["score"])
    # Restore a stable file order by rank (highest risk first), which is already the sort.
    document = {
        "generated_at": GENERATED_AT,
        "dataset_label": "FIXTURE",
        "budget_total_usd": BUDGET,
        "budget_source": (
            "Hackathon planning figure of about $605 million. "
            "This file is agent/fixtures/projects.json, used only when output/projects.json is absent. "
            "Published BPS FY27 project budgets are in data/schools/PUBLIC_capital_plan_fy27.csv."
        ),
        "weights": weights,
        "projects": projects,
    }
    _write(OUT / "projects.json", document)
    allocation = allocate(projects, weights, BUDGET)
    public = {
        "budget_total_usd": allocation["budget_total_usd"],
        "method": allocation["method"],
        "funded": [
            {key: row[key] for key in ("project_id", "amount_usd", "cumulative_usd", "rank")}
            for row in allocation["funded"]
        ],
        "deferred": [
            {key: row[key] for key in ("project_id", "amount_usd", "rank", "reason")}
            for row in allocation["deferred"]
        ],
        "cut_line_rank": allocation["cut_line_rank"],
        "unallocated_usd": allocation["unallocated_usd"],
    }
    _write(OUT / "allocation.json", public)
    _briefs(projects)
    _programs()
    _write(
        OUT / "enrichment" / "index.json",
        {
            "generated_at": GENERATED_AT,
            "dataset_label": "FIXTURE",
            "projects": [
                {
                    "project_id": "CPS25051",
                    "summary": (
                        "Fixture note only: Madison Park is the district vocational high school in this test catalog. "
                        "This is not an external news lookup and not a live enrichment file."
                    ),
                    "sources": [{"title": "Fixture note", "path": "agent/fixtures/enrichment/index.json"}],
                }
            ],
        },
    )
    _write(
        OUT / "cost_model.json",
        {
            "generated_at": GENERATED_AT,
            "dataset_label": "FIXTURE",
            "note": "Illustrative net-cost figures for the assistant fixture. Not output/cost_model.json.",
            "projects": [
                {
                    "project_id": "CPS25051",
                    "gross_project_cost_usd": 150_000_000,
                    "msba_reimbursement_rate": 0.55,
                    "msba_reimbursement_usd": 82_500_000,
                    "net_city_cost_usd": 67_500_000,
                    "cost_of_delay_usd_per_year": 4_500_000,
                    "reimbursement_is_simulated": True,
                    "assumptions": [
                        "MSBA rate 0.55 is the simulated exercise assumption, not a project-specific MSBA vote.",
                    ],
                    "sources": [
                        "data/schools/SIMULATED_district_context.json",
                        "agent/fixtures/cost_model.json",
                    ],
                }
            ],
        },
    )
    _sqlite(projects)
    funded = [row["project_id"] for row in public["funded"]]
    print("funded", funded)
    print("cut", public["cut_line_rank"], "unallocated", public["unallocated_usd"])
    scenario = allocate(projects, {**weights, "energy_use": weights["energy_use"] * 2}, BUDGET)
    # allocate() rescales. Multiply properly:
    from agent.scoring import normalize_weights

    scaled = normalize_weights({key: (value * 2 if key == "energy_use" else value) for key, value in weights.items()})
    scenario = allocate(projects, scaled, BUDGET)
    base_ids = set(funded)
    scen_ids = {row["project_id"] for row in scenario["funded"]}
    print("entered", sorted(scen_ids - base_ids))
    print("left", sorted(base_ids - scen_ids))


if __name__ == "__main__":
    main()
