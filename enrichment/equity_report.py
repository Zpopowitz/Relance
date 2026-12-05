"""Equity distribution, projector graphics, and the data-issues register.

Reads the committed outputs (projects, allocation, cost model, enrichment,
architecture). Does not read simulated source tables.

    python enrichment/equity_report.py
"""

from __future__ import annotations

import json
import math
import os
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "enrichment"


def output_dir() -> Path:
    """Folder that holds projects.json and allocation.json.

    The district pipeline sets RELANCE_OUT. Reading allocation from that folder
    at run time is what keeps the equity dollars on the same funded set as the score.
    """
    env = os.environ.get("RELANCE_OUT")
    if env:
        return Path(env)
    return ROOT / "output"
CACHE = Path(__file__).resolve().parent / "cache"
ARTIFACTS = Path("/opt/cursor/artifacts")

NEIGHBORHOOD_URL = (
    "https://raw.githubusercontent.com/blackmad/neighborhoods/master/boston.geojson"
)
RETRIEVED = "2026-12-05"

FLOOD_LABEL = {
    0: "Outside projected flood",
    1: "2070s 1% flood",
    2: "2050s 1% flood",
    3: "2030s flood or FEMA SFHA",
}
QUARTILE_LABEL = {
    "Q1": "Q1 lowest",
    "Q2": "Q2",
    "Q3": "Q3",
    "Q4": "Q4 highest",
    "unknown": "Unknown",
    "district-wide": "District-wide",
}


def load(path):
    return json.loads(Path(path).read_text())


def money(value):
    return int(round(value))


def split_integer(total, weights):
    """Largest-remainder split so the pieces sum to total."""
    weights = list(weights)
    if not weights or total is None:
        return []
    weight_sum = sum(weights)
    if weight_sum <= 0:
        even = [0] * len(weights)
        return even
    raw = [total * weight / weight_sum for weight in weights]
    floors = [math.floor(x) for x in raw]
    left = int(total) - sum(floors)
    order = sorted(range(len(raw)), key=lambda i: (raw[i] - floors[i], -i), reverse=True)
    for index in order[:left]:
        floors[index] += 1
    return floors


def percentile(values, p):
    ordered = sorted(values)
    if not ordered:
        return None
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * p
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def quartile(value, cuts):
    if value is None:
        return "unknown"
    if value <= cuts[0]:
        return "Q1"
    if value <= cuts[1]:
        return "Q2"
    if value <= cuts[2]:
        return "Q3"
    return "Q4"


def xml(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def ring_path(ring, project):
    if len(ring) < 3:
        return ""
    parts = [f"M {project(ring[0][0], ring[0][1])[0]:.1f} {project(ring[0][0], ring[0][1])[1]:.1f}"]
    for lon, lat in ring[1:]:
        x, y = project(lon, lat)
        parts.append(f"L {x:.1f} {y:.1f}")
    parts.append("Z")
    return " ".join(parts)


def geometry_paths(geometry, project):
    gtype = geometry["type"]
    coords = geometry["coordinates"]
    paths = []
    if gtype == "Polygon":
        paths.append(" ".join(ring_path(ring, project) for ring in coords))
    elif gtype == "MultiPolygon":
        for polygon in coords:
            paths.append(" ".join(ring_path(ring, project) for ring in polygon))
    return paths


def bbox_center(geometry):
    xs = []
    ys = []

    def walk(node):
        if isinstance(node[0], (int, float)):
            xs.append(node[0])
            ys.append(node[1])
        else:
            for child in node:
                walk(child)

    walk(geometry["coordinates"])
    if not xs:
        return None
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def centroid(geometry):
    points = []

    def walk(node):
        if isinstance(node[0], (int, float)):
            points.append(node)
        else:
            for child in node:
                walk(child)

    walk(geometry["coordinates"])
    if not points:
        return None
    lon = sum(p[0] for p in points) / len(points)
    lat = sum(p[1] for p in points) / len(points)
    return lon, lat


def fetch_neighborhoods():
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / "boston_neighborhoods.geojson"
    if not path.exists() or path.stat().st_size < 1000:
        request = urllib.request.Request(NEIGHBORHOOD_URL, headers={"User-Agent": "RelanceEnrichment/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            path.write_bytes(response.read())
    return json.loads(path.read_text())


def build_projects(folder: Path | None = None):
    folder = folder or output_dir()
    projects = load(folder / "projects.json")
    allocation = load(folder / "allocation.json")
    enrichment_path = folder / "enrichment" / "buildings_enrichment.json"
    enrichment = load(enrichment_path)
    funded_rows = allocation["funded"]
    funded_sum = sum(row["amount_usd"] for row in funded_rows)
    stated = allocation.get("funded_planning_cost_usd")
    if stated is not None and stated != funded_sum:
        raise SystemExit(
            f"allocation.json funded_planning_cost_usd is {stated} but the funded rows sum to {funded_sum}"
        )
    buildings = {row["building_id"]: row for row in enrichment["buildings"]}
    funded = {row["project_id"]: row for row in allocation["funded"]}
    deferred = {row["project_id"]: row for row in allocation["deferred"]}

    high_needs_values = [
        row["values"]["dese_high_needs_pct"]
        for row in enrichment["buildings"]
        if row["values"].get("dese_high_needs_pct") is not None
    ]
    poverty_values = [
        row["values"]["acs_pct_children_in_poverty"]
        for row in enrichment["buildings"]
        if row["values"].get("acs_pct_children_in_poverty") is not None
    ]
    cuts = {
        "high_needs_pct": {
            "p25": round(percentile(high_needs_values, 0.25), 1),
            "p50": round(percentile(high_needs_values, 0.50), 1),
            "p75": round(percentile(high_needs_values, 0.75), 1),
            "buildings": len(high_needs_values),
        },
        "child_poverty_pct": {
            "p25": round(percentile(poverty_values, 0.25), 1),
            "p50": round(percentile(poverty_values, 0.50), 1),
            "p75": round(percentile(poverty_values, 0.75), 1),
            "buildings": len(poverty_values),
        },
    }
    hn_cuts = (cuts["high_needs_pct"]["p25"], cuts["high_needs_pct"]["p50"], cuts["high_needs_pct"]["p75"])
    pov_cuts = (
        cuts["child_poverty_pct"]["p25"],
        cuts["child_poverty_pct"]["p50"],
        cuts["child_poverty_pct"]["p75"],
    )
    scores = sorted(project["risk"]["score"] for project in projects["projects"])
    risk_cut = percentile(scores, 0.75)

    rows = []
    for project in projects["projects"]:
        project_id = project["project_id"]
        if project_id in funded:
            status = "funded"
            amount = funded[project_id]["amount_usd"]
        elif project_id in deferred:
            status = "deferred"
            amount = deferred[project_id]["amount_usd"]
        else:
            status = "unallocated"
            amount = 0
        ids = []
        for building_id in project.get("building_ids") or []:
            if building_id and building_id not in ids:
                ids.append(building_id)
        linked = [buildings[building_id] for building_id in ids if building_id in buildings]
        district = len(linked) == 0
        pieces = []
        for building in linked:
            values = building["values"]
            pieces.append(
                {
                    "building_id": building["building_id"],
                    "neighborhood": building.get("neighborhood") or "Unknown",
                    "high_needs_pct": values.get("dese_high_needs_pct"),
                    "high_needs_quartile": quartile(values.get("dese_high_needs_pct"), hn_cuts),
                    "child_poverty_pct": values.get("acs_pct_children_in_poverty"),
                    "child_poverty_quartile": quartile(values.get("acs_pct_children_in_poverty"), pov_cuts),
                    "flood_ordinal": values.get("flood_exposure_ordinal"),
                    "flood_class": FLOOD_LABEL.get(values.get("flood_exposure_ordinal"), "Unknown"),
                    "enrollment": values.get("enrollment_sy2026"),
                    "latitude": building.get("latitude"),
                    "longitude": building.get("longitude"),
                    "school_name": building.get("school_name"),
                }
            )
        rows.append(
            {
                "project_id": project_id,
                "project_name": project["project_name"],
                "status": status,
                "amount_usd": amount,
                "risk_score": project["risk"]["score"],
                "risk_rank": project["risk"]["rank"],
                "risk_tier": project["risk"]["tier"],
                "highest_risk": project["risk"]["score"] >= risk_cut,
                "district_wide": district,
                "buildings": pieces,
                "published_neighborhood": project.get("neighborhood"),
            }
        )
    return {
        "projects": rows,
        "buildings": buildings,
        "cuts": cuts,
        "risk_cut": round(risk_cut, 1),
        "budget_note": projects.get("budget_source"),
        "allocation_method": allocation.get("method"),
        "funded_total": funded_sum,
        "deferred_total": sum(row["amount_usd"] for row in allocation["deferred"]),
        "allocation_path": str(folder / "allocation.json"),
    }


def group_rows(bundle, key_fn):
    """Attribute each building-linked project across its buildings. District-wide stays whole."""
    buckets = {}

    def bucket(name):
        if name not in buckets:
            buckets[name] = {
                "group": name,
                "funded_usd": 0,
                "deferred_usd": 0,
                "project_weight": 0.0,
                "risk_weight": 0.0,
                "project_ids": [],
                "building_ids": set(),
                "students": 0,
                "buildings_missing_enrollment": 0,
                "enrollment_seen": set(),
            }
        return buckets[name]

    for project in bundle["projects"]:
        amount = project["amount_usd"]
        funded = amount if project["status"] == "funded" else 0
        deferred = amount if project["status"] == "deferred" else 0
        if project["district_wide"]:
            target = bucket("district-wide")
            target["funded_usd"] += funded
            target["deferred_usd"] += deferred
            target["project_weight"] += 1
            target["risk_weight"] += project["risk_score"]
            target["project_ids"].append(project["project_id"])
            continue
        shares = split_integer(funded, [1] * len(project["buildings"]))
        deferred_shares = split_integer(deferred, [1] * len(project["buildings"]))
        for building, funded_share, deferred_share in zip(project["buildings"], shares, deferred_shares):
            target = bucket(key_fn(building))
            target["funded_usd"] += funded_share
            target["deferred_usd"] += deferred_share
            target["project_weight"] += 1 / len(project["buildings"])
            target["risk_weight"] += project["risk_score"] / len(project["buildings"])
            if project["project_id"] not in target["project_ids"]:
                target["project_ids"].append(project["project_id"])
            if building["building_id"] not in target["enrollment_seen"]:
                target["building_ids"].add(building["building_id"])
                target["enrollment_seen"].add(building["building_id"])
                if building["enrollment"] is None:
                    target["buildings_missing_enrollment"] += 1
                else:
                    target["students"] += building["enrollment"]

    funded_total = bundle["funded_total"] or 1
    deferred_total = bundle["deferred_total"] or 1
    results = []
    for name, row in buckets.items():
        students = row["students"]
        complete = row["buildings_missing_enrollment"] == 0 and students > 0
        results.append(
            {
                "group": name,
                "funded_usd": row["funded_usd"],
                "deferred_usd": row["deferred_usd"],
                "funded_share_pct": round(100 * row["funded_usd"] / funded_total, 1),
                "deferred_share_pct": round(100 * row["deferred_usd"] / deferred_total, 1),
                "project_count": round(row["project_weight"], 2),
                "projects_touching": len(row["project_ids"]),
                "project_ids": row["project_ids"],
                "building_count": len(row["building_ids"]),
                "mean_risk_score": round(row["risk_weight"] / row["project_weight"], 1) if row["project_weight"] else None,
                "students": students if students else None,
                "buildings_missing_enrollment": row["buildings_missing_enrollment"],
                "funded_usd_per_student": money(row["funded_usd"] / students) if complete and row["funded_usd"] else (0 if complete else None),
                "deferred_usd_per_student": money(row["deferred_usd"] / students) if complete and students else None,
            }
        )
    return results


def order_groups(rows, order):
    rank = {name: index for index, name in enumerate(order)}
    return sorted(rows, key=lambda row: (rank.get(row["group"], 50), row["group"]))


def headlines(bundle, groups):
    hn = {row["group"]: row for row in groups["high_needs_quartile"]}
    flood = {row["group"]: row for row in groups["flood_exposure"]}
    q4 = hn.get("Q4 highest", {"funded_share_pct": 0, "funded_usd": 0, "deferred_usd": 0, "students": None, "funded_usd_per_student": None})
    q1 = hn.get("Q1 lowest", {"funded_share_pct": 0, "funded_usd": 0, "students": None, "funded_usd_per_student": None})
    district = next(row for row in groups["neighborhood"] if row["group"] == "district-wide")
    top_projects = [project for project in bundle["projects"] if project["highest_risk"]]
    top_buildings = []
    top_q4 = 0
    for project in top_projects:
        for building in project["buildings"]:
            top_buildings.append(building)
            if building["high_needs_quartile"] == "Q4":
                top_q4 += 1
    # unique buildings
    seen = set()
    unique_top = []
    unique_q4 = 0
    for building in top_buildings:
        if building["building_id"] in seen:
            continue
        seen.add(building["building_id"])
        unique_top.append(building)
        if building["high_needs_quartile"] == "Q4":
            unique_q4 += 1
    y_pct = round(100 * unique_q4 / len(unique_top), 1) if unique_top else None
    flood_row = flood.get("2030s flood or FEMA SFHA", {"funded_share_pct": 0, "funded_usd": 0, "deferred_usd": 0, "building_count": 0})
    flood_buildings = [
        building
        for building in bundle["buildings"].values()
        if building["values"].get("flood_exposure_ordinal") == 3
    ]
    flood_neighborhoods = {building.get("neighborhood") for building in flood_buildings}
    where = (
        "All of them are in " + next(iter(flood_neighborhoods)) + "."
        if len(flood_neighborhoods) == 1
        else "They are in " + ", ".join(sorted(name for name in flood_neighborhoods if name)) + "."
    )
    per_student = ""
    if q4.get("funded_usd_per_student") is not None and q1.get("funded_usd_per_student") is not None:
        per_student = (
            f" Funded dollars per student are ${q4['funded_usd_per_student']:,} in the highest-need quartile "
            f"and ${q1['funded_usd_per_student']:,} in the lowest, counting only groups where every served building has an enrollment."
        )
    lines = [
        (
            f"Schools in the highest-need quartile get {q4['funded_share_pct']}% of funded dollars "
            f"(${q4['funded_usd']:,}) and hold {y_pct}% of the buildings on the highest-risk projects "
            f"({unique_q4} of {len(unique_top)})."
        ),
        (
            f"District-wide programs, kept in one row, are ${district['funded_usd']:,} of funded dollars "
            f"({district['funded_share_pct']}%) and ${district['deferred_usd']:,} of deferred dollars "
            f"across {district['projects_touching']} projects. That money is not spread across neighborhoods."
        ),
        (
            f"Buildings in the 2030s flood layer or a FEMA special flood hazard area sit on "
            f"{flood_row['funded_share_pct']}% of funded dollars (${flood_row['funded_usd']:,}) and "
            f"${flood_row['deferred_usd']:,} of deferred dollars. {len(flood_buildings)} buildings are in that class. {where}"
        ),
    ]
    if per_student:
        lines.append(per_student.strip())
    poverty = {row["group"]: row for row in groups["child_poverty_quartile"]}
    pq4 = poverty.get("Q4 highest")
    if pq4:
        lines.append(
            f"Schools in the highest child-poverty quartile get {pq4['funded_share_pct']}% of funded dollars "
            f"(${pq4['funded_usd']:,}) and ${pq4['deferred_usd']:,} of deferred dollars. "
            f"The lowest quartile is every tract whose published child-poverty rate is 0, and many of those rates have a large margin of error."
        )
    lines.append(
        "Two joins inside the highest-need dollars are unsettled. The $50 million Ruth Batson line is on BPS-110A in the risk score and on BPS-068 in the plan set. "
        "The $27 million bathroom line is titled for various schools, and only Condon is in the building table, so the whole amount sits on that school."
    )
    return lines


def write_map(bundle, neighborhoods):
    funded_by_building = defaultdict(int)
    deferred_by_building = defaultdict(int)
    flood_by_building = {}
    info = {}
    for project in bundle["projects"]:
        if project["district_wide"]:
            continue
        funded = project["amount_usd"] if project["status"] == "funded" else 0
        deferred = project["amount_usd"] if project["status"] == "deferred" else 0
        f_shares = split_integer(funded, [1] * len(project["buildings"]))
        d_shares = split_integer(deferred, [1] * len(project["buildings"]))
        for building, f_share, d_share in zip(project["buildings"], f_shares, d_shares):
            funded_by_building[building["building_id"]] += f_share
            deferred_by_building[building["building_id"]] += d_share
            flood_by_building[building["building_id"]] = building["flood_ordinal"]
            info[building["building_id"]] = building
    # buildings with no project still get a dot
    for building_id, row in bundle["buildings"].items():
        if building_id not in info:
            values = row["values"]
            info[building_id] = {
                "building_id": building_id,
                "neighborhood": row.get("neighborhood"),
                "latitude": row.get("latitude"),
                "longitude": row.get("longitude"),
                "school_name": row.get("school_name"),
                "flood_ordinal": values.get("flood_exposure_ordinal"),
            }
            flood_by_building[building_id] = values.get("flood_exposure_ordinal")

    lons = []
    lats = []
    for feature in neighborhoods["features"]:
        def walk(node):
            if isinstance(node[0], (int, float)):
                lons.append(node[0])
                lats.append(node[1])
            else:
                for child in node:
                    walk(child)
        walk(feature["geometry"]["coordinates"])
    minlon, maxlon = min(lons), max(lons)
    minlat, maxlat = min(lats), max(lats)
    cos = math.cos(math.radians((minlat + maxlat) / 2))
    origin_x, origin_y = 20, 108
    map_w, map_h = 1120, 840

    def project(lon, lat):
        x = origin_x + (lon - minlon) * cos / ((maxlon - minlon) * cos) * map_w
        y = origin_y + (maxlat - lat) / (maxlat - minlat) * map_h
        return x, y

    max_funded = max(funded_by_building.values()) if funded_by_building else 1
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="980" viewBox="0 0 1600 980">',
        '<rect width="1600" height="980" fill="#F6F3EC"/>',
        '<text x="28" y="46" font-family="Inter, Liberation Sans, sans-serif" font-size="30" font-weight="650" fill="#1C1917">Where the FY27 school dollars land</text>',
        '<text x="28" y="76" font-family="Inter, Liberation Sans, sans-serif" font-size="16" fill="#44403C">Teal is funded, orange is deferred, blue is both. Size is funded dollars. A dark ring is the 2030s flood.</text>',
    ]
    labels = []
    for feature in neighborhoods["features"]:
        name = feature["properties"].get("name") or ""
        for path in geometry_paths(feature["geometry"], project):
            parts.append(f'<path d="{path}" fill="#E7E1D6" stroke="#A8A29E" stroke-width="1" fill-rule="evenodd"/>')
        center = bbox_center(feature["geometry"])
        skip = {"Leather District", "Harbor Islands", "South Boston Waterfront", "West End", "Beacon Hill", "Downtown"}
        if center and name not in skip:
            x, y = project(*center)
            if origin_y + 8 < y < origin_y + map_h - 8:
                labels.append((x, y, name))
    dots = []
    for building_id, building in info.items():
        if building.get("longitude") is None:
            continue
        funded = funded_by_building.get(building_id, 0)
        deferred = deferred_by_building.get(building_id, 0)
        if funded and deferred:
            color = "#1E3A8A"
        elif funded:
            color = "#0F766E"
        elif deferred:
            color = "#C2410C"
        else:
            color = "#CBD5E1"
        if funded:
            radius = 5 + 26 * math.sqrt(funded / max_funded)
        elif deferred:
            radius = 7
        else:
            radius = 3.2
        x, y = project(building["longitude"], building["latitude"])
        ring = flood_by_building.get(building_id) == 3
        dots.append((radius, x, y, color, ring, building_id))
    for radius, x, y, color, ring, building_id in sorted(dots, key=lambda item: -item[0]):
        stroke = "#7C2D12" if ring else "#FFFFFF"
        stroke_width = 2.4 if ring else 0.8
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="{color}" stroke="{stroke}" stroke-width="{stroke_width}"><title>{xml(building_id)}</title></circle>'
        )
    for x, y, name in labels:
        parts.append(
            f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="middle" font-family="Inter, Liberation Sans, sans-serif" font-size="12" fill="#44403C" stroke="#F6F3EC" stroke-width="3" paint-order="stroke">{xml(name)}</text>'
        )
    # legend panel
    parts.append('<rect x="1168" y="110" width="390" height="760" rx="16" fill="#FFFcf7" stroke="#E7E1D6"/>')
    parts.append('<text x="1196" y="156" font-family="Inter, Liberation Sans, sans-serif" font-size="20" font-weight="650" fill="#1C1917">How to read the dots</text>')
    legend = [
        ("#0F766E", "Funded, and not also deferred"),
        ("#C2410C", "Deferred"),
        ("#1E3A8A", "On both a funded and a deferred project"),
        ("#CBD5E1", "No FY27 project linked"),
    ]
    y = 200
    for color, label in legend:
        parts.append(f'<circle cx="1216" cy="{y}" r="9" fill="{color}" stroke="#FFFFFF"/>')
        parts.append(f'<text x="1240" y="{y+5}" font-family="Inter, Liberation Sans, sans-serif" font-size="15" fill="#1C1917">{xml(label)}</text>')
        y += 36
    parts.append(f'<circle cx="1216" cy="{y}" r="9" fill="#0F766E" stroke="#7C2D12" stroke-width="2.4"/>')
    parts.append(f'<text x="1240" y="{y+5}" font-family="Inter, Liberation Sans, sans-serif" font-size="15" fill="#1C1917">Ring: 2030s flood or FEMA zone</text>')
    y += 56
    parts.append(f'<text x="1196" y="{y}" font-family="Inter, Liberation Sans, sans-serif" font-size="16" font-weight="650" fill="#1C1917">Size is funded dollars</text>')
    y += 48
    for dollars, label in ((max_funded, "Largest building share"), (max_funded / 4, "One quarter of that share")):
        radius = 5 + 26 * math.sqrt(dollars / max_funded)
        parts.append(f'<circle cx="1224" cy="{y}" r="{radius:.1f}" fill="#0F766E"/>')
        parts.append(f'<text x="1272" y="{y+5}" font-family="Inter, Liberation Sans, sans-serif" font-size="15" fill="#1C1917">{xml(label)}</text>')
        y += radius + 28
    y += 10
    parts.append(f'<text x="1196" y="{y}" font-family="Inter, Liberation Sans, sans-serif" font-size="14" fill="#44403C">District-wide lines, including White</text>')
    parts.append(f'<text x="1196" y="{y+20}" font-family="Inter, Liberation Sans, sans-serif" font-size="14" fill="#44403C">Stadium, are not dots. They are the</text>')
    parts.append(f'<text x="1196" y="{y+40}" font-family="Inter, Liberation Sans, sans-serif" font-size="14" fill="#44403C">district-wide bar on the chart.</text>')
    parts.append(f'<text x="1196" y="{y+78}" font-family="Inter, Liberation Sans, sans-serif" font-size="13" fill="#78716C">Neighborhood boundaries: Boston</text>')
    parts.append(f'<text x="1196" y="{y+96}" font-family="Inter, Liberation Sans, sans-serif" font-size="13" fill="#78716C">neighborhoods GeoJSON, {RETRIEVED}.</text>')
    parts.append("</svg>")
    (OUT / "equity_map.svg").write_text("\n".join(parts))


def write_bars(groups):
    rows = [row for row in groups["high_needs_quartile"]]
    width, height = 1600, 900
    left, right, top, bottom = 110, 60, 150, 120
    plot_w = width - left - right
    plot_h = height - top - bottom
    max_value = max([row["funded_usd"] for row in rows] + [row["deferred_usd"] for row in rows] + [1])
    step = 50_000_000
    ceiling = math.ceil(max_value / step) * step

    def y_of(value):
        return top + plot_h - (value / ceiling) * plot_h

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900">',
        '<rect width="1600" height="900" fill="#F6F3EC"/>',
        '<text x="60" y="58" font-family="Inter, Liberation Sans, sans-serif" font-size="32" font-weight="650" fill="#1C1917">Funded and deferred dollars by student need</text>',
        '<text x="60" y="92" font-family="Inter, Liberation Sans, sans-serif" font-size="16" fill="#44403C">Quartiles of DESE high-needs share. Q4 is the highest need. District-wide programs stay in their own bar. A project\'s dollars are split evenly across its buildings.</text>',
    ]
    marks = range(0, ceiling + 1, step)
    for value in marks:
        y = y_of(value)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" stroke="#E7E1D6"/>')
        parts.append(
            f'<text x="{left - 14}" y="{y + 5:.1f}" text-anchor="end" font-family="Inter, Liberation Sans, sans-serif" font-size="14" fill="#57534E">${value // 1_000_000}M</text>'
        )
    slot = plot_w / len(rows)
    bar_w = min(46, slot * 0.28)
    for index, row in enumerate(rows):
        cx = left + slot * (index + 0.5)
        for value, color, shift in (
            (row["funded_usd"], "#0F766E", -bar_w - 4),
            (row["deferred_usd"], "#C2410C", 4),
        ):
            y = y_of(value)
            h = top + plot_h - y
            parts.append(f'<rect x="{cx + shift:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{max(h, 0):.1f}" rx="4" fill="{color}"/>')
            label = f"${value / 1_000_000:.1f}M" if value else "$0"
            parts.append(
                f'<text x="{cx + shift + bar_w / 2:.1f}" y="{y - 8:.1f}" text-anchor="middle" font-family="Inter, Liberation Sans, sans-serif" font-size="13" fill="#1C1917">{label}</text>'
            )
        parts.append(
            f'<text x="{cx:.1f}" y="{top + plot_h + 32}" text-anchor="middle" font-family="Inter, Liberation Sans, sans-serif" font-size="16" font-weight="650" fill="#1C1917">{xml(row["group"])}</text>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{top + plot_h + 54}" text-anchor="middle" font-family="Inter, Liberation Sans, sans-serif" font-size="13" fill="#57534E">{row["funded_share_pct"]}% of funded</text>'
        )
    parts.append('<rect x="60" y="840" width="16" height="16" rx="3" fill="#0F766E"/>')
    parts.append('<text x="84" y="853" font-family="Inter, Liberation Sans, sans-serif" font-size="15" fill="#1C1917">Funded</text>')
    parts.append('<rect x="180" y="840" width="16" height="16" rx="3" fill="#C2410C"/>')
    parts.append('<text x="204" y="853" font-family="Inter, Liberation Sans, sans-serif" font-size="15" fill="#1C1917">Deferred</text>')
    parts.append("</svg>")
    (OUT / "equity_bars.svg").write_text("\n".join(parts))


def render_pngs():
    import cairosvg

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    pairs = [
        (OUT / "equity_map.svg", OUT / "equity-map.png", ARTIFACTS / "equity-map.png"),
        (OUT / "equity_bars.svg", OUT / "equity-bars.png", ARTIFACTS / "equity-bars.png"),
    ]
    for svg, png, artifact in pairs:
        cairosvg.svg2png(url=str(svg), write_to=str(png), output_width=1600)
        artifact.write_bytes(png.read_bytes())
        print("png", png, png.stat().st_size)


def issue(issues, **kwargs):
    issues.append(kwargs)


def build_issues(bundle, folder: Path | None = None):
    folder = folder or output_dir()
    projects = load(folder / "projects.json")
    cost_path = folder / "cost_model.json"
    if not cost_path.exists():
        cost_path = ROOT / "output" / "cost_model.json"
    arch_path = folder / "architecture" / "index.json"
    if not arch_path.exists():
        arch_path = ROOT / "output" / "architecture" / "index.json"
    cost = load(cost_path)
    enrichment = load(folder / "enrichment" / "buildings_enrichment.json")
    architecture = load(arch_path)
    issues = []

    def ids_with(predicate):
        return [project["project_id"] for project in projects["projects"] if predicate(project)]

    median_ids = ids_with(lambda project: any("district median" in flag.lower() for flag in project.get("data_flags") or []))
    study_ids = ids_with(lambda project: any(flag.startswith("Planning cost uses") for flag in project.get("data_flags") or []))
    blank_ids = ids_with(lambda project: any("description is blank" in flag for flag in project.get("data_flags") or []))
    simulated_band = ids_with(lambda project: any("simulated" in flag.lower() and "cost" in flag.lower() for flag in project.get("data_flags") or []))
    null_building = ids_with(lambda project: not project.get("building_ids"))

    flag_counts = defaultdict(list)
    for building in enrichment["buildings"]:
        for flag in building["flags"]:
            flag_counts[flag.split(":")[0]].append(building["building_id"])

    arch_by_id = {row["project_id"]: row for row in architecture["projects"]}
    score_by_id = {row["project_id"]: row for row in projects["projects"]}
    conflicts = []
    for row in architecture["projects"]:
        scored = score_by_id.get(row["project_id"])
        if scored and scored.get("building_id") != row.get("building_id"):
            conflicts.append(
                f"{row['project_id']}: scoring {scored.get('building_id')} / {scored.get('building_ids')}, architecture {row.get('building_id')}"
            )

    issue(
        issues,
        source_file="output/cost_model.json",
        field_or_row="data_problems[0]; PUBLIC_capital_plan_fy27.csv department = Boston Public Schools",
        issue="The FY27 capital plan has 51 BPS rows and 39 project numbers. Multi-site projects repeat the full budget on every row. Summing rows produces $659,927,256. Counted once, the 39 projects total $579,188,087. The $605 million figure in the product brief matches neither total.",
        impact="A row-sum budget overstates the plan by about $81 million and would fund the wrong cut line. Scores use the unduplicated $579,188,087.",
        severity="high",
        suggested_fix="Publish one budget per project number, and a separate location table that does not repeat total_budget. Retire the $605 million planning figure or document which year's envelope it was.",
        found_by="agent-f, agent-a",
    )
    issue(
        issues,
        source_file="data/schools/DERIVED_school_buildings.csv",
        field_or_row="GHG_MTCO2E_2023",
        issue="The column name says metric tons. The BERDO feature-service alias is kilograms of CO2e, and the values are about 2.5 to 8.2 per square foot, which is the kilogram scale of the Education standard.",
        impact="Reading the column as metric tons multiplies a BERDO penalty by 1,000. The enrichment and the cost model both divide by 1,000 only after treating the stored number as kilograms. The risk score itself does not use this column.",
        severity="high",
        suggested_fix="Rename the field to GHG_KGCO2E_2023 in the building master, and publish the unit in the data dictionary next to the BERDO source alias.",
        found_by="agent-e, agent-f, agent-a",
    )
    issue(
        issues,
        source_file="output/enrichment/buildings_enrichment.json",
        field_or_row="flag berdo_record_shared_with on " + ", ".join(flag_counts.get("berdo_record_shared_with", [])[:12]),
        issue="Some buildings share one BERDO emissions total. The same greenhouse-gas figure and floor area are copied onto each building id. Pairs include Madison Park with the O'Bryant, and the two West Roxbury complex records.",
        impact="Summing building-level alternative compliance payments double-counts the campus. The enrichment flags the share and the cost model splits by floor area. A campus total and a building total are not the same number.",
        severity="high",
        suggested_fix="Give each BPS building its own BERDO property id, or publish an explicit campus id and a rule for splitting floor area and emissions.",
        found_by="agent-e, agent-f",
    )
    issue(
        issues,
        source_file="output/projects.json",
        field_or_row="building_id is null for " + ", ".join(null_building),
        issue="The capital plan does not carry the BPS building id. Matches are a name crosswalk. "
        + str(len(null_building))
        + " of 39 projects still have no building, so their facility factors use the district median.",
        impact="Median-filled factors pull those projects toward the middle of the risk ranking. White Stadium, the ARP reserve, capital maintenance, cameras, technology, pools, drinking water, and the districtwide pre-K line are in this set. Their dollars are real; their risk scores are not building-specific.",
        severity="high",
        suggested_fix="Add BUILDING_ID, or a list of building ids, to every capital-plan location. Keep a separate districtwide flag for lines that truly have no site.",
        found_by="agent-a",
    )
    issue(
        issues,
        source_file="output/projects.json",
        field_or_row="data_flags contain 'district median' for " + ", ".join(median_ids),
        issue="Where a project has no matched building, or a matched building is missing a factor, the score uses the district median for that factor.",
        impact="Those projects cannot rise or fall on their own roof, age, or energy. Rank order among them is driven by the factors that did match, plus the median filler.",
        severity="high",
        suggested_fix="Do not score a project on a factor the building does not have. Leave the factor out and renormalize the weights, and show the gap on the project card.",
        found_by="agent-a",
    )
    issue(
        issues,
        source_file="output/projects.json",
        field_or_row="Planning cost restored from an earlier capital plan for " + ", ".join(study_ids),
        issue="Several FY27 lines are a few hundred thousand to a few million dollars while FY24–FY26 published a construction-scale budget for the same project number. The allocation charges the earlier published budget when the FY27 line is under half of it and the status is In Design or To Be Scheduled.",
        impact="This is the main reason funded-plus-deferred planning cost ($741 million) is larger than the FY27 envelope ($579 million). Blackstone, Allston, West Roxbury, Mel King, Ruth Batson, and Shaw-Taylor move by tens of millions.",
        severity="high",
        suggested_fix="Publish the current full project budget and the amount still to be appropriated as two fields. Do not reuse a project number for a study if the old construction budget is no longer the plan.",
        found_by="agent-a",
    )
    issue(
        issues,
        source_file="output/projects.json",
        field_or_row="risk.factors where source_is_simulated is true",
        issue="Systems condition, work-order pressure, design capacity, enrollment projections, and parts of the cost-of-delay repair bill come from SIMULATED_* files. They are stand-ins, not the city's work-order or assessment system.",
        impact="About half the default risk weight sits on simulated factors (systems 0.162, work orders 0.108, enrollment mismatch 0.108, plus a simulated slice of delay on some projects). Ranks will move when real work orders and a real facility-condition index replace them.",
        severity="high",
        suggested_fix="Replace the simulated systems, work-order, capacity, and projection files with the exports BPS already keeps. Until then, every public slide that quotes those factors has to say simulated.",
        found_by="agent-a, agent-f",
    )
    issue(
        issues,
        source_file="output/architecture/index.json",
        field_or_row="; ".join(conflicts),
        issue="Scoring and the architectural program do not use the same building id on two projects. Ruth Batson is BPS-110A in the risk file and BPS-068 in the plan set. The cost model also joins Ruth Batson to BPS-068 because the MSBA id and the capital-plan pin point at the McCormack building, while the SY2026 school name Ruth Batson Academy is on BPS-110A. West Roxbury is BPS-011B in the risk file and BPS-011A in the plan set; both ids are the same complex.",
        impact="A $50 million Ruth Batson line is counted in Hyde Park in the equity view because that is the building the risk score used. The pin and the MSBA id say Dorchester. Neighborhood totals for those two projects are not safe to read aloud until the building id is settled.",
        severity="high",
        suggested_fix="Pick one building id for Ruth Batson in the capital plan, the MSBA record, and the student information system, and publish the other id as a former site. For West Roxbury, publish one complex id plus the two building records.",
        found_by="agent-a, agent-b, agent-f",
    )
    issue(
        issues,
        source_file="output/projects.json",
        field_or_row="DESE code shared or disagreed, including BPS-037 Kenny and BPS-121 Holland both carrying Holland Elementary",
        issue="DERIVED_school_buildings sometimes pastes one DESE school onto two buildings that are not a lower/upper pair. The risk score then refuses that headcount. Enrichment still reports the DESE percentage on the code the building file carries, and flags dese_code_shared_by_multiple_buildings.",
        impact="Enrollment-based factors and dollars per student are blank or shared for those buildings. A high-needs percentage can be attached to the wrong school.",
        severity="high",
        suggested_fix="Maintain a building-to-school crosswalk with a start date, and do not copy one org code onto two campuses unless they are a documented lower/upper pair.",
        found_by="agent-a, agent-e",
    )
    issue(
        issues,
        source_file="output/cost_model.json",
        field_or_row="totals.cost_of_delay_3yr_usd versus totals.cost_of_delay_3yr_buildings_once_usd",
        issue="A building can sit on more than one project. The John F. Kennedy school is on the geothermal project, the roof project, and a life-safety project. Adding cost-of-delay across projects double-counts that building's operating bill.",
        impact="The straight sum overstates the district's three-year cost of waiting. The buildings-once total is the one to quote for a district figure.",
        severity="med",
        suggested_fix="Publish cost of delay at the building grain, and a rule for which project owns the operating bill when several projects touch one school.",
        found_by="agent-f",
    )
    issue(
        issues,
        source_file="output/cost_model.json",
        field_or_row="data_problems utility 'Unknown' site",
        issue="Utility invoices include an Unknown site of about $4.1 million a year in 2023–2025 electric, gas, and oil, plus non-school accounts. That spend is not on a project.",
        impact="Energy savings in the cost-of-delay model miss this account. A project-level energy number is not the whole BPS utility bill.",
        severity="med",
        suggested_fix="Assign every utility account to a building id. Split truly shared accounts with a published rule instead of an Unknown site.",
        found_by="agent-f",
    )
    issue(
        issues,
        source_file="output/cost_model.json",
        field_or_row="MSBA reimbursement rates and the active pipeline with no FY27 project",
        issue="Boston's reimbursement rates are not in the local MSBA csv. The model uses rates posted on MSBA's Boston project pages. Ten active Accelerated Repair or Core schools have no dedicated FY27 project. The $50 million ARP reserve may be meant to cover some of them and is not school-specific.",
        impact="Reimbursement dollars are only as good as the posted rate and the assumption that the reserve is not also booked on a school line. English High, Kilmer, Hurley, Hernandez, and others can be missed in a school-by-school ask.",
        severity="med",
        suggested_fix="Store the reimbursement rate, the MSBA project id, and the capital-plan project number on one table. Say which pipeline projects the reserve is for.",
        found_by="agent-f",
    )
    issue(
        issues,
        source_file="output/projects.json",
        field_or_row="blank FY27 description on " + ", ".join(blank_ids),
        issue="Several capital-plan descriptions are blank. Scope for those lines is inferred from the title or the MSBA list.",
        impact="A renovation versus a window project changes the cost model and whether a building program is written. Blank text makes that a judgment.",
        severity="med",
        suggested_fix="Require a scope sentence on every published capital-plan row before it is loaded into the budget system.",
        found_by="agent-a, agent-f",
    )
    issue(
        issues,
        source_file="output/cost_model.json",
        field_or_row="CPS25395 Adams reimbursement",
        issue="The Adams capital-plan line is about $20 million. MSBA's posted estimated grant for the Adams window project is about $10 to $10.5 million. The model still applies the 58.94 percent rate to the escalated city line.",
        impact="Expected MSBA revenue on Adams may be high if part of the city line is outside the MSBA scope.",
        severity="med",
        suggested_fix="Split the city line into the MSBA scope and the locally funded scope, and apply the rate only to the MSBA scope.",
        found_by="agent-f",
    )
    issue(
        issues,
        source_file="output/cost_model.json",
        field_or_row="assumptions msba_building_funding_limit",
        issue="An August 19, 2026 MSBA staff memo recommends higher funding limits effective January 1, 2027 ($625 per square foot for the building and $75 for sitework). The model uses the limits in effect on January 1, 2026 because the board vote was not in the local source set.",
        impact="Reimbursement caps on projects that bid after January 2027 may be understated.",
        severity="med",
        suggested_fix="Confirm the January 1, 2027 limits against the board vote and version the cap in the cost model.",
        found_by="agent-f",
    )
    issue(
        issues,
        source_file="output/methodology.md",
        field_or_row="Known gaps: PUBLIC_schools_buildbps_2015-16.csv",
        issue="The BuildBPS facilities file is not valid UTF-8. Condition, year built, and the joined enrollment and energy fields are read from DERIVED_school_buildings.csv instead.",
        impact="A single rating quoted in a vote cannot be opened in the original file without an encoding repair. The derived table is the working source.",
        severity="med",
        suggested_fix="Republish the BuildBPS extract as UTF-8 and keep the derived table as a view on top of it, not as the only readable copy.",
        found_by="agent-a",
    )
    issue(
        issues,
        source_file="output/projects.json",
        field_or_row="simulated cost-option band on " + ", ".join(simulated_band[:12]),
        issue="SIMULATED_cost_options.csv widens the low-high estimate band. Those figures are not the amount charged and are not bids.",
        impact="A reader who quotes the high end of the band is quoting a simulated replacement or renovation price, not the capital plan.",
        severity="med",
        suggested_fix="Keep simulated ranges in a column named simulated, and keep the charged amount in its own column so a slide cannot mix them.",
        found_by="agent-a",
    )
    issue(
        issues,
        source_file="output/cost_model.json",
        field_or_row="data_problems on South Boston Education Complex, Dorchester Field House, Boston Collaborative, Roxbury elementary study",
        issue="Those sites are not clean keys in the 141-building master. Boston Collaborative is in the state directory and not in the building table. The Roxbury preK-6 study names no site. The field house is not a school building.",
        impact="Bathroom improvements score only Condon. The Roxbury study and the field house use district medians. A future school has no condition to rank.",
        severity="med",
        suggested_fix="Add non-school facilities that the capital plan funds, and leave a null site explicit on studies that have not chosen one.",
        found_by="agent-f, agent-a",
    )
    issue(
        issues,
        source_file="output/enrichment/buildings_enrichment.json",
        field_or_row="flag berdo_2023_not_linked on " + str(len(flag_counts.get("berdo_2023_not_linked", []))) + " buildings",
        issue="23 buildings have no 2023 BERDO report linked, and 13 more matched on a nearby street number rather than an exact address. One linked row is missing emissions or area.",
        impact="BERDO intensity and the alternative-compliance screen are null for the unlinked buildings. Fuzzy matches can attach the wrong property's emissions.",
        severity="med",
        suggested_fix="Join BERDO on the city's parcel or building id, not on a normalized street address. Publish the match status.",
        found_by="agent-e",
    )
    issue(
        issues,
        source_file="output/enrichment/buildings_enrichment.json",
        field_or_row="flag no_dese_school_code and dese_sy2026_school_row_missing",
        issue=f"{len(flag_counts.get('no_dese_school_code', []))} buildings have no DESE school code and {len(flag_counts.get('dese_sy2026_school_row_missing', []))} have a code with no SY2025-26 school row in the enrollment extract.",
        impact="High-needs share and enrollment are null there, so those buildings fall out of the need quartiles and out of dollars per student.",
        severity="med",
        suggested_fix="Publish the organization code for every occupied building each October, including closed programs and swing space, with a status so a missing row is distinguishable from a join failure.",
        found_by="agent-e",
    )
    issue(
        issues,
        source_file="output/enrichment/buildings_enrichment.json",
        field_or_row="BPS-022C longitude",
        issue="Snowden at Copley, 140 Clarendon Street, is published with longitude +71.074564. The other Copley rows use about -71.07. The enrichment flips the sign and flags longitude_sign_corrected_from_71.074564.",
        impact="Any map that trusts the raw building file places this lease in the wrong hemisphere. Flood, heat, census, and transit for this building use the corrected coordinate.",
        severity="med",
        suggested_fix="Store longitude with its sign in the building master, and reject a Boston building whose longitude is positive.",
        found_by="agent-e",
    )
    issue(
        issues,
        source_file="output/enrichment/buildings_enrichment.json",
        field_or_row="flag acs_child_poverty_margin_of_error_at_least_20_points",
        issue=f"The tract child-poverty rate has a margin of error of 20 percentage points or more for {len(flag_counts.get('acs_child_poverty_margin_of_error_at_least_20_points', []))} buildings. A few published estimates are 0 or 100.",
        impact="A quartile can move on a noisy tract rate. The equity file still uses the point estimate, and the margin is on the building record.",
        severity="med",
        suggested_fix="When a rate is quoted for one school, print the margin beside it. Do not color a single school as 0% or 100% child poverty without that margin.",
        found_by="agent-e",
    )
    issue(
        issues,
        source_file="output/enrichment/buildings_enrichment.json",
        field_or_row="BPS-011A and BPS-011B, tract 25025980900",
        issue="Median household income is suppressed for the census tract that contains the West Roxbury complex.",
        impact="Those two buildings have no income figure. Child poverty is published there with a margin of error of 100 points, which is not a usable rate.",
        severity="low",
        suggested_fix="Use the school high-needs share for this campus, and do not fill the suppressed tract income with a neighboring tract.",
        found_by="agent-e",
    )
    issue(
        issues,
        source_file="output/methodology.md",
        field_or_row="Known gaps: expended dollars and MSBA status",
        issue="Expended dollars are not treated as a remaining balance. MSBA status is a flag on the brief, not a term in the risk score. Thirty simulated facility-condition PDFs were not parsed.",
        impact="A project that has already spent most of its budget still ranks on the full published total. An active MSBA partnership does not by itself raise or lower the score.",
        severity="low",
        suggested_fix="Publish remaining budget as total minus expended, and decide explicitly whether an active MSBA partnership should change the rank.",
        found_by="agent-a",
    )
    issue(
        issues,
        source_file="output/cost_model.json",
        field_or_row="assumptions work_order_growth_cap, work_order_avoided_share_full_renovation, midpoint years",
        issue="Repair growth and the share of tickets a renovation is assumed to retire are marked simulated. Midpoint durations of 1.5, 3, and 4.5 years come from the simulated cost-option file, not from a BPS schedule.",
        impact="Escalation and the repair slice of cost-of-delay move with those assumptions. They are labeled simulated in the cost model.",
        severity="med",
        suggested_fix="Replace the durations with the capital plan's own design and construction dates, and replace the repair share with a facilities rule BPS will sign.",
        found_by="agent-f",
    )
    for index, row in enumerate(issues, start=1):
        row["id"] = f"DI-{index:03d}"
    order = {"high": 0, "med": 1, "low": 2}
    issues.sort(key=lambda row: (order[row["severity"]], row["id"]))
    for index, row in enumerate(issues, start=1):
        row["id"] = f"DI-{index:03d}"
    return issues


def main():
    global OUT
    folder = output_dir()
    OUT = folder / "enrichment"
    OUT.mkdir(parents=True, exist_ok=True)
    bundle = build_projects(folder)
    groups = {
        "neighborhood": order_groups(
            group_rows(bundle, lambda building: building["neighborhood"]),
            [
                "Allston",
                "Back Bay",
                "Bay Village",
                "Brighton",
                "Charlestown",
                "Chinatown",
                "Dorchester",
                "East Boston",
                "Fenway",
                "Hyde Park",
                "Jamaica Plain",
                "Longwood Medical Area",
                "Mattapan",
                "Mission Hill",
                "North End",
                "Roslindale",
                "Roxbury",
                "South Boston",
                "South End",
                "West Roxbury",
                "district-wide",
            ],
        ),
        "high_needs_quartile": order_groups(
            group_rows(
                bundle,
                lambda building: QUARTILE_LABEL.get(building["high_needs_quartile"], building["high_needs_quartile"]),
            ),
            ["Q1 lowest", "Q2", "Q3", "Q4 highest", "Unknown", "district-wide"],
        ),
        "child_poverty_quartile": order_groups(
            group_rows(
                bundle,
                lambda building: QUARTILE_LABEL.get(building["child_poverty_quartile"], building["child_poverty_quartile"]),
            ),
            ["Q1 lowest", "Q2", "Q3", "Q4 highest", "Unknown", "district-wide"],
        ),
        "flood_exposure": order_groups(
            group_rows(bundle, lambda building: building["flood_class"]),
            [
                "Outside projected flood",
                "2070s 1% flood",
                "2050s 1% flood",
                "2030s flood or FEMA SFHA",
                "district-wide",
            ],
        ),
    }
    # district-wide key from group_rows is the string "district-wide"; quartile key_fn is not used for those.
    # Flood and quartile district rows already use bucket name "district-wide".
    lines = headlines(bundle, groups)
    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    payload = {
        "generated_at": generated_at,
        "method": (
            "Dollars are read from allocation.json at run time: funded_usd is the sum of funded[].amount_usd "
            f"({bundle['funded_total']:,} on this run, from {bundle['allocation_path']}). "
            "A project with no linked building is district-wide and is not spread across neighborhoods, quartiles, or flood classes. "
            "A project with buildings is split evenly across those buildings, and each building's share is counted in that building's neighborhood, "
            "its own high-needs quartile, its own child-poverty quartile, and its own flood class. "
            "Quartile cuts are the 25th, 50th, and 75th percentiles of the 141-building file, using buildings that have the measure. "
            "Q1 is the lowest share. Q4 is the highest. "
            "Mean risk is the average of project risk scores weighted by the share of the project that landed in the group. "
            "Project count is that same weight, so a building's slice of a project counts as a fraction and the fractions sum to 39. "
            "Dollars per student use DESE SY2025-26 enrollment. The field is null when any building in the group is missing enrollment. "
            "Highest-risk projects are those at or above the 75th percentile of the 39 risk scores."
        ),
        "funded_usd": bundle["funded_total"],
        "deferred_usd": bundle["deferred_total"],
        "project_count": len(bundle["projects"]),
        "quartile_cuts": bundle["cuts"],
        "highest_risk_score_cutoff": bundle["risk_cut"],
        "headlines": lines,
        "groups": groups,
        "sources": [
            "output/projects.json",
            "output/allocation.json",
            "output/cost_model.json",
            "output/enrichment/buildings_enrichment.json",
        ],
    }
    # Drop the set-only fields by re-serializing through the group dicts already plain.
    (OUT / "equity_distribution.json").write_text(json.dumps(payload, indent=2) + "\n")
    neighborhoods = fetch_neighborhoods()
    write_map(bundle, neighborhoods)
    write_bars(groups)
    render_pngs()
    issues = build_issues(bundle, folder)
    register = {
        "generated_at": generated_at,
        "issue_count": len(issues),
        "by_severity": {
            "high": sum(1 for row in issues if row["severity"] == "high"),
            "med": sum(1 for row in issues if row["severity"] == "med"),
            "low": sum(1 for row in issues if row["severity"] == "low"),
        },
        "summary": (
            f"{len(issues)} data problems found in the city's published files and in the joins this tool had to make. "
            "This is the list we would send back to BPS and the budget office. Simulated stand-ins are included because they are standing in for files the city holds and has not published here."
        ),
        "issues": issues,
    }
    (folder / "data_issues.json").write_text(json.dumps(register, indent=2) + "\n")
    written = json.loads((OUT / "equity_distribution.json").read_text())
    if written["funded_usd"] != bundle["funded_total"]:
        raise SystemExit("equity_distribution.json funded_usd does not match allocation.json")
    print("HEADLINES")
    for line in lines:
        print("-", line)
    print("issues", register["issue_count"], register["by_severity"])
    for name, rows in groups.items():
        funded = sum(row["funded_usd"] for row in rows)
        deferred = sum(row["deferred_usd"] for row in rows)
        weight = sum(row["project_count"] for row in rows)
        print(f"{name}: funded {funded} deferred {deferred} weight {weight:.2f}")


if __name__ == "__main__":
    main()
