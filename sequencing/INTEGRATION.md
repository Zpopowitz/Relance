# How to consume `output/sequencing.json`

Agent H owns `sequencing/`, `output/sequencing.json`, and `output/sequencing/`. Do not edit those from another agent. Read them.

Rebuild with:

```bash
bash scripts/fetch_data.sh
python sequencing/run.py
```

The committed JSON is what the dashboard should read. The script needs `output/projects.json`, `output/cost_model.json`, and `costmodel/run.py` (it reads the schedule class from `PROJECT_META` and does not rewrite that file).

## Join keys

`project_id` is the capital-plan project number, unchanged, for example `CPS25051`.

Every scheduled row also carries `project_name`, `school_name`, and `building_id` (null when the project names no building). Join `output/projects.json` and `output/cost_model.json` on `project_id`.

`catalog[]` is the static description of each project: status, whether it is pinned, the preferred start year, the cash-flow curve, the risk score and rank, and the 1/3/5-year delay figures. The schedule rows are the decision. Do not recompute delay in the browser. Use `delay_cost_usd` and `slip_years` from the schedule.

## Which object is which

| Path | What it is |
| --- | --- |
| `headline` | The sentence to put on the sequencing page. This run: optimized sequencing saves $3,050,722 in escalation and delay versus the published order, at the same annual cash. |
| `savings_vs_published_usd` | That saving as an integer. Positive means the optimized schedule costs less delay than the published one. |
| `cash_limits_by_fy` | The annual cap the four schedules were built against. Keys `FY27`–`FY31`, integer dollars. |
| `cash_limits_basis` | `published_phasing` on the default file. `even` or `custom` if the script was rerun that way. |
| `cash_limit_presets.published_phasing` | Cap implied by publish_status. This is the default. |
| `cash_limit_presets.even` | The escalated total divided by five. |
| `schedules.published` | Array of 39 projects at the status timing. District programs are split evenly. |
| `schedules.risk_first` | Same cap. Earliest cash goes to the highest risk score. |
| `schedules.optimized` | Same cap. Minimizes delay cost plus risk exposure. |
| `schedules.cut_10pct` | Cap reduced 10 percent, with pinned projects kept whole. Rows may include `FY32`–`FY34`. |
| `summary.<schedule>` | Totals for that schedule. See below. |
| `alternatives.even_split` | The same schedules solved against the flat cap, without the cut scenario. `summary.published.within_cash_limits` is false: the status timing overruns a flat FY27. |
| `assumptions` | Plain-language strings. Safe to show in a "how this was built" drawer. |
| `data_problems` | Show these before the chart. The plan has no fiscal-year columns, the bid-date PDF could not be read, expended dollars are still inside the bars, and some delay dollars include simulated repair tickets. |
| `solver` | Which engine produced each schedule. `cbc` is PuLP with CBC. |

## One project row

```json
{
  "project_id": "CPS25353",
  "project_name": "Roof Repairs at Various Schools",
  "school_name": "…",
  "building_id": "BPS-002",
  "start_fy": "FY27",
  "end_fy": "FY28",
  "spend_by_fy": {"FY27": 5804679, "FY28": 5804678, "FY29": 0, "FY30": 0, "FY31": 0},
  "net_city_cost_by_fy": {"FY27": 0, "FY28": 0, "FY29": 0, "FY30": 0, "FY31": 0},
  "slip_years": -1.5,
  "delay_cost_usd": -1134410,
  "risk_exposure_usd": 0,
  "pinned": false,
  "lane": "district_program",
  "risk_rank": 14,
  "risk_score": 51.0,
  "schedule_class": "annual",
  "publish_status": "Annual Program"
}
```

`slip_years` is versus the published start, not versus today. Negative means earlier. For a district program it is the shift of the dollar-weighted middle, so it can be a decimal. For any other project it is a whole number of fiscal years.

`delay_cost_usd` is negative when the project starts earlier than published. Summing it across the optimized rows is the headline saving (the published sum is zero).

`spend_by_fy` is escalated cash, not the capital-plan appropriation and not the net city cost. The five plan years are always present. A cut-scenario row can also have `FY32`, `FY33`, or `FY34`.

`lane` is one of `in_construction`, `in_design`, `district_program`, `not_yet_scheduled`. The SVG charts use it for color.

`pinned` true means the start year is fixed. Do not offer a drag handle on those rows unless the dashboard is only previewing. Changing a pin means rerunning the script.

## Summary block

`summary.optimized` (and the same shape for `published`, `risk_first`, and `cut_10pct`):

| Field | Use |
| --- | --- |
| `total_delay_cost_usd` | Sum of `delay_cost_usd`. The headline saving is published minus optimized. |
| `total_risk_exposure_usd` | The 2 percent risk term. On this run it is $775,500, all of it from holding the MSBA reserve. |
| `objective_usd` | Delay plus exposure. This is what the solver minimized. |
| `peak_year`, `peak_year_spend_usd` | Highest year of escalated spend. |
| `spend_by_fy`, `net_city_cost_by_fy` | Plan-year totals. Net is the city's share after the modeled MSBA rate, spread with the spending. |
| `overflow_spend_usd` | Escalated cash in FY32–FY34. Zero except in the cut. |
| `projects_slipped` | Rows with slip greater than 0.05 years, highest delay first. |
| `projects_pulled_forward` | Rows that start earlier than published. |
| `within_cash_limits` | False only if a year is more than $100 over the cap. Rounding can move a few tens of dollars. |
| `cut_10pct.versus_optimized` | Only on the cut. `added_delay_cost_usd` is the cut's delay minus the optimized delay. `projects_that_slip_further` lists what moved, with `added_delay_cost_usd` per project. `cash_limits_by_fy` is the reduced cap. `cut_note` is the sentence that says pinned work was kept whole. |

Do not add `delay_cost_usd` into `spend_by_fy`. The bars are the escalated budget. The delay line is the cost of being off the published year.

## Charts

Committed SVGs, already labeled:

- `output/sequencing/gantt_published.svg`
- `output/sequencing/gantt_optimized.svg`
- `output/sequencing/spend_by_year.svg`

The spend chart stacks in-construction, in-design, programs the optimizer moved earlier, everything else, and programs it moved later. The black line is the cash limit. The purple dashed line is the 10 percent cut. Left bar is published, right bar is optimized.

If the dashboard draws its own chart, use `spend_by_fy` and `lane` from the schedule arrays, and draw `cash_limits_by_fy` as the line. Sort the Gantt by `risk_rank`.

## Showing another cash limit

Two limits are already solved:

- the default object, published phasing
- `alternatives.even_split`, a flat fifth of the escalated total

A limit the user types in the dashboard is not solved in the browser. Write `{ "FY27": 0, "FY28": 0, "FY29": 0, "FY30": 0, "FY31": 0 }` and run:

```bash
python sequencing/run.py --limits limits.json
```

The script replaces `cash_limits_by_fy` and rebuilds all four schedules. It will not also solve the even split when a custom file is passed. `--preset even` uses the flat cap as the main schedules. `--risk-rate` changes the 2 percent exposure term. `--seed` defaults to 2026.

## What not to do

- Do not treat `slip_years` of zero as "no urgency." It means "on the published year."
- Do not drop pinned projects out of a cut. The cut scenario already keeps them and takes the reduction from the movable lines.
- Do not present the simulated repair-ticket portion of a delay dollar as an invoice. Point at `costmodel/METHOD.md` and at `data_problems`.
- Do not add these dollars to `cost.total_usd` in `output/projects.json`.
