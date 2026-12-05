# District input files

A district config (`config/district.example.yaml`) points at these files. Paths may be omitted. The capital plan is the only file the run refuses to start without. Anything else that is missing is skipped, and the run says so.

Check a config before a long run:

```bash
python -m relance validate --config config/bps.yaml
```

`project_id` in every output is the capital plan's `project_number`. One `total_budget` is counted per project number. If the same number appears on several location rows, the full budget is repeated and must not be summed again.

## Capital projects (required)

CSV. Boston file: `PUBLIC_capital_plan_fy27.csv`.

| Column | Required | Meaning |
|---|---|---|
| `department` | yes | Kept when it equals `department` in the config. |
| `project_number` | yes | Becomes `project_id`. |
| `project_title` | yes | Project name. |
| `total_budget` | yes | Dollars for the whole project. Repeated on multi-site rows. |
| `location` | no | Site or school name. Repeated rows become `sites`. |
| `project_description` | no | Plain-language scope. |
| `publish_status` | no | For example In Construction, In Design, Annual Program. |
| `sub_category` | no | Plan category. |
| `expended` | no | Already spent. Shown, not subtracted. |

## Buildings (optional, needed for facility scores)

CSV. Boston file: `DERIVED_school_buildings.csv`.

| Column | Required | Meaning |
|---|---|---|
| `BUILDING_ID` | yes | Join key, for example `BPS-031` or your own id. |
| `SCHOOL_NAME_BUILDBPS` | yes | Building name. Prefer this over a program name that can be copied onto the wrong building. |
| `NEIGHBORHOOD` | no | |
| `YEAR_BUILT` | no | |
| `MSBA_YEAR_RENOVATED` | no | Later of this and year built is the effective age. |
| `OVERALL_BUILDING_CONDITION_2015` | no | Poor, Fair, Good, Excellent, or Not Assessed. |
| `TOTAL_GSF` | no | Used to pick the map pin when a project names several buildings. |
| `DESE_SCHOOL_CODE` | no | Join to enrollment. Eight digits if you have them. |
| `ENROLLMENT_SY2026` | no | |
| `LOW_INCOME_PCT_SY2026` | no | Share from 0 to 1. |
| `SITE_EUI_KBTU_SF_2023` | no | Site energy intensity. |

## Cost options (optional)

CSV. Used only as an estimate band for new construction and major renovation, not as the amount charged.

Required: `BUILDING_ID`, `OPTION`, `COST_LOW_USD`, `COST_HIGH_USD`.

`OPTION` should be one of `Repair: Poor/Critical systems only`, `Renovate in place`, `Addition / renovation`, `Replace (new building)` if you want the Boston scorer to find it.

## Systems, work orders, enrollment (optional)

Systems CSV required columns when the file is present: `BUILDING_ID`, `SYSTEM`, `CONDITION_1_TO_5` (1 excellent through 5 critical).

Work orders: `BUILDING_ID`, `DATE_OPENED`. Optional `PRIORITY`, `MATERIAL_COST_USD`.

Enrollment history: `sy`, `org_code`, `org_type`, `total_cnt`. School rows use `org_type` School.

If a file is absent, the run continues. Factors that needed it use a district median or are left out. They are not filled with zero.

## Enrichment and cost model (optional)

`inputs.enrichment` may point at `buildings_enrichment.json`. If it is missing, BERDO, flood, and high-needs are left out and the other weights are renormalized.

`inputs.cost_model` may point at `cost_model.json`. If it is missing, net city cost and the cost of waiting are left off.

## Crosswalk (required)

YAML file named by `crosswalk`. Shape:

```yaml
projects:
  PROJECT-NUMBER:
    school_name: Name shown on the brief
    buildings: [BUILDING_ID]
    project_type: systems_repair   # or major_renovation, new_construction, other
    needs_building_program: false
    cost_option: null
    msba_queries: []
    notes: []
```

`buildings` may be empty for a district-wide program. Do not invent a building from the project title.

## Rates

`escalation_rate` is the annual construction escalation used by the cost model (Boston uses 0.051). `discount_rate` and `sequencing.risk_rate` are the annual rates for the five-year schedule (Boston uses 0.02). `sequencing.horizon` lists the fiscal years. The scheduler shipped today uses FY27 through FY31 and will say so if the list differs.
