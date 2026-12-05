"""Low / base / high enrollment variants for the ten building-program projects."""

from __future__ import annotations

import json
import math

import architect.draw as ad
from architect.enrollment import EnrollmentBook, _grades_from_row, _largest_remainder, design_for
from architect.layout import build_plans
from architect.program import build_program, category_totals
from architect.select import select_projects
from architect.standards import GRADE_ORDER

from plans.common import (
    COST_BASIS,
    MSBA_USD_PER_SF,
    STRUCTURAL_BREAK,
    VARIANT_DISCLAIMER,
    begin_sheet,
    finish_sheet,
    money,
    money_short,
    paragraphs,
    project_for_sheet,
    rel_path,
    sheet_record,
    simulated_banner,
)

LETTERS = {"low": "L", "base": "B", "high": "H"}
ELEM_GRADES = ["PK", "K", "1", "2", "3", "4", "5", "6"]
SEC_GRADES = ["7", "8", "9", "10", "11", "12"]


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("empty")
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * fraction
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return ordered[low]
    weight = position - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def _total(row: dict) -> int:
    return int(float(row["total_cnt"] or 0))


def _windows(book: EnrollmentBook, orgs: list[str]) -> tuple[list[float], list[str]]:
    """Five-year fractional changes. Absolute changes above the break threshold are reported and dropped."""
    if not orgs:
        return [], []
    years = None
    for org in orgs:
        have = {year for code, year in book.history if code == org}
        years = have if years is None else years & have
    kept: list[float] = []
    breaks: list[str] = []
    for year in sorted(years or []):
        end = year + 5
        if end not in (years or set()):
            continue
        start = sum(_total(book.history[(org, year)]) for org in orgs)
        finish = sum(_total(book.history[(org, end)]) for org in orgs)
        if start <= 0:
            continue
        change = (finish - start) / start
        if abs(change) > STRUCTURAL_BREAK:
            breaks.append(f"SY{year}–SY{end} {change:+.0%} (excluded, structural break)")
        else:
            kept.append(change)
    return kept, breaks


def _band_of_row(row: dict) -> str:
    grades = _grades_from_row(row)
    elementary = sum(grades[grade] for grade in ELEM_GRADES)
    secondary = sum(grades[grade] for grade in SEC_GRADES)
    return "secondary" if secondary > elementary else "elementary"


def _band_pool(book: EnrollmentBook) -> dict[str, list[float]]:
    latest: dict[str, dict] = {}
    for (org, year), row in book.history.items():
        if row.get("org_type") != "School":
            continue
        current = latest.get(org)
        if current is None or year > current[0]:
            latest[org] = (year, row)
    pools = {"elementary": [], "secondary": []}
    for org, (_year, row) in latest.items():
        band = _band_of_row(row)
        changes, _breaks = _windows(book, [org])
        pools[band].extend(changes)
    return pools


def enrollment_band(project: dict, book: EnrollmentBook, pools: dict[str, list[float]]) -> dict:
    """Return low and high multipliers around the base design enrollment."""
    orgs = list(project.get("org_codes") or [])
    level = project["level"]
    band = "elementary" if level == "elementary" else "secondary"
    changes, breaks = _windows(book, orgs)
    if len(changes) >= 3:
        source = "school"
        used = changes
        who = "DESE " + ", ".join(orgs)
    elif len(pools.get(band, [])) >= 3:
        source = "grade_band"
        used = pools[band]
        who = f"the {band} grade band across BPS schools in PUBLIC_enrollment_history.csv"
        if orgs and not changes:
            breaks.append("This school did not have three usable 5-year windows.")
        elif not orgs:
            breaks.append("This project has no DESE org, so the school series cannot be used.")
    else:
        source = "fallback"
        used = []
        who = "a documented ±15% fallback"
    if source == "fallback":
        low_factor, high_factor = 0.85, 1.15
        low_p = high_p = None
    else:
        low_p = percentile(used, 0.10)
        high_p = percentile(used, 0.90)
        low_factor = 1 + low_p
        high_factor = 1 + high_p
        if low_factor > high_factor:
            low_factor, high_factor = high_factor, low_factor
            low_p, high_p = high_p, low_p
    return {
        "source": source,
        "who": who,
        "n": len(used),
        "low_factor": low_factor,
        "high_factor": high_factor,
        "low_percentile": low_p,
        "high_percentile": high_p,
        "breaks": breaks,
        "band": band,
    }


def _scale(grades: dict, sp: int, factor: float) -> tuple[dict, int, int]:
    if abs(factor - 1.0) < 1e-9:
        copied = {grade: int(grades.get(grade, 0)) for grade in GRADE_ORDER}
        return copied, sp, sum(copied.values()) + sp
    base = sum(grades.values()) + sp
    target = max(1, int(round(base * factor)))
    if base <= 0:
        return {grade: 0 for grade in GRADE_ORDER}, 0, target
    sp_target = int(round(sp * target / base))
    graded_target = max(0, target - sp_target)
    weights = {grade: float(grades.get(grade, 0)) for grade in GRADE_ORDER}
    scaled = _largest_remainder(weights, graded_target)
    actual = sum(scaled.values()) + sp_target
    return scaled, sp_target, actual


def _classrooms(spaces: list[dict]) -> int:
    total = 0
    for row in spaces:
        if "classroom" in row["name"].lower():
            total += int(row["count"])
    return total


def _basis_text(key: str, band: dict, base_enrollment: int, simulated: bool, target: int) -> str:
    breaks = " ".join(band["breaks"]) if band["breaks"] else "No 5-year change above 75% in absolute value was excluded."
    sim = (
        "The base enrollment is the simulated SY2032 projection, so this variant is touched by SIMULATED_enrollment_projection.csv."
        if simulated
        else "The base enrollment is not taken from the simulated projection."
    )
    if key == "base":
        return (
            f"Base is the design enrollment published in the architecture program, {base_enrollment:,} students. "
            f"{sim}"
        )
    if band["source"] == "fallback":
        pct = -15 if key == "low" else 15
        return (
            f"{key.title()} is the base enrollment {pct:+d}%, because fewer than three usable 5-year windows "
            f"were available for the school and for its grade band. Rounded enrollment is {target:,}. {breaks} {sim}"
        )
    raw = band["low_percentile"] if key == "low" else band["high_percentile"]
    rank = "10th" if key == "low" else "90th"
    return (
        f"{key.title()} applies the {rank} percentile of 5-year enrollment change ({raw:+.1%}) "
        f"from {band['who']} ({band['n']} windows in PUBLIC_enrollment_history.csv). "
        f"Factor {band['low_factor'] if key == 'low' else band['high_factor']:.3f} times the base, "
        f"rounded to {target:,} students. {breaks} {sim}"
    )


def _program(level: str, grades: dict, enrollment: int, sp: int, swd_pct, swd_source: str, site_acres):
    built = build_program(
        {
            "level": level,
            "grade_counts": grades,
            "design_enrollment": enrollment,
            "graded_enrollment": sum(grades.values()),
            "swd_pct": swd_pct,
            "swd_source": swd_source,
            "sp_students": sp,
        }
    )
    built["category_totals"] = category_totals(built["spaces"])
    layout = build_plans({"level": level, "site_acres": site_acres}, built["spaces"])
    return built, layout


def draw_variant_floor(project: dict, layout: dict, plan, number: str, title: str, banner: str | None) -> str:
    """architect.draw.draw_floor, with a caller-supplied sheet number and a simulated banner."""
    x0, y0, x1, y1 = ad.plan_bounds_item(plan)
    n_rooms = len(plan.rooms)
    cols = 3 if n_rooms <= 42 else 4 if n_rooms <= 72 else 5
    rows = math.ceil(n_rooms / cols) if n_rooms else 1
    sched_h = min(0.28 + rows * 0.145, 5.6)
    top = 1.05 if banner else 0.42
    ox, oy, scale, ft_per_in = ad._fit(x0 - 12, y0 - 14, x1 + 12, y1 + 10, 0.4, top, 30.85, 23.15 - sched_h - (top - 0.42))
    disclaimer = VARIANT_DISCLAIMER
    if banner:
        disclaimer += " SIMULATED inputs are marked on this sheet."
    body = begin_sheet(project, number, title, f'1" = {ft_per_in}\'', disclaimer)
    if banner:
        body.extend(simulated_banner(0.45, 0.40, 30.8, banner))
    geo = []
    for box in plan.boxes:
        fill = ad.BOX_FILL.get(box.kind, "#eee")
        sw = 0.35 if box.kind == "corridor" else 0.5
        geo.append(
            f'<rect x="{box.x:.2f}" y="{box.y:.2f}" width="{box.w:.2f}" height="{box.d:.2f}" '
            f'fill="{fill}" stroke="#444" stroke-width="{sw}"/>'
        )
    for room in plan.rooms:
        fill = ad.FILL.get(room.category, "#f6f6f6")
        geo.append(
            f'<rect x="{room.x:.2f}" y="{room.y:.2f}" width="{room.w:.2f}" height="{room.d:.2f}" '
            f'fill="{fill}" stroke="#222" stroke-width="0.35"/>'
        )
        geo.append(ad._exterior(room))
        geo.append(ad._door(room))
        geo.append(ad._windows(room))
    geo.append(ad._dim_h(x0, x1, y0 - 6))
    geo.append(ad._dim_v(y0, y1, x0 - 6))
    body.append(f'<g transform="translate({ox:.4f},{oy:.4f}) scale({scale:.6f},{-scale:.6f})">{"".join(geo)}</g>')
    for room in plan.rooms:
        cx, cy = room.x + room.w / 2, room.y + room.d / 2
        sx, sy = ad._sheet(cx, cy, ox, oy, scale)
        body.extend(ad._room_text(room, sx, sy, room.w * scale, room.d * scale))
    for box in plan.boxes:
        if box.kind == "corridor" and box.w > 40 and box.d < 20:
            sx, sy = ad._sheet(box.x + box.w / 2, box.y + box.d / 2, ox, oy, scale)
            if box.w * scale > 1.2:
                body.append(ad._text(sx, sy, "CORRIDOR", 0.09, anchor="middle", fill="#666"))
        elif box.kind != "corridor":
            sx, sy = ad._sheet(box.x + box.w / 2, box.y + box.d / 2, ox, oy, scale)
            label = {"stair": "STAIR", "elevator": "ELEV", "lobby": "ENTRY", "toilet": "TOILET"}.get(box.kind, box.name.upper())
            body.append(ad._text(sx, sy, label, 0.08, anchor="middle", weight=700))
    mx, my = ad._sheet((x0 + x1) / 2, y0 - 6, ox, oy, scale)
    body.append(ad._text(mx, my + 0.18, f"{x1 - x0:.0f} ft", 0.12, anchor="middle"))
    vx, vy = ad._sheet(x0 - 8, (y0 + y1) / 2, ox, oy, scale)
    body.append(ad._text(vx, vy, f"{y1 - y0:.0f} ft", 0.12, anchor="middle"))
    body.append(ad._north_arrow(28.8, top))
    body.append(ad._scale_bar(0.55, 23.25 - sched_h, ft_per_in))
    body.append(ad._legend(0.55, top + 0.05))
    body.append(ad._schedule(plan, 0.45, 23.55 - sched_h, sched_h, cols))
    header_y = top + 0.55 if banner else 0.38
    body.append(ad._text(
        0.5,
        header_y,
        f"{title}   ·   overall {x1 - x0:.0f} ft east-west by {y1 - y0:.0f} ft north-south   ·   north is up",
        0.12,
    ))
    return finish_sheet(body, project, number)


def _thumbnail(plan, cell_x, cell_y, cell_w, cell_h, scale: float) -> list[str]:
    x0, y0, x1, y1 = ad.plan_bounds_item(plan)
    width = (x1 - x0) * scale
    height = (y1 - y0) * scale
    ox = cell_x + (cell_w - width) / 2 - x0 * scale
    oy = cell_y + (cell_h - height) / 2 + y1 * scale
    parts = [
        f'<rect x="{cell_x:.2f}" y="{cell_y:.2f}" width="{cell_w:.2f}" height="{cell_h:.2f}" fill="#F7F5F0" stroke="#DDD" stroke-width="0.01"/>'
    ]
    for box in plan.boxes:
        fill = ad.BOX_FILL.get(box.kind, "#eee")
        sx, sy = ox + scale * box.x, oy - scale * (box.y + box.d)
        parts.append(
            f'<rect x="{sx:.2f}" y="{sy:.2f}" width="{box.w * scale:.2f}" height="{box.d * scale:.2f}" fill="{fill}" stroke="#888" stroke-width="0.01"/>'
        )
    for room in plan.rooms:
        fill = ad.FILL.get(room.category, "#eee")
        sx, sy = ox + scale * room.x, oy - scale * (room.y + room.d)
        parts.append(
            f'<rect x="{sx:.2f}" y="{sy:.2f}" width="{room.w * scale:.2f}" height="{room.d * scale:.2f}" fill="{fill}" stroke="#222" stroke-width="0.015"/>'
        )
    return parts


def _room_phrase(delta: int) -> str:
    count = abs(delta)
    noun = "classroom" if count == 1 else "classrooms"
    if delta < 0:
        return f"removes {count} {noun}"
    if delta > 0:
        return f"adds {count} {noun}"
    return "does not change the classroom count"


def _takeaway(low: dict, base: dict, high: dict) -> str:
    if base["enrollment"] <= 0:
        return "The base enrollment is zero, so the variants are not compared."
    drop = base["enrollment"] - low["enrollment"]
    if drop > 0:
        pct = drop / base["enrollment"]
        rooms = low["program_summary"]["classrooms"] - base["program_summary"]["classrooms"]
        cost = base["cost_est_usd"] - low["cost_est_usd"]
        return f"A {pct:.0%} drop in enrollment {_room_phrase(rooms)} and {money_short(abs(cost))}."
    rise = high["enrollment"] - base["enrollment"]
    pct = rise / base["enrollment"] if base["enrollment"] else 0
    rooms = high["program_summary"]["classrooms"] - base["program_summary"]["classrooms"]
    cost = high["cost_est_usd"] - base["cost_est_usd"]
    return f"A {pct:.0%} rise in enrollment {_room_phrase(rooms)} and {money_short(abs(cost))}."


def draw_comparison(project: dict, variants: list[dict], takeaway: str, folder, banner: str | None) -> dict:
    sheet_project = project_for_sheet(project, project.get("school_name"))
    body = begin_sheet(sheet_project, "V-001", "Variant comparison", "as noted", VARIANT_DISCLAIMER + (" SIMULATED inputs are marked on this sheet." if banner else ""))
    y = 0.48
    if banner:
        body.extend(simulated_banner(0.45, 0.40, 30.8, banner))
        y = 1.15
    body.append(ad._text(0.5, y, "Low / base / high design enrollment", 0.18, weight=700))
    y += 0.16
    take_lines = ad._wrap(takeaway, 140)
    body.append(
        f'<rect x="0.45" y="{y:.2f}" width="30.8" height="{0.22 + 0.2 * len(take_lines):.2f}" fill="#E7F0E4" stroke="#222" stroke-width="0.012"/>'
    )
    for index, line in enumerate(take_lines):
        body.append(ad._text(0.6, y + 0.22 + index * 0.2, line, 0.14, weight=700))
    y += 0.36 + 0.2 * len(take_lines)

    header = ["", "Low", "Base", "High"]
    by_key = {item["key"]: item for item in variants}
    rows = [header]
    def row(label, getter):
        rows.append((label, *[getter(by_key[key]) for key in ("low", "base", "high")]))

    row("Design enrollment", lambda item: f"{item['enrollment']:,}")
    row("Classrooms", lambda item: str(item["program_summary"]["classrooms"]))
    row("Program rooms", lambda item: str(item["program_summary"]["program_rooms"]))
    row("Net SF", lambda item: f"{item['program_summary']['total_nsf']:,}")
    row("Gross SF", lambda item: f"{item['gsf']:,}")
    row("Floors", lambda item: str(item["program_summary"]["stories"]))
    row("Construction cost", lambda item: money(item["cost_est_usd"]))
    row("Cost per student", lambda item: money(item["cost_est_usd"] / item["enrollment"]) if item["enrollment"] else "—")
    body.append(ad._table(0.5, y, [4.4, 5.4, 5.4, 5.4], rows, row_h=0.32, font=0.12))
    table_bottom = y + 0.32 * len(rows)

    plans = [by_key[key]["level1"] for key in ("low", "base", "high")]
    bounds = [ad.plan_bounds_item(plan) for plan in plans]
    cell_w, cell_h = 10.15, 8.4
    span_x = max(item[2] - item[0] for item in bounds)
    span_y = max(item[3] - item[1] for item in bounds)
    scale = min((cell_w - 0.5) / max(span_x, 1), (cell_h - 0.7) / max(span_y, 1))
    thumb_y = table_bottom + 0.35
    body.append(ad._text(0.5, thumb_y, "Level 1 footprints at the same scale. North is up.", 0.14, weight=700))
    thumb_y += 0.12
    for index, key in enumerate(("low", "base", "high")):
        item = by_key[key]
        cell_x = 0.45 + index * (cell_w + 0.15)
        body.extend(_thumbnail(item["level1"], cell_x, thumb_y, cell_w, cell_h, scale))
        x0, y0, x1, y1 = bounds[index]
        caption = f"{key.title()}  ·  {x1 - x0:.0f} × {y1 - y0:.0f} ft  ·  {item['program_summary']['stories']} floors"
        body.append(ad._text(cell_x + cell_w / 2, thumb_y + cell_h - 0.18, caption, 0.11, anchor="middle"))
    body.append(ad._north_arrow(28.9, thumb_y + 0.15))
    ft_per_in = max(1, int(round(1 / scale)))
    body.append(ad._scale_bar(0.55, min(22.3, thumb_y + cell_h + 0.05), ft_per_in))
    note_y = min(22.7, thumb_y + cell_h + 0.55)
    note = (
        f"{by_key['low']['basis']} {by_key['high']['basis']} "
        f"{COST_BASIS} "
        "Classrooms are rooms whose name contains “classroom,” including pre-kindergarten and kindergarten, "
        "rounded with the same 963 CMR class-size midpoints the architecture program uses. "
        "Core spaces step inside that program builder. "
        "The base plan set is output/architecture/"
        f"{project['project_id']}/planset.pdf."
    )
    # Keep the note on the sheet. The title block owns the right edge.
    if note_y < 22.6:
        lines, _ = paragraphs(0.5, note_y, note, 155, 0.10, 0.14)
        body.extend(lines[:6])
    record = sheet_record(folder, "V-001", "Variant comparison")
    record["_file"].write_text(finish_sheet(body, sheet_project, "V-001"), encoding="utf-8")
    return {key: record[key] for key in ("id", "title", "path")}


def render_variants(selected: dict, book: EnrollmentBook, pools: dict, folder, architecture_dir) -> tuple[list[dict], dict, list[str]]:
    folder.mkdir(parents=True, exist_ok=True)
    published = json.loads((architecture_dir / selected["project_id"] / "program.json").read_text(encoding="utf-8"))
    # folder is output/plans/<id>, parents[1] is output.
    enrollment = design_for(selected, book)
    grades = {grade: int(published["grade_counts"].get(grade, 0)) for grade in GRADE_ORDER}
    if enrollment["grade_counts"] != grades or enrollment["design_enrollment"] != published["design_enrollment"]:
        # The published program is the base of record. swd still comes from the same enrollment function.
        pass
    sp = int(published["design_enrollment"]) - sum(grades.values())
    band = enrollment_band(selected, book, pools)
    swd_pct = enrollment["swd_pct"] if enrollment["swd_pct"] is not None else 0.20
    swd_source = enrollment["swd_source"] or "No school swd_pct was available; 20% is a placeholder."
    simulated = bool(published.get("enrollment_is_simulated"))
    banner = None
    simulated_inputs: list[str] = []
    if simulated:
        simulated_inputs.append("data/schools/SIMULATED_enrollment_projection.csv")
        banner = "SIMULATED: the base design enrollment uses SIMULATED_enrollment_projection.csv. Low and high scale that base by real 5-year history."

    built_variants = []
    for key, factor in (("low", band["low_factor"]), ("base", 1.0), ("high", band["high_factor"])):
        scaled, sp_n, total = _scale(grades, sp, factor)
        program, layout = _program(selected["level"], scaled, total, sp_n, swd_pct, swd_source, selected.get("site_acres"))
        cost = int(program["gross_sf"]) * MSBA_USD_PER_SF
        summary = {
            "classrooms": _classrooms(program["spaces"]),
            "program_rooms": sum(int(row["count"]) for row in program["spaces"]),
            "total_nsf": program["total_nsf"],
            "grossing_factor": program["grossing_factor"],
            "stories": layout["stories"],
            "grade_counts": scaled,
            "sp_students": sp_n,
            "category_totals": program["category_totals"],
        }
        letter = LETTERS[key]
        sheets = []
        level1 = None
        for plan in layout["plans"]:
            sheet_id = f"V-10{plan.level}-{letter}"
            title = f"Level {plan.level} floor plan, {key} enrollment"
            svg = draw_variant_floor(project_for_sheet(selected), layout, plan, sheet_id, title, banner)
            path = folder / f"{sheet_id}.svg"
            path.write_text(svg, encoding="utf-8")
            sheets.append({"id": sheet_id, "title": title, "path": rel_path(path)})
            if plan.level == 1:
                level1 = plan
        built_variants.append({
            "key": key,
            "label": key.title(),
            "enrollment": total,
            "basis": _basis_text(key, band, published["design_enrollment"], simulated, total),
            "program_summary": summary,
            "gsf": program["gross_sf"],
            "cost_est_usd": cost,
            "cost_basis": COST_BASIS,
            "sheets": sheets,
            "level1": level1,
            "factor": factor,
        })

    # Confirm the rebuilt base matches the published gross area.
    base = next(item for item in built_variants if item["key"] == "base")
    if base["gsf"] != published["gross_sf"]:
        base["basis"] += (
            f" Rebuilt gross area is {base['gsf']:,} SF; the published architecture program is {published['gross_sf']:,} SF."
        )

    takeaway = _takeaway(
        next(item for item in built_variants if item["key"] == "low"),
        base,
        next(item for item in built_variants if item["key"] == "high"),
    )
    comparison = draw_comparison(selected, built_variants, takeaway, folder, banner)
    sheets = [comparison]
    payload_variants = []
    for item in built_variants:
        sheets.extend(item["sheets"])
        payload_variants.append({key: item[key] for key in (
            "key", "label", "enrollment", "basis", "program_summary", "gsf", "cost_est_usd", "cost_basis", "sheets"
        )})
    payload = {
        "project_id": selected["project_id"],
        "project_name": selected["project_name"],
        "school_name": selected["school_name"],
        "building_id": selected.get("building_id"),
        "base_program_path": f"output/architecture/{selected['project_id']}/program.json",
        "takeaway": takeaway,
        "volatility": {
            "source": band["source"],
            "low_factor": round(band["low_factor"], 4),
            "high_factor": round(band["high_factor"], 4),
            "low_percentile": None if band["low_percentile"] is None else round(band["low_percentile"], 4),
            "high_percentile": None if band["high_percentile"] is None else round(band["high_percentile"], 4),
            "windows": band["n"],
            "structural_breaks": band["breaks"],
            "population": band["who"],
        },
        "comparison_sheet": comparison,
        "variants": payload_variants,
        "simulated_inputs": simulated_inputs,
    }
    (folder / "variants.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return sheets, payload, simulated_inputs
