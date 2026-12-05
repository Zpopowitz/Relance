"""Build output/enrichment from public climate, BERDO, census, DESE, and MBTA sources.

    python enrichment/run.py
    python enrichment/run.py --refresh

Reads the Grokathon schools files (gitignored under data/grokathon/) and live
public endpoints. Cached downloads live in enrichment/cache/ and are not committed.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from shapely.geometry import Point, shape

from logic import (
    ACP_USD_PER_MT,
    EDUCATION_STANDARDS_KG_PER_SF,
    annual_exposure,
    applicability,
    earliest_1pct_label,
    flood_exposure_ordinal,
    haversine_m,
    intensity_kg_per_sf,
    norm_addr,
    num,
    period_label,
    share_to_percent,
    to_decimal,
)

ROOT = Path(__file__).resolve().parents[1]
SCHOOLS = ROOT / "data" / "grokathon" / "data" / "schools"
CACHE = Path(__file__).resolve().parent / "cache"
OUT_DIR = ROOT / "output" / "enrichment"

RETRIEVED = "2026-12-05"
UA = "RelanceEnrichment/1.0 (BPS capital planning research; public data only)"
BOSTON = "https://services.arcgis.com/sFnw0xNflSi8J0uh/arcgis/rest/services"

FLOOD_LAYERS = {
    "crb_in_9in_slr_1pct_flood": 7,
    "crb_in_21in_slr_1pct_flood": 1,
    "crb_in_36in_slr_1pct_flood": 4,
    "crb_in_21in_slr_high_tide": 2,
}

SFHA_ZONES = {"A", "AE", "AH", "AO", "AR", "A99", "V", "VE"}
ZONE_SEVERITY = {"VE": 0, "V": 1, "A": 2, "AE": 3, "AH": 4, "AO": 5, "AR": 6, "A99": 7}


def log(message: str) -> None:
    print(message, flush=True)


def fetch_bytes(url: str, timeout: int = 60, retries: int = 3) -> bytes:
    last = None
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read()
            if len(body) < 20:
                raise RuntimeError(f"empty response from {url[:120]}")
            if body.lstrip().startswith(b"<"):
                raise RuntimeError(f"HTML instead of data from {url[:120]}")
            return body
        except Exception as exc:  # noqa: BLE001 - retry any transport failure, then raise
            last = exc
            time.sleep(1.2 * (attempt + 1))
    raise last


def cached_bytes(url: str, cache_name: str, refresh: bool, timeout: int = 60) -> bytes:
    path = CACHE / cache_name
    if path.exists() and path.stat().st_size > 100 and not refresh:
        return path.read_bytes()
    body = fetch_bytes(url, timeout=timeout)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return body


def cached_json(url: str, cache_name: str, refresh: bool, timeout: int = 90):
    path = CACHE / cache_name
    if path.exists() and path.stat().st_size > 100 and not refresh:
        return json.loads(path.read_text())
    body = fetch_bytes(url, timeout=timeout)
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"not JSON ({len(body)} bytes) from {url[:140]}") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return payload


def read_csv(path: Path):
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        return list(csv.DictReader(handle))


def blank(value) -> bool:
    return value is None or str(value).strip() == ""


def flag(building, message: str) -> None:
    if message not in building["flags"]:
        building["flags"].append(message)


def load_geoms(collection):
    geoms = []
    for feature in collection.get("features") or []:
        raw = feature.get("geometry")
        if not raw:
            continue
        geom = shape(raw)
        if geom.is_empty:
            continue
        if not geom.is_valid:
            geom = geom.buffer(0)
        geoms.append((geom, feature.get("properties") or {}))
    if not geoms:
        raise RuntimeError("layer returned no geometry")
    minx, miny, maxx, maxy = geoms[0][0].bounds
    for geom, _props in geoms[1:]:
        bx = geom.bounds
        minx, miny = min(minx, bx[0]), min(miny, bx[1])
        maxx, maxy = max(maxx, bx[2]), max(maxy, bx[3])
    if not (-74 < minx < -69 and -74 < maxx < -69 and 41 < miny < 43 and 41 < maxy < 43):
        raise RuntimeError(f"geometry is not WGS84 lon/lat: {(minx, miny, maxx, maxy)}")
    return geoms


def arcgis_geojson(service: str, layer: int, cache_name: str, refresh: bool):
    path = CACHE / cache_name
    if path.exists() and path.stat().st_size > 100 and not refresh:
        return json.loads(path.read_text())
    features = []
    offset = 0
    while True:
        query = urllib.parse.urlencode(
            {
                "where": "1=1",
                "outFields": "*",
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "geojson",
                "resultOffset": offset,
                "resultRecordCount": 2000,
            }
        )
        url = f"{BOSTON}/{service}/FeatureServer/{layer}/query?{query}"
        page = json.loads(fetch_bytes(url, timeout=180))
        batch = page.get("features") or []
        features.extend(batch)
        if not page.get("exceededTransferLimit") or not batch:
            break
        offset += len(batch)
    collection = {"type": "FeatureCollection", "features": features}
    path.write_text(json.dumps(collection))
    return collection


def covering(geoms, lon, lat):
    point = Point(lon, lat)
    return [props for geom, props in geoms if geom.covers(point)]


def load_buildings():
    rows = read_csv(SCHOOLS / "DERIVED_school_buildings.csv")
    buildings = []
    for row in rows:
        lat = to_decimal(row.get("LAT"))
        lon = to_decimal(row.get("LON"))
        code = (row.get("DESE_SCHOOL_CODE") or "").strip()
        latitude = float(lat) if lat is not None else None
        longitude = float(lon) if lon is not None else None
        flags = []
        # BuildBPS published a positive longitude for at least one Back Bay
        # lease. Boston is west of Greenwich, so a +71 value is the same
        # magnitude with the sign dropped.
        if (
            latitude is not None
            and longitude is not None
            and longitude > 0
            and 70 <= longitude <= 72
            and 42 <= latitude <= 43
        ):
            flags.append(f"longitude_sign_corrected_from_{longitude}")
            longitude = -longitude
        buildings.append(
            {
                "building_id": row["BUILDING_ID"].strip(),
                "school_name": (row.get("SCHOOL_NAME_BUILDBPS") or "").strip(),
                "address": (row.get("ADDRESS") or "").strip(),
                "neighborhood": (row.get("NEIGHBORHOOD") or "").strip() or None,
                "latitude": latitude,
                "longitude": longitude,
                "dese_school_code": code or None,
                "values": {},
                "flags": flags,
                "_src": row,
            }
        )
    return buildings


def choose_raw_berdo(rows):
    def score(row):
        owner = (row.get("Property_Owner_Name") or "").upper()
        ptype = (row.get("Largest_Property_Type") or "").lower()
        city = 1 if ("BOSTON" in owner or "SCHOOL" in owner) else 0
        school = 1 if "school" in ptype else 0
        gfa = to_decimal(row.get("Reported_Gross_Floor_Area__Sq_F")) or Decimal("0")
        return (city, school, gfa)

    return max(rows, key=score)


def apply_berdo(buildings):
    raw_rows = read_csv(SCHOOLS / "energy_berdo" / "PUBLIC_berdo_schools_2023.csv")
    by_addr = defaultdict(list)
    for row in raw_rows:
        by_addr[norm_addr(row.get("Building_Address"))].append(row)

    matched = 0
    for building in buildings:
        src = building["_src"]
        derived_addr = norm_addr(src.get("BERDO_ADDRESS"))
        raw = choose_raw_berdo(by_addr[derived_addr]) if derived_addr and by_addr.get(derived_addr) else None
        link = (src.get("BERDO_LINK_METHOD") or "").strip()
        derived_ghg = to_decimal(src.get("GHG_MTCO2E_2023"))
        derived_gfa = to_decimal(src.get("BERDO_GROSS_FLOOR_AREA_SF_2023"))
        derived_eui = to_decimal(src.get("SITE_EUI_KBTU_SF_2023"))
        derived_star = to_decimal(src.get("ENERGY_STAR_SCORE_2023"))

        if raw is not None:
            matched += 1
            ghg = to_decimal(raw.get("Estimated_Total_GHG_Emissions__"))
            gfa = to_decimal(raw.get("Reported_Gross_Floor_Area__Sq_F"))
            eui = to_decimal(raw.get("Site_EUI__Energy_Use_Intensity_"))
            star = to_decimal(raw.get("Energy_Star_Score"))
            ptype = (raw.get("Largest_Property_Type") or "").strip() or None
            status = (raw.get("BERDO_Report_Status") or "").strip() or None
            building["values"]["berdo_emissions_row"] = "berdo_2023_reported"
            if derived_ghg is not None and ghg is not None and derived_ghg != 0:
                if abs(derived_ghg - ghg) / abs(derived_ghg) > Decimal("0.01"):
                    flag(building, "berdo_derived_ghg_differs_from_raw_2023")
        else:
            ghg, gfa, eui, star = derived_ghg, derived_gfa, derived_eui, derived_star
            ptype, status = None, None
            if derived_ghg is None and derived_gfa is None:
                building["values"]["berdo_emissions_row"] = None
                flag(building, "berdo_2023_not_linked")
            else:
                building["values"]["berdo_emissions_row"] = "derived_building_table"
                flag(building, "berdo_raw_2023_address_not_matched")

        if link and link != "exact address":
            flag(building, "berdo_address_link_fuzzy")
        elif not link and building["values"].get("berdo_emissions_row"):
            flag(building, "berdo_link_method_blank")

        if ptype and "school" not in ptype.lower() and "education" not in ptype.lower():
            flag(building, f"berdo_property_type_not_school:{ptype}")
        elif building["values"].get("berdo_emissions_row") and not ptype:
            flag(building, "berdo_property_type_missing_assumed_education")

        intensity = intensity_kg_per_sf(ghg, gfa)
        period = applicability(gfa)
        standard = EDUCATION_STANDARDS_KG_PER_SF.get(period)

        def exposure(which):
            limit = EDUCATION_STANDARDS_KG_PER_SF[which]
            if period == "not_covered" or period == "unknown" or intensity is None or gfa is None:
                return None, None, None
            # A later period always applies to a building that is already covered.
            if which == "2025_2029" and period != "2025_2029":
                return None, None, None
            gap = intensity - limit
            excess_mt, acp = annual_exposure(intensity, limit, gfa)
            return gap, excess_mt, acp

        gap, excess_mt, acp = exposure(period) if standard is not None else (None, None, None)
        gap_2030, _excess_2030, acp_2030 = exposure("2030_2034")
        _gap_2025, _excess_2025, acp_2025 = exposure("2025_2029")
        _gap_2035, _excess_2035, acp_2035 = exposure("2035_2039")

        if period == "not_covered":
            flag(building, "berdo_under_20000_sf_not_covered")
        elif period == "2030_2034":
            flag(building, "berdo_standard_begins_with_2030_emissions")
        elif period == "unknown":
            flag(building, "berdo_floor_area_missing")
        if intensity is None and period != "unknown":
            flag(building, "berdo_2023_emissions_or_area_missing")

        property_key = derived_addr or (norm_addr(raw.get("Building_Address")) if raw else None)
        values = building["values"]
        values.update(
            {
                "berdo_property_key": property_key or None,
                "berdo_property_type": ptype,
                "berdo_report_status": status,
                "berdo_gfa_sf": int(gfa) if gfa is not None else None,
                "berdo_ghg_kgco2e_2023": num(ghg, "0.1"),
                "berdo_ghg_intensity_kgco2e_sf_2023": num(intensity, "0.01"),
                "berdo_site_eui_kbtu_sf_2023": num(eui, "0.1"),
                "berdo_energy_star_score_2023": int(star) if star is not None else None,
                "berdo_first_standard_period": period_label(period),
                "berdo_first_standard_kgco2e_sf": num(standard, "0.1"),
                "berdo_gap_vs_first_standard_kgco2e_sf": num(gap, "0.01"),
                "berdo_excess_mtco2e_first_standard": num(excess_mt, "0.01"),
                "berdo_acp_usd_annual_first_standard": acp,
                "berdo_acp_usd_annual_2025_standard": acp_2025,
                "berdo_gap_vs_2030_standard_kgco2e_sf": num(gap_2030, "0.01"),
                "berdo_acp_usd_annual_2030_standard": acp_2030,
                "berdo_acp_usd_annual_2035_standard": acp_2035,
                "berdo_over_first_standard": None if gap is None else int(gap > 0),
            }
        )

    shared = defaultdict(list)
    for building in buildings:
        key = building["values"].get("berdo_property_key")
        if key:
            shared[key].append(building["building_id"])
    for ids in shared.values():
        if len(ids) < 2:
            continue
        for building in buildings:
            if building["building_id"] in ids:
                others = [item for item in ids if item != building["building_id"]]
                flag(building, "berdo_record_shared_with:" + ",".join(others))
    log(f"BERDO raw-address matches: {matched} of {len(buildings)}")


def apply_climate(buildings, refresh: bool):
    try:
        fema = load_geoms(
            arcgis_geojson("CurrentFEMA_Clip", 0, "fema_current.geojson", refresh)
        )
    except Exception as exc:  # noqa: BLE001
        fema = None
        log(f"FAILED FEMA: {exc}")
        for building in buildings:
            flag(building, f"fema_layer_unavailable: {type(exc).__name__}")

    flood = {}
    for key, layer_id in FLOOD_LAYERS.items():
        try:
            flood[key] = load_geoms(
                arcgis_geojson(
                    "Climate_Ready_Boston_Sea_Level_Rise_Inundation",
                    layer_id,
                    f"crb_flood_{layer_id}.geojson",
                    refresh,
                )
            )
            log(f"flood layer {key}: {len(flood[key])} polygon features")
        except Exception as exc:  # noqa: BLE001
            flood[key] = None
            log(f"FAILED {key}: {exc}")

    try:
        heat = load_geoms(arcgis_geojson("Heat_Metrics", 1, "heat_tracts.geojson", refresh))
        log(f"heat tracts: {len(heat)}")
    except Exception as exc:  # noqa: BLE001
        heat = None
        log(f"FAILED heat: {exc}")

    for building in buildings:
        lon, lat = building["longitude"], building["latitude"]
        if lon is None or lat is None:
            flag(building, "coordinates_missing")
            continue
        if fema is not None:
            zones = []
            sfha = 0
            for props in covering(fema, lon, lat):
                zone = (props.get("FLD_ZONE") or "").strip()
                if zone:
                    zones.append(zone)
                if (props.get("SFHA_TF") or "").strip().upper() == "T" or zone in SFHA_ZONES:
                    sfha = 1
            unique = sorted(set(zones), key=lambda zone: ZONE_SEVERITY.get(zone, 50))
            building["values"]["fema_flood_zone"] = ", ".join(unique) if unique else "Outside SFHA"
            building["values"]["fema_in_sfha"] = 1 if unique and sfha else 0
        else:
            building["values"]["fema_flood_zone"] = None
            building["values"]["fema_in_sfha"] = None

        for key, geoms in flood.items():
            if geoms is None:
                building["values"][key] = None
                flag(building, f"{key}_unavailable")
            else:
                building["values"][key] = 1 if covering(geoms, lon, lat) else 0

        in9 = building["values"].get("crb_in_9in_slr_1pct_flood")
        in21 = building["values"].get("crb_in_21in_slr_1pct_flood")
        in36 = building["values"].get("crb_in_36in_slr_1pct_flood")
        tide = building["values"].get("crb_in_21in_slr_high_tide")
        building["values"]["crb_earliest_1pct_flood"] = earliest_1pct_label(in9, in21, in36)
        building["values"]["flood_exposure_ordinal"] = flood_exposure_ordinal(
            building["values"].get("fema_in_sfha"), in9, in21, in36, tide
        )

        if heat is None:
            building["values"]["heat_afternoon_temp_f"] = None
            building["values"]["heat_afternoon_heat_index_f"] = None
            building["values"]["heat_evening_heat_index_f"] = None
            building["values"]["heat_tract_geoid"] = None
            flag(building, f"heat_layer_unavailable")
        else:
            found = covering(heat, lon, lat)
            if not found:
                flag(building, "heat_tract_not_found")
                building["values"]["heat_afternoon_temp_f"] = None
                building["values"]["heat_afternoon_heat_index_f"] = None
                building["values"]["heat_evening_heat_index_f"] = None
                building["values"]["heat_tract_geoid"] = None
            else:
                if len(found) > 1:
                    flag(building, "heat_tract_boundary")
                props = found[0]
                building["values"]["heat_tract_geoid"] = props.get("ID") or props.get("NAME")
                building["values"]["heat_afternoon_temp_f"] = num(props.get("Mean_p2_T_"), "0.1")
                building["values"]["heat_afternoon_heat_index_f"] = num(props.get("Mean_p2_HI"), "0.1")
                building["values"]["heat_evening_heat_index_f"] = num(props.get("Mean_ev_HI"), "0.1")


def parse_census_payload(payload):
    data = payload["response"]["data"]
    header, rows = data[0], data[1:]
    index = {name: position for position, name in enumerate(header)}
    parsed = {}
    for row in rows:
        tract = row[index["GEO_ID"]][-11:]
        parsed[tract] = {
            "name": row[index["NAME"]] if "NAME" in index else None,
            "row": row,
            "index": index,
        }
    return parsed


def census_table(dataset: str, refresh: bool):
    url = f"https://data.census.gov/api/access/data/table?id={dataset}&g=0500000US25025$1400000"
    cache_name = dataset.replace(".", "_") + "_suffolk.json"
    payload = cached_json(url, cache_name, refresh, timeout=180)
    return parse_census_payload(payload)


def census_tracts(dataset: str, tracts, refresh: bool):
    """Per-tract census pull. The wide S1701 table returns an empty body for the whole county."""
    parsed = {}
    missing = []
    for tract in sorted(set(tracts)):
        cache_name = f"acs/{dataset.replace('.', '_')}_{tract}.json"
        path = CACHE / cache_name
        if path.exists() and path.stat().st_size > 100 and not refresh:
            parsed.update(parse_census_payload(json.loads(path.read_text())))
        else:
            missing.append(tract)
    if not missing:
        return parsed
    log(f"census {dataset}: downloading {len(missing)} tracts")

    def fetch_one(tract):
        url = f"https://data.census.gov/api/access/data/table?id={dataset}&g=1400000US{tract}"
        cache_name = f"acs/{dataset.replace('.', '_')}_{tract}.json"
        payload = cached_json(url, cache_name, refresh=False, timeout=60)
        return parse_census_payload(payload)

    failures = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fetch_one, tract): tract for tract in missing}
        done = 0
        for future in as_completed(futures):
            tract = futures[future]
            done += 1
            try:
                parsed.update(future.result())
            except Exception as exc:  # noqa: BLE001
                failures.append(tract)
                log(f"  {dataset} {tract} failed: {type(exc).__name__}")
            if done % 25 == 0:
                log(f"  {dataset} {done}/{len(missing)}")
    if failures:
        log(f"{dataset}: {len(failures)} tracts failed")
    return parsed


def census_value(record, column):
    if record is None:
        return None
    position = record["index"].get(column)
    if position is None:
        return None
    raw = record["row"][position]
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value <= -999999:
        return None
    return value


def suffolk_tracts(refresh: bool):
    """2020 census tracts for Suffolk County. GEOIDs match ACS 2024 tables."""
    path = CACHE / "suffolk_tracts.geojson"
    if not (path.exists() and path.stat().st_size > 1000 and not refresh):
        features = []
        offset = 0
        while True:
            query = urllib.parse.urlencode(
                {
                    "where": "STATE='25' AND COUNTY='025'",
                    "outFields": "GEOID,NAME",
                    "returnGeometry": "true",
                    "outSR": "4326",
                    "f": "geojson",
                    "resultOffset": offset,
                    "resultRecordCount": 500,
                }
            )
            url = (
                "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/"
                f"Tracts_Blocks/MapServer/0/query?{query}"
            )
            page = json.loads(fetch_bytes(url, timeout=120))
            batch = page.get("features") or []
            features.extend(batch)
            if not page.get("exceededTransferLimit") or not batch:
                break
            offset += len(batch)
        path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
        log(f"saved {len(features)} Suffolk census tracts")
    return load_geoms(json.loads(path.read_text()))


def apply_equity(buildings, refresh: bool):
    enrollment = read_csv(SCHOOLS / "PUBLIC_enrollment_history.csv")
    dese = {}
    for row in enrollment:
        if row.get("sy") == "2026" and row.get("org_type") == "School":
            dese[row.get("org_code", "").strip().zfill(8)] = row
    code_users = defaultdict(list)
    for building in buildings:
        if building["dese_school_code"]:
            code_users[building["dese_school_code"].zfill(8)].append(building["building_id"])

    for building in buildings:
        code = building["dese_school_code"]
        if not code:
            flag(building, "no_dese_school_code")
            building["values"]["dese_high_needs_pct"] = None
            building["values"]["dese_low_income_pct"] = None
            building["values"]["enrollment_sy2026"] = None
            continue
        padded = code.zfill(8)
        if len(code_users[padded]) > 1:
            flag(building, "dese_code_shared_by_multiple_buildings")
        row = dese.get(padded)
        if row is None:
            flag(building, "dese_sy2026_school_row_missing")
            building["values"]["dese_high_needs_pct"] = None
            building["values"]["dese_low_income_pct"] = None
            building["values"]["enrollment_sy2026"] = None
            continue
        building["values"]["dese_high_needs_pct"] = share_to_percent(row.get("hn_pct"))
        building["values"]["dese_low_income_pct"] = share_to_percent(row.get("li_pct"))
        count = to_decimal(row.get("total_cnt"))
        building["values"]["enrollment_sy2026"] = int(count) if count is not None else None

    def blank_acs(building):
        building["values"]["acs_tract_geoid"] = None
        building["values"]["acs_median_household_income_usd"] = None
        building["values"]["acs_median_household_income_moe_usd"] = None
        building["values"]["acs_pct_children_in_poverty"] = None
        building["values"]["acs_pct_children_in_poverty_moe"] = None

    try:
        tract_geoms = suffolk_tracts(refresh)
    except Exception as exc:  # noqa: BLE001
        tract_geoms = None
        log(f"FAILED census tracts: {exc}")

    tracts = []
    for building in buildings:
        if tract_geoms is None or building["longitude"] is None:
            building["_tract"] = None
            if tract_geoms is None:
                flag(building, f"census_tract_layer_unavailable: {type(exc).__name__}")
            continue
        hits = covering(tract_geoms, building["longitude"], building["latitude"])
        if not hits:
            building["_tract"] = None
            flag(building, "census_tract_not_found")
            continue
        if len(hits) > 1:
            flag(building, "census_tract_boundary")
        building["_tract"] = hits[0].get("GEOID")
        if building["_tract"]:
            tracts.append(building["_tract"])
    log(f"buildings with a census tract: {len(tracts)}")

    try:
        income = census_table("ACSDT5Y2024.B19013", refresh)
        log(f"ACS income tracts: {len(income)}")
    except Exception as exc:  # noqa: BLE001
        log(f"ACS income bulk failed ({exc}); fetching building tracts")
        income = census_tracts("ACSDT5Y2024.B19013", tracts, refresh) if tracts else {}

    # The county-wide S1701 request returns an empty body. Pull the tracts we need.
    poverty = census_tracts("ACSST5Y2024.S1701", tracts, refresh) if tracts else {}
    log(f"ACS poverty tracts: {len(poverty)}")

    for building in buildings:
        tract = building.get("_tract")
        if not tract:
            blank_acs(building)
            continue
        building["values"]["acs_tract_geoid"] = tract
        income_row = income.get(tract) if income else None
        poverty_row = poverty.get(tract) if poverty else None
        if income_row is None:
            flag(building, "acs_income_tract_missing")
        if poverty_row is None:
            flag(building, "acs_child_poverty_tract_missing")
        median = census_value(income_row, "B19013_001E")
        median_moe = census_value(income_row, "B19013_001M")
        children = census_value(poverty_row, "S1701_C03_002E")
        children_moe = census_value(poverty_row, "S1701_C03_002M")
        if income_row is not None and median is None:
            flag(building, "acs_median_income_suppressed")
        if poverty_row is not None and children is None:
            flag(building, "acs_child_poverty_suppressed")
        if children_moe is not None and children_moe >= 20:
            flag(building, "acs_child_poverty_margin_of_error_at_least_20_points")
        building["values"]["acs_median_household_income_usd"] = int(median) if median is not None else None
        building["values"]["acs_median_household_income_moe_usd"] = int(round(median_moe)) if median_moe is not None else None
        building["values"]["acs_pct_children_in_poverty"] = num(children, "0.1")
        building["values"]["acs_pct_children_in_poverty_moe"] = num(children_moe, "0.1")


def _gtfs_rows(archive, name):
    return csv.DictReader(io.TextIOWrapper(archive.open(name), encoding="utf-8-sig", newline=""))


def load_mbta(refresh: bool):
    path = CACHE / "MBTA_GTFS.zip"
    if refresh or not path.exists() or path.stat().st_size < 1000:
        log("downloading MBTA GTFS")
        path.write_bytes(fetch_bytes("https://cdn.mbta.com/MBTA_GTFS.zip", timeout=180))
    with zipfile.ZipFile(path) as archive:
        feed = next(_gtfs_rows(archive, "feed_info.txt"))
        routes = list(_gtfs_rows(archive, "routes.txt"))
        rapid_ids = {row["route_id"] for row in routes if (row.get("route_desc") or "") == "Rapid Transit"}
        frequent_ids = {row["route_id"] for row in routes if (row.get("route_desc") or "") == "Frequent Bus"}
        label = {
            row["route_id"]: (row.get("route_short_name") or row["route_id"]).strip()
            for row in routes
        }
        wanted = rapid_ids | frequent_ids
        trip_route = {}
        for row in _gtfs_rows(archive, "trips.txt"):
            if row["route_id"] in wanted:
                trip_route[row["trip_id"]] = row["route_id"]
        stop_routes = defaultdict(set)
        for row in _gtfs_rows(archive, "stop_times.txt"):
            route_id = trip_route.get(row["trip_id"])
            if route_id:
                stop_routes[row["stop_id"]].add(route_id)
        rapid_stops = []
        frequent_stops = []
        for row in _gtfs_rows(archive, "stops.txt"):
            routes_here = stop_routes.get(row["stop_id"])
            if not routes_here or blank(row.get("stop_lat")) or blank(row.get("stop_lon")):
                continue
            stop = {
                "stop_id": row["stop_id"],
                "name": (row.get("stop_name") or "").strip(),
                "lon": float(row["stop_lon"]),
                "lat": float(row["stop_lat"]),
            }
            rapid = sorted({label[item] for item in routes_here if item in rapid_ids})
            frequent = sorted({label[item] for item in routes_here if item in frequent_ids})
            if rapid:
                rapid_stops.append({**stop, "routes": " ".join(rapid)})
            if frequent:
                frequent_stops.append({**stop, "routes": " ".join(frequent)})
    rapid_names = sorted({label[item] for item in rapid_ids})
    frequent_names = sorted({label[item] for item in frequent_ids}, key=lambda name: (len(name), name))
    log(
        f"MBTA feed {feed.get('feed_version')}: "
        f"{len(rapid_stops)} rapid stops, {len(frequent_stops)} frequent-bus stops"
    )
    return {
        "feed_version": feed.get("feed_version"),
        "feed_start": feed.get("feed_start_date"),
        "feed_end": feed.get("feed_end_date"),
        "rapid_routes": rapid_names,
        "frequent_routes": frequent_names,
        "rapid_stops": rapid_stops,
        "frequent_stops": frequent_stops,
    }


def nearest_stop(lon, lat, stops):
    best = None
    for stop in stops:
        dist = haversine_m(lon, lat, stop["lon"], stop["lat"])
        if best is None or dist < best[0] or (dist == best[0] and stop["stop_id"] < best[1]["stop_id"]):
            best = (dist, stop)
    return best


def apply_access(buildings, refresh: bool):
    try:
        mbta = load_mbta(refresh)
    except Exception as exc:  # noqa: BLE001
        log(f"FAILED MBTA: {exc}")
        for building in buildings:
            flag(building, f"mbta_gtfs_unavailable: {type(exc).__name__}")
            for key in (
                "mbta_nearest_rapid_transit_m",
                "mbta_nearest_rapid_transit_stop",
                "mbta_nearest_rapid_transit_line",
                "mbta_nearest_frequent_bus_m",
                "mbta_nearest_frequent_bus_stop",
                "mbta_nearest_frequent_bus_route",
                "mbta_nearest_rapid_or_frequent_bus_m",
            ):
                building["values"][key] = None
        return None

    for building in buildings:
        lon, lat = building["longitude"], building["latitude"]
        if lon is None or lat is None:
            for key in (
                "mbta_nearest_rapid_transit_m",
                "mbta_nearest_rapid_transit_stop",
                "mbta_nearest_rapid_transit_line",
                "mbta_nearest_frequent_bus_m",
                "mbta_nearest_frequent_bus_stop",
                "mbta_nearest_frequent_bus_route",
                "mbta_nearest_rapid_or_frequent_bus_m",
            ):
                building["values"][key] = None
            continue
        rapid = nearest_stop(lon, lat, mbta["rapid_stops"])
        frequent = nearest_stop(lon, lat, mbta["frequent_stops"])
        if rapid:
            building["values"]["mbta_nearest_rapid_transit_m"] = int(Decimal(str(rapid[0])).quantize(Decimal("1")))
            building["values"]["mbta_nearest_rapid_transit_stop"] = rapid[1]["name"]
            building["values"]["mbta_nearest_rapid_transit_line"] = rapid[1]["routes"]
        else:
            building["values"]["mbta_nearest_rapid_transit_m"] = None
            building["values"]["mbta_nearest_rapid_transit_stop"] = None
            building["values"]["mbta_nearest_rapid_transit_line"] = None
            flag(building, "mbta_rapid_transit_stop_not_found")
        if frequent:
            building["values"]["mbta_nearest_frequent_bus_m"] = int(Decimal(str(frequent[0])).quantize(Decimal("1")))
            building["values"]["mbta_nearest_frequent_bus_stop"] = frequent[1]["name"]
            building["values"]["mbta_nearest_frequent_bus_route"] = frequent[1]["routes"]
        else:
            building["values"]["mbta_nearest_frequent_bus_m"] = None
            building["values"]["mbta_nearest_frequent_bus_stop"] = None
            building["values"]["mbta_nearest_frequent_bus_route"] = None
            flag(building, "mbta_frequent_bus_stop_not_found")
        distances = [
            building["values"].get("mbta_nearest_rapid_transit_m"),
            building["values"].get("mbta_nearest_frequent_bus_m"),
        ]
        present = [item for item in distances if item is not None]
        building["values"]["mbta_nearest_rapid_or_frequent_bus_m"] = min(present) if present else None
    return mbta


def spot_check_nfhl(buildings):
    """Compare a handful of city-clip SFHA calls to FEMA's national layer. Best effort."""
    sample = []
    inside = [b for b in buildings if b["values"].get("fema_in_sfha") == 1]
    outside = [b for b in buildings if b["values"].get("fema_in_sfha") == 0]
    sample.extend(inside[:4])
    sample.extend(outside[:4])
    if not sample:
        return "FEMA national layer was not spot-checked because the city clip produced no SFHA calls."
    url_base = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28/query"
    cache_path = CACHE / "nfhl_spotcheck.txt"
    compared = []
    errors = []
    for building in sample:
        query = urllib.parse.urlencode(
            {
                "geometry": f"{building['longitude']},{building['latitude']}",
                "geometryType": "esriGeometryPoint",
                "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": "FLD_ZONE,SFHA_TF",
                "returnGeometry": "false",
                "f": "json",
            }
        )
        try:
            payload = json.loads(fetch_bytes(f"{url_base}?{query}", timeout=20, retries=2))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{building['building_id']}: {type(exc).__name__}")
            continue
        features = payload.get("features") or []
        national_zones = sorted(
            {
                (feat.get("attributes") or {}).get("FLD_ZONE")
                for feat in features
                if (feat.get("attributes") or {}).get("FLD_ZONE")
            }
        )
        national_sfha = bool(national_zones) and any(zone in SFHA_ZONES for zone in national_zones)
        city_sfha = building["values"].get("fema_in_sfha") == 1
        compared.append((building["building_id"], city_sfha, national_sfha, national_zones))
    if not compared:
        if cache_path.exists():
            cached = cache_path.read_text().strip()
            return (
                "FEMA national NFHL spot check did not complete on this run. "
                f"A successful check from earlier on {RETRIEVED} is kept below.\n\n{cached}"
            )
        return (
            "FEMA national NFHL spot check did not complete ("
            + "; ".join(errors)
            + "). SFHA calls use Boston Maps CurrentFEMA_Clip only."
        )
    agree = sum(1 for _bid, city, national, _zones in compared if city == national)
    lines = [
        f"Spot check against FEMA NFHL layer 28 (national flood hazard polygons), {agree} of {len(compared)} buildings agreed on whether the point is in an SFHA:"
    ]
    for bid, city, national, zones in compared:
        lines.append(
            f"- {bid}: city clip SFHA={city}, national SFHA={national}, national zones={zones or 'none'}"
        )
    if errors:
        lines.append("Requests that failed: " + "; ".join(errors))
    note = "\n".join(lines)
    cache_path.write_text(note + "\n")
    return note


def count_value(buildings, key, predicate):
    return sum(1 for building in buildings if predicate(building["values"].get(key)))


def median(numbers):
    ordered = sorted(number for number in numbers if number is not None)
    if not ordered:
        return None
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def fmt_num(value, pattern):
    if value is None:
        return "n/a"
    return format(value, pattern)


def portfolio(buildings, horizon: str):
    """Standalone vs netted ACP for one emissions standard.

    horizon is 2025_2029, 2030_2034, or 2035_2039.
    Buildings under 20,000 sf are left out. 20,000-34,999 sf buildings are
    left out of the 2025 horizon because the standard does not apply yet.
    Shared BERDO rows are counted once.
    """
    standard = EDUCATION_STANDARDS_KG_PER_SF[horizon]
    allowed = {"2025-2029", "2030-2034"}
    if horizon == "2025_2029":
        allowed = {"2025-2029"}
    groups = defaultdict(list)
    for building in buildings:
        period = building["values"].get("berdo_first_standard_period")
        if period not in allowed:
            continue
        if building["values"].get("berdo_ghg_intensity_kgco2e_sf_2023") is None:
            continue
        key = building["values"].get("berdo_property_key") or building["building_id"]
        groups[key].append(building)
    standalone_kg = Decimal("0")
    net_kg = Decimal("0")
    over = 0
    for group in groups.values():
        record = group[0]
        intensity = to_decimal(record["values"]["berdo_ghg_intensity_kgco2e_sf_2023"])
        gfa = to_decimal(record["values"]["berdo_gfa_sf"])
        if intensity is None or gfa is None:
            continue
        excess_kg = (intensity - standard) * gfa
        net_kg += excess_kg
        if excess_kg > 0:
            standalone_kg += excess_kg
            over += 1
    def acp(kg):
        if kg <= 0:
            return 0
        return int((kg / Decimal("1000") * ACP_USD_PER_MT).quantize(Decimal("1")))

    return {
        "properties": len(groups),
        "over": over,
        "standalone_usd": acp(standalone_kg),
        "portfolio_net_usd": acp(net_kg),
    }


def indicator_catalog(mbta):
    frequent = ", ".join(mbta["frequent_routes"]) if mbta else "unavailable"
    rapid = ", ".join(mbta["rapid_routes"]) if mbta else "unavailable"
    feed = mbta["feed_version"] if mbta else "unavailable"
    berdo_note = (
        "2023 reported kilograms of CO2e divided by reported gross floor area, compared with the "
        "Education row of BERDO ordinance Table 1. The derived column is named GHG_MTCO2E_2023, but the "
        "live BERDO field alias is Estimated Total GHG Emissions (kgCO2e); values near 4 kg/sf match that unit, "
        "not metric tons. ACP is $234 per excess metric ton, holding 2023 emissions constant. It is a screening "
        "estimate, not a bill: electricity emissions factors are scheduled to fall, and a BPS portfolio could "
        "net buildings that are under the standard against buildings that are over it."
    )
    return [
        {
            "key": "fema_flood_zone",
            "label": "FEMA flood zone at the building point",
            "unit": "zone code",
            "source_url": f"{BOSTON}/CurrentFEMA_Clip/FeatureServer/0",
            "retrieved": RETRIEVED,
            "notes": "Boston Maps CurrentFEMA_Clip. The layer contains special flood hazard polygons (A, AE, AO, VE). A point that misses every polygon is reported as Outside SFHA, which is not the same as a mapped Zone X.",
        },
        {
            "key": "fema_in_sfha",
            "label": "Inside a FEMA special flood hazard area",
            "unit": "1 = yes, 0 = no",
            "source_url": f"{BOSTON}/CurrentFEMA_Clip/FeatureServer/0",
            "retrieved": RETRIEVED,
            "notes": "1 when the point intersects a polygon with SFHA_TF = T or a zone code in A, AE, AH, AO, AR, A99, V, VE.",
        },
        {
            "key": "crb_in_9in_slr_1pct_flood",
            "label": "In Climate Ready Boston 9-inch sea-level-rise 1% annual flood",
            "unit": "1 = yes, 0 = no",
            "source_url": "https://data.boston.gov/dataset/climate-ready-boston-sea-level-rise-inundation",
            "retrieved": RETRIEVED,
            "notes": "Layer '9inch Sea Level Rise 1pct Annual Flood'. City description: 9 inches is likely as early as the 2030s. Coastal and riverine. Service last edited 2020-07-08.",
        },
        {
            "key": "crb_in_21in_slr_1pct_flood",
            "label": "In Climate Ready Boston 21-inch sea-level-rise 1% annual flood",
            "unit": "1 = yes, 0 = no",
            "source_url": "https://data.boston.gov/dataset/climate-ready-boston-sea-level-rise-inundation",
            "retrieved": RETRIEVED,
            "notes": "Layer '21inch Sea Level Rise 1pct Annual Flood'. City description: 21 inches is expected in the second half of the century.",
        },
        {
            "key": "crb_in_36in_slr_1pct_flood",
            "label": "In Climate Ready Boston 36-inch sea-level-rise 1% annual flood",
            "unit": "1 = yes, 0 = no",
            "source_url": "https://data.boston.gov/dataset/climate-ready-boston-sea-level-rise-inundation",
            "retrieved": RETRIEVED,
            "notes": "Layer '36inch Sea Level Rise 1pct Annual Flood'. City description: 36 inches is the high end, more likely late century.",
        },
        {
            "key": "crb_in_21in_slr_high_tide",
            "label": "In Climate Ready Boston 21-inch sea-level-rise high tide",
            "unit": "1 = yes, 0 = no",
            "source_url": "https://data.boston.gov/dataset/climate-ready-boston-sea-level-rise-inundation",
            "retrieved": RETRIEVED,
            "notes": "Layer '21inch Sea Level Rise High Tide'. This is regular tidal flooding, not a storm. A building here would flood on high tides under that sea-level scenario.",
        },
        {
            "key": "crb_earliest_1pct_flood",
            "label": "Earliest Climate Ready Boston 1% flood scenario that reaches the point",
            "unit": "category",
            "source_url": "https://data.boston.gov/dataset/climate-ready-boston-sea-level-rise-inundation",
            "retrieved": RETRIEVED,
            "notes": "One of 2030s_9in_1pct, 2050s_21in_1pct, 2070s_36in_1pct, or none. High tide is tracked separately.",
        },
        {
            "key": "flood_exposure_ordinal",
            "label": "Flood exposure ordinal for scoring",
            "unit": "0 to 3",
            "source_url": "https://data.boston.gov/dataset/climate-ready-boston-sea-level-rise-inundation",
            "retrieved": RETRIEVED,
            "notes": "3 = FEMA SFHA or 2030s 1% flood or 21-inch high tide; 2 = 2050s 1% flood only; 1 = 2070s 1% flood only; 0 = none of those. Divide by 3 for a 0-1 risk factor. Null if a required layer failed.",
        },
        {
            "key": "heat_afternoon_temp_f",
            "label": "Census-tract afternoon air temperature",
            "unit": "degrees Fahrenheit",
            "source_url": "https://data.boston.gov/dataset/ct-mean-heat-index",
            "retrieved": RETRIEVED,
            "notes": "City field Mean_p2_T_ on Heat_Metrics layer CT Mean Heat Index. The layer publishes morning (Mean_am), a middle period (Mean_p2), and evening (Mean_ev). Mean_p2 is the hottest of the three and is used here as the afternoon temperature. Modeled tract value, not a reading at the school.",
        },
        {
            "key": "heat_afternoon_heat_index_f",
            "label": "Census-tract afternoon heat index",
            "unit": "degrees Fahrenheit",
            "source_url": "https://data.boston.gov/dataset/ct-mean-heat-index",
            "retrieved": RETRIEVED,
            "notes": "City field Mean_p2_HI. Heat index combines temperature and humidity. Same modeled tract surface as heat_afternoon_temp_f.",
        },
        {
            "key": "heat_evening_heat_index_f",
            "label": "Census-tract evening heat index",
            "unit": "degrees Fahrenheit",
            "source_url": "https://data.boston.gov/dataset/ct-mean-heat-index",
            "retrieved": RETRIEVED,
            "notes": "City field Mean_ev_HI. Evening value from the same three-period surface, useful where buildings stay hot after classes.",
        },
        {
            "key": "heat_tract_geoid",
            "label": "Heat-layer tract id",
            "unit": "id",
            "source_url": "https://data.boston.gov/dataset/ct-mean-heat-index",
            "retrieved": RETRIEVED,
            "notes": "Identifier on the heat polygon that contained the point. Not used as the ACS join key; ACS uses the Census FCC 2020 tract.",
        },
        {
            "key": "berdo_property_key",
            "label": "BERDO property key",
            "unit": "normalized address",
            "source_url": "https://www.arcgis.com/home/item.html?id=3e2cf950eadb4811a90e7601a86b67c1",
            "retrieved": RETRIEVED,
            "notes": "Normalized 2023 BERDO street address. Buildings that share a key share one reported emissions row. Sum ACP once per key.",
        },
        {
            "key": "berdo_property_type",
            "label": "BERDO reported property type",
            "unit": "text",
            "source_url": "https://www.arcgis.com/home/item.html?id=3e2cf950eadb4811a90e7601a86b67c1",
            "retrieved": RETRIEVED,
            "notes": "Largest property type on the 2023 school BERDO extract. Standards below use the ordinance Education row, which is the category for K-12 schools.",
        },
        {
            "key": "berdo_report_status",
            "label": "BERDO 2023 report status",
            "unit": "text",
            "source_url": "https://www.arcgis.com/home/item.html?id=3e2cf950eadb4811a90e7601a86b67c1",
            "retrieved": RETRIEVED,
            "notes": "Reporting status, not emissions-standard compliance. Emissions standards start with 2025 data.",
        },
        {
            "key": "berdo_emissions_row",
            "label": "Which BERDO row supplied emissions",
            "unit": "text",
            "source_url": "https://www.arcgis.com/home/item.html?id=3e2cf950eadb4811a90e7601a86b67c1",
            "retrieved": RETRIEVED,
            "notes": "berdo_2023_reported when the address matched PUBLIC_berdo_schools_2023.csv. derived_building_table when only the organizer join in DERIVED_school_buildings.csv had numbers.",
        },
        {
            "key": "berdo_gfa_sf",
            "label": "BERDO reported gross floor area",
            "unit": "square feet",
            "source_url": "https://www.arcgis.com/home/item.html?id=3e2cf950eadb4811a90e7601a86b67c1",
            "retrieved": RETRIEVED,
            "notes": "Reported gross floor area for 2023. Used both for emissions intensity and for the 20,000 / 35,000 sf coverage thresholds.",
        },
        {
            "key": "berdo_ghg_kgco2e_2023",
            "label": "BERDO 2023 greenhouse gas emissions",
            "unit": "kgCO2e",
            "source_url": "https://www.arcgis.com/home/item.html?id=3e2cf950eadb4811a90e7601a86b67c1",
            "retrieved": RETRIEVED,
            "notes": berdo_note,
        },
        {
            "key": "berdo_ghg_intensity_kgco2e_sf_2023",
            "label": "BERDO 2023 emissions intensity",
            "unit": "kgCO2e per square foot",
            "source_url": "https://www.boston.gov/sites/default/files/file/2023/12/BERDO%202.0%20Final%20Amended%20Docket%200775_1.pdf",
            "retrieved": RETRIEVED,
            "notes": "kgCO2e divided by reported square feet. The Education standard is 3.9 for 2025-2029 and 2.4 for 2030-2034.",
        },
        {
            "key": "berdo_site_eui_kbtu_sf_2023",
            "label": "BERDO 2023 site energy use intensity",
            "unit": "kBtu per square foot",
            "source_url": "https://www.arcgis.com/home/item.html?id=3e2cf950eadb4811a90e7601a86b67c1",
            "retrieved": RETRIEVED,
            "notes": "Site EUI as reported. Context for the emissions figure; the ordinance regulates emissions, not EUI.",
        },
        {
            "key": "berdo_energy_star_score_2023",
            "label": "ENERGY STAR score, BERDO 2023",
            "unit": "1-100 score",
            "source_url": "https://www.arcgis.com/home/item.html?id=3e2cf950eadb4811a90e7601a86b67c1",
            "retrieved": RETRIEVED,
            "notes": "As reported to BERDO. Blank scores stay null.",
        },
        {
            "key": "berdo_first_standard_period",
            "label": "First BERDO emissions period that applies",
            "unit": "period",
            "source_url": "https://www.boston.gov/sites/default/files/file/2023/12/BERDO%202.0%20Final%20Amended%20Docket%200775_1.pdf",
            "retrieved": RETRIEVED,
            "notes": "2025-2029 when reported area is at least 35,000 sf. 2030-2034 when area is 20,000 to 34,999 sf (ordinance: standards begin with 2030 emissions, reported in 2031). not covered under 20,000 sf.",
        },
        {
            "key": "berdo_first_standard_kgco2e_sf",
            "label": "Education emissions standard in the first applicable period",
            "unit": "kgCO2e per square foot",
            "source_url": "https://www.boston.gov/sites/default/files/file/2023/12/BERDO%202.0%20Final%20Amended%20Docket%200775_1.pdf",
            "retrieved": RETRIEVED,
            "notes": "3.9 for 2025-2029, 2.4 for 2030-2034. Null when the building is under 20,000 sf.",
        },
        {
            "key": "berdo_gap_vs_first_standard_kgco2e_sf",
            "label": "2023 intensity minus the first applicable Education standard",
            "unit": "kgCO2e per square foot",
            "source_url": "https://www.boston.gov/sites/default/files/file/2023/12/BERDO%202.0%20Final%20Amended%20Docket%200775_1.pdf",
            "retrieved": RETRIEVED,
            "notes": "Positive means the 2023 performance would miss the standard. Negative means it would pass. This is the raw value suggested for the risk factor.",
        },
        {
            "key": "berdo_excess_mtco2e_first_standard",
            "label": "Excess emissions versus the first applicable standard",
            "unit": "metric tons CO2e per year",
            "source_url": "https://www.boston.gov/sites/default/files/file/2023/12/BERDO%202.0%20Final%20Amended%20Docket%200775_1.pdf",
            "retrieved": RETRIEVED,
            "notes": "max(0, intensity - standard) times area, divided by 1000. Zero when the building would pass.",
        },
        {
            "key": "berdo_acp_usd_annual_first_standard",
            "label": "Annual alternative compliance payment at the first applicable standard",
            "unit": "USD per year",
            "source_url": "https://www.boston.gov/sites/default/files/file/2024/02/Complying%20with%20BERDO%20Emissions%20Standards.pdf",
            "retrieved": RETRIEVED,
            "notes": "Excess metric tons times $234. The ordinance sets $234 as the initial price and allows the Review Board to adjust it every five years. Not a projection of a future invoice.",
        },
        {
            "key": "berdo_acp_usd_annual_2025_standard",
            "label": "Annual ACP if the 2025-2029 standard applied to 2023 emissions",
            "unit": "USD per year",
            "source_url": "https://www.boston.gov/sites/default/files/file/2024/02/Complying%20with%20BERDO%20Emissions%20Standards.pdf",
            "retrieved": RETRIEVED,
            "notes": "Null for buildings under 35,000 sf, because that standard does not apply to them yet. Zero means the building would be under 3.9 kg/sf.",
        },
        {
            "key": "berdo_gap_vs_2030_standard_kgco2e_sf",
            "label": "2023 intensity minus the 2030-2034 Education standard",
            "unit": "kgCO2e per square foot",
            "source_url": "https://www.boston.gov/sites/default/files/file/2023/12/BERDO%202.0%20Final%20Amended%20Docket%200775_1.pdf",
            "retrieved": RETRIEVED,
            "notes": "Common horizon for every covered building. Standard is 2.4 kg/sf. Null under 20,000 sf.",
        },
        {
            "key": "berdo_acp_usd_annual_2030_standard",
            "label": "Annual ACP if 2023 emissions were scored against the 2030-2034 standard",
            "unit": "USD per year",
            "source_url": "https://www.boston.gov/sites/default/files/file/2024/02/Complying%20with%20BERDO%20Emissions%20Standards.pdf",
            "retrieved": RETRIEVED,
            "notes": "Shows the cost of still operating at 2023 emissions when the standard drops to 2.4. Same caveats as the first-period ACP.",
        },
        {
            "key": "berdo_acp_usd_annual_2035_standard",
            "label": "Annual ACP if 2023 emissions were scored against the 2035-2039 standard",
            "unit": "USD per year",
            "source_url": "https://www.boston.gov/sites/default/files/file/2024/02/Complying%20with%20BERDO%20Emissions%20Standards.pdf",
            "retrieved": RETRIEVED,
            "notes": "2035-2039 Education standard is 1.8 kg/sf. Same screening caveats.",
        },
        {
            "key": "berdo_over_first_standard",
            "label": "2023 emissions would miss the first applicable standard",
            "unit": "1 = over, 0 = at or under",
            "source_url": "https://www.boston.gov/sites/default/files/file/2023/12/BERDO%202.0%20Final%20Amended%20Docket%200775_1.pdf",
            "retrieved": RETRIEVED,
            "notes": "Null when the building is not covered or emissions are missing.",
        },
        {
            "key": "acs_tract_geoid",
            "label": "2020 census tract",
            "unit": "GEOID",
            "source_url": "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Tracts_Blocks/MapServer/0",
            "retrieved": RETRIEVED,
            "notes": "Census TIGERweb tract polygon (Suffolk County, state 25, county 025) that contains the building coordinate. These GEOIDs match the ACS 2024 tables tract for tract.",
        },
        {
            "key": "acs_median_household_income_usd",
            "label": "Tract median household income",
            "unit": "USD",
            "source_url": "https://data.census.gov/table/ACSDT5Y2024.B19013?g=050XX00US25025$1400000",
            "retrieved": RETRIEVED,
            "notes": "ACS 2020-2024 5-year table B19013, variable B19013_001E, for the tract containing the building. Margin of error is the next field. Suppressed estimates are null.",
        },
        {
            "key": "acs_median_household_income_moe_usd",
            "label": "Margin of error, tract median household income",
            "unit": "USD",
            "source_url": "https://data.census.gov/table/ACSDT5Y2024.B19013?g=050XX00US25025$1400000",
            "retrieved": RETRIEVED,
            "notes": "B19013_001M, 90% margin of error published with the estimate.",
        },
        {
            "key": "acs_pct_children_in_poverty",
            "label": "Percent of children in the tract below the poverty level",
            "unit": "percent",
            "source_url": "https://data.census.gov/table/ACSST5Y2024.S1701?g=050XX00US25025$1400000",
            "retrieved": RETRIEVED,
            "notes": "ACS 2020-2024 5-year subject table S1701, variable S1701_C03_002E (percent below poverty, under 18).",
        },
        {
            "key": "acs_pct_children_in_poverty_moe",
            "label": "Margin of error, percent of children in poverty",
            "unit": "percentage points",
            "source_url": "https://data.census.gov/table/ACSST5Y2024.S1701?g=050XX00US25025$1400000",
            "retrieved": RETRIEVED,
            "notes": "S1701_C03_002M. Tract poverty rates for small populations are noisy; read them with the margin of error.",
        },
        {
            "key": "dese_high_needs_pct",
            "label": "DESE high-needs student share",
            "unit": "percent of enrollment",
            "source_url": "https://educationtocareer.data.mass.gov/d/t8td-gens",
            "retrieved": "2026-12-03",
            "notes": "PUBLIC_enrollment_history.csv, sy=2026 (school year 2025-26), org_type=School, field hn_pct, joined on DESE_SCHOOL_CODE. High needs means low income, English learner, or a student with disabilities. The file's ecd_pct column is blank for this year; low income is the published successor.",
        },
        {
            "key": "dese_low_income_pct",
            "label": "DESE low-income student share",
            "unit": "percent of enrollment",
            "source_url": "https://educationtocareer.data.mass.gov/d/t8td-gens",
            "retrieved": "2026-12-03",
            "notes": "Same enrollment extract, field li_pct. This is the school-level economic measure. It is not the census tract poverty rate.",
        },
        {
            "key": "enrollment_sy2026",
            "label": "DESE enrollment, school year 2025-26",
            "unit": "students",
            "source_url": "https://educationtocareer.data.mass.gov/d/t8td-gens",
            "retrieved": "2026-12-03",
            "notes": "total_cnt for the linked school. A building with more than one school program may only carry the one DESE code in the building table.",
        },
        {
            "key": "mbta_nearest_rapid_transit_m",
            "label": "Distance to nearest MBTA rapid transit stop",
            "unit": "meters",
            "source_url": "https://cdn.mbta.com/MBTA_GTFS.zip",
            "retrieved": RETRIEVED,
            "notes": f"Straight-line distance from the building coordinate to the nearest stop served by a route whose GTFS route_desc is Rapid Transit ({rapid}). Feed: {feed}. Not a walking-network distance.",
        },
        {
            "key": "mbta_nearest_rapid_transit_stop",
            "label": "Nearest MBTA rapid transit stop",
            "unit": "stop name",
            "source_url": "https://cdn.mbta.com/MBTA_GTFS.zip",
            "retrieved": RETRIEVED,
            "notes": "Stop name from GTFS stops.txt for the nearest rapid-transit stop.",
        },
        {
            "key": "mbta_nearest_rapid_transit_line",
            "label": "Lines at the nearest rapid transit stop",
            "unit": "route short names",
            "source_url": "https://cdn.mbta.com/MBTA_GTFS.zip",
            "retrieved": RETRIEVED,
            "notes": "Route short names from the Winter 2027 GTFS that serve that stop.",
        },
        {
            "key": "mbta_nearest_frequent_bus_m",
            "label": "Distance to nearest MBTA frequent bus stop",
            "unit": "meters",
            "source_url": "https://cdn.mbta.com/MBTA_GTFS.zip",
            "retrieved": RETRIEVED,
            "notes": f"Frequent Bus is the MBTA's own GTFS route_desc, the current high-frequency network that replaced the older key-bus label. Routes in this feed: {frequent}. Includes the Silver Line.",
        },
        {
            "key": "mbta_nearest_frequent_bus_stop",
            "label": "Nearest frequent bus stop",
            "unit": "stop name",
            "source_url": "https://cdn.mbta.com/MBTA_GTFS.zip",
            "retrieved": RETRIEVED,
            "notes": "Stop name for the nearest Frequent Bus stop.",
        },
        {
            "key": "mbta_nearest_frequent_bus_route",
            "label": "Frequent bus routes at the nearest stop",
            "unit": "route short names",
            "source_url": "https://cdn.mbta.com/MBTA_GTFS.zip",
            "retrieved": RETRIEVED,
            "notes": "Short names of Frequent Bus routes that serve the nearest such stop. A stop can serve more than one.",
        },
        {
            "key": "mbta_nearest_rapid_or_frequent_bus_m",
            "label": "Distance to nearest rapid transit or frequent bus stop",
            "unit": "meters",
            "source_url": "https://cdn.mbta.com/MBTA_GTFS.zip",
            "retrieved": RETRIEVED,
            "notes": "Minimum of the rapid-transit and frequent-bus distances. About 800 meters is a 10-minute walk at 80 meters a minute; this field is straight-line, so the walk is at least this long.",
        },
    ]


def render_sources(buildings, mbta, nfhl_note, generated_at) -> str:
    def vals(key):
        return [building["values"].get(key) for building in buildings]

    n = len(buildings)
    fema_n = count_value(buildings, "fema_in_sfha", lambda v: v == 1)
    n9 = count_value(buildings, "crb_in_9in_slr_1pct_flood", lambda v: v == 1)
    n21 = count_value(buildings, "crb_in_21in_slr_1pct_flood", lambda v: v == 1)
    n36 = count_value(buildings, "crb_in_36in_slr_1pct_flood", lambda v: v == 1)
    ntide = count_value(buildings, "crb_in_21in_slr_high_tide", lambda v: v == 1)
    heat_n = count_value(buildings, "heat_afternoon_heat_index_f", lambda v: v is not None)
    berdo_n = count_value(buildings, "berdo_ghg_intensity_kgco2e_sf_2023", lambda v: v is not None)
    over_n = count_value(buildings, "berdo_over_first_standard", lambda v: v == 1)
    acs_n = count_value(buildings, "acs_median_household_income_usd", lambda v: v is not None)
    child_n = count_value(buildings, "acs_pct_children_in_poverty", lambda v: v is not None)
    hn_n = count_value(buildings, "dese_high_needs_pct", lambda v: v is not None)
    rapid_n = count_value(buildings, "mbta_nearest_rapid_transit_m", lambda v: v is not None)
    bus_n = count_value(buildings, "mbta_nearest_frequent_bus_m", lambda v: v is not None)

    p2025 = portfolio(buildings, "2025_2029")
    p2030 = portfolio(buildings, "2030_2034")
    p2035 = portfolio(buildings, "2035_2039")

    hot = count_value(buildings, "heat_afternoon_heat_index_f", lambda v: v is not None and v >= 95)
    far = count_value(buildings, "mbta_nearest_rapid_or_frequent_bus_m", lambda v: v is not None and v > 800)
    ordinal3 = count_value(buildings, "flood_exposure_ordinal", lambda v: v == 3)

    ranked_properties = []
    seen_properties = set()
    for building in sorted(
        buildings,
        key=lambda item: item["values"].get("berdo_acp_usd_annual_first_standard") or 0,
        reverse=True,
    ):
        amount = building["values"].get("berdo_acp_usd_annual_first_standard")
        if not amount:
            continue
        key = building["values"].get("berdo_property_key") or building["building_id"]
        if key in seen_properties:
            continue
        seen_properties.add(key)
        siblings = [
            other["building_id"]
            for other in buildings
            if (other["values"].get("berdo_property_key") or other["building_id"]) == key
        ]
        ranked_properties.append((building, siblings))
        if len(ranked_properties) == 8:
            break
    acp_lines = "\n".join(
        f"- {', '.join(siblings)} {building['school_name']} ({building['neighborhood']}): "
        f"${building['values']['berdo_acp_usd_annual_first_standard']:,} per year at the "
        f"{building['values']['berdo_first_standard_period']} standard, "
        f"intensity {building['values']['berdo_ghg_intensity_kgco2e_sf_2023']} kg/sf"
        + (" (one BERDO property shared by these building ids)" if len(siblings) > 1 else "")
        for building, siblings in ranked_properties
    ) or "- none"

    flood_neighborhoods = defaultdict(int)
    for building in buildings:
        if building["values"].get("flood_exposure_ordinal") == 3 and building.get("neighborhood"):
            flood_neighborhoods[building["neighborhood"]] += 1
    neighborhood_lines = "\n".join(
        f"- {name}: {count}"
        for name, count in sorted(flood_neighborhoods.items(), key=lambda item: -item[1])
    ) or "- none"

    intensities = [value for value in vals("berdo_ghg_intensity_kgco2e_sf_2023") if value is not None]
    income = [value for value in vals("acs_median_household_income_usd") if value is not None]
    children = [value for value in vals("acs_pct_children_in_poverty") if value is not None]
    needs = [value for value in vals("dese_high_needs_pct") if value is not None]
    rapid_m = [value for value in vals("mbta_nearest_rapid_transit_m") if value is not None]

    frequent = ", ".join(mbta["frequent_routes"]) if mbta else "not loaded"
    rapid_routes = ", ".join(mbta["rapid_routes"]) if mbta else "not loaded"
    feed = mbta["feed_version"] if mbta else "not loaded"

    return f"""# Sources for building enrichment

Generated {generated_at}. Retrieval date for live layers and the census pull: {RETRIEVED}.

Every number in `buildings_enrichment.json` comes from a public file or a public endpoint. Simulated Grokathon tables were not used. Coordinates were already on all {n} buildings in `DERIVED_school_buildings.csv` (BuildBPS latitude and longitude). No geocoding was done.

A null field means that source did not return a value. The building's `flags` array says why. Flags are data-quality notes, not findings. Being outside a flood layer is a value (`Outside SFHA` or `0`), not a flag.

## Coverage

| Indicator group | Buildings with a value | Of |
|---|---:|---:|
| FEMA SFHA call | {count_value(buildings, "fema_in_sfha", lambda v: v is not None)} | {n} |
| Climate Ready Boston flood scenarios | {count_value(buildings, "crb_in_9in_slr_1pct_flood", lambda v: v is not None)} | {n} |
| Tract afternoon heat index | {heat_n} | {n} |
| BERDO 2023 emissions intensity | {berdo_n} | {n} |
| ACS median household income | {acs_n} | {n} |
| ACS percent of children in poverty | {child_n} | {n} |
| DESE high-needs share | {hn_n} | {n} |
| Distance to rapid transit | {rapid_n} | {n} |
| Distance to a frequent bus stop | {bus_n} | {n} |

## Headline findings

These are screening results for staff, not a determination that a building will flood or that a payment is due.

- {fema_n} building points sit in a FEMA special flood hazard area on Boston Maps' current flood-hazard clip.
- {n9} sit in the Climate Ready Boston 9-inch (2030s) 1% annual flood, {n21} in the 21-inch (2050s) 1% flood, and {n36} in the 36-inch (2070s) 1% flood.
- {ntide} sit in the 21-inch high-tide layer, which is regular tidal flooding rather than a storm.
- {ordinal3} score 3 on the flood ordinal (FEMA SFHA, 2030s 1% flood, or 21-inch high tide). By neighborhood:
{neighborhood_lines}
- {berdo_n} buildings have a 2023 emissions intensity. Median intensity is {fmt_num(median(intensities), ".2f")} kgCO2e/sf. The 2025 Education standard is 3.9 and the 2030 standard is 2.4. {over_n} buildings would miss the first standard that applies to their size.
- If each covered property complied on its own, and 2023 emissions did not change, the alternative compliance payments would be about ${p2025['standalone_usd']:,} per year under the 2025 standard ({p2025['over']} properties over 3.9 kg/sf, of {p2025['properties']} properties at or above 35,000 sf) and about ${p2030['standalone_usd']:,} per year under the 2030 standard ({p2030['over']} of {p2030['properties']} covered properties).
- If BPS were allowed to net every covered school property as one portfolio, those same 2023 emissions would imply about ${p2025['portfolio_net_usd']:,} per year at the 2025 standard and about ${p2030['portfolio_net_usd']:,} per year at the 2030 standard. At the 2025 standard the net is lower because some properties are under 3.9 kg/sf. At the 2030 standard every covered property in this file is over 2.4 kg/sf, so there is no surplus to net against and the two figures match. The ordinance allows portfolios only with Review Board approval. Treat the standalone sum as the upper bound.
- Against the 2035 Education standard of 1.8 kg/sf, the standalone figure is about ${p2035['standalone_usd']:,} per year and the netted portfolio figure is about ${p2035['portfolio_net_usd']:,}.
- Largest standalone first-period payments in this screen:
{acp_lines}
- Tract afternoon heat index is populated for {heat_n} buildings and runs only from the mid-90s to about 100°F. {hot} are at or above 95°F. The district is hot everywhere on this surface, so the layer is context for a hearing, not a way to rank one school above another. Median tract median household income is ${fmt_num(median(income), ",.0f")}. Median tract child-poverty rate is {fmt_num(median(children), ".1f")}%. Several of those rates are 0 or 100 with a large margin of error; buildings where the margin is 20 points or more are flagged `acs_child_poverty_margin_of_error_at_least_20_points`. Median school high-needs share is {fmt_num(median(needs), ".1f")}%.
- Median straight-line distance to rapid transit is {fmt_num(median(rapid_m), ",.0f")} meters. {far} buildings are more than 800 meters, straight-line, from both rapid transit and a frequent bus stop.

## Climate

FEMA. Boston Maps service `CurrentFEMA_Clip`, layer 0, retrieved {RETRIEVED}.

{nfhl_note}

Climate Ready Boston. Analyze Boston dataset "Climate Ready Boston Sea Level Rise Inundation", feature service `Climate_Ready_Boston_Sea_Level_Rise_Inundation`. The city describes 9 inches as likely as early as the 2030s, 21 inches in the second half of the century, and 36 inches as the high end toward the end of the century. The service metadata lists a last edit of 2020-07-08. The underlying study is the Climate Ready Boston reanalysis of the MassDOT-FHWA coastal flood model. A point on a roof coordinate can miss a flood polygon that still covers part of a large parcel. This is a point-in-polygon screen, not a site survey.

Heat. Analyze Boston "CT Mean Heat Index" (Boston Maps `Heat_Metrics` layer 1), retrieved {RETRIEVED}. Fields used: `Mean_p2_T_`, `Mean_p2_HI`, `Mean_ev_HI`. The layer has three periods (morning `Mean_am`, middle `Mean_p2`, evening `Mean_ev`). The middle period is the hottest and is labeled afternoon here. Values are degrees Fahrenheit. The surface is a modeled census-tract mean from the city's canopy and heat work, not a sensor at the school.

## BERDO 2.0

Emissions and floor area: `energy_berdo/PUBLIC_berdo_schools_2023.csv`, which is the city's 2023 BERDO feature service filtered to school property types (organizer download 2026-12-03, item https://www.arcgis.com/home/item.html?id=3e2cf950eadb4811a90e7601a86b67c1). Addresses were normalized and matched to `BERDO_ADDRESS` on the building table. Where the raw row did not match, the pipeline fell back to the GHG, area, and EUI already joined on `DERIVED_school_buildings.csv` and flagged the building.

Unit. The building table names the column `GHG_MTCO2E_2023`. The feature service alias is "Estimated Total GHG Emissions (kgCO2e)". Intensities computed as kilograms per square foot land between about 2.5 and 8.2, which is the same scale as the ordinance standards. Treating the column as metric tons would overstate emissions by 1000. This pipeline uses kilograms.

Standards. City of Boston ordinance, BERDO 2.0, Table 1, Education row (kgCO2e/sf/year): 3.9 (2025-2029), 2.4 (2030-2034), 1.8 (2035-2039), 1.2 (2040-2044), 0.6 (2045-2049), 0 (2050 onward). Source PDF: https://www.boston.gov/sites/default/files/file/2023/12/BERDO%202.0%20Final%20Amended%20Docket%200775_1.pdf

Who is covered. Same ordinance: non-residential buildings at or above 35,000 square feet meet emissions standards starting with 2025. Buildings from 20,000 up to but not including 35,000 square feet are not subject until reporting year 2030 (compliance reported in 2031). Under 20,000 square feet, the emissions standards do not apply. Thresholds use reported BERDO area.

Payment. The ordinance sets the initial alternative compliance payment at $234 per metric ton of CO2e and allows a review every five years. The February 2024 city guide repeats $234: https://www.boston.gov/sites/default/files/file/2024/02/Complying%20with%20BERDO%20Emissions%20Standards.pdf

What the dollar figure is not. It holds 2023 total emissions constant. It does not model a cleaner electric grid, fuel switching, a hardship plan, an individual compliance schedule, or renewable-energy purchases. It does not split a shared campus row across the buildings that point at it. Summing building rows without deduping `berdo_property_key` double-counts those campuses. A district portfolio, if the Review Board approved one, would pay on the net excess only.

K-12 School, vocational school, and preschool rows are scored on the Education standard. Anything else is still scored on Education, because these are school buildings, and flagged.

## Equity

Census. The building coordinate is placed in a Suffolk County census tract from Census TIGERweb (Tracts_Blocks MapServer layer 0). All 235 tract GEOIDs in that layer match ACS 2024 table B19013 for Suffolk County, so the vintage is the one the 2020-2024 estimates use. Income is table B19013 via data.census.gov. Child poverty is subject table S1701 variable S1701_C03_002E, the percent of people under 18 below the poverty level, with the published margin of error. A county-wide S1701 request comes back empty, so each building tract is requested on its own from the same data.census.gov table. The Census API itself now requires a key; data.census.gov served these official tables without one. Tract estimates are neighborhood context, not a description of the students inside the school.

DESE. `PUBLIC_enrollment_history.csv` from the E2C hub dataset t8td-gens, downloaded 2026-12-03: https://educationtocareer.data.mass.gov/d/t8td-gens . School year field `sy=2026`, `hn_pct` and `li_pct`. The economically disadvantaged column `ecd_pct` is empty in that extract, so it is not reported. High needs is the share of students who are low income, English learners, or students with disabilities. Where several buildings share one DESE code, they share one percentage and are flagged.

## Access

MBTA GTFS static feed https://cdn.mbta.com/MBTA_GTFS.zip , feed version `{feed}`.

Rapid transit routes in that feed (route_desc = Rapid Transit): {rapid_routes}.

Frequent bus routes (route_desc = Frequent Bus), which is how the MBTA labels the high-frequency network after the bus network redesign, including the Silver Line: {frequent}.

Distance is a straight line on the WGS84 sphere. It is shorter than a walk. An 800 meter straight line is a reasonable screen for "not a short walk," not a service-planning walk shed.

## Building identity

`building_id` is copied from `DERIVED_school_buildings.csv` with its zero padding (`BPS-031`, not `BPS-31`). Join to projects on that exact string. `school_name` is the BuildBPS name, which will not always match the capital-plan project title.

`BPS-022C` (Snowden at Copley, 140 Clarendon Street) is published with longitude `+71.074564`. Boston is west of the prime meridian, and the other Copley Snowden rows use about `-71.07`. The pipeline flips that one sign, keeps the magnitude, and flags `longitude_sign_corrected_from_71.074564`. The corrected coordinate is what the flood, heat, census, and transit joins use.
"""


def write_outputs(buildings, indicators, mbta, nfhl_note):
    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    keys = [item["key"] for item in indicators]
    public_buildings = []
    for building in sorted(buildings, key=lambda item: item["building_id"]):
        for key in keys:
            building["values"].setdefault(key, None)
        public_buildings.append(
            {
                "building_id": building["building_id"],
                "school_name": building["school_name"],
                "address": building["address"],
                "neighborhood": building["neighborhood"],
                "latitude": building["latitude"],
                "longitude": building["longitude"],
                "dese_school_code": building["dese_school_code"],
                "values": {key: building["values"].get(key) for key in keys},
                "flags": sorted(building["flags"]),
            }
        )
    payload = {
        "generated_at": generated_at,
        "indicators": indicators,
        "buildings": public_buildings,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUT_DIR / "buildings_enrichment.json"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    csv_path = OUT_DIR / "buildings_enrichment.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        fieldnames = [
            "building_id",
            "school_name",
            "address",
            "neighborhood",
            "latitude",
            "longitude",
            "dese_school_code",
            *keys,
            "flags",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for building in public_buildings:
            row = {
                "building_id": building["building_id"],
                "school_name": building["school_name"],
                "address": building["address"],
                "neighborhood": building["neighborhood"] or "",
                "latitude": building["latitude"],
                "longitude": building["longitude"],
                "dese_school_code": building["dese_school_code"] or "",
                "flags": " | ".join(building["flags"]),
            }
            for key in keys:
                value = building["values"][key]
                row[key] = "" if value is None else value
            writer.writerow(row)
    sources = render_sources(public_buildings, mbta, nfhl_note, generated_at)
    (OUT_DIR / "SOURCES.md").write_text(sources)
    log(f"wrote {json_path}")
    log(f"wrote {csv_path}")
    log(f"wrote {OUT_DIR / 'SOURCES.md'}")
    return payload


def sanity_check(payload):
    buildings = payload["buildings"]
    if len(buildings) != 141:
        raise SystemExit(f"expected 141 buildings, found {len(buildings)}")
    keys = [item["key"] for item in payload["indicators"]]
    adams = next(item for item in buildings if item["building_id"] == "BPS-031")
    intensity = adams["values"]["berdo_ghg_intensity_kgco2e_sf_2023"]
    if intensity is None or not (4.0 <= intensity <= 4.6):
        raise SystemExit(f"Adams intensity {intensity} is outside the kilogram check")
    for building in buildings:
        missing = [key for key in keys if key not in building["values"]]
        if missing:
            raise SystemExit(f"{building['building_id']} missing keys {missing}")
        if building["latitude"] is None or not (42.0 < building["latitude"] < 42.5):
            raise SystemExit(f"bad latitude {building['building_id']}")
        if building["longitude"] is None or not (-71.3 < building["longitude"] < -70.8):
            raise SystemExit(f"bad longitude {building['building_id']}")
    log(
        "sanity: 141 buildings, Adams intensity "
        f"{intensity} kg/sf, ACP ${adams['values']['berdo_acp_usd_annual_first_standard']}"
    )


def main():
    parser = argparse.ArgumentParser(description="Build BPS building enrichment outputs")
    parser.add_argument("--refresh", action="store_true", help="ignore cached downloads")
    args = parser.parse_args()
    if not SCHOOLS.exists():
        sys.exit(f"Missing {SCHOOLS}. Run bash scripts/fetch_data.sh from the repo root.")
    CACHE.mkdir(parents=True, exist_ok=True)
    buildings = load_buildings()
    log(f"buildings: {len(buildings)}")
    apply_berdo(buildings)
    apply_climate(buildings, args.refresh)
    apply_equity(buildings, args.refresh)
    mbta = apply_access(buildings, args.refresh)
    nfhl_note = spot_check_nfhl(buildings)
    log(nfhl_note)
    indicators = indicator_catalog(mbta)
    payload = write_outputs(buildings, indicators, mbta, nfhl_note)
    sanity_check(payload)


if __name__ == "__main__":
    main()
