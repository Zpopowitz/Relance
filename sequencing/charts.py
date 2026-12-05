"""Projector-readable SVG charts for the FY27–FY31 schedules."""

from __future__ import annotations

from pathlib import Path

LANES = [
    ("in_construction", "In construction", "#0B3A6A"),
    ("in_design", "In design", "#0E7C66"),
    ("district_program", "District programs", "#C47B00"),
    ("not_yet_scheduled", "Not yet scheduled", "#5B2C6F"),
]
LANE_COLOR = {key: color for key, _label, color in LANES}
PLAN_YEARS = ["FY27", "FY28", "FY29", "FY30", "FY31"]
FONT = "DejaVu Sans, Liberation Sans, Arial, sans-serif"


def _xml(text: object) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _short(name: str, limit: int = 42) -> str:
    text = name.replace("BPS: ", "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _millions(dollars: float) -> str:
    if abs(dollars) < 1:
        return "$0"
    value = dollars / 1_000_000
    if abs(value) >= 100:
        return f"${value:.0f}M"
    return f"${value:.1f}M"


def _timing_sets(document: dict) -> tuple[set[str], set[str], list[str], list[str]]:
    """Programs the optimizer moved, so the spend chart can show that shift."""
    earlier: list[str] = []
    later: list[str] = []
    earlier_ids: set[str] = set()
    later_ids: set[str] = set()
    for row in document["schedules"]["optimized"]:
        if row.get("lane") != "district_program":
            continue
        slip = float(row.get("slip_years") or 0)
        if slip <= -0.5:
            earlier_ids.add(row["project_id"])
            earlier.append(_short(row["project_name"], 28))
        elif slip >= 0.5:
            later_ids.add(row["project_id"])
            later.append(_short(row["project_name"], 28))
    return earlier_ids, later_ids, earlier, later


def _bucket_spend(rows: list[dict], earlier_ids: set[str], later_ids: set[str]) -> dict[str, dict[str, int]]:
    keys = ["in_construction", "in_design", "earlier", "other", "later"]
    totals = {key: {year: 0 for year in PLAN_YEARS} for key in keys}
    for row in rows:
        if row["project_id"] in earlier_ids:
            bucket = "earlier"
        elif row["project_id"] in later_ids:
            bucket = "later"
        elif row.get("lane") == "in_construction":
            bucket = "in_construction"
        elif row.get("lane") == "in_design":
            bucket = "in_design"
        else:
            bucket = "other"
        for year in PLAN_YEARS:
            totals[bucket][year] += int(row["spend_by_fy"].get(year, 0))
    return totals


def render_spend(document: dict) -> str:
    earlier_ids, later_ids, earlier_names, later_names = _timing_sets(document)
    published = _bucket_spend(document["schedules"]["published"], earlier_ids, later_ids)
    optimized = _bucket_spend(document["schedules"]["optimized"], earlier_ids, later_ids)
    limits = document["cash_limits_by_fy"]
    stack = [
        ("in_construction", "In construction", "#0B3A6A"),
        ("in_design", "In design", "#0E7C66"),
        ("earlier", f"Moved earlier ({len(earlier_names)})", "#1F7A3A"),
        ("other", "Other projects", "#C47B00"),
        ("later", f"Moved later ({len(later_names)})", "#9C3B2E"),
    ]
    cut_limits = (
        document.get("summary", {})
        .get("cut_10pct", {})
        .get("versus_optimized", {})
        .get("cash_limits_by_fy", {})
    )
    peak = 0.0
    for year in PLAN_YEARS:
        peak = max(peak, int(limits.get(year, 0)), int(cut_limits.get(year, 0) or 0))
        for source in (published, optimized):
            peak = max(peak, sum(source[key][year] for key, _label, _color in stack))
    peak = max(peak, 1)

    width, height = 1440, 920
    left, right, top, bottom = 96, 36, 132, 210
    plot_w = width - left - right
    plot_h = height - top - bottom
    group_w = plot_w / len(PLAN_YEARS)
    bar_w = 54
    y_max = peak * 1.18

    def y_of(dollars: float) -> float:
        return top + plot_h * (1 - dollars / y_max)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<rect width=\"100%\" height=\"100%\" fill=\"#ffffff\"/>",
        f'<text x="48" y="42" font-family="{FONT}" font-size="26" font-weight="700" fill="#142033">Escalated cash by fiscal year</text>',
        f'<text x="48" y="72" font-family="{FONT}" font-size="16" fill="#142033">{_xml(document.get("headline", ""))}</text>',
        f'<text x="48" y="96" font-family="{FONT}" font-size="14" fill="#3d4a5c">Left bar is the published schedule. Right bar is optimized. Both use the same annual cash limit.</text>',
        f'<text x="48" y="116" font-family="{FONT}" font-size="14" fill="#3d4a5c">Green marks district programs moved earlier. Red marks programs held later. The Gantt names each project.</text>',
    ]

    # Y grid
    for step in range(6):
        dollars = y_max * step / 5
        y = y_of(dollars)
        parts.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" stroke="#e2e6ec" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left - 12}" y="{y + 4:.1f}" text-anchor="end" font-family="{FONT}" font-size="13" fill="#3d4a5c">{_millions(dollars)}</text>'
        )

    def draw_stack(source: dict, x: float, year_key: str) -> None:
        cursor = 0
        for key, _label, color in stack:
            dollars = source[key][year_key]
            if dollars <= 0:
                continue
            y = y_of(cursor + dollars)
            h = y_of(cursor) - y
            parts.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w}" height="{max(h, 0):.1f}" fill="{color}"/>'
            )
            cursor += dollars

    limit_points = []
    cut_points = []
    for index, year in enumerate(PLAN_YEARS):
        cx = left + group_w * index + group_w / 2
        draw_stack(published, cx - bar_w - 6, year)
        draw_stack(optimized, cx + 6, year)
        limit_points.append((cx, y_of(int(limits.get(year, 0)))))
        if cut_limits:
            cut_points.append((cx, y_of(int(cut_limits.get(year, 0)))))
        parts.append(
            f'<text x="{cx:.1f}" y="{top + plot_h + 28}" text-anchor="middle" font-family="{FONT}" font-size="16" font-weight="700" fill="#142033">{year}</text>'
        )
        parts.append(
            f'<text x="{cx - bar_w / 2 - 6:.1f}" y="{top + plot_h + 48}" text-anchor="middle" font-family="{FONT}" font-size="12" fill="#3d4a5c">Published</text>'
        )
        parts.append(
            f'<text x="{cx + bar_w / 2 + 6:.1f}" y="{top + plot_h + 48}" text-anchor="middle" font-family="{FONT}" font-size="12" fill="#3d4a5c">Optimized</text>'
        )

    if len(limit_points) > 1:
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in limit_points)
        parts.append(
            f'<polyline points="{path}" fill="none" stroke="#142033" stroke-width="3"/>'
        )
        for x, y in limit_points:
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#142033"/>')
    if len(cut_points) > 1:
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in cut_points)
        parts.append(
            f'<polyline points="{path}" fill="none" stroke="#4A306D" stroke-width="2.5" stroke-dasharray="7 5"/>'
        )

    # Legend
    legend_y = height - 100
    legend_x = 48
    for _key, label, color in stack:
        parts.append(f'<rect x="{legend_x}" y="{legend_y}" width="16" height="16" fill="{color}"/>')
        parts.append(
            f'<text x="{legend_x + 22}" y="{legend_y + 13}" font-family="{FONT}" font-size="14" fill="#142033">{label}</text>'
        )
        legend_x += 200
    parts.append(
        f'<line x1="48" y1="{height - 64}" x2="78" y2="{height - 64}" stroke="#142033" stroke-width="3"/>'
    )
    parts.append(
        f'<text x="86" y="{height - 59}" font-family="{FONT}" font-size="14" fill="#142033">Annual cash limit</text>'
    )
    if cut_points:
        parts.append(
            f'<line x1="280" y1="{height - 64}" x2="310" y2="{height - 64}" stroke="#4A306D" stroke-width="2.5" stroke-dasharray="7 5"/>'
        )
        parts.append(
            f'<text x="318" y="{height - 59}" font-family="{FONT}" font-size="14" fill="#142033">Limit after a 10% cut</text>'
        )
    parts.append(
        f'<text x="48" y="{height - 14}" font-family="{FONT}" font-size="12" fill="#5c6b7a">Escalated dollars from output/cost_model.json. The limit is the published status phasing, because the capital plan has no fiscal-year columns. Delay savings are not inside the bars.</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def render_gantt(document: dict, schedule_key: str, title: str) -> str:
    rows = document["schedules"][schedule_key]
    years = list(PLAN_YEARS)
    # Include a later year only when this schedule spends there.
    extra = []
    for row in rows:
        for year in row["spend_by_fy"]:
            if year not in years and year not in extra and row["spend_by_fy"][year] > 0:
                extra.append(year)
    extra.sort()
    years.extend(extra[:3])

    width = 1500
    label_w = 520
    right = 36
    top = 108
    row_h = 26
    axis_h = 36
    foot = 72
    height = top + axis_h + row_h * len(rows) + foot
    plot_w = width - label_w - right
    year_w = plot_w / len(years)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<rect width=\"100%\" height=\"100%\" fill=\"#ffffff\"/>",
        f'<text x="32" y="40" font-family="{FONT}" font-size="26" font-weight="700" fill="#142033">{_xml(title)}</text>',
        f'<text x="32" y="68" font-family="{FONT}" font-size="15" fill="#142033">{_xml(document.get("headline", ""))}</text>',
        f'<text x="32" y="90" font-family="{FONT}" font-size="13" fill="#3d4a5c">Each bar is escalated cash. Color is where the project sits in the plan. A red outline means the start moved later than published. Rank 1 is the highest risk.</text>',
    ]
    header_y = top + 22
    for index, year in enumerate(years):
        x = label_w + year_w * index
        parts.append(
            f'<text x="{x + year_w / 2:.1f}" y="{header_y}" text-anchor="middle" font-family="{FONT}" font-size="14" font-weight="700" fill="#142033">{year}</text>'
        )
        parts.append(
            f'<line x1="{x:.1f}" y1="{top + axis_h}" x2="{x:.1f}" y2="{top + axis_h + row_h * len(rows)}" stroke="#e6eaf0" stroke-width="1"/>'
        )

    for index, row in enumerate(rows):
        y = top + axis_h + index * row_h
        if index % 2 == 0:
            parts.append(
                f'<rect x="24" y="{y}" width="{width - 48}" height="{row_h}" fill="#f6f8fb"/>'
            )
        rank = row.get("risk_rank", "")
        slip = row.get("slip_years", 0)
        slip_note = ""
        if isinstance(slip, (int, float)) and slip > 0.05:
            slip_note = f"  +{slip:g} yr"
        elif isinstance(slip, (int, float)) and slip < -0.05:
            slip_note = f"  {slip:g} yr"
        label = f"{rank:>2}. {_short(row['project_name'], 40)}{slip_note}"
        parts.append(
            f'<text x="32" y="{y + 17}" font-family="{FONT}" font-size="13" fill="#142033">{_xml(label)}</text>'
        )
        color = LANE_COLOR.get(row.get("lane"), "#5B2C6F")
        start = row["start_fy"]
        end = row["end_fy"]
        if start not in years:
            start = years[0]
        if end not in years:
            end = years[-1]
        x0 = label_w + year_w * years.index(start) + 4
        x1 = label_w + year_w * (years.index(end) + 1) - 4
        bar_y = y + 5
        bar_h = row_h - 10
        stroke = "#8C2F39" if isinstance(slip, (int, float)) and slip > 0.05 else "none"
        stroke_w = 2 if stroke != "none" else 0
        parts.append(
            f'<rect x="{x0:.1f}" y="{bar_y}" width="{max(x1 - x0, 6):.1f}" height="{bar_h}" rx="3" fill="{color}" stroke="{stroke}" stroke-width="{stroke_w}"/>'
        )

    legend_y = height - 40
    legend_x = 32
    for _key, label, color in LANES:
        parts.append(f'<rect x="{legend_x}" y="{legend_y}" width="14" height="14" rx="2" fill="{color}"/>')
        parts.append(
            f'<text x="{legend_x + 20}" y="{legend_y + 12}" font-family="{FONT}" font-size="13" fill="#142033">{label}</text>'
        )
        legend_x += 220
    parts.append(
        f'<rect x="{legend_x}" y="{legend_y}" width="14" height="14" rx="2" fill="none" stroke="#8C2F39" stroke-width="2"/>'
    )
    parts.append(
        f'<text x="{legend_x + 20}" y="{legend_y + 12}" font-family="{FONT}" font-size="13" fill="#142033">Slipped later</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def write_charts(document: dict, directory: Path) -> dict[str, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    files = {
        "gantt_published.svg": render_gantt(document, "published", "Published schedule, FY27–FY31"),
        "gantt_optimized.svg": render_gantt(document, "optimized", "Optimized schedule, FY27–FY31"),
        "spend_by_year.svg": render_spend(document),
    }
    written = {}
    for name, svg in files.items():
        path = directory / name
        path.write_text(svg)
        written[name] = path
    return written
