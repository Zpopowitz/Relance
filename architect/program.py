"""Turn a design enrollment into an MSBA-shaped room list."""

from __future__ import annotations

import math

from architect.standards import (
    CATEGORY_ORDER,
    CATEGORY_SHARE,
    CLASSROOM_NSF,
    CLASS_SIZE,
    CTE_EXPLORATORY_NSF,
    CTE_RELATED_NSF,
    CTE_SHOPS,
    ELEMENTARY_SEATINGS,
    GRADE_ORDER,
    GROSSING_FACTOR,
    GUIDELINE_NSF,
    GYM_NSF_BASE,
    HS_CLASS_SIZE,
    HS_GENERAL_PERIODS,
    HS_PERIODS,
    HS_SCIENCE_PERIODS,
    HS_UTILIZATION,
    NSF_PER_SEAT,
    SECONDARY_SEATINGS,
    SOURCES,
    STANDARD_TEXT,
    VOCATIONAL_ACADEMIC_FACTOR,
    gsf_per_student,
    interpolate,
)

PLANNING = "Relance planning allowance for an MSBA space-summary room type; NSF is not fixed in 963 CMR 2.09."
PROPOSED = (
    "Room type recommended in the October 21, 2026 MSBA memo for Board actions on or after January 1, 2027. "
    + PLANNING
)
REG_CLASS = "Net area is the midpoint of the 963 CMR 2.09 Table 4 range."


def build_program(school: dict) -> dict:
    """school needs level, grade_counts, design_enrollment, graded_enrollment, swd_pct, sp_students."""
    level = school["level"]
    grades = school["grade_counts"]
    enrollment = int(school["design_enrollment"])
    graded = int(school["graded_enrollment"])
    swd_pct = school.get("swd_pct")
    if swd_pct is None:
        swd_pct = 0.20
        swd_note = "No school swd_pct was available; 20% is a placeholder and must be replaced."
    else:
        swd_note = school.get("swd_source") or "School swd_pct."
    swd_students = int(round(enrollment * swd_pct))
    factor = VOCATIONAL_ACADEMIC_FACTOR if level == "vocational" else 1.0

    spaces: list[dict] = []

    def add(category: str, name: str, count: int, nsf_each: int, notes: str, prefer: int = 0) -> None:
        count = int(count)
        nsf_each = int(round(nsf_each))
        if count <= 0 or nsf_each <= 0:
            return
        spaces.append(
            {
                "category": category,
                "name": name,
                "count": count,
                "nsf_each": nsf_each,
                "nsf_total": count * nsf_each,
                "notes": notes,
                "prefer_level": prefer,
            }
        )

    _core(add, level, grades, graded, factor)
    _sped(add, level, enrollment, swd_students, swd_pct, swd_note)
    _arts(add, level, enrollment)
    if level == "vocational":
        _shops(add)
    elif level == "secondary":
        add(
            "Vocations & Technology",
            "Technology / Engineering Room",
            max(1, enrollment // 400),
            1200,
            PLANNING + " Comprehensive high school, not a Chapter 74 shop.",
            0,
        )
    _pe(add, level, enrollment)
    _media(add, level, enrollment)
    if level != "elementary":
        _auditorium(add, enrollment)
    _dining(add, level, enrollment)
    _medical(add, level, enrollment)
    _admin(add, level, enrollment)
    _custodial(add, enrollment)
    _other(add, grades)

    spaces.sort(key=lambda row: (CATEGORY_ORDER.index(row["category"]), row["name"]))
    total_nsf = sum(row["nsf_total"] for row in spaces)
    gross = int(round(total_nsf * GROSSING_FACTOR))
    check = _guideline_check(level, grades, enrollment, total_nsf, gross)
    assumptions = _assumptions(level, factor, swd_note, swd_students, check)
    return {
        "spaces": spaces,
        "total_nsf": total_nsf,
        "grossing_factor": GROSSING_FACTOR,
        "gross_sf": gross,
        "standard": STANDARD_TEXT,
        "assumptions": assumptions,
        "sources": list(SOURCES) + _extra_sources(level),
        "guideline_check": check,
        "swd_students": swd_students,
        "swd_pct": round(swd_pct, 4),
    }


def _core(add, level: str, grades: dict, graded: int, factor: float) -> None:
    if level == "elementary":
        pk = grades.get("PK", 0)
        kinder = grades.get("K", 0)
        add("Other", "Pre-Kindergarten Classroom with Toilet", _rooms(pk, CLASS_SIZE["PK"]), CLASSROOM_NSF["pk"],
            REG_CLASS + " Count is PK enrollment divided by a class of 16. MSBA reviews pre-K individually; it sits in Other, not Core Academic.", 1)
        add("Core Academic", "Kindergarten Classroom with Toilet", _rooms(kinder, CLASS_SIZE["K"]), CLASSROOM_NSF["k"],
            REG_CLASS + " Count is kindergarten enrollment divided by a class of 20.", 1)
        for grade in ("1", "2", "3", "4", "5", "6"):
            count = _rooms(grades.get(grade, 0), CLASS_SIZE[grade])
            add("Core Academic", f"Grade {grade} Classroom", count, CLASSROOM_NSF["elementary"],
                REG_CLASS + f" Class size assumption is {CLASS_SIZE[grade]}.", 0)
        ste_students = sum(grades.get(g, 0) for g in ("3", "4", "5", "6"))
        ste = math.ceil(ste_students / 150) if ste_students else 0
        add("Core Academic", "STE Room (Grades 3-6)", ste, 1080, PLANNING + " One room per 150 students in grades 3-6.", 0)
        add("Core Academic", "STE Storage", math.ceil(ste / 2) if ste else 0, 200, PLANNING, 0)
        classrooms = sum(row_count for row_count in (
            _rooms(grades.get(g, 0), CLASS_SIZE[g]) for g in ("K", "1", "2", "3", "4", "5", "6")
        ))
        add("Core Academic", "Teacher Planning Area", max(1, math.ceil(classrooms / 8)) if classrooms else 0, 350, PROPOSED, 0)
        return

    # Secondary and vocational: departmental schedule, not homerooms.
    nsf = CLASSROOM_NSF["high"]
    general = _stations(graded, HS_GENERAL_PERIODS, factor)
    labs = _stations(graded, HS_SCIENCE_PERIODS, factor)
    add("Core Academic", "General Classroom", general, nsf,
        REG_CLASS + (
            f" Stations assume a {HS_PERIODS}-period day, class size {HS_CLASS_SIZE}, "
            f"{HS_UTILIZATION:.0%} utilization, and {HS_GENERAL_PERIODS} periods in a general classroom. "
            + (f"Academic stations are multiplied by {factor:.2f} because Madison Park alternates academic and CTE weeks. " if factor != 1 else "")
        ), 0)
    # Split a 7-12 school's general rooms so the plan shows the middle grades, without changing the count.
    if any(grades.get(g, 0) for g in ("7", "8")) and any(grades.get(g, 0) for g in ("9", "10", "11", "12")):
        pass  # one pool; the schedule is departmental across 7-12
    add("Core Academic", "Science Classroom / Lab", labs, 1200,
        PLANNING + " One science period per student, same utilization as general classrooms."
        + (" Academic factor applied." if factor != 1 else ""), 0)
    add("Core Academic", "Science Prep Room", math.ceil(labs / 2) if labs else 0, 200, PLANNING, 0)
    add("Core Academic", "Central Chemical Storage", 1 if labs else 0, 180, PLANNING, 0)
    seminars = max(2, graded // 250)
    add("Core Academic", "Small Group Seminar", seminars, 400, PLANNING, 0)
    add("Core Academic", "Teacher Planning", max(1, math.ceil(general / 10)) if general else 0, 300, PLANNING, 0)


def _stations(enrollment: int, periods: float, factor: float) -> int:
    if enrollment <= 0:
        return 0
    raw = enrollment * periods / (HS_CLASS_SIZE * HS_PERIODS * HS_UTILIZATION) * factor
    return max(1, math.ceil(raw - 1e-9))


def _rooms(students: int, class_size: int) -> int:
    if students <= 0:
        return 0
    return math.ceil(students / class_size)


def _sped(add, level: str, enrollment: int, swd_students: int, swd_pct: float, swd_note: str) -> None:
    room = CLASSROOM_NSF["elementary"] if level == "elementary" else CLASSROOM_NSF["high"]
    separate = max(1, int(round(swd_students * 0.20 / 8))) if swd_students else 1
    resource = max(1, int(round(swd_students * 0.50 / 20))) if swd_students else 1
    small = max(1, math.ceil(resource / 2))
    note = (
        f"{swd_note} Students with disabilities are estimated at {swd_students} "
        f"({swd_pct:.1%} of design enrollment). "
        "Room counts assume 20% of those students need a substantially separate classroom of 8 "
        "and 50% are served from resource rooms planned at 20 students per room. "
        "Both shares are Relance assumptions. DESE reviews special-education space."
    )
    add("Special Education", "Self-Contained Special Education Classroom", separate, room, note + " " + REG_CLASS, 0)
    add("Special Education", "Self-Contained Special Education Toilet", separate, 70, PLANNING, 0)
    add("Special Education", "Resource Room", resource, 500, PLANNING, 0)
    add("Special Education", "Small Group Room", small, 280, PLANNING, 0)
    add("Special Education", "Special Education Office", 1, 150, PROPOSED, 0)
    add("Special Education", "Special Education Conference Room", 1, 220, PROPOSED, 0)
    add("Special Education", "Special Education Team Chair Office", 1, 120, PROPOSED, 0)
    ot = 2 if enrollment >= 700 else 1
    add("Special Education", "OT/PT Room", ot, 450, PROPOSED, 0)
    add("Special Education", "OT/PT Storage", 1, 80, PROPOSED, 0)
    add("Special Education", "Speech & Language Room", ot, 250, PROPOSED, 0)


def _arts(add, level: str, enrollment: int) -> None:
    if level == "elementary":
        art = 2 if enrollment >= 450 else 1
        add("Art & Music", "Art Classroom", art, 1200, PLANNING, 1)
        add("Art & Music", "Art Workroom with Storage and Kiln", 1, 350, PLANNING, 1)
        add("Art & Music", "Art Storage", 1, 150, PROPOSED, 1)
        add("Art & Music", "Music Classroom", 1 if enrollment < 600 else 2, 1200, PLANNING, 0)
        add("Art & Music", "Music Practice / Ensemble", 1, 250, PLANNING, 0)
        add("Art & Music", "Music Storage", 1, 150, PROPOSED, 0)
        return
    art = 2 if enrollment >= 800 else 1
    add("Art & Music", "Art Classroom", art, 1400, PLANNING, 0)
    add("Art & Music", "Art Workroom with Storage and Kiln", 1, 400, PLANNING, 1)
    add("Art & Music", "Art Storage", 1, 200, PROPOSED, 1)
    add("Art & Music", "Band Room", 1, 1800, PLANNING, 0)
    add("Art & Music", "Chorus Room", 1, 1200, PLANNING, 0)
    add("Art & Music", "Ensemble Room", 1, 500, PLANNING, 0)
    add("Art & Music", "Music Practice Room", 4 if enrollment >= 700 else 2, 80, PLANNING, 0)
    add("Art & Music", "Music Storage", 1, 200, PLANNING, 0)


def _shops(add) -> None:
    note = (
        "Shop name is from the BPS Madison Park Chapter 74 program list. "
        "Area is a Relance planning allowance. 963 CMR 2.09 reviews vocational space case by case under M.G.L. c. 74. "
        "Source: https://www.bostonpublicschools.org/academics/career-and-technical-education/madison-park-technical-vocational-high-school"
    )
    for name, nsf in CTE_SHOPS:
        add("Vocations & Technology", f"{name} Shop", 1, nsf, note, 1)
        add("Vocations & Technology", f"{name} Related Classroom", 1, CTE_RELATED_NSF,
            REG_CLASS + " One related classroom per Chapter 74 program.", 0)
    add("Vocations & Technology", "Exploratory Lab", 1, CTE_EXPLORATORY_NSF,
        PLANNING + " Freshman exploratory rotation. BPS describes it separately from the 20 Chapter 74 programs.", 1)


def _pe(add, level: str, enrollment: int) -> None:
    add("Health & Physical Education", "Gymnasium", 1, GYM_NSF_BASE,
        "6,000 nsf is the elementary and middle gymnasium size MSBA participates in. "
        "A second station, where shown, is a capacity addition and is not guaranteed reimbursement.", 1)
    if level != "elementary" and enrollment >= 700:
        add("Health & Physical Education", "Gymnasium Teaching Station 2", 1, GYM_NSF_BASE,
            "Additional station for secondary enrollment at or above 700. Confirm against the MSBA gymnasium policy before schematic design.", 1)
    if level != "elementary":
        add("Health & Physical Education", "PE Alternatives", 1, 3000, PLANNING + " Named high-school room type; also used here for a 7-12 school.", 1)
        lockers = 800 if enrollment >= 800 else 500
        add("Health & Physical Education", "Locker Room", 2, lockers, PLANNING, 1)
        add("Health & Physical Education", "Athletic Director Office", 1, 140, PLANNING, 1)
        add("Health & Physical Education", "PE Storage", 1, 250, PLANNING, 1)
    add("Health & Physical Education", "Gym Storeroom", 1, 400 if level != "elementary" else 300, PLANNING, 1)
    add("Health & Physical Education", "Health Instructor Office", 1, 200, PLANNING, 1)


def _media(add, level: str, enrollment: int) -> None:
    # Sized to land near the 4% media share in the Oct 2026 memo's Table 1, without forcing the rest of the program.
    if level == "elementary":
        nsf = int(round(1200 + 2.7 * enrollment))
    else:
        nsf = int(round(2000 + 3.2 * enrollment))
    add("Media Center", "Media Center / Reading Room", 1, nsf,
        PLANNING + " Area is set near 4% of a typical academic program, the media share in the Oct 2026 memo Table 1.", 0)


def _auditorium(add, enrollment: int) -> None:
    seats = max(200, int(round(enrollment * 0.6)))
    nsf = max(2400, seats * 8)
    add("Auditorium & Drama", "Auditorium", 1, nsf,
        PLANNING + f" About 8 nsf per seat for {seats} seats (60% of design enrollment, at least 200). "
        "MSBA auditorium participation is limited; treat area above the guideline as a district choice.", 1)
    add("Auditorium & Drama", "Stage", 1, 1200 if enrollment >= 800 else 800, PLANNING, 1)
    add("Auditorium & Drama", "Auditorium Storage", 1, 200, PLANNING, 1)
    add("Auditorium & Drama", "Make-up / Dressing Room", 2, 150, PLANNING, 1)
    add("Auditorium & Drama", "Controls / Lighting / Projection", 1, 120, PLANNING, 1)


def _dining(add, level: str, enrollment: int) -> None:
    seatings = ELEMENTARY_SEATINGS if level == "elementary" else SECONDARY_SEATINGS
    seats = max(1, math.ceil(enrollment / seatings))
    cafe = seats * NSF_PER_SEAT
    add("Dining & Food Service", "Cafeteria / Dining", 1, cafe,
        f"{NSF_PER_SEAT} nsf per seat, {seats} seats, {seatings} seatings. "
        "Seatings are a Relance schedule assumption. 15 nsf per seat is the MSBA dining allowance.", 1)
    kitchen = 1600 + max(0, enrollment - 300)
    add("Dining & Food Service", "Kitchen", 1, kitchen,
        PLANNING + " Starts at 1,600 nsf through 300 students and adds 1 nsf per student after that.", 1)
    add("Dining & Food Service", "Servery", 1, 280 if level == "elementary" else 400, PROPOSED, 1)
    add("Dining & Food Service", "Kitchen Storage", 1, 200, PROPOSED, 1)
    add("Dining & Food Service", "Chair and Table Storage", 1, 180, PLANNING, 1)
    if level == "elementary":
        add("Dining & Food Service", "Stage", 1, 450, PLANNING + " Elementary cafetorium stage named in the space summary.", 1)
    add("Dining & Food Service", "Staff Lunch Room", 1, 240 if enrollment < 700 else 360, PLANNING, 1)
    if enrollment >= 400:
        add("Dining & Food Service", "Quiet / Small Cafe", 1, 220, PROPOSED, 1)
    add("Dining & Food Service", "Dining and Food Service Office", 1, 100, PROPOSED, 1)


def _medical(add, level: str, enrollment: int) -> None:
    add("Medical", "Nurse Office / Waiting", 1, 280 if enrollment < 800 else 400, PLANNING, 1)
    add("Medical", "Examination / Resting Room", 1, 140, PLANNING, 1)
    add("Medical", "Medical Suite Toilet", 1, 60, PLANNING, 1)
    if level == "elementary" or enrollment < 1200:
        add("Medical", "Examination / Isolation Room", 1, 100, PROPOSED, 1)
    if level != "elementary":
        add("Medical", "Interview Room", 1, 100, PLANNING, 1)


def _admin(add, level: str, enrollment: int) -> None:
    waiting = int(round(280 + 0.35 * enrollment))
    add("Administration & Guidance", "General Office / Waiting", 1, waiting, PLANNING, 1)
    add("Administration & Guidance", "Teacher Mail and Time Room", 1, 100, PLANNING, 1)
    add("Administration & Guidance", "Copy Room", 1, 80, PLANNING, 1)
    add("Administration & Guidance", "Records Room", 1, 100, PLANNING, 1)
    add("Administration & Guidance", "Principal Office", 1, 220, PLANNING, 1)
    add("Administration & Guidance", "Principal Secretary / Waiting", 1, 140, PLANNING, 1)
    ap = 1 if enrollment < 450 else 2 if enrollment < 1000 else 3
    add("Administration & Guidance", "Assistant Principal Office", ap, 150, PLANNING, 1)
    if enrollment >= 400:
        add("Administration & Guidance", "Supervisory / Spare Office", 1 if enrollment < 900 else 2, 120, PLANNING, 1)
    add("Administration & Guidance", "Conference Room", 1 if enrollment < 800 else 2, 280, PLANNING, 1)
    counselors = max(1, math.ceil(enrollment / 300))
    add("Administration & Guidance", "Guidance Office", counselors, 150, PLANNING + " One office per 300 students.", 1)
    if level != "elementary":
        add("Administration & Guidance", "Guidance Waiting", 1, 120, PLANNING, 1)
        add("Administration & Guidance", "Career Center", 1, 350, PLANNING, 1)
    add("Administration & Guidance", "Guidance Storeroom", 1, 80, PLANNING, 1)
    add("Administration & Guidance", "Teacher Work Room", 1, 450 if enrollment < 600 else 700, PLANNING, 0)
    add("Administration & Guidance", "Student Support Office", 1, 150, PROPOSED, 1)
    add("Administration & Guidance", "School Safety Office", 1, 120, PROPOSED, 1)
    add("Administration & Guidance", "Wellness Room", 1, 80, PROPOSED, 1)


def _custodial(add, enrollment: int) -> None:
    add("Custodial & Maintenance", "Custodian Office", 1, 120, PLANNING, 1)
    add("Custodial & Maintenance", "Custodian Workshop", 1, 250, PLANNING, 1)
    storage = int(round(180 + 0.15 * enrollment))
    add("Custodial & Maintenance", "Custodian Storage", 1, storage, PLANNING, 1)
    add("Custodial & Maintenance", "Recycling and Trash", 1, 120, PLANNING, 1)
    add("Custodial & Maintenance", "Receiving and General Supply", 1, 300, PLANNING, 1)
    add("Custodial & Maintenance", "Storeroom", 1, 200, PLANNING, 1)
    telecom = 1 if enrollment < 800 else 2
    add("Custodial & Maintenance", "Network / Telecom Room", telecom, 100, PLANNING, 0)


def _other(add, grades: dict) -> None:
    # Pre-K classrooms are added in _core under Other. Nothing else belongs here by default.
    return


def _guideline_check(level: str, grades: dict, enrollment: int, total_nsf: int, gross: int) -> dict:
    pk = grades.get("PK", 0)
    model_enrollment = enrollment - pk
    if level == "elementary":
        family = "elementary"
        gsf_table = "elementary"
    elif level == "vocational":
        family = "high"
        gsf_table = "high"
    else:
        # 7-12 uses the academic high-school tables. A pure middle school would use middle.
        if grades.get("9", 0) or grades.get("10", 0) or grades.get("11", 0) or grades.get("12", 0):
            family = "high"
            gsf_table = "high"
        else:
            family = "middle"
            gsf_table = "middle"
    guide = GUIDELINE_NSF[family]
    current = int(round(interpolate(guide["current"], model_enrollment)))
    proposed = int(round(interpolate(guide["proposed"], model_enrollment)))
    cap_info = gsf_per_student(gsf_table, model_enrollment)
    per = cap_info["gsf_per_student"]
    cap = None if per is None else int(per) * model_enrollment
    return {
        "model": guide["model"],
        "model_family": family,
        "model_enrollment_excluding_pk": model_enrollment,
        "pk_enrollment_excluded_from_model": pk,
        "current_guideline_nsf": current,
        "proposed_guideline_nsf": proposed,
        "program_nsf": total_nsf,
        "program_nsf_over_current": total_nsf - current,
        "program_nsf_over_proposed": total_nsf - proposed,
        "regulatory_gsf_per_student": per,
        "regulatory_gsf_cap": cap,
        "regulatory_gsf_status": cap_info["status"],
        "regulatory_bracket": cap_info["bracket"],
        "program_gsf": gross,
        "program_gsf_over_cap": None if cap is None else gross - cap,
        "category_share_reference": CATEGORY_SHARE[family],
        "vocational_note": (
            "Chapter 74 shops are outside the academic high-school benchmark. "
            "A gap above the high-school net and gross tables is expected, and 963 CMR 2.09 reviews that area case by case."
            if level == "vocational" else None
        ),
    }


def _assumptions(level: str, factor: float, swd_note: str, swd_students: int, check: dict) -> list[str]:
    notes = [
        "Gross area equals total net area times 1.50. That is the maximum grossing factor 963 CMR 2.09 allows for a new school. "
        "It is meant to cover corridors, stairs, elevators, toilets that are not listed as rooms, shafts, partitions, and exterior walls.",
        swd_note + f" The program plans spaces for about {swd_students} students with disabilities.",
        "Where the program net area is above the Oct 2026 memo benchmark, the difference is the planning allowances and any pre-K or Chapter 74 area the benchmark does not include. "
        "It is a variance for MSBA review, not a claim that the area is reimbursable.",
    ]
    if check["program_gsf_over_cap"] is not None and check["program_gsf_over_cap"] > 0:
        notes.append(
            f"Program gross area is {check['program_gsf']:,} sf. The 963 CMR {check['model_family']} table allows about "
            f"{check['regulatory_gsf_cap']:,} sf at {check['regulatory_gsf_per_student']} gsf per student "
            f"({check['regulatory_gsf_status']} bracket {check['regulatory_bracket']}, enrollment used {check['model_enrollment_excluding_pk']}). "
            "The concept does not shrink classrooms below the regulatory range to hit the cap. Schematic design has to reconcile the two limits."
        )
    elif check["regulatory_gsf_cap"] is None:
        notes.append("963 CMR marks gross square feet per student as 'To Be Determined' for this enrollment bracket.")
    else:
        notes.append(
            f"Program gross area is within the 963 CMR cap of {check['regulatory_gsf_cap']:,} sf "
            f"({check['regulatory_gsf_per_student']} gsf per student, {check['regulatory_gsf_status']})."
        )
    if level == "vocational":
        notes.append(
            "Academic teaching stations are halved because Madison Park runs alternating academic and CTE weeks "
            "(published on the school site: freshmen and sophomores in CTE half the day; juniors and seniors in CTE for the CTE week). "
            "Gym, dining, and administration stay sized for the full design enrollment."
        )
        notes.append(check["vocational_note"])
    if level == "secondary":
        notes.append(
            "A 7-12 school is checked against the academic high-school benchmark and the high-school gross-area table, "
            "because it is one building with one gym and one kitchen. Grade 7-8 rooms use the same 900 nsf classroom, which is inside both the middle and high-school ranges."
        )
    if factor == 1 and level == "elementary":
        notes.append(
            "The memo's elementary benchmark is a K-5 model. It is applied to K-6 enrollment, excluding pre-K, "
            "because 963 CMR treats grades 1-6 as one classroom type. Pre-K rooms are extra and are called out in Other."
        )
    return notes


def _extra_sources(level: str) -> list[str]:
    if level == "vocational":
        return [
            "https://www.bostonpublicschools.org/academics/career-and-technical-education/madison-park-technical-vocational-high-school",
            "https://madisonpark.bostonpublicschools.org/career-programs/",
        ]
    return []


def category_totals(spaces: list[dict]) -> list[dict]:
    totals = []
    for category in CATEGORY_ORDER:
        rows = [row for row in spaces if row["category"] == category]
        if not rows:
            continue
        totals.append(
            {
                "category": category,
                "rooms": sum(row["count"] for row in rows),
                "nsf": sum(row["nsf_total"] for row in rows),
            }
        )
    return totals
