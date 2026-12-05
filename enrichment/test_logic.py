"""Unit checks for BERDO math, flood ordinals, and distance. No network."""

from decimal import Decimal

from logic import (
    annual_exposure,
    applicability,
    earliest_1pct_label,
    flood_exposure_ordinal,
    haversine_m,
    intensity_kg_per_sf,
    norm_addr,
    normalize_berdo_gap,
    normalize_high_needs,
    share_to_percent,
)


def test_adams_intensity_and_acp():
    # BPS-031 reported GHG is kilograms, per the BERDO field alias.
    ghg = Decimal("178702.5489")
    gfa = Decimal("41336")
    intensity = intensity_kg_per_sf(ghg, gfa)
    assert Decimal("4.3") < intensity < Decimal("4.4")
    excess_mt, acp = annual_exposure(intensity, Decimal("3.9"), gfa)
    assert Decimal("17") < excess_mt < Decimal("18")
    assert acp == int((excess_mt * Decimal("234")).quantize(Decimal("1")))
    assert acp > 3000


def test_under_standard_is_zero_not_negative():
    excess_mt, acp = annual_exposure(Decimal("3.0"), Decimal("3.9"), Decimal("50000"))
    assert excess_mt == 0
    assert acp == 0


def test_missing_inputs():
    assert annual_exposure(None, Decimal("3.9"), Decimal("50000")) == (None, None)
    assert intensity_kg_per_sf(Decimal("10"), 0) is None


def test_size_thresholds():
    assert applicability(19999) == "not_covered"
    assert applicability(20000) == "2030_2034"
    assert applicability(34999) == "2030_2034"
    assert applicability(35000) == "2025_2029"
    assert applicability("") == "unknown"


def test_gap_normalization():
    assert normalize_berdo_gap(Decimal("-0.4")) == 0.0
    assert normalize_berdo_gap(Decimal("0")) == 0.0
    assert normalize_berdo_gap(Decimal("2")) == 0.5
    assert normalize_berdo_gap(Decimal("4")) == 1.0
    assert normalize_berdo_gap(Decimal("9")) == 1.0
    assert normalize_berdo_gap(None) is None


def test_flood_ordinal_priority():
    assert flood_exposure_ordinal(0, 0, 0, 0, 0) == 0
    assert flood_exposure_ordinal(0, 0, 0, 1, 0) == 1
    assert flood_exposure_ordinal(0, 0, 1, 1, 0) == 2
    assert flood_exposure_ordinal(1, 0, 0, 0, 0) == 3
    assert flood_exposure_ordinal(0, 1, 0, 0, 0) == 3
    assert flood_exposure_ordinal(0, 0, 0, 0, 1) == 3
    assert flood_exposure_ordinal(0, None, 0, 0, 0) is None
    assert earliest_1pct_label(0, 1, 1) == "2050s_21in_1pct"
    assert earliest_1pct_label(0, 0, 0) == "none"


def test_haversine_one_degree_latitude():
    meters = haversine_m(0, 0, 0, 1)
    assert 110_500 < meters < 111_500


def test_address_and_shares():
    assert norm_addr("175 Webster Street") == "175 webster st"
    assert norm_addr("50 School St.") == "50 school st"
    assert share_to_percent("0.685") == 68.5
    assert share_to_percent("68.5") == 68.5
    assert share_to_percent("") is None
    assert normalize_high_needs(80.9) == 0.809


if __name__ == "__main__":
    test_adams_intensity_and_acp()
    test_under_standard_is_zero_not_negative()
    test_missing_inputs()
    test_size_thresholds()
    test_gap_normalization()
    test_flood_ordinal_priority()
    test_haversine_one_degree_latitude()
    test_address_and_shares()
    print("logic tests passed")
