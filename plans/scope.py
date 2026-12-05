"""Scope diagrams for projects that do not already have an architecture plan set."""

from __future__ import annotations

import architect.draw as ad

from plans.common import (
    ASPECT,
    SCOPE_DISCLAIMER,
    TRADE_META,
    begin_sheet,
    berdo_badge,
    condition_color,
    detect_trades,
    estimate_floors,
    finish_sheet,
    fit_map,
    flood_badge,
    footprint,
    gsf_of,
    legend,
    map_scale_bar,
    match_sites,
    money,
    msba_scopes,
    paragraphs,
    project_for_sheet,
    project_ft,
    risk_banner,
    sheet_record,
    simulated_banner,
    trades_from_scopes,
)

DRAW_LEFT = 0.45
DRAW_RIGHT = 20.3
FACTS_X = 20.5
FACTS_W = 10.85


def _site_trades(project: dict, site: dict) -> list[str]:
    description = project.get("description") or ""
    blob = " ".join(
        [
            project.get("project_name") or "",
            description,
            project.get("sub_category") or "",
        ]
    )
    overall = detect_trades(blob)
    scoped = msba_scopes(project.get("data_flags") or [])
    if not scoped:
        return overall
    label_tokens_source = site["label"]
    from plans.common import tokens

    wanted = tokens(label_tokens_source)
    matched: list[str] = []
    for school, scopes in scoped:
        if wanted and tokens(school) & wanted:
            matched.extend(scopes)
        elif not wanted:
            matched.extend(scopes)
    if not matched and len(scoped) == 1:
        matched = scoped[0][1]
    if matched:
        specific = trades_from_scopes(matched)
        if specific != ["general"]:
            return specific
    return overall


def _quantities(trades: list[str], plates: list[dict], description: str) -> list[tuple[str, str, str, str]]:
    rows = []
    for plate in plates:
        name = plate["name"]
        floors = plate["floors"]
        length = plate["length"]
        depth = plate["depth"]
        area = plate["area"]
        gsf = plate["gsf"]
        floor_basis = plate["floor_note"]
        for trade in trades:
            label = TRADE_META[trade][0]
            if trade == "roof":
                rows.append((name, label, f"{area:,.0f} sf roof area", f"Footprint = {gsf:,} GSF / {floors} floors. {floor_basis}"))
            elif trade == "envelope":
                windows = int(round(2 * length / 10.0 * floors))
                perimeter = 2 * (length + depth)
                rows.append((
                    name,
                    label,
                    f"{windows:,} windows (ESTIMATE); {perimeter:,.0f} ft perimeter",
                    "ESTIMATE. One window module per 10 ft along both long sides, each floor. Not a survey count.",
                ))
            elif trade == "hvac":
                rows.append((name, label, f"{floors} mechanical zones", "One schematic zone per floor. Equipment is not located in the capital plan."))
            elif trade == "bathroom":
                rows.append((name, label, "2 schematic toilet cores", "Fixture counts are not in the capital plan."))
            elif trade in {"elevator", "accessibility"}:
                rows.append((name, label, "1 schematic core", "Cab count is not published. The core marks the work, it is not a measured shaft."))
            elif trade == "site":
                rows.append((name, label, "Apron around the footprint", "Site area is schematic. Play and paving quantities are not in the capital plan."))
            elif trade == "athletics":
                rows.append((name, label, "See the site diagram", "Athletic dimensions on S-101 are planning sizes, not a survey."))
            elif trade == "pool":
                rows.append((name, label, "Pool, size not published", "The capital plan does not give pool area."))
            else:
                rows.append((name, label, "Building-wide; count not published", "The capital plan does not give a quantity for this trade."))
    if not rows:
        rows.append(("Program", "Scope", "Not quantified", description or "No description in the capital plan."))
    return rows


def _plate_for_row(row: dict | None, fallback_name: str) -> dict:
    gsf = gsf_of(row)
    floors, floor_note = estimate_floors(gsf)
    length, depth, area = footprint(gsf, floors)
    name = row["SCHOOL_NAME_BUILDBPS"] if row else fallback_name
    return {
        "name": name,
        "building_id": row["BUILDING_ID"] if row else None,
        "gsf": gsf,
        "floors": floors,
        "floor_note": floor_note,
        "length": length,
        "depth": depth,
        "area": area,
        "year": (row.get("YEAR_BUILT") or "—") if row else "—",
        "condition": (row.get("OVERALL_BUILDING_CONDITION_2015") or "—") if row else "—",
        "address": (row.get("ADDRESS") or "") if row else "",
        "neighborhood": (row.get("NEIGHBORHOOD") or "") if row else "",
        "known": row is not None and gsf is not None,
        "row": row,
    }


def draw_building_sheet(project: dict, site: dict, trades: list[str], enrichment: dict, cost: dict, number: str, folder) -> dict:
    plates = []
    if site["rows"]:
        for row in site["rows"]:
            plates.append(_plate_for_row(row, site["label"]))
    else:
        plates.append(_plate_for_row(None, site["label"]))

    # Lay plates out east to west with a 36 ft gap.
    cursor = 0.0
    placed = []
    max_depth = 1.0
    for plate in plates:
        placed.append((cursor, plate))
        cursor += plate["length"] + 36.0
        max_depth = max(max_depth, plate["depth"])
    total_length = cursor - 36.0
    # Apron so site scope has room.
    pad = 28.0
    fit_top = 1.15 if risk_banner(project) else 0.55
    ox, oy, scale, ft_per_in = ad._fit(
        -pad, -pad, total_length + pad, max_depth + pad, DRAW_LEFT, fit_top, 17.6, 19.9 - fit_top
    )

    sheet_project = project_for_sheet(project, site["label"])
    title = "Existing building & scope" if number == "S-101" and not _multi_title(project) else f"Existing building & scope — {site['label']}"
    if len(title) > 80:
        title = "Existing building & scope"
    body = begin_sheet(sheet_project, number, title, f'1" = {ft_per_in}\'', SCOPE_DISCLAIMER)
    banner = risk_banner(project)
    if banner:
        body.extend(simulated_banner(0.45, 0.42, 19.7, banner))

    geo = []
    for origin, plate in placed:
        x, y, length, depth = origin, 0.0, plate["length"], plate["depth"]
        geo.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{length:.2f}" height="{depth:.2f}" fill="#F7F4EE" stroke="#222" stroke-width="1.1"/>'
        )
        if "site" in trades:
            geo.append(
                f'<rect x="{x - 18:.2f}" y="{y - 18:.2f}" width="{length + 36:.2f}" height="{depth + 36:.2f}" '
                f'fill="{TRADE_META["site"][1]}" fill-opacity="0.35" stroke="{TRADE_META["site"][1]}" stroke-width="0.8"/>'
            )
            geo.append(
                f'<rect x="{x:.2f}" y="{y:.2f}" width="{length:.2f}" height="{depth:.2f}" fill="#F7F4EE" stroke="#222" stroke-width="1.1"/>'
            )
        if "roof" in trades:
            geo.append(
                f'<rect x="{x:.2f}" y="{y:.2f}" width="{length:.2f}" height="{depth:.2f}" '
                f'fill="{TRADE_META["roof"][1]}" fill-opacity="0.55" stroke="#222" stroke-width="1.1"/>'
            )
        if "envelope" in trades:
            inset = min(8.0, length * 0.08, depth * 0.08)
            geo.append(
                f'<rect x="{x + inset:.2f}" y="{y + inset:.2f}" width="{length - 2 * inset:.2f}" height="{depth - 2 * inset:.2f}" '
                f'fill="none" stroke="{TRADE_META["envelope"][1]}" stroke-width="3.2"/>'
            )
        if "hvac" in trades:
            zone_w = max(22.0, length * 0.26)
            zone_d = max(18.0, depth * 0.30)
            geo.append(
                f'<rect x="{x + length - zone_w - 6:.2f}" y="{y + depth - zone_d - 6:.2f}" width="{zone_w:.2f}" height="{zone_d:.2f}" '
                f'fill="{TRADE_META["hvac"][1]}" fill-opacity="0.8" stroke="#222" stroke-width="0.6"/>'
            )
        if "bathroom" in trades:
            core_w, core_d = min(16.0, length * 0.18), min(22.0, depth * 0.28)
            geo.append(
                f'<rect x="{x + length / 2 - core_w - 2:.2f}" y="{y + depth / 2 - core_d / 2:.2f}" width="{core_w:.2f}" height="{core_d:.2f}" '
                f'fill="{TRADE_META["bathroom"][1]}" stroke="#222" stroke-width="0.5"/>'
            )
            geo.append(
                f'<rect x="{x + length / 2 + 2:.2f}" y="{y + depth / 2 - core_d / 2:.2f}" width="{core_w:.2f}" height="{core_d:.2f}" '
                f'fill="{TRADE_META["bathroom"][1]}" stroke="#222" stroke-width="0.5"/>'
            )
        if "elevator" in trades or "accessibility" in trades:
            color = TRADE_META["elevator"][1] if "elevator" in trades else TRADE_META["accessibility"][1]
            geo.append(
                f'<rect x="{x + length / 2 - 6:.2f}" y="{y + 8:.2f}" width="12" height="14" fill="{color}" stroke="#222" stroke-width="0.5"/>'
            )
        if "pool" in trades:
            pool_w, pool_d = min(75.0, length * 0.55), min(40.0, depth * 0.4)
            geo.append(
                f'<rect x="{x + 10:.2f}" y="{y + 10:.2f}" width="{pool_w:.2f}" height="{pool_d:.2f}" '
                f'fill="{TRADE_META["pool"][1]}" fill-opacity="0.75" stroke="#222" stroke-width="0.6"/>'
            )
        wide = [trade for trade in trades if trade in {"security", "fire", "electrical", "technology", "plumbing", "general"}]
        if wide:
            color = TRADE_META[wide[0]][1]
            geo.append(
                f'<rect x="{x - 3:.2f}" y="{y - 3:.2f}" width="{length + 6:.2f}" height="{depth + 6:.2f}" '
                f'fill="none" stroke="{color}" stroke-width="1.6" stroke-dasharray="6 4"/>'
            )
    body.append(f'<g transform="translate({ox:.4f},{oy:.4f}) scale({scale:.6f},{-scale:.6f})">{"".join(geo)}</g>')

    for origin, plate in placed:
        cx, cy = origin + plate["length"] / 2, plate["depth"] / 2
        sx, sy = ad._sheet(cx, cy, ox, oy, scale)
        name = plate["name"][:42]
        if not plate["known"]:
            name = "PLACEHOLDER — area not on file"
        body.append(ad._text(sx, sy, name, 0.13, anchor="middle", weight=700))
        body.append(ad._text(sx, sy + 0.18, f"{plate['length']:.0f} ft × {plate['depth']:.0f} ft", 0.10, anchor="middle"))
        if "hvac" in trades:
            hx, hy = ad._sheet(origin + plate["length"] - 8, plate["depth"] - 8, ox, oy, scale)
            body.append(ad._text(hx, hy, "HVAC", 0.09, anchor="end", weight=700, fill="#fff"))
        if "bathroom" in trades:
            body.append(ad._text(sx, sy + 0.38, "TOILETS", 0.09, anchor="middle", weight=700))
    body.append(ad._north_arrow(18.55, fit_top))
    body.append(ad._scale_bar(0.55, 20.55, ft_per_in))
    body.extend(legend(0.5, 20.95, trades))
    body.extend(_facts(project, plates, site, enrichment, cost, 1.15 if banner else 0.55))
    note = (
        f"Footprint shape is not in DERIVED_school_buildings.csv or BuildBPS. "
        f"The rectangle uses a {ASPECT:.1f}:1 aspect (long side to short side). "
        f"Area equals gross square feet divided by the floor count. {plates[0]['floor_note']} "
        "Scope colors are schematic zones, not a demolition plan. "
        "Year, GSF, and 2015 condition are from DERIVED_school_buildings.csv. "
        "Flood and BERDO badges are from output/enrichment. "
        "Budget and net city cost are from output/cost_model.json. "
        "The risk score is from output/projects.json."
    )
    if not site["rows"]:
        note += f" {site['label']} is named in the capital plan and is not matched to a building id on this project."
    lines, _ = paragraphs(0.5, 21.45, note, 118, 0.105, 0.155)
    body.extend(lines[:5])
    record = sheet_record(folder, number, title)
    record["_file"].write_text(finish_sheet(body, sheet_project, number), encoding="utf-8")
    return {key: record[key] for key in ("id", "title", "path")}


def _multi_title(project: dict) -> bool:
    return len(project.get("sites") or []) > 1 or len(project.get("building_ids") or []) > 1


def _facts(project: dict, plates: list[dict], site: dict, enrichment: dict, cost: dict, y: float) -> list[str]:
    parts = [ad._text(FACTS_X, y, "Key facts", 0.16, weight=700)]
    y += 0.12
    risk = project.get("risk") or {}
    rows = []
    for plate in plates:
        prefix = f"{plate['building_id']}  " if plate["building_id"] else ""
        gsf_text = f"{plate['gsf']:,} GSF" if plate["gsf"] else "GSF not on file"
        rows.append((prefix + "Built", str(plate["year"])))
        rows.append((prefix + "Area", gsf_text))
        floor_word = "floors, estimated" if plate["known"] or plate["gsf"] else "floors, placeholder"
        rows.append((prefix + "Floors", f"{plate['floors']} {floor_word}"))
        rows.append((prefix + "2015 condition", str(plate["condition"])))
        enriched = enrichment.get(plate["building_id"]) if plate["building_id"] else None
        rows.append(("Flood", flood_badge(enriched)))
        rows.append(("BERDO", berdo_badge(enriched)))
    rows.append(("Project risk", f"{risk.get('score', '—')} ({risk.get('tier', '—')})"))
    rows.append(("Capital-plan budget", money(cost.get("capital_plan_usd") if cost else project["cost"].get("capital_plan_usd"))))
    rows.append(("Net city cost", money(cost.get("net_city_cost_usd") if cost else project["cost"].get("net_city_cost_usd"))))
    rows.append(("Neighborhood", plates[0]["neighborhood"] or project.get("neighborhood") or "—"))
    for label, value in rows:
        parts.append(f'<rect x="{FACTS_X:.2f}" y="{y:.2f}" width="{FACTS_W:.2f}" height="0.72" fill="#F7F5F0" stroke="#222" stroke-width="0.01"/>')
        parts.append(ad._text(FACTS_X + 0.1, y + 0.2, label[:42], 0.11, fill="#555"))
        wrapped = ad._wrap(str(value), 42)
        parts.append(ad._text(FACTS_X + 0.1, y + 0.46, wrapped[0], 0.16, weight=700))
        if len(wrapped) > 1:
            parts.append(ad._text(FACTS_X + 0.1, y + 0.64, wrapped[1][:48], 0.11))
        y += 0.72
        if y > 19.6:
            break
    return parts


def draw_schedule(project: dict, sites: list[dict], trades_by_site: list[list[str]], cost: dict, folder, number: str, title: str) -> dict:
    sheet_project = project_for_sheet(project)
    body = begin_sheet(sheet_project, number, title, "N.T.S.", SCOPE_DISCLAIMER)
    banner = risk_banner(project)
    y = 0.48
    if banner:
        body.extend(simulated_banner(0.45, 0.42, 30.8, banner))
        y = 1.05
    body.append(ad._text(0.5, y, title, 0.2, weight=700))
    y += 0.16
    table = [("Site", "Scope", "Quantity", "Basis")]
    description = (project.get("description") or "").strip()
    for site, trades in zip(sites, trades_by_site):
        plates = [_plate_for_row(row, site["label"]) for row in site["rows"]] or [_plate_for_row(None, site["label"])]
        for site_name, item, quantity, basis in _quantities(trades, plates, description):
            table.append((site_name[:34], item, quantity[:46], basis[:78]))
    row_h = 0.36 if len(table) < 16 else 0.30
    body.append(ad._table(0.45, y, [6.4, 3.6, 7.2, 13.2], table, row_h=row_h, font=0.105))
    y += row_h * len(table) + 0.28
    body.append(ad._text(0.5, y, "Capital-plan description (verbatim)", 0.14, weight=700))
    y += 0.22
    if description:
        quoted = description
    else:
        quoted = "(blank in the FY27 capital plan project_description field)"
    lines, y = paragraphs(0.5, y, quoted, 150, 0.12, 0.18)
    body.extend(lines)
    y += 0.12
    budget = money(cost.get("capital_plan_usd") if cost else None)
    net = money(cost.get("net_city_cost_usd") if cost else None)
    note = (
        f"Project budget {budget}. Net city cost {net}. "
        "Both figures are from output/cost_model.json (the budget is the capital-plan dollar; "
        "net city cost is the escalated cost minus expected MSBA reimbursement). "
        "Window counts marked ESTIMATE are not taken from a drawing or a survey. "
        "Floor counts are estimated, as noted, because the building file has no story count."
    )
    extra, _ = paragraphs(0.5, y, note, 150, 0.11, 0.16)
    body.extend(extra)
    record = sheet_record(folder, number, title)
    record["_file"].write_text(finish_sheet(body, sheet_project, number), encoding="utf-8")
    return {key: record[key] for key in ("id", "title", "path")}


def _rings(geometry: dict):
    coords = geometry.get("coordinates") or []
    if geometry.get("type") == "Polygon":
        yield from coords
    elif geometry.get("type") == "MultiPolygon":
        for polygon in coords:
            yield from polygon


def draw_map(
    project: dict,
    folder,
    number: str,
    title: str,
    enrichment: dict,
    buildings: dict,
    neighborhoods: dict,
    highlight_ids: set[str],
    color_mode: str,
) -> dict:
    """color_mode is 'condition' (district programs) or 'highlight' (named sites)."""
    sheet_project = project_for_sheet(project)
    rings_ft = []
    xs: list[float] = []
    ys: list[float] = []
    labels = []
    for feature in neighborhoods.get("features") or []:
        for ring in _rings(feature.get("geometry") or {}):
            ring_ft = []
            for lon, lat in ring:
                x, y = project_ft(lon, lat)
                ring_ft.append((x, y))
                xs.append(x)
                ys.append(y)
            if ring_ft:
                rings_ft.append(ring_ft)
        if rings_ft:
            # centroid of the last ring's parent is approximate: use this feature's first ring
            pass
        name = (feature.get("properties") or {}).get("name")
        first = next(_rings(feature.get("geometry") or {}), None)
        if name and first:
            cx = sum(project_ft(lon, lat)[0] for lon, lat in first) / len(first)
            cy = sum(project_ft(lon, lat)[1] for lon, lat in first) / len(first)
            labels.append((name, cx, cy))

    dots = []
    for building_id, enriched in enrichment.items():
        lat = enriched.get("latitude")
        lon = enriched.get("longitude")
        if lat is None or lon is None:
            continue
        x, y = project_ft(float(lon), float(lat))
        row = buildings.get(building_id) or {}
        dots.append({
            "id": building_id,
            "x": x,
            "y": y,
            "name": enriched.get("school_name") or row.get("SCHOOL_NAME_BUILDBPS") or building_id,
            "condition": row.get("OVERALL_BUILDING_CONDITION_2015") or "Not Assessed",
            "highlight": building_id in highlight_ids,
        })
        xs.append(x)
        ys.append(y)

    if not xs:
        xs, ys = [0, 1000], [0, 1000]
    body = begin_sheet(sheet_project, number, title, "as noted", SCOPE_DISCLAIMER)
    banner = risk_banner(project)
    top_note = 0.48
    map_top = 0.95
    if banner:
        body.extend(simulated_banner(0.45, 0.40, 30.8, banner))
        top_note = 1.12
        map_top = 1.55
    pad = 600
    ox, oy, scale, ft_per_in = fit_map(
        min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad, 0.45, map_top, 30.4, 20.35 - map_top
    )
    # The title block prints the scale after the map extent is known.
    body[2] = ad._title_block(sheet_project, number, title, f'1" = {ft_per_in:,} ft')

    geo = []
    for ring in rings_ft:
        if len(ring) < 3:
            continue
        commands = []
        for index, (x, y) in enumerate(ring):
            sx, sy = ad._sheet(x, y, ox, oy, scale)
            commands.append(f"{'M' if index == 0 else 'L'}{sx:.2f},{sy:.2f}")
        commands.append("Z")
        geo.append(
            f'<path d="{" ".join(commands)}" fill="#F3F0E6" stroke="#B7B1A6" stroke-width="0.018" stroke-linejoin="round"/>'
        )
    body.extend(geo)

    # Neighborhood names, only when they will not pile up.
    placed_labels = []
    for name, x, y in labels:
        sx, sy = ad._sheet(x, y, ox, oy, scale)
        if sx < 0.6 or sx > 30.2 or sy < map_top + 0.15 or sy > 20.2:
            continue
        if any(abs(sx - px) < 1.3 and abs(sy - py) < 0.35 for px, py in placed_labels):
            continue
        placed_labels.append((sx, sy))
        body.append(ad._text(sx, sy, name, 0.11, anchor="middle", fill="#8A8478"))

    for dot in dots:
        sx, sy = ad._sheet(dot["x"], dot["y"], ox, oy, scale)
        if color_mode == "highlight":
            if dot["highlight"]:
                fill = "#C4533A"
                radius = 0.13
            else:
                fill = "#C5C5C5"
                radius = 0.055
        else:
            fill = condition_color(dot["condition"])
            radius = 0.07
        body.append(f'<circle cx="{sx:.2f}" cy="{sy:.2f}" r="{radius:.3f}" fill="{fill}" stroke="#222" stroke-width="0.012"/>')
        if dot["highlight"]:
            body.append(ad._text(sx + 0.16, sy + 0.04, dot["name"][:28], 0.11, weight=700))

    body.append(ad._north_arrow(29.15, map_top - 0.15))
    body.append(map_scale_bar(0.55, 20.55, ft_per_in))
    risk = project.get("risk") or {}
    if color_mode == "highlight":
        color_sentence = (
            "Gray dots are every BPS building with a coordinate in output/enrichment/buildings_enrichment.json. "
            "Red dots and labels are the buildings this project names. "
        )
    else:
        color_sentence = (
            "Each dot is a BPS building. Color is the 2015 BuildBPS overall building condition "
            "(DERIVED_school_buildings.csv): green excellent or good, gold fair, red poor, gray not assessed. "
            "This program does not name the buildings it will touch, so the dots are not a project-risk ranking. "
        )
    note = (
        color_sentence
        + f"The capital-plan risk score for this project is {risk.get('score', '—')} ({risk.get('tier', '—')}). "
        + "Neighborhood outlines are a simplified public Boston neighborhood file "
        "(plans/boston_neighborhoods.geojson, from the blackmad/neighborhoods extract). "
        "North is up."
    )
    lines, _ = paragraphs(0.5, 21.15, note, 145, 0.11, 0.16)
    body.extend(lines[:4])
    if color_mode == "condition":
        body.extend(_condition_legend(0.5, top_note))
    record = sheet_record(folder, number, title)
    record["_file"].write_text(finish_sheet(body, sheet_project, number), encoding="utf-8")
    return {key: record[key] for key in ("id", "title", "path")}


def _condition_legend(x: float, y: float) -> list[str]:
    parts = []
    items = [("Excellent", "#1F6B4A"), ("Good", "#4C9A6A"), ("Fair", "#E0A106"), ("Poor", "#C4533A"), ("Not assessed", "#9A9A9A")]
    cursor = x
    for label, color in items:
        parts.append(f'<circle cx="{cursor + 0.08:.2f}" cy="{y:.2f}" r="0.07" fill="{color}" stroke="#222" stroke-width="0.01"/>')
        parts.append(ad._text(cursor + 0.2, y + 0.04, label, 0.10))
        cursor += 1.7 if label != "Not assessed" else 2.2
    return parts


def draw_athletics(project: dict, cost: dict, folder) -> dict:
    """White Stadium grandstand, or a field-house site with no inventory footprint."""
    sheet_project = project_for_sheet(project)
    is_stadium = project["project_id"] == "CPS25133"
    if is_stadium:
        # Planning field, long axis north-south. East grandstand along +x.
        field_w, field_l = 160.0, 360.0
        stand_x, stand_y, stand_w, stand_d = 176.0, 40.0, 52.0, 280.0
        locker = (182.0, 48.0, 40.0, 70.0)
        bounds = (-30, -20, stand_x + stand_w + 20, field_l + 20)
        title = "Site and scope — East Grandstand"
    else:
        field_w, field_l = 100.0, 160.0
        stand_x = stand_y = stand_w = stand_d = 0
        locker = None
        bounds = (-40, -40, field_w + 40, field_l + 40)
        title = "Site and scope — field house"
    ox, oy, scale, ft_per_in = ad._fit(*bounds, 0.5, 0.55, 22.5, 20.2)
    body = begin_sheet(sheet_project, "S-101", title, f'1" = {ft_per_in}\'', SCOPE_DISCLAIMER)
    banner = risk_banner(project)
    if banner:
        body.extend(simulated_banner(0.45, 0.42, 22.2, banner))
    geo = []
    if is_stadium:
        geo.append(f'<rect x="0" y="0" width="{field_w:.1f}" height="{field_l:.1f}" fill="#E5F0DC" stroke="#222" stroke-width="1.2"/>')
        geo.append(
            f'<rect x="{stand_x:.1f}" y="{stand_y:.1f}" width="{stand_w:.1f}" height="{stand_d:.1f}" '
            f'fill="{TRADE_META["athletics"][1]}" fill-opacity="0.85" stroke="#222" stroke-width="1.0"/>'
        )
        lx, ly, lw, ld = locker
        geo.append(f'<rect x="{lx:.1f}" y="{ly:.1f}" width="{lw:.1f}" height="{ld:.1f}" fill="#F4E4D4" stroke="#222" stroke-width="0.7"/>')
    else:
        geo.append(
            f'<rect x="-24" y="-24" width="{field_w + 48:.1f}" height="{field_l + 48:.1f}" '
            f'fill="{TRADE_META["site"][1]}" fill-opacity="0.35" stroke="{TRADE_META["site"][1]}" stroke-width="0.8"/>'
        )
        geo.append(
            f'<rect x="0" y="0" width="{field_w:.1f}" height="{field_l:.1f}" fill="#F7F4EE" stroke="#222" stroke-width="1.2"/>'
        )
    body.append(f'<g transform="translate({ox:.4f},{oy:.4f}) scale({scale:.6f},{-scale:.6f})">{"".join(geo)}</g>')
    if is_stadium:
        sx, sy = ad._sheet(field_w / 2, field_l / 2, ox, oy, scale)
        body.append(ad._text(sx, sy, "FIELD", 0.16, anchor="middle", weight=700))
        body.append(ad._text(sx, sy + 0.2, "160 ft × 360 ft planning size", 0.10, anchor="middle"))
        gx, gy = ad._sheet(stand_x + stand_w / 2, stand_y + stand_d / 2, ox, oy, scale)
        body.append(ad._text(gx, gy, "EAST", 0.12, anchor="middle", weight=700, fill="#fff"))
        body.append(ad._text(gx, gy + 0.18, "GRANDSTAND", 0.12, anchor="middle", weight=700, fill="#fff"))
        lx, ly, lw, ld = locker
        tx, ty = ad._sheet(lx + lw / 2, ly + ld / 2, ox, oy, scale)
        body.append(ad._text(tx, ty, "LOCKERS", 0.10, anchor="middle", weight=700))
        note = (
            "White Stadium is not in the 141-building inventory, so this sheet has no gross area, year built, or enrichment point. "
            "The field is a planning rectangle, 160 by 360 feet, not a survey of Franklin Park. "
            "The east grandstand is 52 feet deep and 280 feet long, a planning size for the new stands, locker rooms, and support space in the capital-plan description. "
            "Existing stands, if any, are not drawn."
        )
    else:
        sx, sy = ad._sheet(field_w / 2, field_l / 2, ox, oy, scale)
        body.append(ad._text(sx, sy, "FIELD HOUSE", 0.14, anchor="middle", weight=700))
        body.append(ad._text(sx, sy + 0.2, "footprint not published", 0.10, anchor="middle"))
        note = (
            "The Dorchester Field House is not in the 141-building inventory. "
            "The rectangle is a placeholder, 100 by 160 feet, at a 1.6:1 aspect. It is not a measured plan. "
            "The tint is the exterior ground-improvement scope. "
            "The capital plan says the field house is adjacent to Ruth Batson Academy. That adjacency is not surveyed on this sheet."
        )
    body.append(ad._north_arrow(1.15, 1.25))
    body.append(ad._scale_bar(0.55, 21.15, ft_per_in))
    body.extend(_athletics_facts(project, cost, 0.7))
    lines, _ = paragraphs(0.5, 21.7, note, 100, 0.105, 0.15)
    body.extend(lines[:4])
    record = sheet_record(folder, "S-101", title)
    record["_file"].write_text(finish_sheet(body, sheet_project, "S-101"), encoding="utf-8")
    return {key: record[key] for key in ("id", "title", "path")}


def _athletics_facts(project: dict, cost: dict, y: float) -> list[str]:
    risk = project.get("risk") or {}
    rows = [
        ("Inventory building", "None"),
        ("Year built", "Not in the building file"),
        ("Gross area", "Not in the building file"),
        ("Floors", "Not applicable"),
        ("2015 condition", "Not assessed for this site"),
        ("Flood", "No building point in enrichment"),
        ("BERDO", "No building point in enrichment"),
        ("Project risk", f"{risk.get('score', '—')} ({risk.get('tier', '—')})"),
        ("Capital-plan budget", money(cost.get("capital_plan_usd"))),
        ("Net city cost", money(cost.get("net_city_cost_usd"))),
    ]
    parts = [ad._text(FACTS_X, y, "Key facts", 0.16, weight=700)]
    y += 0.28
    for label, value in rows:
        parts.append(f'<rect x="{FACTS_X:.2f}" y="{y:.2f}" width="{FACTS_W:.2f}" height="0.52" fill="#F7F5F0" stroke="#222" stroke-width="0.01"/>')
        parts.append(ad._text(FACTS_X + 0.1, y + 0.18, label, 0.09, fill="#555"))
        parts.append(ad._text(FACTS_X + 0.1, y + 0.38, value[:48], 0.12, weight=700))
        y += 0.52
    return parts


def render_scope_project(project: dict, kind: str, folder, buildings, enrichment, cost, neighborhoods) -> list[dict]:
    folder.mkdir(parents=True, exist_ok=True)
    if kind == "athletics":
        sheets = [draw_athletics(project, cost, folder)]
        trades = detect_trades(f"{project.get('project_name','')} {project.get('description','')}")
        site = {"label": project.get("school_name") or project["project_name"], "rows": [], "building_ids": []}
        sheets.append(draw_schedule(project, [site], [trades], cost, folder, "S-201", "Scope schedule"))
        return sheets
    if kind == "district_program":
        sheets = [
            draw_map(
                project, folder, "D-001", "District map", enrichment, buildings, neighborhoods, set(), "condition"
            )
        ]
        trades = detect_trades(f"{project.get('project_name','')} {project.get('description','')} {project.get('sub_category','')}")
        site = {"label": "District", "rows": [], "building_ids": []}
        # A district schedule should not invent a footprint. Use a dedicated table.
        sheets.append(_district_schedule(project, trades, cost, folder))
        return sheets

    sites = match_sites(project, buildings)
    trades_by_site = [_site_trades(project, site) for site in sites]
    sheets = []
    for index, (site, trades) in enumerate(zip(sites, trades_by_site), start=1):
        number = "S-101" if len(sites) == 1 else f"S-10{index}" if index < 10 else f"S-{100 + index}"
        # S-101, S-102, ... keeps a readable series. index 10 would be S-110 via the else branch.
        if len(sites) == 1:
            number = "S-101"
        else:
            number = f"S-{100 + index}"
        sheets.append(draw_building_sheet(project, site, trades, enrichment, cost, number, folder))
    if kind == "multi_site":
        highlight = {building_id for site in sites for building_id in site["building_ids"]}
        sheets.append(
            draw_map(project, folder, "D-001", "Sites map", enrichment, buildings, neighborhoods, highlight, "highlight")
        )
    sheets.append(draw_schedule(project, sites, trades_by_site, cost, folder, "S-201", "Scope schedule"))
    return sheets


def _district_schedule(project: dict, trades: list[str], cost: dict, folder) -> dict:
    sheet_project = project_for_sheet(project)
    body = begin_sheet(sheet_project, "D-101", "Program schedule", "N.T.S.", SCOPE_DISCLAIMER)
    banner = risk_banner(project)
    y = 0.55
    if banner:
        body.extend(simulated_banner(0.45, 0.42, 30.8, banner))
        y = 1.15
    body.append(ad._text(0.5, y, "Program schedule", 0.2, weight=700))
    y += 0.2
    description = (project.get("description") or "").strip()
    table = [("Item", "Quantity", "Basis")]
    for trade in trades:
        label = TRADE_META[trade][0]
        if "10 schools" in description:
            quantity = "About 10 schools a year, as the description states"
        else:
            quantity = "District-wide; schools and counts are not named"
        table.append((label, quantity, "The capital plan does not assign this line to a building."))
    body.append(ad._table(0.5, y, [5.5, 12.5, 12.4], table, row_h=0.40, font=0.12))
    y += 0.40 * len(table) + 0.35
    body.append(ad._text(0.5, y, "Capital-plan description (verbatim)", 0.14, weight=700))
    y += 0.22
    quoted = description or "(blank in the FY27 capital plan project_description field)"
    lines, y = paragraphs(0.5, y, quoted, 150, 0.13, 0.2)
    body.extend(lines)
    y += 0.16
    risk = project.get("risk") or {}
    note = (
        f"Budget {money(cost.get('capital_plan_usd'))}. Net city cost {money(cost.get('net_city_cost_usd'))}. "
        f"Project risk score {risk.get('score', '—')} ({risk.get('tier', '—')}). "
        "The district map colors buildings by 2015 condition because this program does not name sites. "
        "That color is not the project risk score. "
        "Budget, net cost, and the risk score are project-level figures from output/cost_model.json and output/projects.json."
    )
    extra, _ = paragraphs(0.5, y, note, 150, 0.12, 0.18)
    body.extend(extra)
    record = sheet_record(folder, "D-101", "Program schedule")
    record["_file"].write_text(finish_sheet(body, sheet_project, "D-101"), encoding="utf-8")
    return {key: record[key] for key in ("id", "title", "path")}
