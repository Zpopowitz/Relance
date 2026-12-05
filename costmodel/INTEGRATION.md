# How to consume `output/cost_model.json`

Agent F owns this file and `costmodel/`. Rebuild with `python costmodel/run.py` after the capital plan or the enrichment folder changes. The committed JSON is what the dashboard should read.

## Join keys

`project_id` is the FY27 capital plan `project_number`, unchanged, for example `CPS25051`.

Also on every project:

- `project_name` — `project_title` from the capital plan
- `school_name` — BuildBPS building name. Several names are joined with `; ` when the project covers more than one building. The SY2026 DESE name is not used as the label, because that column repeats one program name on the wrong building (Kenny and UP Holland both say Holland Elementary).
- `building_id` — the primary BPS building id (`BPS-116`), or `null` when the project names no building (cameras, the repair reserve, White Stadium)
- `building_ids` — every building included in the operating-cost math. For a one-building project this is a one-item list equal to `building_id`.

Join Agent A's `output/projects.json` on `project_id`. When that file is present, the pipeline writes `agent_a_reconciliation` with id mismatches and any `cost.capital_plan_usd` that differs by more than a dollar. As of the first run, `output/projects.json` was not on disk.

`msba_reimbursement_rate` is a fraction. `0.5894` means 58.94 percent. Multiply by 100 for a label.

## Fields the dashboard should show

For the plan and for each project, show two capital numbers side by side:

- **Gross** = `escalated_usd` (capital-plan budget moved to the construction midpoint)
- **Net to the city** = `net_city_cost_usd` (`escalated_usd` minus `msba_reimbursement_usd`)

Keep the raw `capital_plan_usd` available as the appropriation in the published plan. Do not replace it with the net. The city capital plan carries the full project budget. MSBA pays the city back later. Whether that payback creates room for more projects is a treasury question. Until someone confirms it, allocate the capital budget against `capital_plan_usd`, and show the net beside it so the committee can see the state share.

`msba_eligible` false means the reimbursement is zero on purpose (city maintenance, athletics, a study that is not an MSBA project). `msba_in_pipeline` true means the school is on the October 2026 MSBA list for this work. The $50 million Accelerated Repair reserve is eligible and is not a named pipeline project.

## Cost of waiting chart

Use `cost_of_delay_usd`, which has keys `1yr`, `3yr`, and `5yr`.

Stack the bars from `delay_drivers_by_horizon["1yr"|"3yr"|"5yr"]`. Each slice has `label`, `usd`, `source`, and `is_simulated`. The slices add up to that horizon's total. `delay_drivers` is the 3-year stack, duplicated for convenience.

Suggested chart:

- One grouped or small-multiples bar per project, three groups (wait 1 / 3 / 5 years).
- Four stack colors, in this order: city share of construction escalation; emergency repair work orders; energy premium; BERDO payments.
- Hatch or a footnote on any slice with `is_simulated: true`. In this file that is only the work-order slice. The underlying tickets are synthetic. Say that in the footnote, in those words.
- Sort the chart by `cost_of_delay_3yr_rank` (1 is the highest 3-year cost). Offer a second sort by the ratio of the 3-year cost to `capital_plan_usd`, so a small repair on a wasteful building is visible next to White Stadium.

Plan-level caption: use `totals.cost_of_delay_3yr_buildings_once_usd` when the sentence is "if the whole plan slips three years." Use the straight sum `totals.cost_of_delay_3yr_usd` only with a note that a building on two projects is counted twice. The two numbers are close, because escalation (which does not overlap) is most of the plan-wide total.

`data_flags` and `notes` are safe to show in a detail drawer. `data_problems` at the top of the file belongs on a "read this first" panel. `operating_by_building` is the audit trail for the energy and repair slices (`site_eui_used`, `energy_source`, `work_order_annual_usd`).

## How Agent A should use this as a risk factor

Add one factor. Do not fold these dollars into `cost.total_usd`.

```json
{
  "key": "cost_of_delay_3yr",
  "label": "Cost of waiting 3 years",
  "weight": 0.10,
  "raw_value": "<cost_of_delay_usd.3yr>",
  "normalized": "<raw_value / max 3-year cost across projects>",
  "source_file": "output/cost_model.json",
  "source_is_simulated": "<true when that project's delay_drivers include a work-order slice>",
  "explanation": "Waiting three years adds $<raw_value> in city escalation, repair bills, energy, and BERDO payments. Repair bills are simulated and flagged."
}
```

A starting weight of **0.10** is enough for the cost of waiting to move a close call and small enough that it does not swamp life-safety and building-condition factors. Those condition factors already rise for the same failing buildings, so a weight much above 0.15 will count the same building twice. Staff can change the weight in the dashboard; the normalized value is 0–1 and higher means more costly to delay.

Suggested `cost` block additions, leaving Agent A's own estimate fields alone:

- `cost.capital_plan_usd` — must match this file's `capital_plan_usd` (the reconciliation block checks that)
- `cost.escalated_usd` — copy from this file
- `cost.msba_reimbursement_usd` — copy from this file
- `cost.net_city_cost_usd` — copy from this file
- `cost.basis` — one sentence pointing at `costmodel/METHOD.md`

Rank and allocate on Agent A's risk score. Show `cost_of_delay_3yr_rank` as a separate column, not as a replacement rank. A safe project with a huge budget (White Stadium) ranks first on cost of waiting and should not automatically rank first on educational risk.

## Totals the dashboard header can bind to

`totals` in the JSON:

| Key | Meaning |
| --- | --- |
| `project_count` | 39 project numbers |
| `source_row_count` | 51 capital-plan rows before the duplicate budgets were removed |
| `capital_plan_usd` | Unduplicated plan total |
| `escalated_usd` | Gross cost at midpoints |
| `msba_reimbursement_usd` | Expected state share |
| `net_city_cost_usd` | Gross minus state share |
| `cost_of_delay_1yr_usd`, `_3yr_`, `_5yr_` | Straight sum of project delay costs |
| `cost_of_delay_3yr_buildings_once_usd` | 3-year total with each building's operating cost counted once |
| `msba_eligible_project_count`, `msba_pipeline_project_count` | Counts, not dollars |

## Agent E

BERDO is calculated in this pipeline from `DERIVED_school_buildings.csv` and the ordinance. If `output/enrichment/**/*.json` contains objects with `building_id` and `annual_acp_usd` (or `berdo_acp_annual_usd`), that annual payment is used for buildings that have no greenhouse-gas figure in the school file. Buildings that already have a figure keep the ordinance schedule, which tightens in 2030, 2035, 2040, 2045, and 2050. `agent_e_berdo` in the JSON says which path the run took.
