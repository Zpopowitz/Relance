"""Column contracts for district input files. See docs/INPUTS.md."""

from __future__ import annotations

# Required columns must be present. Optional columns are used when they exist.
CAPITAL_PROJECTS = {
    "required": ["department", "project_number", "project_title", "total_budget"],
    "optional": [
        "location",
        "project_description",
        "publish_status",
        "sub_category",
        "expended",
        "facility_id",
    ],
}
BUILDINGS = {
    "required": ["BUILDING_ID", "SCHOOL_NAME_BUILDBPS"],
    "optional": [
        "NEIGHBORHOOD",
        "YEAR_BUILT",
        "MSBA_YEAR_RENOVATED",
        "OVERALL_BUILDING_CONDITION_2015",
        "TOTAL_GSF",
        "DESE_SCHOOL_CODE",
        "DESE_SCHOOL_NAME_SY2026",
        "ENROLLMENT_SY2026",
        "LOW_INCOME_PCT_SY2026",
        "SITE_EUI_KBTU_SF_2023",
    ],
}
COST_OPTIONS = {
    "required": ["BUILDING_ID", "OPTION", "COST_LOW_USD", "COST_HIGH_USD"],
    "optional": ["DURATION_YEARS_LOW", "DURATION_YEARS_HIGH", "MSBA_PATH", "COST_BASIS", "SOURCE"],
}
SYSTEMS = {
    "required": ["BUILDING_ID", "SYSTEM", "CONDITION_1_TO_5"],
    "optional": ["EXPECTED_LIFE_YRS", "INSTALL_OR_LAST_REPLACED", "URGENCY", "REPAIR_COST_USD"],
}
ENROLLMENT = {
    "required": ["sy", "org_code", "org_type", "total_cnt"],
    "optional": ["dist_name", "org_name"],
}
WORK_ORDERS = {
    "required": ["BUILDING_ID", "DATE_OPENED"],
    "optional": ["PRIORITY", "MATERIAL_COST_USD", "STATUS"],
}

FILE_SCHEMAS = {
    "capital_projects": CAPITAL_PROJECTS,
    "buildings": BUILDINGS,
    "cost_options": COST_OPTIONS,
    "systems": SYSTEMS,
    "enrollment_history": ENROLLMENT,
    "work_orders": WORK_ORDERS,
}
