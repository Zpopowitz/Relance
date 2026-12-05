"""Design enrollment from real grade history, with the simulated projection where a school is still open."""

from __future__ import annotations

import csv
import math
from pathlib import Path

from architect.standards import BANDS, GRADE_KEYS, GRADE_ORDER

DESIGN_YEAR = 2032


def _read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _int(value: str | None) -> int:
    if value is None or str(value).strip() == "":
        return 0
    return int(float(value))


def _grades_from_row(row: dict) -> dict[str, int]:
    return {grade: _int(row[GRADE_KEYS[grade]]) for grade in GRADE_ORDER}


class EnrollmentBook:
    def __init__(self, data: Path):
        history: dict[tuple[str, int], dict] = {}
        for row in _read_csv(data / "PUBLIC_enrollment_history.csv"):
            history[(row["org_code"], int(row["sy"]))] = row
        self.history = history
        projection: dict[tuple[str, str, int], dict] = {}
        for row in _read_csv(data / "SIMULATED_enrollment_projection.csv"):
            projection[(row["DESE_SCHOOL_CODE"], row["GRADE_BAND"], int(row["SCHOOL_YEAR"]))] = row
        self.projection = projection
        self.buildings = _read_csv(data / "DERIVED_school_buildings.csv")
        self.district_row = history.get(("00350000", 2026))

    def latest(self, org: str) -> tuple[int, dict] | None:
        years = sorted(year for code, year in self.history if code == org)
        if not years:
            return None
        return years[-1], self.history[(org, years[-1])]

    def row(self, org: str, year: int) -> dict | None:
        return self.history.get((org, year))


def _largest_remainder(weights: dict[str, float], target: int) -> dict[str, int]:
    if target <= 0 or not weights or sum(weights.values()) <= 0:
        return {key: 0 for key in weights}
    total = sum(weights.values())
    raw = {key: weights[key] / total * target for key in weights}
    floors = {key: math.floor(raw[key]) for key in weights}
    left = target - sum(floors.values())
    ranked = sorted(weights, key=lambda key: (raw[key] - floors[key], key), reverse=True)
    for key in ranked:
        if left <= 0:
            break
        floors[key] += 1
        left -= 1
    return floors


def _scale_band(actual: dict[str, int], grades: list[str], projected: int) -> dict[str, int]:
    weights = {grade: float(actual.get(grade, 0)) for grade in grades}
    if sum(weights.values()) <= 0:
        return {grade: 0 for grade in grades}
    return _largest_remainder(weights, projected)


def design_for(project: dict, book: EnrollmentBook) -> dict:
    mode = project["mode"]
    if mode == "projection_2032":
        result = _from_projection(project, book)
    elif mode == "historical_pk6":
        result = _historical_pk6(project, book)
    elif mode == "roxbury_median":
        result = _roxbury_median(book)
    elif mode == "west_roxbury_7_12":
        result = _west_roxbury(book)
    elif mode == "sum_orgs_2032":
        result = _sum_orgs(project, book)
    else:
        raise SystemExit(f"Unknown enrollment mode {mode}")
    result["design_enrollment"] = int(result["design_enrollment"])
    result["grades_label"] = _grades_label(result["grade_counts"])
    return result


def _from_projection(project: dict, book: EnrollmentBook) -> dict:
    org = project["org_codes"][0]
    latest = book.latest(org)
    if latest is None:
        raise SystemExit(f"No enrollment history for {org}")
    year, row = latest
    actual = _grades_from_row(row)
    sp = _int(row.get("sp_cnt"))
    graded_total = sum(actual.values())
    # If sp_cnt was not broken out, the gap between total and graded counts is the same population.
    if sp == 0 and _int(row["total_cnt"]) > graded_total:
        sp = _int(row["total_cnt"]) - graded_total
    swd = float(row["swd_pct"]) if (row.get("swd_pct") or "").strip() else None

    design_grades = {grade: 0 for grade in GRADE_ORDER}
    band_notes = []
    simulated = False
    for band, grades in BANDS.items():
        proj = book.projection.get((org, band, DESIGN_YEAR))
        actual_band = sum(actual[g] for g in grades)
        if proj is None:
            # Keep the latest actual grades in this band when the file has no projection for it.
            if actual_band:
                for grade in grades:
                    design_grades[grade] = actual[grade]
                band_notes.append(
                    f"{band}: no simulated {DESIGN_YEAR} row; kept SY{year} count of {actual_band}."
                )
            continue
        projected = int(round(float(proj["PROJECTED_ENROLLMENT"])))
        simulated = True
        if actual_band == 0:
            band_notes.append(
                f"{band}: simulated SY{DESIGN_YEAR} projection is {projected}, but SY{year} has no students "
                f"in those grades, so the band was not added. {proj['METHOD']}"
            )
            continue
        scaled = _scale_band(actual, grades, projected)
        for grade, count in scaled.items():
            design_grades[grade] = count
        band_notes.append(
            f"{band}: SY{year} actual {actual_band} scaled to the simulated SY{DESIGN_YEAR} projection "
            f"of {projected} ({proj['METHOD']}). Actual field on that row is {proj['ACTUAL_SY2026']}."
        )

    graded = sum(design_grades.values())
    assumptions = [
        f"Latest actual enrollment is SY{year} total {_int(row['total_cnt'])} "
        f"({row['org_name']}, DESE {org}) from PUBLIC_enrollment_history.csv.",
        *band_notes,
    ]
    if sp:
        assumptions.append(
            f"{sp} students in sp_cnt are not in the simulated grade-band projection "
            f"(the projection's SY2026 actual matches the graded count). They are added, unscaled, "
            f"from the real SY{year} file, and they are not given general classrooms."
        )
    if simulated:
        assumptions.append(
            f"Design enrollment is the simulated SY{DESIGN_YEAR} projection, inside the planning horizon "
            f"named in SIMULATED_district_context.json (FY2028-FY2032). It is not an MSBA-certified enrollment."
        )
    return {
        "grade_counts": design_grades,
        "graded_enrollment": graded,
        "sp_students": sp,
        "design_enrollment": graded + sp,
        "actual_year": year,
        "actual_total": _int(row["total_cnt"]),
        "actual_grades": actual,
        "swd_pct": swd,
        "swd_source": f"PUBLIC_enrollment_history.csv swd_pct for DESE {org} in SY{year}",
        "simulated": simulated,
        "assumptions": assumptions,
    }


def _sum_orgs(project: dict, book: EnrollmentBook) -> dict:
    """Add the design enrollments of every org that will occupy the renovated building."""
    parts = []
    for org in project["org_codes"]:
        single = dict(project)
        single["org_codes"] = [org]
        parts.append(_from_projection(single, book))
    grades = {grade: 0 for grade in GRADE_ORDER}
    sp = 0
    actual = 0
    weighted = 0.0
    weight = 0
    simulated = False
    assumptions = [
        "Design enrollment adds the schools that will share this building. Each school's own note is below."
    ]
    for part in parts:
        for grade, count in part["grade_counts"].items():
            grades[grade] += count
        sp += part["sp_students"]
        actual += part["actual_total"]
        simulated = simulated or part["simulated"]
        if part["swd_pct"] is not None and part["actual_total"]:
            weighted += part["swd_pct"] * part["actual_total"]
            weight += part["actual_total"]
        assumptions.extend(part["assumptions"])
    graded = sum(grades.values())
    return {
        "grade_counts": grades,
        "graded_enrollment": graded,
        "sp_students": sp,
        "design_enrollment": graded + sp,
        "actual_year": 2026,
        "actual_total": actual,
        "actual_grades": grades,
        "swd_pct": (weighted / weight) if weight else None,
        "swd_source": "Enrollment-weighted mean of the schools' own swd_pct values",
        "simulated": simulated,
        "assumptions": assumptions,
    }


def _historical_pk6(project: dict, book: EnrollmentBook) -> dict:
    org = project["org_codes"][0]
    row = book.row(org, 2022)
    if row is None:
        raise SystemExit(f"SY2022 enrollment missing for {org}")
    actual = _grades_from_row(row)
    keep = ["PK", "K", "1", "2", "3", "4", "5", "6"]
    grades = {grade: (actual[grade] if grade in keep else 0) for grade in GRADE_ORDER}
    dropped = sum(actual[g] for g in ("7", "8"))
    swd = float(row["swd_pct"]) if (row.get("swd_pct") or "").strip() else None
    total = sum(grades.values())
    return {
        "grade_counts": grades,
        "graded_enrollment": total,
        "sp_students": 0,
        "design_enrollment": total,
        "actual_year": 2022,
        "actual_total": _int(row["total_cnt"]),
        "actual_grades": actual,
        "swd_pct": swd,
        "swd_source": f"PUBLIC_enrollment_history.csv swd_pct for DESE {org} in SY2022",
        "simulated": False,
        "assumptions": [
            f"Jackson-Mann (DESE {org}) SY2022 total is {_int(row['total_cnt'])}. "
            f"Grades 7-8 ({dropped} students) are outside the preK-6 project and are not in the program.",
            f"Design enrollment is the real SY2022 PK-6 count of {total}. No simulated projection exists for this org. "
            "The capital plan does not publish a design enrollment. This number is historical, and Allston housing growth since the closure is not in it.",
            "BuildBPS 2015 enrollment for the K-8 was higher. It is context on the building record, not the design enrollment.",
        ],
    }


def _roxbury_orgs(book: EnrollmentBook) -> list[dict]:
    """Roxbury schools that actually run an elementary grade span in SY2026."""
    seen = set()
    found = []
    by_code = {}
    for building in book.buildings:
        if building["NEIGHBORHOOD"] != "Roxbury":
            continue
        if building["TYPOLOGY"] not in {"Elementary School", "K-8"}:
            continue
        code = building["DESE_SCHOOL_CODE"]
        if not code or code in seen:
            continue
        latest = book.latest(code)
        if latest is None or latest[0] != 2026:
            continue
        grades = _grades_from_row(latest[1])
        # Drop early-childhood-only programs. A preK-6 prototype needs an elementary grade.
        if max((grades[g] for g in ("3", "4", "5", "6")), default=0) <= 0:
            continue
        if grades["9"] or grades["10"] or grades["11"] or grades["12"]:
            continue
        seen.add(code)
        by_code[code] = {
            "org": code,
            "name": latest[1]["org_name"],
            "total": _int(latest[1]["total_cnt"]),
            "grades": grades,
            "swd_pct": float(latest[1]["swd_pct"]) if (latest[1].get("swd_pct") or "").strip() else None,
            "building_id": building["BUILDING_ID"],
        }
        found.append(by_code[code])
    found.sort(key=lambda item: (item["total"], item["org"]))
    return found


def _roxbury_median(book: EnrollmentBook) -> dict:
    schools = _roxbury_orgs(book)
    if not schools:
        raise SystemExit("No Roxbury elementary schools found for the prototype enrollment.")
    span = ["PK", "K", "1", "2", "3", "4", "5", "6"]
    for school in schools:
        school["pk6"] = sum(school["grades"][grade] for grade in span)
    totals = [school["pk6"] for school in schools]
    mid = len(totals) // 2
    if len(totals) % 2:
        design = totals[mid]
    else:
        design = int(round((totals[mid - 1] + totals[mid]) / 2))
    # Grade mix is the average PK-6 share. Grades 7-8 in a K-8 are outside this preK-6 project.
    shares = {grade: 0.0 for grade in span}
    swd_values = []
    for school in schools:
        base = school["pk6"] or 1
        for grade in span:
            shares[grade] += school["grades"][grade] / base
        if school["swd_pct"] is not None:
            swd_values.append(school["swd_pct"])
    for grade in shares:
        shares[grade] /= len(schools)
    scaled = _largest_remainder(shares, design)
    grades = {grade: scaled.get(grade, 0) for grade in GRADE_ORDER}
    listing = ", ".join(f"{school['name']} PK-6 {school['pk6']}" for school in schools)
    swd = sum(swd_values) / len(swd_values) if swd_values else None
    return {
        "grade_counts": grades,
        "graded_enrollment": sum(grades.values()),
        "sp_students": 0,
        "design_enrollment": design,
        "actual_year": 2026,
        "actual_total": design,
        "actual_grades": grades,
        "swd_pct": swd,
        "swd_source": "Unweighted mean of SY2026 swd_pct for the Roxbury schools in the median set",
        "simulated": False,
        "assumptions": [
            f"No site and no enrollment are published for this project. Design enrollment {design} is the median "
            f"of SY2026 PK-6 enrollment (grades 7 and 8 left out) for Roxbury elementary and K-8 schools "
            f"with at least one student in grades 3-6: {listing}.",
            "The grade-by-grade mix is the average PK-6 share of those same schools, scaled to the median. "
            "This is a prototype so a plan can be drawn. It is not a neighborhood forecast and it is not simulated.",
            "High schools, the Carter School, and early-childhood programs that stop before grade 3 are not in the median.",
        ],
    }


def _west_roxbury(book: EnrollmentBook) -> dict:
    wanted = {}
    for building in book.buildings:
        if building["NEIGHBORHOOD"] != "West Roxbury":
            continue
        code = building["DESE_SCHOOL_CODE"]
        if not code or code in wanted:
            continue
        latest = book.latest(code)
        if latest is None or latest[0] != 2026:
            continue
        grades = _grades_from_row(latest[1])
        if grades["7"] + grades["8"] <= 0:
            continue
        if grades["9"] or grades["10"] or grades["11"] or grades["12"]:
            continue
        wanted[code] = {
            "name": latest[1]["org_name"],
            "g7": grades["7"],
            "g8": grades["8"],
        }
    g7 = sum(item["g7"] for item in wanted.values())
    g8 = sum(item["g8"] for item in wanted.values())
    middle = g7 + g8
    district = book.district_row
    if district is None:
        raise SystemExit("Boston district SY2026 enrollment row is missing.")
    d_middle = _int(district["g7_cnt"]) + _int(district["g8_cnt"])
    d_high = sum(_int(district[f"g{n}_cnt"]) for n in (9, 10, 11, 12))
    if d_middle <= 0:
        raise SystemExit("District grades 7-8 enrollment is zero.")
    ratio = d_high / d_middle
    high_total = int(round(middle * ratio))
    high_shares = {str(n): float(_int(district[f"g{n}_cnt"])) for n in (9, 10, 11, 12)}
    high_counts = _largest_remainder(high_shares, high_total)
    grades = {grade: 0 for grade in GRADE_ORDER}
    grades["7"] = g7
    grades["8"] = g8
    for grade, count in high_counts.items():
        grades[grade] = count
    listing = ", ".join(
        f"{item['name']} grade 7 {item['g7']} and grade 8 {item['g8']}" for item in wanted.values()
    )
    swd = float(district["swd_pct"]) if (district.get("swd_pct") or "").strip() else None
    return {
        "grade_counts": grades,
        "graded_enrollment": sum(grades.values()),
        "sp_students": 0,
        "design_enrollment": sum(grades.values()),
        "actual_year": 2026,
        "actual_total": middle,
        "actual_grades": {"7": g7, "8": g8},
        "swd_pct": swd,
        "swd_source": "Boston district SY2026 swd_pct from PUBLIC_enrollment_history.csv (no single school org)",
        "simulated": False,
        "assumptions": [
            f"Grades 7-8 design count is {middle} ({listing}). Each DESE org is counted once.",
            f"Grades 9-12 design count is {high_total}, equal to {middle} times the SY2026 district ratio "
            f"of grades 9-12 ({d_high}) to grades 7-8 ({d_middle}), which is {ratio:.3f}. "
            "The grade 9-12 split follows the district grade mix. This ratio is an assumption, not the simulated projection file.",
            "Closed-school enrollment from 2015 (Urban Science Academy and West Roxbury Academy) is not used. "
            "Those programs were no longer operating, and the project describes a new comprehensive 7-12 school.",
            "Using every West Roxbury grade 7-8 student assumes they would attend this school. Some will not. "
            "Replace this number with the enrollment MSBA and the district agree on.",
        ],
    }


def _grades_label(counts: dict[str, int]) -> str:
    present = [grade for grade in GRADE_ORDER if counts.get(grade, 0) > 0]
    if not present:
        return ""
    indexes = [GRADE_ORDER.index(grade) for grade in present]
    if indexes == list(range(indexes[0], indexes[-1] + 1)):
        if present[0] == present[-1]:
            return present[0]
        return f"{present[0]}-{present[-1]}"
    return ", ".join(present)
