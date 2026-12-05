"""Hand-checked crosswalk from each FY27 BPS project number to buildings.

The capital plan does not carry BUILDING_ID. Names below were matched to
DERIVED_school_buildings.csv (BuildBPS name, historical name, or DESE name).
Anything still ambiguous is called out in notes so a planner can see it.
"""

from __future__ import annotations

import os
from pathlib import Path

# cost_option values match SIMULATED_cost_options.csv OPTION exactly.
# They are used only to show an estimate band, never as the charged cost.

CATALOG: dict[str, dict] = {
    "CPS24683": {
        "school_name": "Districtwide",
        "buildings": [],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [],
    },
    "CPS24887": {
        "school_name": "Blackstone School",
        "buildings": ["BPS-079"],
        "project_type": "major_renovation",
        "needs_building_program": True,
        "cost_option": "Renovate in place",
        "msba_queries": [],
        "notes": [],
    },
    "CPS24969": {
        "school_name": "Guild, O'Donnell, Kenny, Conley, and Gardner",
        "buildings": ["BPS-091", "BPS-070", "BPS-037", "BPS-089", "BPS-064"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [
            "BPS-037 is Kenny in the BuildBPS name and Holland in the DESE name on the derived building table. This project follows the capital plan and the BuildBPS name.",
        ],
    },
    "CPS24970": {
        "school_name": "Mattahunt School",
        "buildings": ["BPS-003"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [],
    },
    "CPS24979": {
        "school_name": "Districtwide",
        "buildings": [],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [],
    },
    "CPS25007": {
        "school_name": "Districtwide",
        "buildings": [],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [],
    },
    "CPS25043": {
        "school_name": "Mather School",
        "buildings": ["BPS-055"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [],
    },
    "CPS25051": {
        "school_name": "Madison Park Technical Vocational High School",
        "buildings": ["BPS-116"],
        "project_type": "major_renovation",
        "needs_building_program": True,
        "cost_option": "Renovate in place",
        "msba_queries": ["Madison Park"],
        "notes": [],
    },
    "CPS25056": {
        "school_name": "Kennedy Academy (Farragut building)",
        "buildings": ["BPS-002"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [
            "The capital plan says the Farragut building. BuildBPS lists that historical name on BPS-002, Kennedy Academy for Health Careers grades 9-10.",
        ],
    },
    "CPS25085": {
        "school_name": "Districtwide",
        "buildings": [],
        "project_type": "other",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [],
    },
    "CPS25087": {
        "school_name": "New Allston preK-6 (Jackson/Mann site)",
        "buildings": ["BPS-081B"],
        "neighborhood": "Allston",
        "project_type": "new_construction",
        "needs_building_program": True,
        "cost_option": "Replace (new building)",
        "msba_queries": [],
        "notes": [
            "The new school is planned on the Jackson/Mann site. Condition and age describe the building that is there now (BPS-081B), not a building that has been designed.",
        ],
    },
    "CPS25090": {
        "school_name": "New Roxbury preK-6 (site not selected)",
        "buildings": [],
        "neighborhood": "Roxbury",
        "project_type": "new_construction",
        "needs_building_program": True,
        "cost_option": None,
        "msba_queries": [],
        "notes": [
            "No site is named in the capital plan, so no building is scored. Facility factors use the district median. The FY27 line is a study appropriation, not the cost of a building.",
        ],
    },
    "CPS25132": {
        "school_name": "West Roxbury Education Complex",
        "buildings": ["BPS-011B", "BPS-011A"],
        "primary_building_id": "BPS-011B",
        "project_type": "new_construction",
        "needs_building_program": True,
        "cost_option": "Replace (new building)",
        "msba_queries": [],
        "notes": [
            "Two West Roxbury building records share the 011 campus id (BPS-011B West Roxbury Academy and BPS-011A Urban Science Academy). Both are scored. The simulated replacement band sums them and can overstate one shared structure.",
        ],
    },
    "CPS25133": {
        "school_name": "White Stadium",
        "buildings": [],
        "project_type": "other",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [
            "White Stadium is not in the 141-building school inventory. Facility factors use district medians. This is an athletics grandstand, not a school building program.",
        ],
    },
    "CPS25134": {
        "school_name": "Mel King Academy",
        "buildings": ["BPS-125"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [
            "Matched to BPS-125, McKinley South End Academy, whose DESE name is Melvin H. King South End Academy. Two other McKinley buildings carry a similar DESE name; confirm the site before design.",
            "The FY27 description is envelope repairs and windows. Earlier capital plans published a much larger budget for this project number. Confirm whether the scope shrank before treating the older budget as the current need.",
        ],
    },
    "CPS25140": {
        "school_name": "John F. Kennedy School",
        "buildings": ["BPS-112"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [],
    },
    "CPS25172": {
        "school_name": "Districtwide",
        "buildings": [],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [],
    },
    "CPS25233": {
        "school_name": "Charlestown High, Curley, Blackstone, Condon, Higginson-Lewis, and Harvard-Kent",
        "buildings": ["BPS-056", "BPS-083", "BPS-090", "BPS-079", "BPS-046", "BPS-015", "BPS-094"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [
            "Curley is two buildings (BPS-083 lower and BPS-090 upper). Both are scored.",
        ],
    },
    "CPS25234": {
        "school_name": "UP Academy Dorchester, UP Academy Holland, Murphy, Curley, and Hennigan",
        "buildings": ["BPS-077", "BPS-121", "BPS-001", "BPS-083", "BPS-090", "BPS-047A"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [],
    },
    "CPS25235": {
        "school_name": "East Boston High and TechBoston Academy",
        "buildings": ["BPS-122", "BPS-124"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": ["East Boston High"],
        "notes": [
            "The description names future phases at Boston Latin Academy. Those schools are not in the current scope and are not scored.",
        ],
    },
    "CPS25238": {
        "school_name": "Districtwide",
        "buildings": [],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [],
    },
    "CPS25252": {
        "school_name": "Ruth Batson Academy",
        "buildings": ["BPS-110A"],
        "project_type": "major_renovation",
        "needs_building_program": True,
        "cost_option": "Renovate in place",
        "msba_queries": ["Ruth Batson"],
        "notes": [],
    },
    "CPS25255": {
        "school_name": "Shaw-Taylor Elementary School",
        "buildings": ["BPS-088", "BPS-006"],
        "primary_building_id": "BPS-088",
        "project_type": "major_renovation",
        "needs_building_program": True,
        "cost_option": "Renovate in place",
        "msba_queries": ["Shaw-Taylor"],
        "notes": [
            "Shaw (BPS-088) is the building whose current DESE name is Shaw-Taylor. Taylor (BPS-006) is included because the project name names both schools.",
        ],
    },
    "CPS25260": {
        "school_name": "Bates, Lee Academy, Kenny, and Brighton High",
        "buildings": ["BPS-087", "BPS-057", "BPS-037", "BPS-060"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": ["Kenny"],
        "notes": [
            "Lee Pilot Academy is BPS-057 Lee Academy, not the Lee K-8. Future schools named in the description are not scored.",
        ],
    },
    "CPS25306": {
        "school_name": "Condon K-8 and Boston Collaborative High School",
        "buildings": ["BPS-046"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [
            "Boston Collaborative High School is in the state directory (215 Dorchester St) but not in the 141-building master, so only Condon (BPS-046) is scored.",
        ],
    },
    "CPS25313": {
        "school_name": "Umana, Orchard Gardens, Holmes, and Hurley",
        "buildings": ["BPS-067", "BPS-127", "BPS-085", "BPS-113"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": ["Orchard Gardens", "Hurley"],
        "notes": [],
    },
    "CPS25314": {
        "school_name": "Haynes Early Education Center, Madison Park, and Curley",
        "buildings": ["BPS-061", "BPS-116", "BPS-083", "BPS-090"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": ["Madison Park"],
        "notes": [],
    },
    "CPS25319": {
        "school_name": "John F. Kennedy School and Otis School",
        "buildings": ["BPS-112", "BPS-052"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [],
    },
    "CPS25353": {
        "school_name": "Farragut, Otis, Community Academy, Kennedy, and English High",
        "buildings": ["BPS-002", "BPS-052", "BPS-058", "BPS-112", "BPS-019"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": ["English High"],
        "notes": [
            "Farragut is BPS-002. Community Academy is BPS-058, not the Community Academy of Science and Health.",
        ],
    },
    "CPS25366": {
        "school_name": "Dorchester Field House",
        "buildings": [],
        "neighborhood": "Dorchester",
        "project_type": "other",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [
            "Site work at a field house, not a school building in the inventory. Facility factors use district medians.",
        ],
    },
    "CPS25367": {
        "school_name": "Brighton High School",
        "buildings": ["BPS-060"],
        "project_type": "major_renovation",
        "needs_building_program": True,
        "cost_option": "Renovate in place",
        "msba_queries": [],
        "notes": [],
    },
    "CPS25369": {
        "school_name": "South Boston Education Complex",
        "buildings": ["BPS-129"],
        "project_type": "major_renovation",
        "needs_building_program": True,
        "cost_option": "Renovate in place",
        "msba_queries": [],
        "notes": [
            "BuildBPS historical name for Excel High (BPS-129) is South Boston Ed Complex. The FY27 description is blank, so scope is the title only.",
        ],
    },
    "CPS25370": {
        "school_name": "Frederick School",
        "buildings": ["BPS-062"],
        "project_type": "major_renovation",
        "needs_building_program": True,
        "cost_option": "Renovate in place",
        "msba_queries": [],
        "notes": [
            "The project renovates the Frederick building for the Winthrop and Clap merger. Winthrop (BPS-073) and Clap (BPS-075) are not the building under renovation and are not scored.",
        ],
    },
    "CPS25376": {
        "school_name": "Districtwide",
        "buildings": [],
        "project_type": "other",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": [],
        "notes": [
            "The FY27 description is blank. Scope is the title, preK expansion districtwide.",
        ],
    },
    "CPS25395": {
        "school_name": "Adams Elementary School",
        "buildings": ["BPS-031"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": ["Adams"],
        "notes": [],
    },
    "CPS25396": {
        "school_name": "Everett Elementary and Murphy K-8",
        "buildings": ["BPS-114", "BPS-001"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": ["Everett", "Murphy"],
        "notes": [],
    },
    "CPS25397": {
        "school_name": "Kenny Elementary and O'Donnell Elementary",
        "buildings": ["BPS-037", "BPS-070"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": ["Kenny", "O'Donnell"],
        "notes": [
            "The capital plan spells O'Donnell as O'Donell in one other project. BPS-070 is O'Donnell. BPS-037 is Kenny in BuildBPS.",
        ],
    },
    "CPS25398": {
        "school_name": "Lyndon K-8 and Gardner Pilot Academy",
        "buildings": ["BPS-043", "BPS-064"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": ["Lyndon", "Gardner"],
        "notes": [
            "Gardner is BPS-064. BPS-074's DESE name is also Gardner, but its BuildBPS name is Dearborn STEM, so it is not used.",
        ],
    },
    "CPS25399": {
        "school_name": "Orchard Gardens, Mildred Avenue, and the Margarita Muñoz Academy",
        "buildings": ["BPS-127", "BPS-092", "BPS-040B"],
        "project_type": "systems_repair",
        "needs_building_program": False,
        "cost_option": None,
        "msba_queries": ["Orchard Gardens", "Mildred", "Muniz"],
        "notes": [],
    },
}


def _catalog_from_env() -> dict:
    """Optional crosswalk from RELANCE_CROSSWALK. The embedded map is the default."""
    raw = os.environ.get("RELANCE_CROSSWALK", "").strip()
    if not raw:
        return CATALOG
    path = Path(raw)
    text = path.read_text(encoding="utf-8")
    try:
        import yaml
    except ImportError as exc:
        raise SystemExit("Reading a YAML crosswalk requires PyYAML. pip install pyyaml") from exc
    loaded = yaml.safe_load(text)
    projects = loaded.get("projects") if isinstance(loaded, dict) else None
    if not isinstance(projects, dict) or not projects:
        raise SystemExit(f"{path} must contain a projects map.")
    return projects


if os.environ.get("RELANCE_CROSSWALK", "").strip():
    CATALOG = _catalog_from_env()
