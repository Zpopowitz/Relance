"""Pure calculations for BPS building enrichment.

No downloads and no file paths. enrichment/run.py loads sources and calls these.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal, ROUND_HALF_UP

# BERDO 2.0 ordinance Table 1, Education row, kgCO2e per square foot per year.
# City of Boston Code, Ordinances, Chapter VII, Section 7-2.2, as amended
# (docket 0775, text dated December 2023).
EDUCATION_STANDARDS_KG_PER_SF = {
    "2025_2029": Decimal("3.9"),
    "2030_2034": Decimal("2.4"),
    "2035_2039": Decimal("1.8"),
    "2040_2044": Decimal("1.2"),
    "2045_2049": Decimal("0.6"),
    "2050_on": Decimal("0"),
}

# Initial alternative compliance payment, same ordinance, section 7-2.2(m).
ACP_USD_PER_MT = Decimal("234")

# Gap (kgCO2e/sf) that maps to a full risk score. About one extra standard's
# worth of emissions above the 2025 Education limit of 3.9.
BERDO_GAP_CAP_KG_PER_SF = Decimal("4.0")

STREET_SUFFIX = {
    "street": "st",
    "st": "st",
    "avenue": "ave",
    "ave": "ave",
    "boulevard": "blvd",
    "blvd": "blvd",
    "road": "rd",
    "rd": "rd",
    "drive": "dr",
    "dr": "dr",
    "parkway": "pkwy",
    "pkwy": "pkwy",
    "place": "pl",
    "pl": "pl",
    "terrace": "ter",
    "ter": "ter",
    "court": "ct",
    "ct": "ct",
    "lane": "ln",
    "ln": "ln",
    "highway": "hwy",
    "hwy": "hwy",
    "square": "sq",
    "sq": "sq",
    "circle": "cir",
    "cir": "cir",
    "way": "way",
}


def to_decimal(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, str):
        value = value.strip().replace(",", "")
        if value == "":
            return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def money(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def quantize(value, places: str):
    if value is None:
        return None
    decimal = value if isinstance(value, Decimal) else to_decimal(value)
    if decimal is None:
        return None
    return decimal.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def num(value, places: str):
    """Decimal rounded to a fixed number of places, as a JSON float."""
    quantized = quantize(value, places)
    if quantized is None:
        return None
    return float(quantized)


def applicability(gfa_sf) -> str:
    """Which BERDO emissions period first applies, from gross floor area.

    Ordinance: buildings at or above 35,000 sf meet standards starting with
    2025 emissions. Buildings from 20,000 sf up to but not including 35,000 sf
    are not subject until 2031, reporting 2030 emissions (the 2030-2034
    standard). Under 20,000 sf, the emissions standards do not apply.
    """
    gfa = to_decimal(gfa_sf)
    if gfa is None:
        return "unknown"
    if gfa < 20000:
        return "not_covered"
    if gfa < 35000:
        return "2030_2034"
    return "2025_2029"


def period_label(period: str) -> str:
    return {
        "2025_2029": "2025-2029",
        "2030_2034": "2030-2034",
        "2035_2039": "2035-2039",
        "2040_2044": "2040-2044",
        "2045_2049": "2045-2049",
        "2050_on": "2050 onward",
        "not_covered": "not covered",
        "unknown": "unknown",
    }.get(period, period)


def intensity_kg_per_sf(ghg_kg, gfa_sf):
    ghg = to_decimal(ghg_kg)
    gfa = to_decimal(gfa_sf)
    if ghg is None or gfa is None or gfa == 0:
        return None
    return ghg / gfa


def annual_exposure(intensity, standard, gfa_sf):
    """Excess metric tons and annual ACP dollars if this intensity continues.

    Returns (excess_mt, acp_usd). Both are zero when the building is at or
    under the standard. Both are None when an input is missing.
    """
    intensity = to_decimal(intensity)
    standard = to_decimal(standard)
    gfa = to_decimal(gfa_sf)
    if intensity is None or standard is None or gfa is None:
        return None, None
    excess_kg = (intensity - standard) * gfa
    if excess_kg <= 0:
        return Decimal("0"), 0
    excess_mt = excess_kg / Decimal("1000")
    acp = money(excess_mt * ACP_USD_PER_MT)
    return excess_mt, acp


def normalize_berdo_gap(gap_kg_per_sf, cap=BERDO_GAP_CAP_KG_PER_SF):
    """0 when at or under the standard, 1 when the gap reaches the cap."""
    gap = to_decimal(gap_kg_per_sf)
    if gap is None:
        return None
    if gap <= 0:
        return 0.0
    cap = to_decimal(cap)
    return float(min(Decimal("1"), gap / cap))


def flood_exposure_ordinal(in_sfha, in_9in_1pct, in_21in_1pct, in_36in_1pct, in_21in_high_tide) -> int:
    """0-3, higher means the flood constraint shows up sooner.

    3: in today's FEMA special flood hazard area, the 2030s 1% flood, or
       regular high-tide flooding under 21 inches of sea level rise.
    2: first shows up in the 2050s 1% flood.
    1: first shows up in the 2070s 1% flood.
    0: outside all of those layers.
    """
    if any(flag is None for flag in (in_sfha, in_9in_1pct, in_21in_1pct, in_36in_1pct, in_21in_high_tide)):
        return None
    if in_sfha or in_9in_1pct or in_21in_high_tide:
        return 3
    if in_21in_1pct:
        return 2
    if in_36in_1pct:
        return 1
    return 0


def earliest_1pct_label(in_9in, in_21in, in_36in) -> str:
    if in_9in is None or in_21in is None or in_36in is None:
        return None
    if in_9in:
        return "2030s_9in_1pct"
    if in_21in:
        return "2050s_21in_1pct"
    if in_36in:
        return "2070s_36in_1pct"
    return "none"


def haversine_m(lon1, lat1, lon2, lat2) -> float:
    """Great-circle distance in meters. Inputs are WGS84 degrees."""
    radius = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def norm_addr(value: str) -> str:
    text = (value or "").lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    parts = [STREET_SUFFIX.get(part, part) for part in text.split()]
    return " ".join(parts)


def share_to_percent(value):
    """DESE stores selected-population shares as fractions (0.685 = 68.5%)."""
    number = to_decimal(value)
    if number is None:
        return None
    if number <= 1:
        number *= 100
    return float(quantize(number, "0.1"))


def normalize_high_needs(percent):
    number = to_decimal(percent)
    if number is None:
        return None
    return float(min(Decimal("1"), max(Decimal("0"), number / Decimal("100"))))
