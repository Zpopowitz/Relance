"""Published limits and planning allowances for Relance building programs.

Classroom net areas and the grossing-factor cap come from 963 CMR 2.09
(copy in the data folder: rules/PUBLIC_963_cmr_2_msba_regulations.pdf).
The 6,000 nsf gymnasium figure is the MSBA elementary/middle participation
size. Support-room areas that the regulation does not quantify are Relance
planning allowances for room types named in the MSBA space summary, and
every one of those rooms is tagged that way in the program notes.

The October 21, 2026 MSBA memorandum (recommended to apply to Board
actions on or after January 1, 2027) is used as a check on total net area,
not as a room-by-room NSF table. That spreadsheet is not in the data folder.
"""

from __future__ import annotations

# 963 CMR 2.09 Table 4. Values are the regulatory min and max.
# Programs use the midpoint, which sits inside the allowed range.
CLASSROOM_NSF = {
    "pk": 1200,  # range 1,100–1,300, includes self-contained toilet
    "k": 1200,  # range 1,100–1,300, includes self-contained toilet
    "elementary": 950,  # grades 1–6, range 900–1,000
    "middle": 900,  # range 850–950
    # 900 is inside the high-school range 825–950 and matches the middle midpoint,
    # so a 7–12 school can stack one classroom module.
    "high": 900,
}

# 963 CMR 2.09: the Authority shall not approve a new-school grossing factor above 1.50.
GROSSING_FACTOR = 1.50

# MSBA dining programs size seating at 15 nsf per seat. Seatings are a Relance assumption.
NSF_PER_SEAT = 15
ELEMENTARY_SEATINGS = 3
SECONDARY_SEATINGS = 2

# Elementary/middle gymnasium MSBA will participate in, before any extra teaching station.
GYM_NSF_BASE = 6000

# Class size is a Relance loading assumption. MSBA sizes the room, not the roster.
CLASS_SIZE = {
    "PK": 16,
    "K": 20,
    "1": 22,
    "2": 22,
    "3": 22,
    "4": 25,
    "5": 25,
    "6": 25,
    "7": 25,
    "8": 25,
}

# High-school schedule used to turn enrollment into teaching stations.
HS_PERIODS = 7
HS_CLASS_SIZE = 24
HS_UTILIZATION = 0.85
# Periods a student spends in a general classroom (not science, art, music, or PE).
HS_GENERAL_PERIODS = 5
HS_SCIENCE_PERIODS = 1

# Vocational week: Madison Park publishes an alternating academic week and CTE week,
# so academic stations are planned at half of a comprehensive schedule.
VOCATIONAL_ACADEMIC_FACTOR = 0.50

# Oct 21, 2026 memo, Tables 3–5. Current = guidelines in force when the memo was written.
# Proposed = staff recommendation for Board actions on or after January 1, 2027.
# Points are (enrollment, total net sf) for the model grade span, which does not
# include a pre-kindergarten program (pre-K is reviewed separately).
GUIDELINE_NSF = {
    "elementary": {
        "current": [(300, 38165), (600, 62755), (900, 84850)],
        "proposed": [(300, 44845), (600, 70580), (900, 96155)],
        "model": "Grades K–5 model in the memo; applied here to K–6 because 963 CMR groups grades 1–6 as one elementary classroom.",
    },
    "middle": {
        "current": [(600, 71535), (900, 98475), (1200, 123625)],
        "proposed": [(600, 78915), (900, 107565), (1200, 133875)],
        "model": "Grades 6–8.",
    },
    "high": {
        "current": [(900, 120803), (1200, 150365), (1500, 177738)],
        "proposed": [(900, 127923), (1200, 158095), (1500, 186878)],
        "model": "Grades 9–12 academic high school. Not a Chapter 74 vocational template.",
    },
}

# Category share of proposed area in recent Core Program projects.
# Oct 21, 2026 memo, Table 1. Used only as a comparison, not to force room sizes.
CATEGORY_SHARE = {
    "elementary": {
        "Core Academic": 0.45,
        "Special Education": 0.15,
        "Art & Music": 0.05,
        "Health & Physical Education": 0.10,
        "Media Center": 0.04,
        "Dining & Food Service": 0.11,
        "Medical": 0.01,
        "Administration & Guidance": 0.04,
        "Custodial & Maintenance": 0.03,
        "Other": 0.02,
    },
    "middle": {
        "Core Academic": 0.43,
        "Special Education": 0.12,
        "Art & Music": 0.05,
        "Vocations & Technology": 0.04,
        "Health & Physical Education": 0.10,
        "Media Center": 0.05,
        "Dining & Food Service": 0.10,
        "Medical": 0.01,
        "Administration & Guidance": 0.03,
        "Custodial & Maintenance": 0.02,
        "Other": 0.05,
    },
    "high": {
        "Core Academic": 0.35,
        "Special Education": 0.08,
        "Art & Music": 0.05,
        "Vocations & Technology": 0.12,
        "Health & Physical Education": 0.16,
        "Media Center": 0.04,
        "Auditorium & Drama": 0.06,
        "Dining & Food Service": 0.06,
        "Medical": 0.01,
        "Administration & Guidance": 0.04,
        "Custodial & Maintenance": 0.01,
        "Other": 0.02,
    },
}

CATEGORY_ORDER = [
    "Core Academic",
    "Special Education",
    "Art & Music",
    "Vocations & Technology",
    "Health & Physical Education",
    "Media Center",
    "Auditorium & Drama",
    "Dining & Food Service",
    "Medical",
    "Administration & Guidance",
    "Custodial & Maintenance",
    "Other",
]

# 963 CMR 2.09 Tables 1–3. (low inclusive, high inclusive, gross sf per student).
# High-school rows from 860–959 were not recovered as discrete numbers from the
# regulation text extraction; those five brackets are linear interpolations and
# are flagged at lookup time. "None" means the regulation says "To Be Determined".
ELEMENTARY_GSF = [
    (0, 299, 180),
    (300, 309, 180),
    (310, 319, 179),
    (320, 329, 178),
    (330, 339, 177),
    (340, 349, 175),
    (350, 359, 174),
    (360, 369, 173),
    (370, 379, 172),
    (380, 389, 171),
    (390, 399, 170),
    (400, 409, 168),
    (410, 419, 167),
    (420, 429, 166),
    (430, 439, 165),
    (440, 449, 164),
    (450, 459, 163),
    (460, 469, 161),
    (470, 479, 160),
    (480, 489, 159),
    (490, 499, 158),
    (500, 509, 157),
    (510, 519, 156),
    (520, 529, 154),
    (530, 539, 153),
    (540, 549, 152),
    (550, 559, 151),
    (560, 569, 150),
    (570, 579, 149),
    (580, 589, 147),
    (590, 599, 146),
    (600, 100000, 145),
]
MIDDLE_GSF = [
    (0, 399, 190),
    (400, 409, 190),
    (410, 419, 189),
    (420, 429, 188),
    (430, 439, 187),
    (440, 449, 187),
    (450, 459, 186),
    (460, 469, 185),
    (470, 479, 184),
    (480, 489, 183),
    (490, 499, 182),
    (500, 509, 181),
    (510, 519, 181),
    (520, 529, 180),
    (530, 539, 179),
    (540, 549, 178),
    (550, 559, 177),
    (560, 569, 176),
    (570, 579, 175),
    (580, 589, 175),
    (590, 599, 174),
    (600, 609, 173),
    (610, 619, 172),
    (620, 629, 171),
    (630, 639, 170),
    (640, 649, 169),
    (650, 659, 169),
    (660, 669, 168),
    (670, 679, 167),
    (680, 689, 166),
    (690, 699, 165),
    (700, 709, 164),
    (710, 719, 163),
    (720, 729, 163),
    (730, 739, 162),
    (740, 749, 161),
    (750, 100000, 160),
]
# Third element is "published" or "interpolated".
HIGH_GSF = [
    (0, 599, None, "tbd"),
    (600, 619, 228, "published"),
    (620, 639, 227, "published"),
    (640, 659, 224, "published"),
    (660, 679, 220, "published"),
    (680, 699, 218, "published"),
    (700, 719, 216, "published"),
    (720, 739, 214, "published"),
    (740, 759, 213, "published"),
    (760, 779, 211, "published"),
    (780, 799, 209, "published"),
    (800, 819, 207, "published"),
    (820, 839, 206, "published"),
    (840, 859, 205, "published"),
    (860, 879, 204, "interpolated"),
    (880, 899, 203, "interpolated"),
    (900, 919, 202, "interpolated"),
    (920, 939, 201, "interpolated"),
    (940, 959, 200, "interpolated"),
    (960, 979, 198, "published"),
    (980, 999, 197, "published"),
    (1000, 1019, 197, "published"),
    (1020, 1039, 197, "published"),
    (1040, 1059, 196, "published"),
    (1060, 1079, 196, "published"),
    (1080, 1099, 194, "published"),
    (1100, 1119, 193, "published"),
    (1120, 1139, 192, "published"),
    (1140, 1159, 191, "published"),
    (1160, 1179, 190, "published"),
    (1180, 1199, 189, "published"),
    (1200, 1219, 188, "published"),
    (1220, 1239, 188, "published"),
    (1240, 1259, 187, "published"),
    (1260, 1279, 186, "published"),
    (1280, 1299, 185, "published"),
    (1300, 1319, 184, "published"),
    (1320, 1339, 183, "published"),
    (1340, 1359, 183, "published"),
    (1360, 1379, 182, "published"),
    (1380, 1399, 181, "published"),
    (1400, 1419, 181, "published"),
    (1420, 1439, 181, "published"),
    (1440, 1459, 180, "published"),
    (1460, 1479, 179, "published"),
    (1480, 1499, 178, "published"),
    (1500, 1519, 178, "published"),
    (1520, 1539, 179, "published"),
    (1540, 1559, 178, "published"),
    (1560, 1579, 177, "published"),
    (1580, 1599, 176, "published"),
    (1600, 1619, 176, "published"),
    (1620, 1639, 175, "published"),
    (1640, 1659, 175, "published"),
    (1660, 1679, 175, "published"),
    (1680, 1699, 174, "published"),
    (1700, 1719, 173, "published"),
    (1720, 1739, 173, "published"),
    (1740, 1759, 172, "published"),
    (1760, 1779, 172, "published"),
    (1780, 1799, 172, "published"),
    (1800, 1819, 173, "published"),
    (1820, 1839, 173, "published"),
    (1840, 1859, 172, "published"),
    (1860, 1879, 172, "published"),
    (1880, 1899, 171, "published"),
    (1900, 1919, 171, "published"),
    (1920, 1939, 170, "published"),
    (1940, 1959, 170, "published"),
    (1960, 1979, 170, "published"),
    (1980, 1999, 169, "published"),
    (2000, 100000, None, "tbd"),
]

# Chapter 74 shops at Madison Park, named as published by BPS.
# NSF is a Relance planning allowance. 963 CMR 2.09 says vocational space is
# reviewed case by case under M.G.L. c. 74, so these are not regulatory maximums.
# Exploratory is the freshman rotation, not one of the 20 Chapter 74 programs.
CTE_SHOPS = [
    ("Automotive Technology", 3200),
    ("Automotive Collision Repair & Refinishing", 3200),
    ("Carpentry", 2200),
    ("Cosmetology", 1300),
    ("Culinary Arts", 2400),
    ("Dental Assisting", 1400),
    ("Electricity", 2200),
    ("Facilities Management", 1800),
    ("Design and Visual Communications", 1300),
    ("Graphic Communications", 1300),
    ("Health Assisting", 1400),
    ("HVAC", 2200),
    ("Hospitality Management", 1600),
    ("Information Support & Networking", 1300),
    ("Marketing", 1200),
    ("Medical Assisting", 1400),
    ("Metal Fabrication", 3200),
    ("Plumbing", 2200),
    ("Programming & Web Development", 1200),
    ("Radio & Television Broadcasting", 1600),
]
CTE_EXPLORATORY_NSF = 2400
CTE_RELATED_NSF = 850  # inside the high-school general-classroom range

GRADE_ORDER = ["PK", "K", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"]
GRADE_KEYS = {
    "PK": "pk_cnt",
    "K": "k_cnt",
    "1": "g1_cnt",
    "2": "g2_cnt",
    "3": "g3_cnt",
    "4": "g4_cnt",
    "5": "g5_cnt",
    "6": "g6_cnt",
    "7": "g7_cnt",
    "8": "g8_cnt",
    "9": "g9_cnt",
    "10": "g10_cnt",
    "11": "g11_cnt",
    "12": "g12_cnt",
}
BANDS = {
    "PK_5": ["PK", "K", "1", "2", "3", "4", "5"],
    "G6_8": ["6", "7", "8"],
    "G9_12": ["9", "10", "11", "12"],
}

SELECTION_RULE = (
    "A Boston Public Schools row in PUBLIC_capital_plan_fy27.csv is included when the project "
    "is new construction, a replacement, or a major renovation or redesign of a school. "
    "The test is: sub_category is 'MSBA Core' (Core Program means major renovation, addition/renovation, "
    "or new construction; MSBA SOGR is the Accelerated Repair Program and is excluded), or the "
    "project description states construction of a new school, demolish and rebuild, a major renovation, "
    "or a major redesign, or the project renovates a whole school for a new educational use "
    "(Brighton High for enrollment growth, the South Boston Education Complex, and the Frederick building for the Winthrop and Clap merger). "
    "Excluded on purpose: Accelerated Repair and capital-maintenance projects, "
    "districtwide programs, envelope or system upgrades that do not redesign the school "
    "(including Mel King, the Mather envelope, and bathroom packages), Mattahunt site and life-safety work, "
    "and White Stadium "
    "(an athletic grandstand, not a school educational program). "
    "project_id is the capital plan project_number so this file joins to the rest of Relance."
)

STANDARD_TEXT = (
    "Classroom areas are the midpoints of 963 CMR 2.09 Table 4 "
    "(pre-K and kindergarten 1,200 nsf inside 1,100–1,300, including toilet; "
    "grades 1–6 classrooms 950 nsf inside 900–1,000; middle-school classrooms 900 nsf inside 850–950; "
    "high-school classrooms 900 nsf inside 825–950). "
    "Grossing factor is 1.50, the maximum 963 CMR 2.09 allows for a new school. "
    "The elementary/middle gymnasium is 6,000 nsf, the MSBA participation size. "
    "Cafeteria seating is 15 nsf per seat. "
    "Other room NSF values are Relance planning allowances for room types named in the MSBA space summary "
    "(current types, plus room types the October 21, 2026 MSBA memo recommends adding for Board actions "
    "on or after January 1, 2027). The MSBA space-summary spreadsheet itself is not in the data folder. "
    "Totals are checked against that memo's current and proposed net-area benchmarks and against the "
    "963 CMR gross-square-feet-per-student tables."
)

SOURCES = [
    "data/schools/PUBLIC_capital_plan_fy27.csv",
    "data/schools/rules/DERIVED_msba_process_notes.md",
    "data/schools/rules/PUBLIC_963_cmr_2_msba_regulations.pdf",
    "data/schools/DERIVED_school_buildings.csv",
    "data/schools/DERIVED_msba_project_list.csv",
    "data/schools/PUBLIC_enrollment_history.csv",
    "data/schools/PUBLIC_schools_directory.csv",
    "data/schools/SIMULATED_enrollment_projection.csv",
    "data/schools/SIMULATED_building_attributes.csv",
    "data/schools/SIMULATED_district_context.json",
    "https://www.law.cornell.edu/regulations/massachusetts/963-CMR-2-09",
    "https://www.massschoolbuildings.org/sites/default/files/edit-contentfiles/About_Us/Board_Meetings/2026_Board/10.28.2026/FY27_MSBA_Space_Summary_Guidelines_Adjustments_Memo_October_2026.pdf",
    "https://www.massschoolbuildings.org/sites/default/files/edit-contentfiles/About_Us/Board_Meetings/2016_Board/11_9_16/Space_Summary_Guidelines_for_Auditoriums_and_Gymnasiums.pdf",
]


def interpolate(points: list[tuple[int, int]], enrollment: float) -> float:
    """Piecewise-linear interpolation, extrapolated on the end slopes."""
    if enrollment <= points[0][0]:
        x0, y0 = points[0]
        x1, y1 = points[1]
        return y0 + (enrollment - x0) * (y1 - y0) / (x1 - x0)
    if enrollment >= points[-1][0]:
        x0, y0 = points[-2]
        x1, y1 = points[-1]
        return y1 + (enrollment - x1) * (y1 - y0) / (x1 - x0)
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= enrollment <= x1:
            return y0 + (enrollment - x0) * (y1 - y0) / (x1 - x0)
    return float(points[-1][1])


def gsf_per_student(table_name: str, enrollment: int) -> dict:
    """Look up 963 CMR gross sf per student. Returns value, status, and the bracket."""
    if table_name == "elementary":
        rows = [(lo, hi, val, "published") for lo, hi, val in ELEMENTARY_GSF]
    elif table_name == "middle":
        rows = [(lo, hi, val, "published") for lo, hi, val in MIDDLE_GSF]
    elif table_name == "high":
        rows = HIGH_GSF
    else:
        raise KeyError(table_name)
    for lo, hi, val, status in rows:
        if lo <= enrollment <= hi:
            return {
                "gsf_per_student": val,
                "status": status,
                "bracket": f"{lo}-{hi}" if hi < 100000 else f"{lo} and greater",
                "table": table_name,
            }
    return {"gsf_per_student": None, "status": "tbd", "bracket": "unmatched", "table": table_name}
