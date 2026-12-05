#!/usr/bin/env python3
"""Net cost to the city and cost of delay for every FY27 BPS capital project.

Run from the repo root or from anywhere:

    python costmodel/run.py

Reads the Grokathon schools files from data/grokathon/data/schools
(see scripts/fetch_data.sh). Writes output/cost_model.json.
Uses only the Python standard library.
"""

from __future__ import annotations

import csv
import json
import math
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from uncertainty import apply_uncertainty

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "output" / "cost_model.json"

# Dollars in the FY27 capital plan are treated as today's dollars (calendar 2026).
BASE_YEAR = 2026.0

# U.S. Commerce new school buildings index, +5.1% from July 2025 to July 2026,
# as published in the ENR 3Q 2026 cost report. Not in the local data folder.
ESCALATION_RATE = 0.051
ESCALATION_SOURCE = (
    "ENR 3Q 2026 cost report, U.S. Commerce new school buildings index, "
    "+5.1% year to July 2026 "
    "(https://www.enr.com/ext/resources/Issues/National_Issues/2026/28-Sep/ENR09282026_3QCR_compressed.pdf)"
)

# Boston rates posted on the MSBA district project list (LEA 0035).
# The local DERIVED_msba_project_list.csv has phases and scopes, not rates.
MSBA_RATE_ARP_2024 = 0.5894  # Adams, Everett, Gardner, Kenny, Lyndon, Murphy, O'Donnell
MSBA_RATE_MADISON_PARK = 0.6189  # 202500350537, OPM selection
MSBA_RATE_RUTH_BATSON = 0.6189  # 202400350179, designer selection
MSBA_RATE_SHAW = 0.5831  # 202300350014, feasibility; 58.31% of $2,200,000 = $1,282,820
MSBA_LIST_SOURCE = (
    "MSBA district project list for Boston, LEA code 0035 "
    "(https://info.massschoolbuildings.org/Project_List/ShowProject.aspx?LEA_Code=0035 "
    "and https://project-info.massschoolbuildings.org/0035)"
)

# Funding limits in effect for Project Scope and Budget approvals on or after
# January 1, 2026. MSBA staff memo, August 20, 2025.
MSBA_BUILDING_USD_PER_SF = 605.0
MSBA_SITE_USD_PER_SF = 73.0
MSBA_SOFT_COST_CAP = 0.20  # 963 CMR 2.09: soft costs over 20% of construction are ineligible
MSBA_DEMO_USD_PER_SF = 42.0
MSBA_CAP_SOURCE = (
    "MSBA Project Funding Level Policy memo, August 20, 2025, effective January 1, 2026 "
    "(https://www.massschoolbuildings.org/wp-content/uploads/2025/08/FY26_Project_Funding_Level_Policy_Memo.pdf); "
    "soft-cost cap from 963 CMR 2.09 in rules/PUBLIC_963_cmr_2_msba_regulations.pdf"
)

# BERDO 2.0, City of Boston Code 7-2.2. Education use. ACP is $234 per metric ton.
BERDO_ACP_USD_PER_MT = 234.0
BERDO_STANDARDS = (
    (2029, 3.9),
    (2034, 2.4),
    (2039, 1.8),
    (2044, 1.2),
    (2049, 0.6),
    (9999, 0.0),
)
BERDO_SOURCE = (
    "City of Boston BERDO ordinance, education emissions standards and the $234 per metric ton "
    "alternative compliance payment "
    "(https://www.boston.gov/sites/default/files/file/2023/12/BERDO%202.0%20Final%20Amended%20Docket%200775_1.pdf)"
)

# BLS OEWS May 2024, Boston-Cambridge-Newton, SOC 49-9071, median hourly wage.
# Benefits and overhead are not added. Work-order hours themselves are simulated.
LABOR_WAGE_USD_PER_HOUR = 27.87
LABOR_SOURCE = (
    "U.S. BLS Occupational Employment and Wage Statistics, May 2024, "
    "Boston-Cambridge-Newton, Maintenance and Repair Workers, General (SOC 49-9071), "
    "median $27.87 per hour ($57,960 / 2,080). Benefits are not included. "
    "https://www.bls.gov/oes/2024/may/oes_14460.htm"
)

WO_YEARS = (2022, 2023, 2024, 2025)
ENERGY_YEARS = (2023, 2024, 2025)
KWH_TO_KBTU = 3.412
THERM_TO_KBTU = 100.0
OIL_GAL_TO_KBTU = 138.5
MAX_WO_GROWTH = 0.12

# Utility SiteName -> [(building_id, share of that account)].
# Shares for one site sum to 1. Assignments that are not one-site-one-building are flagged.
SITE_SHARES = {
    "Adams": [("BPS-031", 1.0)],
    "Otis": [("BPS-052", 1.0)],
    "Kennedy JF": [("BPS-112", 1.0)],
    "Kennedy, JF": [("BPS-112", 1.0)],
    "Lyndon": [("BPS-043", 1.0)],
    "Gardner": [("BPS-064", 1.0)],
    "Brighton HS": [("BPS-060", 1.0)],
    "Bates": [("BPS-087", 1.0)],
    "Fifield": [("BPS-057", 1.0)],
    "Kenny": [("BPS-037", 1.0)],
    "East Boston HS": [("BPS-122", 1.0)],
    # TechBoston Academy occupies the former Dorchester High. Flagged in data problems.
    "Dorchester HS": [("BPS-124", 1.0)],
    "Everett": [("BPS-114", 1.0)],
    "Murphy": [("BPS-001", 1.0)],
    "Umana": [("BPS-067", 1.0)],
    "Orchard Gardens": [("BPS-127", 1.0)],
    "Holmes": [("BPS-085", 1.0)],
    "Hurley": [("BPS-113", 1.0)],
    "Holland": [("BPS-121", 1.0)],
    # Two Curley buildings. JM is assigned to the larger upper school, Mary to the lower school.
    "Curley JM": [("BPS-090", 1.0)],
    "Curley, JM": [("BPS-090", 1.0)],
    "Curley Mary": [("BPS-083", 1.0)],
    "Curley, Mary": [("BPS-083", 1.0)],
    "Hennigan": [("BPS-047A", 1.0)],
    "Lilla Fredrick": [("BPS-062", 1.0)],
    "Mather": [("BPS-055", 1.0)],
    "Guild": [("BPS-091", 1.0)],
    "Odonnell": [("BPS-070", 1.0)],
    "Conley": [("BPS-089", 1.0)],
    "Farragut": [("BPS-002", 1.0)],
    "Condon": [("BPS-046", 1.0)],
    "Charlestown HS": [("BPS-056", 1.0)],
    "Blackstone": [("BPS-079", 1.0)],
    "Lewis": [("BPS-015", 1.0)],
    "Kent": [("BPS-094", 1.0)],
    "Mildred": [("BPS-092", 1.0)],
    # Muniz and Mission Hill share one BERDO record. The only nearby utility site is "Mission".
    "Mission": [("BPS-040A", 0.5), ("BPS-040B", 0.5)],
    # Campus account. O'Bryant has no separate site name in the utility file.
    "MP ORC": [("BPS-116", 1.0)],
    "English HS": [("BPS-019", 1.0)],
    "South Boston HS": [("BPS-129", 1.0)],
    "Mattahunt": [("BPS-003", 1.0)],
    "Jackson Mann": [("BPS-081B", 1.0)],
    "West Roxbury HS": [("BPS-011B", 0.5), ("BPS-011A", 0.5)],
    "Taylor": [("BPS-006", 1.0)],
    "Shaw PA": [("BPS-088", 1.0)],
    "Shaw, PA": [("BPS-088", 1.0)],
    "King": [("BPS-118", 1.0)],
    "Tynan": [("BPS-109", 1.0)],
    "Russell": [("BPS-117", 1.0)],
    "Lee": [("BPS-027", 1.0)],
    "White Stadium": [("WHITE-STADIUM", 1.0)],
}

# MSBA projects in the local pipeline file that this capital plan covers.
COVERED_MSBA_IDS = {
    "202400350302",  # Adams windows
    "202400350088",  # Everett windows
    "202400350326",  # Gardner windows
    "202400350262",  # Lyndon windows
    "202400350240",  # Murphy windows
    "202400350328",  # Kenny roof
    "202400350141",  # O'Donnell roof
    "202500350537",  # Madison Park core
    "202400350179",  # Ruth Batson core
    "202300350014",  # Shaw-Taylor core
    "202500350549",  # Muniz heat pump
    "202500350257",  # Orchard Gardens heat pump and roof
    "202500350378",  # Mildred Avenue roof
}

ACTIVE_MSBA_PHASES_EXCLUDED = {"Closeout", "Building Complete", "Final Audit Approved"}


def meta(**kwargs):
    base = {
        "buildings": [],
        "schedule": "other",
        "project_type": "other",
        "energy_capture": 0.0,
        "wo_mode": "none",  # none | trades | all
        "wo_trades": (),
        "wo_factor": 0.0,
        "msba": None,
        "notes": (),
    }
    base.update(kwargs)
    return base


def msba(rate, program, in_pipeline, rate_label, feasibility=False, apply_sf_cap=False):
    return {
        "rate": rate,
        "program": program,
        "in_pipeline": in_pipeline,
        "feasibility": feasibility,
        "apply_sf_cap": apply_sf_cap,
        "rate_label": rate_label,
    }


ARP = (
    "58.94 percent, the rate MSBA posts on Boston's 2024 Accelerated Repair projects "
    "(Adams, Everett, Gardner, Kenny, Lyndon, Murphy, O'Donnell)"
)
ARP_2025 = (
    "58.94 percent, Boston's posted 2024 Accelerated Repair rate. "
    "The 2025 roof and heat-pump projects are in eligibility or OPM selection and do not "
    "yet show a separate rate on the MSBA list, so the current Boston repair rate is used."
)

# Classification for all 39 unduplicated FY27 project numbers.
# Buildings listed here are the ones whose repair bills, energy bills, and BERDO
# exposure are tied to THIS project. "Future phases may include" schools in the
# capital-plan text are named in notes and are not in the math.
PROJECT_META = {
    "CPS25133": meta(
        schedule="new",
        project_type="other",
        notes=(
            "White Stadium is a new east grandstand for BPS athletics. It is in the school department's capital plan and it is not a school building, so no MSBA reimbursement is applied.",
            "The project is already in construction. The delay figures are a what-if if the job stopped and restarted later.",
        ),
    ),
    "CPS25051": meta(
        buildings=["BPS-116"],
        schedule="renovation",
        project_type="major_renovation",
        energy_capture=0.70,
        wo_mode="all",
        wo_factor=0.75,
        msba=msba(MSBA_RATE_MADISON_PARK, "Core", True, "61.89 percent, the rate MSBA posts on Madison Park (MSBA ID 202500350537, OPM selection)", apply_sf_cap=True),
        notes=(
            "Madison Park is in the MSBA Core pipeline. The $100 million line is an early appropriation for a major redesign, not a finished Project Scope and Budget. MSBA's posted remaining grant on the public list is still the small feasibility-stage figure.",
            "A full vocational-school renovation will cost more than this line. The $/sf funding limit is checked and, at $100 million, it does not bind for a building of this size.",
            "Utility account 'MP ORC' is applied to Madison Park. O'Bryant has the same BERDO emissions figure and no separate utility site, so this energy bill may cover the campus.",
        ),
    ),
    "CPS24683": meta(
        schedule="annual",
        project_type="systems_repair",
        msba=msba(MSBA_RATE_ARP_2024, "Accelerated Repair", False, ARP + ". Applied to the reserve because the line is explicitly an MSBA Accelerated Repair reserve, not a named school."),
        notes=(
            "This is a reserve for future Accelerated Repair invitations, not a school with a Statement of Interest. Reimbursement is booked only if MSBA invites the work.",
            "No building is named, so repair bills, energy, and BERDO are not added. Several Boston schools are already in the MSBA pipeline without their own capital-plan line; they are listed in data_problems and may be what this reserve is for.",
        ),
    ),
    "CPS25306": meta(
        buildings=["BPS-046"],
        schedule="annual",
        project_type="systems_repair",
        wo_mode="trades",
        wo_trades=("Plumbing",),
        wo_factor=1.0,
        notes=(
            "Current named scope is Boston Collaborative High School and the Condon K-8. Collaborative High School is not in the building master file, so only Condon is in the repair estimate.",
            "The description also names later phases at Tynan, the John F. Kennedy, TechBoston, Russell, and others. Those later schools are not in this project's operating-cost math.",
        ),
    ),
    "CPS25319": meta(
        buildings=["BPS-052", "BPS-112"],
        schedule="repair",
        project_type="systems_repair",
        energy_capture=0.50,
        wo_mode="trades",
        wo_trades=("HVAC",),
        wo_factor=1.0,
        notes=(
            "Renew Boston Trust Phase 3C: HVAC at the Otis and a geothermal heating system at the John F. Kennedy. It is a city energy project, not an MSBA project.",
            "The full budget is one project. Operating costs are the sum of the two buildings. The budget is not split into two appropriations.",
        ),
    ),
    "CPS25172": meta(
        schedule="annual",
        project_type="other",
        notes=("Security cameras at unnamed schools. Cameras do not retire repair backlogs or energy waste, so the cost of waiting is construction escalation only.",),
    ),
    "CPS25007": meta(
        schedule="annual",
        project_type="systems_repair",
        notes=("District-wide capital maintenance with no school list. Operating costs cannot be tied to a building, so they are left out rather than spread across all 141 schools.",),
    ),
    "CPS25395": meta(
        buildings=["BPS-031"],
        schedule="repair",
        project_type="systems_repair",
        energy_capture=0.25,
        wo_mode="trades",
        wo_trades=("Carpentry",),
        wo_factor=1.0,
        msba=msba(MSBA_RATE_ARP_2024, "Accelerated Repair", True, ARP),
        notes=(
            "The capital-plan description is blank. Scope is taken from the MSBA list: Adams Elementary, 2024 Accelerated Repair, windows and doors, design development.",
            "MSBA's public project list shows an estimated Adams grant on the order of $10 to $10.5 million, which is below 58.94 percent of this $20.0 million capital-plan line. The line may include city work beyond the MSBA window project. The model still applies the posted rate to the whole line and says so.",
            "The work-order file has no windows trade. Carpentry is the closest simulated trade, so the repair-bill piece is a lower bound.",
        ),
    ),
    "CPS24970": meta(
        buildings=["BPS-003"],
        schedule="renovation",
        project_type="systems_repair",
        wo_mode="trades",
        wo_trades=("Life safety", "Grounds"),
        wo_factor=1.0,
        notes=("Mattahunt scope is play equipment, parking, fire safety, accessibility, and lighting. It is not treated as an energy project.",),
    ),
    "CPS25369": meta(
        buildings=["BPS-129"],
        schedule="renovation",
        project_type="major_renovation",
        notes=(
            "The capital-plan description is blank. The location 'South Boston Education Complex' is mapped to Excel High at 95 G Street, the building whose utility account is still named South Boston HS. Staff should confirm the building.",
            "Because the scope is unpublished, no repair, energy, or BERDO savings are assumed.",
        ),
    ),
    "CPS25085": meta(
        schedule="annual",
        project_type="other",
        notes=("Technology and network upgrades at unnamed schools. Waiting costs escalation only.",),
    ),
    "CPS25398": meta(
        buildings=["BPS-043", "BPS-064"],
        schedule="repair",
        project_type="systems_repair",
        energy_capture=0.25,
        wo_mode="trades",
        wo_trades=("Carpentry",),
        wo_factor=1.0,
        msba=msba(MSBA_RATE_ARP_2024, "Accelerated Repair", True, ARP),
        notes=(
            "MSBA Accelerated Repair, windows and doors, at Lyndon K-8 and Gardner Pilot Academy. The capital-plan total matches the sum of the two MSBA project budgets.",
            "No windows trade in the work-order file; carpentry is used as the closest stand-in.",
        ),
    ),
    "CPS24979": meta(
        schedule="annual",
        project_type="systems_repair",
        notes=("Drinking-water fixtures at about ten unnamed schools a year. Schools are not listed, so operating costs are not guessed.",),
    ),
    "CPS25367": meta(
        buildings=["BPS-060"],
        schedule="renovation",
        project_type="major_renovation",
        energy_capture=0.40,
        wo_mode="trades",
        wo_trades=("HVAC", "Roofing", "Plumbing"),
        wo_factor=1.0,
        notes=(
            "Brighton High renovations to take students from other closures. Named work includes auditorium, bathrooms, HVAC, and roof.",
            "Roof and HVAC work of this kind can be submitted to the Accelerated Repair Program. This line is budgeted as a city renovation, so no MSBA reimbursement is booked.",
        ),
    ),
    "CPS25260": meta(
        buildings=["BPS-087", "BPS-057", "BPS-037", "BPS-060"],
        schedule="annual",
        project_type="systems_repair",
        energy_capture=0.50,
        wo_mode="trades",
        wo_trades=("HVAC",),
        wo_factor=1.0,
        notes=(
            "Current named schools: Bates, Lee Pilot Academy (Lee Academy at the Fifield), Kenny, and Brighton High.",
            "Later phases named in the description (Lee K-8, Curley, English High, Josiah Quincy Elementary) are not in this project's operating-cost math.",
        ),
    ),
    "CPS25235": meta(
        buildings=["BPS-122", "BPS-124"],
        schedule="annual",
        project_type="systems_repair",
        energy_capture=0.25,
        wo_mode="trades",
        wo_trades=("Roofing", "Carpentry"),
        wo_factor=1.0,
        notes=(
            "Current named schools: East Boston High and TechBoston Academy. Later Boston Latin Academy work is not in the operating-cost math.",
            "TechBoston is matched to the utility account 'Dorchester HS' because the academy occupies the former Dorchester High. Confirm the meter.",
        ),
    ),
    "CPS25238": meta(
        schedule="annual",
        project_type="other",
        notes=("Pool repairs at unnamed schools. Pools are called out as ineligible space in the MSBA regulations. No reimbursement is booked, and no school is named for operating costs.",),
    ),
    "CPS25353": meta(
        buildings=["BPS-002", "BPS-052", "BPS-058", "BPS-112", "BPS-019"],
        schedule="annual",
        project_type="systems_repair",
        energy_capture=0.25,
        wo_mode="trades",
        wo_trades=("Roofing",),
        wo_factor=1.0,
        notes=(
            "Named roofs: the Farragut building (mapped to the Kennedy Academy building at 10 Fenwood, BPS-002), Otis, Community Academy, the John F. Kennedy, and English High.",
            "Community Academy has no matching utility site name, so its energy premium uses BERDO site EUI and the district's recent price per kBtu.",
            "These roofs are budgeted as city capital maintenance, not as MSBA Accelerated Repair, so no reimbursement is booked.",
        ),
    ),
    "CPS25314": meta(
        buildings=["BPS-061", "BPS-116", "BPS-083", "BPS-090"],
        schedule="annual",
        project_type="systems_repair",
        wo_mode="trades",
        wo_trades=("Life safety",),
        wo_factor=1.0,
        notes=("PA and fire alarm work at the Haynes Early Education Center, Madison Park, and both Curley buildings. Later phases are not included.",),
    ),
    "CPS25396": meta(
        buildings=["BPS-114", "BPS-001"],
        schedule="repair",
        project_type="systems_repair",
        energy_capture=0.25,
        wo_mode="trades",
        wo_trades=("Carpentry",),
        wo_factor=1.0,
        msba=msba(MSBA_RATE_ARP_2024, "Accelerated Repair", True, ARP),
        notes=("MSBA Accelerated Repair, windows and doors, at Everett and the Murphy K-8. The capital-plan total matches the sum of the two MSBA project budgets.",),
    ),
    "CPS25313": meta(
        buildings=["BPS-067", "BPS-127", "BPS-085", "BPS-113"],
        schedule="annual",
        project_type="other",
        wo_mode="trades",
        wo_trades=("Grounds",),
        wo_factor=1.0,
        notes=("Schoolyards at the Umana, Orchard Gardens, Holmes, and Hurley. Yards do not change building energy use.",),
    ),
    "CPS25234": meta(
        buildings=["BPS-077", "BPS-121", "BPS-001", "BPS-083", "BPS-090", "BPS-047A"],
        schedule="annual",
        project_type="systems_repair",
        wo_mode="trades",
        wo_trades=("Elevator",),
        wo_factor=1.0,
        notes=("Elevators at UP Academy Dorchester, UP Academy Holland, Murphy, both Curley buildings, and the Hennigan. UP Academy Dorchester has no clear utility site name; elevator math does not need one.",),
    ),
    "CPS25370": meta(
        buildings=["BPS-062"],
        schedule="renovation",
        project_type="major_renovation",
        wo_mode="trades",
        wo_trades=("Grounds",),
        wo_factor=1.0,
        notes=("Frederick renovation for the Winthrop and Clap merger: a new schoolyard and interior improvements. Interior scope is not specific enough to claim an energy premium.",),
    ),
    "CPS25043": meta(
        buildings=["BPS-055"],
        schedule="repair",
        project_type="systems_repair",
        energy_capture=0.25,
        wo_mode="trades",
        wo_trades=("Roofing", "Carpentry"),
        wo_factor=1.0,
        notes=("Mather envelope: roof, masonry, windows, and doors. The scope matches Accelerated Repair work, and the line is budgeted as a city renovation, so no MSBA reimbursement is booked.",),
    ),
    "CPS24969": meta(
        buildings=["BPS-091", "BPS-070", "BPS-037", "BPS-089", "BPS-064"],
        schedule="annual",
        project_type="systems_repair",
        notes=("Radiator covers at the Guild, O'Donnell (spelled O'Donell in the capital plan), Kenny, Conley, and Gardner. Covers are a safety item, not a heating-plant replacement, so no energy premium is applied.",),
    ),
    "CPS25376": meta(
        schedule="other",
        project_type="other",
        notes=("District-wide pre-K expansion. The description is blank and no school is named. Escalation only.",),
    ),
    "CPS25397": meta(
        buildings=["BPS-037", "BPS-070"],
        schedule="repair",
        project_type="systems_repair",
        energy_capture=0.25,
        wo_mode="trades",
        wo_trades=("Roofing",),
        wo_factor=1.0,
        msba=msba(MSBA_RATE_ARP_2024, "Accelerated Repair", True, ARP),
        notes=("MSBA Accelerated Repair roofs at the Kenny and the O'Donnell.",),
    ),
    "CPS25252": meta(
        buildings=["BPS-068"],
        schedule="study",
        project_type="major_renovation",
        msba=msba(
            MSBA_RATE_RUTH_BATSON,
            "Core",
            True,
            "61.89 percent, the rate MSBA posts on Ruth Batson Academy (MSBA ID 202400350179, designer selection). 61.89 percent of the $2.5 million line equals MSBA's posted remaining grant of $1,547,250.",
            feasibility=True,
        ),
        notes=(
            "The MSBA ID ends in DESE school code 00350179, which is the McCormack building (BPS-068) in the building master file.",
            "SY2026 enrollment data lists the name Ruth Batson Academy on a different building, the Boston Community Leadership Academy (BPS-110A, code 350558). Staff need to confirm which building this design is for. Operating costs are not applied to a design line either way.",
            "This $2.5 million line is design, not construction. The energy and repair costs of leaving the building as it is belong to the future construction project, which is not yet a capital-plan line.",
        ),
    ),
    "CPS25255": meta(
        buildings=["BPS-088", "BPS-006"],
        schedule="study",
        project_type="major_renovation",
        msba=msba(
            MSBA_RATE_SHAW,
            "Core",
            True,
            "58.31 percent, the rate MSBA posts on Shaw-Taylor (MSBA ID 202300350014, feasibility study). 58.31 percent of $2,200,000 is $1,282,820, which matches MSBA's posted grant estimate.",
            feasibility=True,
        ),
        notes=(
            "The MSBA ID matches the Shaw building (BPS-088, DESE 350014). The Taylor building (BPS-006) is included because the capital plan names both schools. DESE now lists Shaw-Taylor at the Shaw address.",
            "This line is a study and design appropriation. Operating costs of the occupied buildings are not charged to the study.",
        ),
    ),
    "CPS25366": meta(
        schedule="other",
        project_type="other",
        notes=("Exterior work at the Dorchester Field House, next to Ruth Batson Academy. The field house is not in the school building master file. Field houses are limited MSBA space. Escalation only.",),
    ),
    "CPS25056": meta(
        buildings=["BPS-002"],
        schedule="repair",
        project_type="systems_repair",
        energy_capture=0.25,
        wo_mode="trades",
        wo_trades=("Roofing", "Carpentry"),
        wo_factor=1.0,
        notes=("Kennedy Academy envelope: roof and masonry at the Farragut building, mapped to BPS-002 (10 Fenwood Street). Budgeted as city capital maintenance, not MSBA.",),
    ),
    "CPS25233": meta(
        buildings=["BPS-056", "BPS-090", "BPS-083", "BPS-079", "BPS-046", "BPS-015", "BPS-094"],
        schedule="repair",
        project_type="systems_repair",
        notes=("Door alarms at Charlestown High, both Curley buildings, Blackstone, Condon, Higginson-Lewis, and Harvard-Kent. Alarms do not clear the repair backlog or cut energy use.",),
    ),
    "CPS25399": meta(
        buildings=["BPS-127", "BPS-092", "BPS-040B"],
        schedule="repair",
        project_type="systems_repair",
        energy_capture=0.55,
        wo_mode="trades",
        wo_trades=("Roofing", "HVAC"),
        wo_factor=1.0,
        msba=msba(MSBA_RATE_ARP_2024, "Accelerated Repair", True, ARP_2025),
        notes=(
            "Title scope is roofs and heat pumps at Orchard Gardens, Mildred Avenue, and the Margarita Muñiz Academy. All three are on the October 2026 MSBA list (heat pump, roof, or both).",
            "Muñiz has no utility site of its own. Half of the 'Mission' account is used, because Muñiz and Mission Hill share one BERDO record.",
        ),
    ),
    "CPS25140": meta(
        buildings=["BPS-112"],
        schedule="repair",
        project_type="systems_repair",
        wo_mode="trades",
        wo_trades=("Life safety",),
        wo_factor=1.0,
        notes=("John F. Kennedy fire alarm line. The description says the work may also include electrical, roof, and accessibility items. Only the life-safety repair bills are counted, because the roof is not a committed scope.",),
    ),
    "CPS24887": meta(
        buildings=["BPS-079"],
        schedule="study",
        project_type="major_renovation",
        notes=("Blackstone study and design. The $500,000 line is not construction, so the building's repair and energy bills are not counted as a cost of delaying this line.",),
    ),
    "CPS25134": meta(
        buildings=["BPS-125"],
        schedule="study",
        project_type="systems_repair",
        notes=(
            "Mel King Academy is the program DESE calls Melvin H. King South End Academy, which occupies more than one McKinley building. The primary building used here is the Warren Avenue site (BPS-125).",
            "This is a $500,000 design line for envelope and window work. Operating costs are not charged to the design appropriation.",
        ),
    ),
    "CPS25087": meta(
        buildings=["BPS-081B"],
        schedule="study",
        project_type="new_construction",
        notes=("Study for a new preK-6 school on the Jackson Mann site. Design dollars only. The energy cost of the existing Jackson Mann is not charged to this study line.",),
    ),
    "CPS25090": meta(
        schedule="study",
        project_type="new_construction",
        notes=("Study for a new preK-6 school in Roxbury. No site is named in the capital plan, so there is no building to attach.",),
    ),
    "CPS25132": meta(
        buildings=["BPS-011B", "BPS-011A"],
        schedule="study",
        project_type="new_construction",
        notes=(
            "Design study to demolish and rebuild the West Roxbury Education Complex as a 7-12 school. Buildings used are West Roxbury Academy and Urban Science Academy, which share one BERDO record.",
            "This is a design study. Operating costs of the complex are not charged to the study line.",
        ),
    ),
}


def schools_dir() -> Path:
    env = os.environ.get("RELANCE_SCHOOLS_DATA")
    candidates = []
    if env:
        candidates.append(Path(env))
    candidates.append(ROOT / "data" / "grokathon" / "data" / "schools")
    for path in candidates:
        if (path / "PUBLIC_capital_plan_fy27.csv").exists():
            return path
    raise SystemExit(
        "Schools data not found. Run bash scripts/fetch_data.sh "
        "or set RELANCE_SCHOOLS_DATA to the data/schools directory."
    )


def read_csv(path: Path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        yield from csv.DictReader(handle)


def num(value):
    if value is None:
        return None
    text = str(value).strip().replace(",", "").replace("$", "").replace("%", "")
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def money(value: float) -> int:
    if value is None or math.isnan(value):
        return 0
    return int(math.floor(value + 0.5)) if value >= 0 else int(math.ceil(value - 0.5))


def iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def midpoint_year(status: str, schedule: str) -> float:
    """Construction (or study-spend) midpoint, in calendar years."""
    if schedule == "annual" or status == "Annual Program":
        return 2029.0
    if schedule == "study":
        return {
            "In Construction": 2026.5,
            "In Design": 2028.0,
            "Study Underway": 2028.5,
            "To Be Scheduled": 2030.0,
            "New Project": 2029.0,
        }.get(status, 2029.0)
    duration = {"repair": 1.5, "renovation": 3.0, "new": 4.5, "other": 2.0}[schedule]
    if status == "In Construction":
        return 2026.0 + duration / 4.0
    start = {
        "In Design": 2028.0,
        "Study Underway": 2029.0,
        "To Be Scheduled": 2030.0,
        "New Project": 2029.0,
    }.get(status, 2029.0)
    return start + duration / 2.0


def escalate(capital: float, midpoint: float, extra_years: float = 0.0) -> float:
    years = (midpoint - BASE_YEAR) + extra_years
    if years <= 0:
        return capital
    return capital * ((1.0 + ESCALATION_RATE) ** years)


def funding_cap_usd(gsf: float) -> float:
    """Maximum eligible project cost at the January 2026 MSBA limits."""
    construction = gsf * (MSBA_BUILDING_USD_PER_SF + MSBA_SITE_USD_PER_SF)
    soft = construction * MSBA_SOFT_COST_CAP
    demo = gsf * MSBA_DEMO_USD_PER_SF
    return construction + soft + demo


def reimbursement(gross: float, spec: dict | None, gsf: float) -> tuple[float, bool]:
    if not spec:
        return 0.0, False
    eligible = gross
    capped = False
    if spec.get("apply_sf_cap") and gsf and gsf > 0:
        cap = funding_cap_usd(gsf)
        if eligible > cap:
            eligible = cap
            capped = True
    return eligible * spec["rate"], capped


def berdo_standard(year: int, gsf: float):
    if gsf is None or gsf < 20000:
        return None
    if gsf < 35000 and year < 2030:
        return None
    for last_year, standard in BERDO_STANDARDS:
        if year <= last_year:
            return standard
    return 0.0


def percentile(values, p: float) -> float:
    ordered = sorted(v for v in values if v is not None)
    if not ordered:
        raise RuntimeError("no values for percentile")
    if len(ordered) == 1:
        return ordered[0]
    k = (len(ordered) - 1) * p
    lo = math.floor(k)
    hi = math.ceil(k)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def berdo_by_start_year(ops, capture: float, midpoint: float) -> dict:
    """BERDO cost of a 3-year wait if the midpoint slips to each whole year."""
    table = {}
    if capture <= 0:
        return table
    lo = int(math.floor(midpoint))
    hi = int(math.floor(midpoint + 2.0))
    for start in range(lo, hi + 1):
        table[start] = sum(berdo_cost(op, capture, float(start), 3) for op in ops)
    return table


def geometric_sum(annual: float, growth: float, years: int) -> float:
    if years <= 0 or annual <= 0:
        return 0.0
    if growth <= 1e-9:
        return annual * years
    return annual * (((1.0 + growth) ** years) - 1.0) / growth


def load_buildings(path: Path):
    buildings = {}
    for row in read_csv(path):
        bid = (row.get("BUILDING_ID") or "").strip()
        if not bid:
            continue
        buildings[bid] = {
            "building_id": bid,
            "name_buildbps": (row.get("SCHOOL_NAME_BUILDBPS") or "").strip(),
            "name_dese": (row.get("DESE_SCHOOL_NAME_SY2026") or "").strip(),
            "neighborhood": (row.get("NEIGHBORHOOD") or "").strip(),
            "gsf": num(row.get("TOTAL_GSF")),
            "eui": num(row.get("SITE_EUI_KBTU_SF_2023")),
            "ghg_kg": num(row.get("GHG_MTCO2E_2023")),
            "year_built": num(row.get("YEAR_BUILT")),
            "berdo_shared_with": [],
        }
    # Identical EUI and GHG on more than one building means one BERDO property
    # was joined to several schools. Split the kilograms by floor area.
    groups = defaultdict(list)
    for bid, rec in buildings.items():
        if rec["ghg_kg"] and rec["eui"]:
            key = (round(rec["ghg_kg"], 1), round(rec["eui"], 2))
            groups[key].append(bid)
    for ids in groups.values():
        if len(ids) < 2:
            continue
        total_ghg = buildings[ids[0]]["ghg_kg"]
        total_gsf = sum(buildings[i]["gsf"] or 0 for i in ids)
        for bid in ids:
            buildings[bid]["berdo_shared_with"] = [i for i in ids if i != bid]
            if total_gsf > 0 and buildings[bid]["gsf"]:
                buildings[bid]["ghg_kg"] = total_ghg * (buildings[bid]["gsf"] / total_gsf)
    return buildings


def display_name(rec: dict) -> str:
    # BuildBPS is the building name used across the facilities files. The SY2026
    # DESE name is the program in the building, and in this file the same DESE
    # name is sometimes copied onto the wrong building.
    return rec["name_buildbps"] or rec["name_dese"] or rec["building_id"]


def load_capital_plan(path: Path):
    grouped = {}
    order = []
    for row in read_csv(path):
        if (row.get("department") or "").strip() != "Boston Public Schools":
            continue
        pid = (row.get("project_number") or "").strip()
        if not pid:
            continue
        if pid not in grouped:
            grouped[pid] = {
                "project_id": pid,
                "project_name": (row.get("project_title") or "").strip(),
                "description": (row.get("project_description") or "").strip(),
                "status": (row.get("publish_status") or "").strip(),
                "sub_category": (row.get("sub_category") or "").strip(),
                "budgets": [],
                "expended": [],
                "locations": [],
            }
            order.append(pid)
        item = grouped[pid]
        budget = num(row.get("total_budget")) or 0.0
        item["budgets"].append(budget)
        item["expended"].append(num(row.get("expended")) or 0.0)
        loc = (row.get("location") or "").strip()
        if loc and loc not in item["locations"]:
            item["locations"].append(loc)
        # Keep the longest description if duplicates differ.
        desc = (row.get("project_description") or "").strip()
        if len(desc) > len(item["description"]):
            item["description"] = desc
    projects = []
    for pid in order:
        item = grouped[pid]
        budgets = item["budgets"]
        item["capital_plan_usd"] = max(budgets) if budgets else 0.0
        item["budget_rows_disagree"] = (max(budgets) - min(budgets)) > 1 if budgets else False
        item["row_count"] = len(budgets)
        item["expended_usd"] = max(item["expended"]) if item["expended"] else 0.0
        if item["description"].lower() == "nan":
            item["description"] = ""
        projects.append(item)
    return projects


def load_energy(path: Path):
    """Annual 2023-2025 energy cost and kBtu by building, plus a district $/kBtu price."""
    cost_by_site_year = defaultdict(float)
    kbtu_by_site_year = defaultdict(float)
    kbtu = 0.0
    cost_for_price = 0.0
    unknown_cost = 0.0
    for row in read_csv(path):
        year_text = (row.get("InvoiceDate") or "")[:4]
        if not year_text.isdigit():
            continue
        year = int(year_text)
        if year not in ENERGY_YEARS:
            continue
        kind = (row.get("EnergyTypeName") or "").strip()
        if kind not in {"Electric", "Natural Gas", "#2 Oil"}:
            continue
        cost = num(row.get("TotalCost")) or 0.0
        site = (row.get("SiteName") or "").strip() or "Unknown"
        cost_by_site_year[(site, year)] += cost
        if site == "Unknown":
            unknown_cost += cost
        unit = (row.get("UomName") or "").strip()
        consumption = num(row.get("TotalConsumption")) or 0.0
        site_kbtu = 0.0
        if unit == "kWh":
            site_kbtu = consumption * KWH_TO_KBTU
        elif unit == "Therms":
            site_kbtu = consumption * THERM_TO_KBTU
        elif unit == "Gal" and kind == "#2 Oil":
            site_kbtu = consumption * OIL_GAL_TO_KBTU
        if site_kbtu:
            kbtu_by_site_year[(site, year)] += site_kbtu
            kbtu += site_kbtu
            cost_for_price += cost
    annual_cost = defaultdict(float)
    annual_kbtu = defaultdict(float)
    for (site, _year), cost in cost_by_site_year.items():
        annual_cost[site] += cost
    for (site, _year), amount in kbtu_by_site_year.items():
        annual_kbtu[site] += amount
    for site in set(annual_cost) | set(annual_kbtu):
        annual_cost[site] /= float(len(ENERGY_YEARS))
        annual_kbtu[site] /= float(len(ENERGY_YEARS))
    by_building = defaultdict(lambda: {"annual_usd": 0.0, "annual_kbtu": 0.0, "sites": []})
    for site, annual in annual_cost.items():
        for bid, share in SITE_SHARES.get(site, []):
            by_building[bid]["annual_usd"] += annual * share
            by_building[bid]["annual_kbtu"] += annual_kbtu[site] * share
            by_building[bid]["sites"].append(site)
    price = (cost_for_price / kbtu) if kbtu else 0.0
    return by_building, price, unknown_cost / float(len(ENERGY_YEARS))


def wo_growth(values_by_year: dict) -> float:
    first = values_by_year.get(WO_YEARS[0], 0.0)
    last = values_by_year.get(WO_YEARS[-1], 0.0)
    if first <= 0 or last <= 0 or last < first:
        return 0.0
    span = WO_YEARS[-1] - WO_YEARS[0]
    cagr = (last / first) ** (1.0 / span) - 1.0
    if cagr < 0:
        return 0.0
    return min(cagr, MAX_WO_GROWTH)


def load_work_orders(path: Path):
    """Simulated emergency and high-priority tickets, priced with a public wage."""
    # building -> trade -> year -> cost. trade "*" is the all-trades total.
    buckets = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    for row in read_csv(path):
        if (row.get("SOURCE") or "").strip().upper() not in {"", "SIMULATED"}:
            pass
        priority = (row.get("PRIORITY") or "").strip()
        if priority not in {"Emergency", "High"}:
            continue
        year_text = (row.get("DATE_OPENED") or "")[:4]
        if not year_text.isdigit():
            continue
        year = int(year_text)
        if year not in WO_YEARS:
            continue
        bid = (row.get("BUILDING_ID") or "").strip()
        trade = (row.get("TRADE") or "").strip()
        material = num(row.get("MATERIAL_COST_USD")) or 0.0
        hours = num(row.get("LABOR_HOURS")) or 0.0
        cost = material + hours * LABOR_WAGE_USD_PER_HOUR
        buckets[bid][trade][year] += cost
        buckets[bid]["*"][year] += cost

    def summarize(year_map):
        annual = sum(year_map.get(y, 0.0) for y in WO_YEARS) / float(len(WO_YEARS))
        return {"annual": annual, "growth": wo_growth(year_map)}

    stats = {}
    for bid, trades in buckets.items():
        stats[bid] = {trade: summarize(years) for trade, years in trades.items()}
    return stats


def load_msba(path: Path):
    rows = []
    for row in read_csv(path):
        label = row.get("DISTRICT_AND_SCHOOL_AS_PRINTED") or ""
        if "boston" not in label.lower() and "Boston" not in label:
            # The column mashes district and school; Boston also appears mid-string.
            if "boston" not in label.lower():
                continue
        rows.append(
            {
                "msba_id": (row.get("MSBA_ID") or "").strip(),
                "name": label.strip(),
                "phase": (row.get("Project_Phase") or "").strip(),
                "type": (row.get("Project_Type") or "").strip(),
                "scope": (row.get("Project_Scope") or "").strip(),
                "soi": (row.get("SOI") or "").strip(),
            }
        )
    return rows


def building_ops_annual(bid, spec, buildings, energy, wo_stats, price_per_kbtu, benchmark_eui):
    """One building's annual operating pieces for this project, after capture shares."""
    rec = buildings.get(bid)
    result = {
        "building_id": bid,
        "school_name": display_name(rec) if rec else bid,
        "energy_premium_annual_usd": 0.0,
        "energy_cost_annual_usd": 0.0,
        "energy_source": None,
        "work_order_annual_usd": 0.0,
        "work_order_growth": 0.0,
        "ghg_kg": rec["ghg_kg"] if rec else None,
        "gsf": rec["gsf"] if rec else None,
        "eui": rec["eui"] if rec else None,
        "berdo_shared_with": rec["berdo_shared_with"] if rec else [],
    }
    if rec is None:
        return result
    capture = spec["energy_capture"]
    invoice = energy.get(bid)
    eui = rec["eui"]
    eui_from_invoices = False
    if (not eui) and invoice and invoice["annual_kbtu"] and rec["gsf"]:
        candidate = invoice["annual_kbtu"] / rec["gsf"]
        # A school site EUI outside this band is a mixed meter or a unit problem, not a benchmark.
        if 15 <= candidate <= 250:
            eui = candidate
            eui_from_invoices = True
    result["eui"] = eui
    if capture > 0 and eui and eui > benchmark_eui:
        gap = 1.0 - (benchmark_eui / eui)
        if invoice and invoice["annual_usd"] > 0:
            result["energy_cost_annual_usd"] = invoice["annual_usd"]
            result["energy_premium_annual_usd"] = invoice["annual_usd"] * gap * capture
            sites = ", ".join(sorted(set(invoice["sites"])))
            if eui_from_invoices:
                result["energy_source"] = (
                    f"utility invoices 2023-2025, site {sites}; site EUI computed from those "
                    "bills because the 2023 BERDO EUI is blank"
                )
            else:
                result["energy_source"] = f"utility invoices 2023-2025, site {sites}"
        elif rec["gsf"] and price_per_kbtu:
            estimated = eui * rec["gsf"] * price_per_kbtu
            result["energy_cost_annual_usd"] = estimated
            result["energy_premium_annual_usd"] = estimated * gap * capture
            result["energy_source"] = (
                "no utility site match; BERDO 2023 site EUI times floor area times the "
                "district 2023-2025 average energy price per kBtu"
            )
    elif capture > 0 and eui and eui <= benchmark_eui:
        result["energy_source"] = (
            "2023 site EUI is already at or below the efficient-building benchmark, so the energy premium is zero"
        )
    factor = spec["wo_factor"]
    if factor > 0 and spec["wo_mode"] != "none":
        stats = wo_stats.get(bid, {})
        if spec["wo_mode"] == "all":
            chosen = [stats.get("*", {"annual": 0.0, "growth": 0.0})]
        else:
            chosen = [stats.get(trade, {"annual": 0.0, "growth": 0.0}) for trade in spec["wo_trades"]]
        annual = sum(item["annual"] for item in chosen) * factor
        weight = sum(item["annual"] for item in chosen)
        growth = 0.0
        if weight > 0:
            growth = sum(item["annual"] * item["growth"] for item in chosen) / weight
        result["work_order_annual_usd"] = annual
        result["work_order_growth"] = growth
    return result


def berdo_cost(op, capture: float, midpoint: float, years: int) -> float:
    if capture <= 0 or not op["ghg_kg"] or not op["gsf"]:
        return 0.0
    start = int(math.floor(midpoint))
    total = 0.0
    for offset in range(years):
        year = start + offset
        standard = berdo_standard(year, op["gsf"])
        if standard is None:
            continue
        actual_mt = op["ghg_kg"] / 1000.0
        limit_mt = standard * op["gsf"] / 1000.0
        excess = actual_mt - limit_mt
        if excess > 0:
            total += excess * BERDO_ACP_USD_PER_MT * capture
    return total


def round_parts(amounts, target):
    rounded = [money(a) for a in amounts]
    drift = target - sum(rounded)
    if rounded and drift:
        index = max(range(len(rounded)), key=lambda i: rounded[i])
        rounded[index] += drift
    return rounded


def load_agent_e_berdo():
    """Optional. Use Agent E only when a file clearly gives a building-level ACP."""
    folder = ROOT / "output" / "enrichment"
    if not folder.exists():
        return {}, "output/enrichment was not present. BERDO is calculated here from the 2023 school energy reports and the BERDO ordinance."
    found = {}
    used_file = None
    for path in sorted(folder.rglob("*.json")):
        try:
            payload = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        rows = payload
        if isinstance(payload, dict):
            rows = payload.get("buildings") or payload.get("projects") or payload.get("records") or []
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict) or "building_id" not in row:
                continue
            acp = row.get("annual_acp_usd", row.get("berdo_acp_annual_usd"))
            if acp is None:
                continue
            found[row["building_id"]] = float(acp)
            used_file = str(path.relative_to(ROOT))
    if found:
        return found, f"Used annual BERDO payments from {used_file} for {len(found)} buildings. The tightening schedule is still applied from the ordinance."
    return {}, "output/enrichment had no building-level annual_acp_usd field. BERDO is calculated in this pipeline."


def reconcile_agent_a(project_ids, capital_by_id):
    path = ROOT / "output" / "projects.json"
    if not path.exists():
        return {
            "status": "not_present",
            "detail": (
                "output/projects.json was not on disk when this file was generated. "
                "project_id values are the FY27 capital plan project_number codes (for example CPS25051)."
            ),
        }
    try:
        payload = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        return {"status": "unreadable", "detail": str(exc)}
    theirs = payload.get("projects") or []
    their_ids = {p.get("project_id") for p in theirs}
    missing_here = sorted(their_ids - project_ids)
    missing_there = sorted(project_ids - their_ids)
    budget_deltas = []
    for project in theirs:
        pid = project.get("project_id")
        if pid not in capital_by_id:
            continue
        cost = (project.get("cost") or {}).get("capital_plan_usd")
        if cost is None:
            continue
        if abs(float(cost) - capital_by_id[pid]) > 1:
            budget_deltas.append(
                {"project_id": pid, "agent_a_usd": cost, "cost_model_usd": capital_by_id[pid]}
            )
    their_sum = None
    if theirs and all((p.get("cost") or {}).get("capital_plan_usd") is not None for p in theirs):
        their_sum = sum(float(p["cost"]["capital_plan_usd"]) for p in theirs)
    return {
        "status": "compared",
        "agent_a_project_count": len(theirs),
        "ids_only_in_agent_a": missing_here,
        "ids_only_in_cost_model": missing_there,
        "capital_plan_usd_mismatches": budget_deltas[:25],
        "agent_a_capital_plan_sum_usd": their_sum,
        "agent_a_budget_total_usd": payload.get("budget_total_usd"),
    }


def main():
    data = schools_dir()
    buildings = load_buildings(data / "DERIVED_school_buildings.csv")
    plan = load_capital_plan(data / "PUBLIC_capital_plan_fy27.csv")
    energy, price_per_kbtu, unknown_energy_annual = load_energy(data / "PUBLIC_energy_monthly_bps.csv")
    wo_stats = load_work_orders(data / "SIMULATED_work_orders.csv")
    msba_rows = load_msba(data / "DERIVED_msba_project_list.csv")
    agent_e, agent_e_note = load_agent_e_berdo()

    euis = [rec["eui"] for rec in buildings.values() if rec["eui"]]
    benchmark_eui = percentile(euis, 0.10)
    # Sanity check on the GHG unit. Values that are really metric tons would
    # imply thousands of kg per square foot. Kilograms land near 3 to 15.
    intensities = [
        rec["ghg_kg"] / rec["gsf"]
        for rec in buildings.values()
        if rec["ghg_kg"] and rec["gsf"]
    ]
    median_intensity = percentile(intensities, 0.50)
    if not 1 < median_intensity < 40:
        raise SystemExit(
            f"BERDO GHG intensity looks wrong (median {median_intensity:.1f} kg/sf). "
            "Refusing to price penalties until the unit is checked."
        )

    unknown_ids = sorted(set(PROJECT_META) - {p["project_id"] for p in plan})
    missing_meta = [p["project_id"] for p in plan if p["project_id"] not in PROJECT_META]

    projects_out = []
    internal = []
    for raw in plan:
        spec = PROJECT_META.get(raw["project_id"]) or meta(
            notes=("This project number was not in the hand-checked crosswalk. Escalation only.",)
        )
        if raw["project_id"] not in PROJECT_META:
            spec = meta(schedule="other", project_type="other", notes=spec["notes"])
        mid = midpoint_year(raw["status"], spec["schedule"])
        gross_now = escalate(raw["capital_plan_usd"], mid)
        gsf_for_cap = 0.0
        for bid in spec["buildings"]:
            rec = buildings.get(bid)
            if rec and rec["gsf"]:
                gsf_for_cap += rec["gsf"]
        reimb_now, cap_bound = reimbursement(gross_now, spec["msba"], gsf_for_cap)

        ops = [
            building_ops_annual(bid, spec, buildings, energy, wo_stats, price_per_kbtu, benchmark_eui)
            for bid in spec["buildings"]
        ]
        # If Agent E published a current-year ACP, use it as the 2025-2029
        # payment and scale later years by how much tighter the standard is.
        # Only when we do not already have a kilograms figure. Prefer the
        # ordinance math when the building file has emissions.

        def horizon(years: int):
            gross = escalate(raw["capital_plan_usd"], mid, years)
            reimb, _capped = reimbursement(gross, spec["msba"], gsf_for_cap)
            city_escalation = (gross - reimb) - (gross_now - reimb_now)
            wo = 0.0
            # Growth is the cost-weighted average across this project's buildings.
            wo_annual = sum(op["work_order_annual_usd"] for op in ops)
            if wo_annual > 0:
                growth = sum(op["work_order_annual_usd"] * op["work_order_growth"] for op in ops) / wo_annual
                wo = geometric_sum(wo_annual, growth, years)
            energy_cost = years * sum(op["energy_premium_annual_usd"] for op in ops)
            berdo = 0.0
            for op in ops:
                if op["building_id"] in agent_e and spec["energy_capture"] > 0 and not op["ghg_kg"]:
                    # Flat published penalty, times years. No invented tightening.
                    berdo += agent_e[op["building_id"]] * spec["energy_capture"] * years
                else:
                    berdo += berdo_cost(op, spec["energy_capture"], mid, years)
            return {
                "gross": gross,
                "reimb": reimb,
                "city_escalation": max(0.0, city_escalation),
                "wo": wo,
                "energy": energy_cost,
                "berdo": berdo,
                "wo_annual": wo_annual,
            }

        horizons = {n: horizon(n) for n in (1, 3, 5)}
        names = []
        neighborhoods = []
        flags = []
        for bid in spec["buildings"]:
            rec = buildings.get(bid)
            if rec is None:
                flags.append(f"{bid} is not in DERIVED_school_buildings.csv")
                names.append(bid)
                continue
            names.append(display_name(rec))
            if rec["neighborhood"] and rec["neighborhood"] not in neighborhoods:
                neighborhoods.append(rec["neighborhood"])
        if not names:
            school_name = "; ".join(raw["locations"]) if raw["locations"] else raw["project_name"]
        else:
            # Keep order, drop duplicates.
            seen = set()
            unique_names = []
            for name in names:
                if name not in seen:
                    seen.add(name)
                    unique_names.append(name)
            school_name = "; ".join(unique_names)
        neighborhood = "; ".join(neighborhoods) if neighborhoods else None
        # Primary id for joins. Multi-building projects also list every id in building_ids.
        building_id = spec["buildings"][0] if spec["buildings"] else None

        notes = list(spec["notes"])
        if raw["row_count"] > 1:
            notes.append(
                f"The capital plan lists this project on {raw['row_count']} rows because it names more than one place. "
                "The budget is the same on each row and is counted once."
            )
        if raw["budget_rows_disagree"]:
            flags.append("location rows do not share one budget; the larger figure is used")
        if raw["status"] == "In Construction":
            notes.append("Status in the FY27 plan is In Construction.")
        if not raw["description"]:
            flags.append("capital plan project_description is blank")
        if len(spec["buildings"]) > 1:
            flags.append("multi-building project; operating costs use every id in building_ids")
        if spec["energy_capture"] > 0:
            for op in ops:
                rec = buildings.get(op["building_id"])
                if rec and not rec["eui"] and not op["energy_source"]:
                    flags.append(f"{op['building_id']} has no 2023 site EUI and no matched utility kBtu, so it has no energy premium")
                elif rec and rec["eui"] and rec["eui"] <= benchmark_eui:
                    flags.append(
                        f"{op['building_id']} 2023 site EUI {rec['eui']} is at or below the benchmark "
                        f"{benchmark_eui:.1f}, so its energy premium is zero"
                    )
        if spec["msba"]:
            notes.append(f"MSBA rate used: {spec['msba']['rate_label']}.")
            if cap_bound:
                notes.append("The MSBA dollars-per-square-foot funding limit reduces the reimbursable amount.")
            elif spec["msba"].get("apply_sf_cap"):
                notes.append(
                    "The January 2026 MSBA funding limit was checked against this building's floor area and does not reduce this appropriation."
                )
            notes.append(
                "The rate is applied to the escalated capital-plan amount. MSBA's final audit still removes ineligible costs such as legal fees, permit fees, financing, swing space, and land. Those are not broken out in the capital plan, so this grant is a planning estimate, not an approved Total Facilities Grant."
            )
        else:
            notes.append("No MSBA reimbursement is applied. The line is not an MSBA Core or Accelerated Repair project in this plan, or its scope is not an invited MSBA project.")

        energy_sources = sorted({op["energy_source"] for op in ops if op["energy_source"]})
        if energy_sources:
            notes.append("Energy premium source: " + "; ".join(energy_sources) + ".")
        shared = []
        for op in ops:
            if op["berdo_shared_with"] and spec["energy_capture"] > 0:
                shared.append(op["building_id"] + " shares a BERDO record with " + ", ".join(op["berdo_shared_with"]))
        if shared:
            notes.append("BERDO emissions were split by floor area because one reported total was joined to more than one building. " + "; ".join(shared) + ".")

        # 3-year drivers are the default stack. 1- and 5-year stacks are included too.
        def drivers_for(pack):
            parts = [
                (
                    "City share of construction escalation",
                    pack["city_escalation"],
                    ESCALATION_SOURCE,
                    False,
                ),
                (
                    "Emergency and high-priority repair work orders while the building waits",
                    pack["wo"],
                    "SIMULATED_work_orders.csv (Emergency and High, 2022-2025), hours priced with " + LABOR_SOURCE,
                    True,
                ),
                (
                    "Energy cost above a relatively efficient BPS building",
                    pack["energy"],
                    "PUBLIC_energy_monthly_bps.csv (2023-2025 electric, gas, and oil) and DERIVED_school_buildings.csv 2023 site EUI",
                    False,
                ),
                (
                    "BERDO alternative compliance payments while the building stays over the education standard",
                    pack["berdo"],
                    BERDO_SOURCE + "; emissions from DERIVED_school_buildings.csv GHG field (values are kilograms, despite the MT column name)",
                    False,
                ),
            ]
            kept = [p for p in parts if p[1] > 0.5]
            target = money(sum(p[1] for p in kept))
            rounded = round_parts([p[1] for p in kept], target)
            out = []
            for part, usd in zip(kept, rounded):
                if usd <= 0:
                    continue
                out.append(
                    {
                        "label": part[0],
                        "usd": usd,
                        "source": part[2],
                        "is_simulated": part[3],
                    }
                )
            return out, target

        delay_by_horizon = {}
        drivers_by_horizon = {}
        for years, key in ((1, "1yr"), (3, "3yr"), (5, "5yr")):
            stack, total = drivers_for(horizons[years])
            delay_by_horizon[key] = total
            drivers_by_horizon[key] = stack

        gross_r = money(gross_now)
        reimb_r = money(reimb_now)
        if reimb_r > gross_r:
            reimb_r = gross_r
        net_r = gross_r - reimb_r

        record = {
            "project_id": raw["project_id"],
            "project_name": raw["project_name"],
            "school_name": school_name,
            "building_id": building_id,
            "building_ids": list(spec["buildings"]),
            "neighborhood": neighborhood,
            "project_type": spec["project_type"],
            "publish_status": raw["status"],
            "sub_category": raw["sub_category"],
            "capital_plan_locations": raw["locations"],
            "project_description": raw["description"],
            "capital_plan_usd": money(raw["capital_plan_usd"]),
            "expended_usd": money(raw["expended_usd"]),
            "escalated_usd": gross_r,
            "midpoint_year": round(mid, 2),
            "msba_eligible": bool(spec["msba"]),
            "msba_in_pipeline": bool(spec["msba"] and spec["msba"]["in_pipeline"]),
            "msba_program": spec["msba"]["program"] if spec["msba"] else None,
            "msba_reimbursement_rate": spec["msba"]["rate"] if spec["msba"] else 0.0,
            "msba_reimbursement_usd": reimb_r,
            "net_city_cost_usd": net_r,
            "cost_of_delay_usd": delay_by_horizon,
            "delay_drivers": drivers_by_horizon["3yr"],
            "delay_drivers_by_horizon": drivers_by_horizon,
            "escalated_if_delayed_usd": {k: money(horizons[n]["gross"]) for n, k in ((1, "1yr"), (3, "3yr"), (5, "5yr"))},
            "data_flags": flags,
            "notes": notes,
            "operating_by_building": [
                {
                    "building_id": op["building_id"],
                    "school_name": op["school_name"],
                    "energy_cost_annual_usd": money(op["energy_cost_annual_usd"]),
                    "energy_premium_annual_usd": money(op["energy_premium_annual_usd"]),
                    "site_eui_used": round(op["eui"], 1) if op.get("eui") else None,
                    "energy_source": op["energy_source"],
                    "work_order_annual_usd": money(op["work_order_annual_usd"]),
                    "work_order_growth_rate": round(op["work_order_growth"], 4),
                }
                for op in ops
            ],
            "sources": [
                "data/schools/PUBLIC_capital_plan_fy27.csv",
                "data/schools/DERIVED_school_buildings.csv",
                "data/schools/DERIVED_msba_project_list.csv",
                "data/schools/PUBLIC_energy_monthly_bps.csv",
                "data/schools/SIMULATED_work_orders.csv",
                "data/schools/rules/PUBLIC_963_cmr_2_msba_regulations.pdf",
            ],
        }
        projects_out.append(record)
        berdo_table = berdo_by_start_year(ops, spec["energy_capture"], mid)
        base_start = int(math.floor(mid))
        target_berdo = horizons[3]["berdo"]
        if berdo_table.get(base_start, 0) > 0:
            scale = target_berdo / berdo_table[base_start]
            berdo_table = {year: value * scale for year, value in berdo_table.items()}
        else:
            berdo_table[base_start] = target_berdo
        cap_usd = None
        if spec["msba"] and spec["msba"].get("apply_sf_cap") and gsf_for_cap > 0:
            cap_usd = funding_cap_usd(gsf_for_cap)
        internal.append(
            {
                "spec": spec,
                "record": record,
                "horizons": horizons,
                "ops": ops,
                "capital": raw["capital_plan_usd"],
                "midpoint": mid,
                "status": raw["status"],
                "gsf": gsf_for_cap,
                "cap_usd": cap_usd,
                "energy_3yr": horizons[3]["energy"],
                "wo_3yr": horizons[3]["wo"],
                "berdo_table": berdo_table,
            }
        )

    # Rank by 3-year cost of delay, highest first. Ties break on project_id.
    ranked = sorted(projects_out, key=lambda p: (-p["cost_of_delay_usd"]["3yr"], p["project_id"]))
    for index, project in enumerate(ranked, start=1):
        project["cost_of_delay_3yr_rank"] = index

    # Building operating costs can sit on more than one project. The deduped
    # total keeps escalation on every project and keeps each building's
    # operating cost on the single project where that cost is largest.
    best = {}
    for entry in internal:
        pid = entry["record"]["project_id"]
        pack = entry["horizons"][3]
        # Split the 3-year operating total back across buildings by their annual shares.
        energy_annual = sum(op["energy_premium_annual_usd"] for op in entry["ops"]) or 0.0
        wo_annual = sum(op["work_order_annual_usd"] for op in entry["ops"]) or 0.0
        for op in entry["ops"]:
            e_share = (op["energy_premium_annual_usd"] / energy_annual) if energy_annual else 0.0
            w_share = (op["work_order_annual_usd"] / wo_annual) if wo_annual else 0.0
            # BERDO is not stored per building on the horizon. Recompute the 3-year piece.
            b3 = berdo_cost(op, entry["spec"]["energy_capture"], entry["record"]["midpoint_year"], 3)
            score = pack["energy"] * e_share + pack["wo"] * w_share + b3
            current = best.get(op["building_id"])
            if current is None or score > current[0]:
                best[op["building_id"]] = (score, pid)

    deduped_3yr = 0
    for entry in internal:
        pid = entry["record"]["project_id"]
        pack = entry["horizons"][3]
        deduped_3yr += pack["city_escalation"]
        energy_annual = sum(op["energy_premium_annual_usd"] for op in entry["ops"]) or 0.0
        wo_annual = sum(op["work_order_annual_usd"] for op in entry["ops"]) or 0.0
        for op in entry["ops"]:
            if best.get(op["building_id"], (0, None))[1] != pid:
                continue
            e_share = (op["energy_premium_annual_usd"] / energy_annual) if energy_annual else 0.0
            w_share = (op["work_order_annual_usd"] / wo_annual) if wo_annual else 0.0
            b3 = berdo_cost(op, entry["spec"]["energy_capture"], entry["record"]["midpoint_year"], 3)
            deduped_3yr += pack["energy"] * e_share + pack["wo"] * w_share + b3

    active_uncovered = []
    for row in msba_rows:
        if row["phase"] in ACTIVE_MSBA_PHASES_EXCLUDED or not row["phase"]:
            continue
        if row["msba_id"] in COVERED_MSBA_IDS:
            continue
        active_uncovered.append(
            f"{row['name']} ({row['type']}, {row['scope'] or 'scope not parsed'}, phase {row['phase']}, id {row['msba_id']})"
        )

    data_problems = [
        (
            "PUBLIC_capital_plan_fy27.csv has 51 Boston Public Schools rows and 39 project numbers. "
            "Multi-site projects repeat the full total_budget on every row. Summing the rows produces "
            f"${sum(p['capital_plan_usd'] for p in projects_out) and 0}. "
            "This model counts each project number once. "
            "SIMULATED_district_context.json says 51 projects and $659,927,256, which is the double-counted row sum. "
            "The unduplicated capital-plan total is the sum in totals.capital_plan_usd. "
            "The $605 million figure used in the product brief is neither of those totals."
        ),
        (
            "DERIVED_school_buildings.csv names the 2023 greenhouse-gas field GHG_MTCO2E_2023, but the values "
            f"match kilograms, not metric tons (median about {median_intensity:.1f} kg per square foot, "
            "which is the right range for a Boston school, and they match energy_berdo 2023 estimated totals). "
            "Penalties divide by 1,000 to reach metric tons. Treating the column as metric tons would overstate BERDO about a thousand-fold."
        ),
        (
            "Some buildings share one BERDO energy and emissions total (same EUI and same GHG copied onto each). "
            "Emissions used for penalties are split by floor area. Pairs include Madison Park with the O'Bryant, "
            "Muñiz with Mission Hill, and the two West Roxbury complex buildings."
        ),
        (
            "Utility invoices include a large 'Unknown' site "
            f"(about ${money(unknown_energy_annual):,} per year in 2023-2025 electric, gas, and oil) plus non-school accounts. "
            "That spend is not assigned to a project."
        ),
        (
            "SIMULATED_work_orders.csv is synthetic. Repair costs in the delay drivers are simulated tickets priced with a real Boston maintenance wage, and they are flagged is_simulated true. "
            "They are not a real work-order history."
        ),
        (
            "SIMULATED_cost_options.csv is not used for dollars. It is a 2026 exercise price, not a BPS or MSBA estimate. "
            "Durations in that file (about 1-2 years for repairs, 2-3 for renovations, 4-5 for replacement) are the reason the midpoint schedule uses 1.5, 3, and 4.5 years."
        ),
        (
            "Boston's reimbursement rates are not in the local MSBA csv. They are the rates posted on MSBA's Boston project list. "
            "The local file is used for pipeline membership, phase, and scope."
        ),
        (
            "Ruth Batson Academy's MSBA ID points at the McCormack building (DESE 00350179, BPS-068). "
            "The SY2026 school name Ruth Batson Academy is on BPS-110A. The design line is joined to BPS-068 and the conflict is flagged on the project."
        ),
        (
            "South Boston Education Complex, the Dorchester Field House, Boston Collaborative High School, and the Roxbury elementary study site are not clean keys in the building master file."
        ),
        (
            "Active MSBA pipeline schools with no dedicated FY27 capital-plan project: "
            + ("; ".join(active_uncovered) if active_uncovered else "none")
            + ". The $50 million Accelerated Repair reserve may be intended to cover some of these. It is not school-specific, so their reimbursement is not booked twice."
        ),
        (
            "A building can appear in more than one project (the John F. Kennedy is on the geothermal project, the roof project, and the fire-alarm project). "
            "Adding cost_of_delay_usd across projects double-counts those operating bills. "
            "totals.cost_of_delay_3yr_usd is the straight sum. "
            "totals.cost_of_delay_3yr_buildings_once_usd keeps each building's operating cost on only one project."
        ),
        (
            "Several capital-plan descriptions are blank (shown as NaN in the file), including some Accelerated Repair lines whose scope is known only from the MSBA list."
        ),
        (
            "DESE_SCHOOL_NAME_SY2026 does not always match the building. Kenny (BPS-037) and UP Academy Holland (BPS-121) both carry the DESE name Holland Elementary School and code 350167. "
            "School names in this file use the BuildBPS building name so a project stays attached to the building the capital plan is talking about."
        ),
        (
            "The Adams capital-plan line is about $20.0 million. MSBA's posted estimated grant for the Adams window project is about $10 to $10.5 million, so part of the city line may be outside the MSBA scope. Reimbursement here is still the posted 58.94 percent rate times the escalated line."
        ),
        (
            "Work-order years 2021 and 2026 are partial (the file runs December 2021 through November 2026). The trend uses complete years 2022-2025 only."
        ),
        (
            "An August 19, 2026 MSBA staff memo recommends higher funding limits effective January 1, 2027 ($625 per square foot for the building and $75 for sitework). "
            "This model uses the limits already in effect on January 1, 2026, because the August 2026 board vote was not in the local source set."
        ),
    ]
    # Fix the clumsy first data problem now that we know the sum.
    unduplicated = sum(p["capital_plan_usd"] for p in projects_out)
    row_sum = 0.0
    # Recompute raw row sum from the plan objects via expended? We didn't keep row sum.
    # capital_plan on each project is already deduped. State the known double count from the file read.
    data_problems[0] = (
        "PUBLIC_capital_plan_fy27.csv has 51 Boston Public Schools rows and "
        f"{len(projects_out)} project numbers. Multi-site projects repeat the full total_budget on every row. "
        "Summing every row double-counts those projects and produces $659,927,256, which is the figure in "
        "SIMULATED_district_context.json (it says 51 projects). "
        f"Counted once, the {len(projects_out)} projects total ${unduplicated:,.0f}. "
        "The $605 million figure in the product brief matches neither total. This model uses the unduplicated project-number total."
    )

    assumptions = [
        {
            "key": "construction_escalation_rate",
            "label": "Annual school-construction escalation applied from calendar 2026 to the midpoint, and again for each year of delay",
            "value": ESCALATION_RATE,
            "unit": "share per year",
            "source": ESCALATION_SOURCE,
            "is_simulated": False,
        },
        {
            "key": "escalation_base_year",
            "label": "Year the capital-plan dollars are treated as current",
            "value": int(BASE_YEAR),
            "unit": "calendar year",
            "source": "FY27-31 capital plan (PUBLIC_capital_plan_fy27.csv), read as current dollars in 2026",
            "is_simulated": False,
        },
        {
            "key": "msba_planning_escalation_rate_not_applied",
            "label": "MSBA staff planning assumption for future construction-cost growth. Shown for comparison. Not used in the dollars.",
            "value": 0.0325,
            "unit": "share per year",
            "source": "MSBA Project Funding Level Policy memo, August 20, 2025, Table 1, FY26 assumption 'Escalation in Future Construction Costs' 3.25 percent",
            "is_simulated": False,
        },
        {
            "key": "msba_statutory_base_points",
            "label": "Statutory starting point for every Massachusetts district. Boston's applied rate is higher than this because of income, property wealth, and poverty factors.",
            "value": 31,
            "unit": "percentage points",
            "source": "M.G.L. c. 70B, § 10, as summarized in rules/PUBLIC_963_cmr_2_msba_regulations.pdf section 2.10 and in context/PUBLIC_massinc_fixing_the_foundation_2025-10.pdf",
            "is_simulated": False,
        },
        {
            "key": "boston_arp_reimbursement_rate",
            "label": "Boston reimbursement rate applied to Accelerated Repair lines and the ARP reserve",
            "value": MSBA_RATE_ARP_2024,
            "unit": "share of escalated capital-plan amount",
            "source": MSBA_LIST_SOURCE + ". 58.94 percent on the 2024 repair projects.",
            "is_simulated": False,
        },
        {
            "key": "boston_madison_park_reimbursement_rate",
            "label": "Rate applied to the Madison Park Core line",
            "value": MSBA_RATE_MADISON_PARK,
            "unit": "share of escalated capital-plan amount",
            "source": MSBA_LIST_SOURCE + ". MSBA ID 202500350537.",
            "is_simulated": False,
        },
        {
            "key": "boston_ruth_batson_reimbursement_rate",
            "label": "Rate applied to the Ruth Batson Core design line",
            "value": MSBA_RATE_RUTH_BATSON,
            "unit": "share of escalated capital-plan amount",
            "source": MSBA_LIST_SOURCE + ". MSBA ID 202400350179. Matches the posted $1,547,250 grant on a $2,500,000 budget.",
            "is_simulated": False,
        },
        {
            "key": "boston_shaw_taylor_reimbursement_rate",
            "label": "Rate applied to the Shaw-Taylor Core feasibility line",
            "value": MSBA_RATE_SHAW,
            "unit": "share of escalated capital-plan amount",
            "source": MSBA_LIST_SOURCE + ". MSBA ID 202300350014. 58.31 percent of $2,200,000 is $1,282,820.",
            "is_simulated": False,
        },
        {
            "key": "msba_incentive_points_not_added",
            "label": "Extra points MSBA may award later (renovation up to 5, maintenance up to 2, energy efficiency up to 3, indoor air up to 1). Not added on top of the posted rates.",
            "value": 0,
            "unit": "percentage points added by this model",
            "source": "963 CMR 2.10(3) in rules/PUBLIC_963_cmr_2_msba_regulations.pdf. No category can exceed 6 points. The total of incentive points cannot exceed 18. The maximum rate is 80 percent.",
            "is_simulated": False,
        },
        {
            "key": "msba_building_funding_limit",
            "label": "MSBA building-cost funding limit",
            "value": MSBA_BUILDING_USD_PER_SF,
            "unit": "usd per eligible square foot",
            "source": MSBA_CAP_SOURCE,
            "is_simulated": False,
        },
        {
            "key": "msba_sitework_allowance",
            "label": "MSBA sitework allowance (12 percent of the building funding limit)",
            "value": MSBA_SITE_USD_PER_SF,
            "unit": "usd per eligible square foot",
            "source": MSBA_CAP_SOURCE + ". MassInc's 2025 report also notes the site cap rises to 12 percent in 2026 (context/PUBLIC_massinc_fixing_the_foundation_2025-10.pdf).",
            "is_simulated": False,
        },
        {
            "key": "msba_soft_cost_cap",
            "label": "Soft costs above this share of construction cost are not reimbursed",
            "value": MSBA_SOFT_COST_CAP,
            "unit": "share of construction cost",
            "source": "963 CMR 2.09 in rules/PUBLIC_963_cmr_2_msba_regulations.pdf",
            "is_simulated": False,
        },
        {
            "key": "msba_demolition_abatement_allowance",
            "label": "Demolition and abatement allowance included in the funding-limit check",
            "value": MSBA_DEMO_USD_PER_SF,
            "unit": "usd per existing square foot",
            "source": MSBA_CAP_SOURCE,
            "is_simulated": False,
        },
        {
            "key": "energy_benchmark_site_eui",
            "label": "Renovated-building energy target: 10th percentile of BPS 2023 site EUI. A project is credited with closing this gap only for the share of energy its scope can touch.",
            "value": round(benchmark_eui, 2),
            "unit": "kBtu per square foot per year",
            "source": "DERIVED_school_buildings.csv column SITE_EUI_KBTU_SF_2023, 10th percentile of buildings with a reported EUI",
            "is_simulated": False,
        },
        {
            "key": "energy_price_per_kbtu",
            "label": "District average energy price, used only when a building has BERDO EUI and no matched utility account",
            "value": round(price_per_kbtu, 5),
            "unit": "usd per kBtu",
            "source": "PUBLIC_energy_monthly_bps.csv, 2023-2025 electric kWh, gas therms, and #2 oil gallons, converted to kBtu",
            "is_simulated": False,
        },
        {
            "key": "energy_capture_full_renovation",
            "label": "Share of the EUI gap credited to a full Core renovation or equivalent whole-building project",
            "value": 0.70,
            "unit": "share of excess energy",
            "source": "Planning judgment recorded in costmodel/METHOD.md. Not a metered savings figure.",
            "is_simulated": False,
        },
        {
            "key": "energy_capture_envelope_or_windows",
            "label": "Share of the EUI gap credited to a roof, window, or envelope project",
            "value": 0.25,
            "unit": "share of excess energy",
            "source": "Planning judgment recorded in costmodel/METHOD.md.",
            "is_simulated": False,
        },
        {
            "key": "energy_capture_hvac",
            "label": "Share of the EUI gap credited to an HVAC or geothermal project",
            "value": 0.50,
            "unit": "share of excess energy",
            "source": "Planning judgment recorded in costmodel/METHOD.md.",
            "is_simulated": False,
        },
        {
            "key": "energy_capture_roof_and_heat_pump",
            "label": "Share of the EUI gap credited to a combined roof and heat-pump project",
            "value": 0.55,
            "unit": "share of excess energy",
            "source": "Planning judgment recorded in costmodel/METHOD.md.",
            "is_simulated": False,
        },
        {
            "key": "berdo_acp",
            "label": "Alternative compliance payment for emissions over the education standard",
            "value": BERDO_ACP_USD_PER_MT,
            "unit": "usd per metric ton CO2e",
            "source": BERDO_SOURCE,
            "is_simulated": False,
        },
        {
            "key": "berdo_education_standard_kg_per_sf",
            "label": "Education emissions standards by period",
            "value": "3.9 through 2029; 2.4 through 2034; 1.8 through 2039; 1.2 through 2044; 0.6 through 2049; 0 from 2050",
            "unit": "kgCO2e per square foot per year",
            "source": BERDO_SOURCE + ". Buildings under 20,000 sf are not covered. Buildings from 20,000 to 34,999 sf are not covered until 2030.",
            "is_simulated": False,
        },
        {
            "key": "work_order_labor_wage",
            "label": "Wage used to price simulated labor hours. Benefits are not included.",
            "value": LABOR_WAGE_USD_PER_HOUR,
            "unit": "usd per hour",
            "source": LABOR_SOURCE,
            "is_simulated": False,
        },
        {
            "key": "work_order_growth_cap",
            "label": "Maximum annual growth applied to a building's emergency and high-priority repair bill. The growth rate is the building's own 2022-2025 rise, or zero if the bill did not rise.",
            "value": MAX_WO_GROWTH,
            "unit": "share per year",
            "source": "Cap chosen so a four-year simulated series cannot explode. The underlying tickets are SIMULATED_work_orders.csv.",
            "is_simulated": True,
        },
        {
            "key": "work_order_avoided_share_full_renovation",
            "label": "Share of emergency and high-priority tickets a full renovation is assumed to retire",
            "value": 0.75,
            "unit": "share of simulated ticket cost",
            "source": "Planning judgment. Some tickets (grounds, minor repairs) continue after a renovation. Recorded in costmodel/METHOD.md.",
            "is_simulated": True,
        },
        {
            "key": "agent_e_berdo",
            "label": "Whether Agent E's enrichment file replaced the BERDO calculation",
            "value": agent_e_note,
            "unit": "note",
            "source": "output/enrichment/ if present at run time",
            "is_simulated": False,
        },
    ]
    uncertainty = apply_uncertainty(projects_out, internal, ROOT)
    assumptions.extend(uncertainty["assumptions"])

    totals = {
        "project_count": len(projects_out),
        "source_row_count": sum(1 for _ in []),  # filled below
        "capital_plan_usd": sum(p["capital_plan_usd"] for p in projects_out),
        "escalated_usd": sum(p["escalated_usd"] for p in projects_out),
        "msba_reimbursement_usd": sum(p["msba_reimbursement_usd"] for p in projects_out),
        "net_city_cost_usd": sum(p["net_city_cost_usd"] for p in projects_out),
        "cost_of_delay_1yr_usd": sum(p["cost_of_delay_usd"]["1yr"] for p in projects_out),
        "cost_of_delay_3yr_usd": sum(p["cost_of_delay_usd"]["3yr"] for p in projects_out),
        "cost_of_delay_5yr_usd": sum(p["cost_of_delay_usd"]["5yr"] for p in projects_out),
        "cost_of_delay_3yr_buildings_once_usd": money(deduped_3yr),
        "msba_eligible_project_count": sum(1 for p in projects_out if p["msba_eligible"]),
        "msba_pipeline_project_count": sum(1 for p in projects_out if p["msba_in_pipeline"]),
        "expended_usd": sum(p["expended_usd"] for p in projects_out),
        "uncertainty": uncertainty["plan"],
    }
    # source rows: re-read count is already known as 51 for this file. Compute from row_count stored? not stored.
    # Use 51 only if it matches a fresh count.
    row_count = 0
    for row in read_csv(data / "PUBLIC_capital_plan_fy27.csv"):
        if (row.get("department") or "").strip() == "Boston Public Schools":
            row_count += 1
    totals["source_row_count"] = row_count

    payload = {
        "generated_at": iso_now(),
        "schema_version": "1",
        "description": (
            "For each FY27 Boston Public Schools capital project: escalated cost at the construction midpoint, "
            "expected MSBA reimbursement, net cost to the city, and the cost of waiting 1, 3, and 5 years. "
            "Read costmodel/METHOD.md before using the numbers in a public meeting."
        ),
        "assumptions": assumptions,
        "projects": projects_out,
        "totals": totals,
        "data_problems": data_problems,
        "agent_a_reconciliation": reconcile_agent_a(
            {p["project_id"] for p in projects_out},
            {p["project_id"]: p["capital_plan_usd"] for p in projects_out},
        ),
        "agent_e_berdo": agent_e_note,
    }

    # Identities a reviewer can check without re-reading the method.
    errors = []
    if len(projects_out) != 39:
        errors.append(f"expected 39 projects, found {len(projects_out)}")
    if len({p['project_id'] for p in projects_out}) != len(projects_out):
        errors.append("duplicate project_id")
    for project in projects_out:
        if project["net_city_cost_usd"] != project["escalated_usd"] - project["msba_reimbursement_usd"]:
            errors.append(f"net identity failed for {project['project_id']}")
        if project["msba_reimbursement_usd"] < 0 or project["escalated_usd"] < project["capital_plan_usd"] * 0.5:
            errors.append(f"suspicious dollars for {project['project_id']}")
        driver_sum = sum(d["usd"] for d in project["delay_drivers"])
        if driver_sum != project["cost_of_delay_usd"]["3yr"]:
            errors.append(
                f"3-year drivers {driver_sum} != delay {project['cost_of_delay_usd']['3yr']} for {project['project_id']}"
            )
        if not project["msba_eligible"] and project["msba_reimbursement_usd"] != 0:
            errors.append(f"reimbursement on ineligible project {project['project_id']}")
        for bid in project["building_ids"]:
            if bid not in buildings:
                errors.append(f"{project['project_id']} building {bid} missing from master file")
    if unknown_ids:
        errors.append("meta ids not in the capital plan: " + ", ".join(unknown_ids))
    if totals["capital_plan_usd"] != sum(p["capital_plan_usd"] for p in projects_out):
        errors.append("total capital mismatch")
    if errors:
        raise SystemExit("cost model failed checks:\n- " + "\n- ".join(errors))

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2) + "\n")

    print(f"Wrote {OUTPUT_PATH}")
    print(f"Projects: {totals['project_count']} (from {totals['source_row_count']} rows)")
    print(f"Capital plan (unduplicated): ${totals['capital_plan_usd']:,.0f}")
    print(f"Escalated at midpoint:      ${totals['escalated_usd']:,.0f}")
    print(f"MSBA reimbursement:         ${totals['msba_reimbursement_usd']:,.0f}")
    print(f"Net city cost:              ${totals['net_city_cost_usd']:,.0f}")
    print(
        "Cost of delay 1/3/5 yr:     "
        f"${totals['cost_of_delay_1yr_usd']:,.0f} / "
        f"${totals['cost_of_delay_3yr_usd']:,.0f} / "
        f"${totals['cost_of_delay_5yr_usd']:,.0f}"
    )
    print(f"3-year delay, buildings once: ${totals['cost_of_delay_3yr_buildings_once_usd']:,.0f}")
    plan = totals["uncertainty"]
    net_band = plan["net_city_cost_usd"]
    print(
        "Funded-list net cost P10/P50/P90: "
        f"${net_band['p10']:,.0f} / ${net_band['p50']:,.0f} / ${net_band['p90']:,.0f}"
    )
    print(
        "P(funded gross escalated > "
        f"${plan['envelope_usd']:,.0f}): {plan['probability_gross_escalated_exceeds_envelope']:.1%}"
    )
    print(f"Energy benchmark EUI p10: {benchmark_eui:.2f} kBtu/sf")
    print(f"District energy price: ${price_per_kbtu:.5f}/kBtu")
    print("Highest 3-year cost of delay:")
    for project in ranked[:8]:
        print(
            f"  {project['cost_of_delay_3yr_rank']:2}. {project['project_id']} "
            f"{project['project_name'][:48]:48} ${project['cost_of_delay_usd']['3yr']:>12,.0f}"
        )
    if missing_meta:
        print("Projects without a hand-checked crosswalk:", ", ".join(missing_meta))


if __name__ == "__main__":
    main()
