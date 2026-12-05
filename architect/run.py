#!/usr/bin/env python3
"""Build a program and a concept plan set for every qualifying BPS capital project.

    python architect/run.py
    python architect/run.py --only CPS25087

Reads the Grokathon school data from data/grokathon/data/schools (gitignored)
and writes output/architecture.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from architect.draw import write_sheets  # noqa: E402
from architect.enrollment import EnrollmentBook, design_for  # noqa: E402
from architect.layout import build_plans  # noqa: E402
from architect.program import build_program, category_totals  # noqa: E402
from architect.select import select_projects, selection_assumptions  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Relance building programs and plan sets")
    parser.add_argument("--only", action="append", default=[], help="project_number to generate (repeatable)")
    parser.add_argument("--layouts-only", action="store_true", help="Write layout.json from the plan geometry and leave existing sheets alone")
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "grokathon" / "data" / "schools")
    parser.add_argument("--out", type=Path, default=ROOT / "output" / "architecture")
    args = parser.parse_args()
    if not args.data.exists():
        raise SystemExit(
            f"School data not found at {args.data}. Clone https://github.com/Enlaye/Grokathon "
            "into data/grokathon (see the repo README). Do not commit that clone."
        )

    projects = select_projects(args.data)
    if args.only:
        wanted = set(args.only)
        projects = [project for project in projects if project["project_id"] in wanted]
        if not projects:
            raise SystemExit(f"No selected project matched {sorted(wanted)}")

    book = EnrollmentBook(args.data)
    if args.layouts_only:
        for project in projects:
            layout = _build_layout(project, book)["layout"]
            folder = args.out / project["project_id"]
            folder.mkdir(parents=True, exist_ok=True)
            _write_layout_json(folder, project, layout)
            rooms = sum(len(plan.rooms) for plan in layout["plans"])
            print(f"{project['project_id']}  layout.json  stories {layout['stories']}  rooms {rooms}")
        return
    # A partial run must not wipe plan sets for projects it is not regenerating.
    if not args.only and args.out.exists():
        shutil.rmtree(args.out)
    args.out.mkdir(parents=True, exist_ok=True)

    records = []
    for project in projects:
        record = generate_one(project, book, args.out)
        records.append(record)
        audit = record.pop("_audit")
        print(
            f"{record['project_id']}  enrollment {record['design_enrollment']}  "
            f"GSF {record['gross_sf']:,}  sheets {len(record['sheets'])}  "
            f"area error {audit['max_area_error']:.2%}  overlaps {audit['overlap_count']}"
        )
        if audit["area_failures"] or audit["overlap_count"]:
            for line in audit["area_failures"][:8]:
                print("  AREA", line)
            for line in audit["overlaps"][:12]:
                print("  OVERLAP", line)

    if args.only and (args.out / "index.json").exists():
        previous = json.loads((args.out / "index.json").read_text(encoding="utf-8"))
        kept = [row for row in previous.get("projects", []) if row["project_id"] not in {r["project_id"] for r in records}]
        records = kept + records

    index = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "projects": records,
    }
    (args.out / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    failed = [row["project_id"] for row in records if row.get("planset_pdf_path") is None]
    if failed:
        raise SystemExit(f"PDF was not written for {failed}")


def _build_layout(project: dict, book: EnrollmentBook):
    """Same geometry the SVG sheets use. Returned for layout.json and for the drawings."""
    enrollment = design_for(project, book)
    program = build_program(
        {
            "level": project["level"],
            "grade_counts": enrollment["grade_counts"],
            "design_enrollment": enrollment["design_enrollment"],
            "graded_enrollment": enrollment["graded_enrollment"],
            "swd_pct": enrollment["swd_pct"],
            "swd_source": enrollment["swd_source"],
            "sp_students": enrollment["sp_students"],
        }
    )
    program["category_totals"] = category_totals(program["spaces"])
    layout = build_plans(
        {"level": project["level"], "site_acres": project.get("site_acres")},
        program["spaces"],
    )
    return {"enrollment": enrollment, "program": program, "layout": layout}


def generate_one(project: dict, book: EnrollmentBook, out: Path) -> dict:
    built = _build_layout(project, book)
    enrollment = built["enrollment"]
    program = built["program"]
    layout = built["layout"]
    project = dict(project)
    project["enrollment"] = enrollment
    folder = out / project["project_id"]
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    sheets = write_sheets(project, program, layout, folder)
    _write_layout_json(folder, project, layout)
    _write_program_json(folder, project, enrollment, program)
    (folder / "program.md").write_text(_markdown(project, enrollment, program, layout, sheets), encoding="utf-8")
    pdf_path = _write_pdf(folder, sheets)

    assumptions = selection_assumptions(project) + enrollment["assumptions"] + program["assumptions"]
    audit = layout["audit"]
    assumptions.append(
        f"Every program room is drawn at its net area. The largest difference between drawn area and "
        f"program NSF is {audit['max_area_error']:.2%}. Circulation (corridors, stairs, elevator, entry, toilets) "
        "is drawn and is inside the 1.50 grossing factor, not in the net total."
    )
    if project.get("existing_gsf"):
        assumptions.append(
            f"The existing building is {project['existing_gsf']:,} gross square feet "
            f"(DERIVED_school_buildings, year built {project.get('year_built') or 'unknown'}, "
            f"2015 condition {project.get('condition_2015') or 'unknown'}). "
            "The plan is a right-sized concept of the program. It is not a measured drawing of that building, "
            "and a renovation may reuse, cut back, or leave part of the existing structure."
        )
    if project.get("building_id"):
        assumptions.append(
            "SIMULATED_building_attributes includes a design capacity for this building. "
            "That figure is synthetic and is not used as the design enrollment."
        )

    return {
        "project_id": project["project_id"],
        "project_name": project["project_name"],
        "school_name": project["school_name"],
        "building_id": project["building_id"],
        "design_enrollment": enrollment["design_enrollment"],
        "grades": enrollment["grades_label"],
        "gross_sf": program["gross_sf"],
        "program_path": f"output/architecture/{project['project_id']}/program.json",
        "program_md_path": f"output/architecture/{project['project_id']}/program.md",
        "sheets": sheets,
        "planset_pdf_path": f"output/architecture/{project['project_id']}/planset.pdf" if pdf_path else None,
        "sources": program["sources"],
        "assumptions": assumptions,
        "_audit": audit,
    }


def _write_layout_json(folder: Path, project: dict, layout: dict) -> None:
    """Feet, same rectangles the SVG floor plans draw. The Blender script reads this file."""
    from architect.draw import BOX_FILL, FILL

    levels = []
    for plan in layout["plans"]:
        rooms = []
        for room in plan.rooms:
            rooms.append(
                {
                    "name": room.name,
                    "number": room.number,
                    "room_type": room.category,
                    "x": round(room.x, 4),
                    "y": round(room.y, 4),
                    "w": round(room.w, 4),
                    "h": round(room.d, 4),
                    "net_sf": round(room.nsf, 2),
                    "side": room.side,
                }
            )
        circulation = []
        for box in plan.boxes:
            circulation.append(
                {
                    "name": box.name,
                    "kind": box.kind,
                    "x": round(box.x, 4),
                    "y": round(box.y, 4),
                    "w": round(box.w, 4),
                    "h": round(box.d, 4),
                }
            )
        levels.append({"level": plan.level, "rooms": rooms, "circulation": circulation})
    bounds = {key: round(value, 4) for key, value in layout["bounds"].items()}
    payload = {
        "project_id": project["project_id"],
        "project_name": project["project_name"],
        "school_name": project["school_name"],
        "building_id": project.get("building_id"),
        "units": "feet",
        "stories": layout["stories"],
        "floor_to_floor_ft": layout["floor_to_floor"],
        "corridor_width_ft": layout["corridor_width"],
        "bounds_ft": bounds,
        "palette": FILL,
        "circulation_palette": BOX_FILL,
        "levels": levels,
    }
    (folder / "layout.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _write_program_json(folder: Path, project: dict, enrollment: dict, program: dict) -> None:
    spaces = []
    for row in program["spaces"]:
        spaces.append(
            {
                "category": row["category"],
                "name": row["name"],
                "count": row["count"],
                "nsf_each": row["nsf_each"],
                "nsf_total": row["nsf_total"],
                "notes": row["notes"],
            }
        )
    payload = {
        "project_id": project["project_id"],
        "project_name": project["project_name"],
        "school_name": project["school_name"],
        "building_id": project["building_id"],
        "design_enrollment": enrollment["design_enrollment"],
        "grades": enrollment["grades_label"],
        "grade_counts": enrollment["grade_counts"],
        "enrollment_is_simulated": enrollment["simulated"],
        "actual_school_year": enrollment["actual_year"],
        "actual_enrollment": enrollment["actual_total"],
        "standard": program["standard"],
        "spaces": spaces,
        "total_nsf": program["total_nsf"],
        "grossing_factor": program["grossing_factor"],
        "gross_sf": program["gross_sf"],
        "category_totals": program["category_totals"],
        "guideline_check": program["guideline_check"],
        "existing_gsf": project.get("existing_gsf"),
        "assumptions": selection_assumptions(project) + enrollment["assumptions"] + program["assumptions"],
        "sources": program["sources"],
    }
    (folder / "program.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _markdown(project, enrollment, program, layout, sheets) -> str:
    enr = enrollment
    check = program["guideline_check"]
    sim = "Yes — simulated SY2032 projection" if enr["simulated"] else "No — not taken from the simulated projection"
    lines = [
        f"# Building program: {project['school_name']}",
        "",
        f"**{project['project_name']}** ({project['project_id']})",
        "",
        "Concept program for Boston Public Schools capital planning. "
        "It is not an MSBA-approved space summary and it is not for construction.",
        "",
        "## Design enrollment",
        "",
        f"| | |",
        f"| --- | --- |",
        f"| Design enrollment | {enr['design_enrollment']:,} |",
        f"| Grades | {enr['grades_label']} |",
        f"| Uses simulated projection | {sim} |",
        f"| Latest actual year in the history file | SY{enr['actual_year']} |",
        f"| Enrollment that year | {enr['actual_total']:,} |",
        f"| Students with disabilities (planning) | {program['swd_students']:,} ({program['swd_pct']:.1%}) |",
        "",
        "Grade counts used to size classrooms:",
        "",
        "| Grade | Students |",
        "| --- | ---: |",
    ]
    for grade, count in enr["grade_counts"].items():
        if count:
            lines.append(f"| {grade} | {count} |")
    lines += [
        "",
        "### How the enrollment was chosen",
        "",
    ]
    for note in enr["assumptions"]:
        lines.append(f"- {note}")
    lines += [
        "",
        "## Space program",
        "",
        f"Standard: {program['standard']}",
        "",
        "| Category | Space | Count | NSF each | NSF total |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for row in program["spaces"]:
        lines.append(
            f"| {row['category']} | {row['name']} | {row['count']} | {row['nsf_each']:,} | {row['nsf_total']:,} |"
        )
    lines += [
        "",
        f"**Total net: {program['total_nsf']:,} NSF.** "
        f"Grossing factor **{program['grossing_factor']:.2f}**. "
        f"**Gross: {program['gross_sf']:,} GSF.**",
        "",
        "| Category | Rooms | NSF | Share |",
        "| --- | ---: | ---: | ---: |",
    ]
    for cat in program["category_totals"]:
        share = cat["nsf"] / program["total_nsf"] if program["total_nsf"] else 0
        lines.append(f"| {cat['category']} | {cat['rooms']} | {cat['nsf']:,} | {share:.0%} |")
    cap = check["regulatory_gsf_cap"]
    cap_text = "to be determined in the regulation" if cap is None else f"{cap:,} GSF"
    lines += [
        "",
        "## Check against the published limits",
        "",
        f"The October 21, 2026 MSBA memo benchmarks ({check['model']}) at "
        f"{check['model_enrollment_excluding_pk']:,} students, excluding pre-kindergarten:",
        "",
        f"- Current guideline: {check['current_guideline_nsf']:,} NSF",
        f"- Proposed guideline (recommended for Board actions on or after January 1, 2027): {check['proposed_guideline_nsf']:,} NSF",
        f"- This program: {check['program_nsf']:,} NSF "
        f"({check['program_nsf_over_current']:+,} vs current, {check['program_nsf_over_proposed']:+,} vs proposed)",
        f"- 963 CMR gross cap: {cap_text}"
        + (
            f" at {check['regulatory_gsf_per_student']} gross square feet per student "
            f"({check['regulatory_gsf_status']} value, bracket {check['regulatory_bracket']})"
            if check["regulatory_gsf_per_student"]
            else ""
        ),
        f"- This program at a {program['grossing_factor']:.2f} grossing factor: {program['gross_sf']:,} GSF",
        "",
    ]
    if check.get("vocational_note"):
        lines.append(check["vocational_note"])
        lines.append("")
    if project.get("existing_gsf"):
        lines += [
            f"The existing building on file is **{project['existing_gsf']:,} GSF** "
            f"(built {project.get('year_built') or 'unknown'}, 2015 condition {project.get('condition_2015') or 'unknown'}). "
            "The drawings are a concept of this program, not a survey of that building.",
            "",
        ]
    lines += [
        "## Plan set",
        "",
        f"{layout['stories']} stories, floor to floor {layout['floor_to_floor']:.1f} feet. "
        "Rooms are drawn at their program net area (within well under 10 percent; the generator sets width so width times depth equals the NSF).",
        "",
        "| Sheet | Title |",
        "| --- | --- |",
    ]
    for sheet in sheets:
        lines.append(f"| {sheet['sheet_number']} | {sheet['title']} |")
    lines += [
        "",
        "Title block on every sheet: concept design generated by Relance, for planning only, requires architect review.",
        "",
        "## Assumptions",
        "",
    ]
    for note in selection_assumptions(project) + program["assumptions"]:
        lines.append(f"- {note}")
    lines += ["", "## Sources", ""]
    for source in program["sources"]:
        lines.append(f"- {source}")
    lines.append("")
    return "\n".join(lines)


def _write_pdf(folder: Path, sheets: list[dict]) -> Path | None:
    import cairosvg
    from pypdf import PdfWriter

    writer = PdfWriter()
    temps = []
    try:
        for sheet in sheets:
            svg = ROOT / sheet["svg_path"]
            temp = folder / f".{sheet['sheet_number']}.pdf"
            cairosvg.svg2pdf(url=str(svg), write_to=str(temp))
            writer.append(str(temp))
            temps.append(temp)
        out = folder / "planset.pdf"
        with out.open("wb") as handle:
            writer.write(handle)
        return out
    finally:
        for temp in temps:
            temp.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
