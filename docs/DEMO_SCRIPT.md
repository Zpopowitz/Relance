# Relance demo script (about 3 minutes)

Presenter: BPS capital planning or Public Facilities. Have the dashboard open on the ranking. If the dashboard is not up, the same figures are in `output/projects.json`, `output/allocation.json`, and `output/briefs/`. Do not quote a simulated factor without saying it is simulated.

## 0:00 — The problem (20 seconds)

Boston Public Schools has 141 buildings and **39** projects in the FY27–31 capital plan. The published school lines, counted once per project number, add up to **$579,188,087**. The brief's $605 million is not in the file, and adding every location row double-counts multi-site projects up to about $660 million. Staff cannot see, in one place, which project is riskiest to delay, or what falls off when the envelope runs out. Relance does that, and every number points at a file.

## 0:20 — Ranking (30 seconds)

Open the ranking, highest risk first.

Point at **South Boston Education Complex Renovation** (CPS25369). Score **64.4**, tier **critical**, rank **1** of 39. Planning cost **$15,000,000**. Say: the score is 0 to 100. It is a weighted sum of 12 factors. Nothing in the score is a hidden adjustment. White Stadium can sit at the top because waiting on a $135 million line is expensive, not because the stadium is a failing school. That is why the cost-of-waiting weight is separate and an override needs a name.

## 0:50 — Factor drill-down (30 seconds)

Open that project.

Lead factor: **High-needs share, cost of deferring this school**, 9.22 points. Read this sentence: "For Excel High (BPS-129), 92.2 percent of students are high-needs in the 2025-26 DESE count, which is who bears a delay, not a defect in the building, from https://educationtocareer.data.mass.gov/d/t8td-gens." Source: `output/enrichment/buildings_enrichment.json`. Simulated: no.

Second factor: **Building condition (BuildBPS 2015-16)**. For Excel High (BPS-129), the 2015-16 BuildBPS assessment rated it Fair, a weak mid-scale rating. Simulated: no.

If you want a single building with a public Poor rating, open **ARP 2024: Adams School Improvements** (CPS25395, rank 8, score 57.5). Building condition (BuildBPS 2015-16) is 1.00 (12.24 points, public or derived). For Adams, Samuel Elementary (BPS-031), the 2015-16 BuildBPS assessment rated it Poor, the worst category in that public file.

## 1:20 — Weight change and override with sign-off (30 seconds)

Move **energy** from 4.9% to 0.9% and **equity** from 6.1% to 10.1%. The weights still sum to 1. The screen should recompute from the stored 0–1 values. No new data pull.

On the committed scores, that shift moves **Shaw School and Taylor School Study and Design** from 52.7 to **56.2**, and **White Stadium Renovation** from 62.4 to **44.0**. Say those two names if the dashboard matches. If it does not, stop and use the committed ranking. Do not invent a third number.

Then override one project, for example mark South Boston Education Complex Renovation "fund even if the score drops," or the reverse. The screen asks for a **name and a reason**. That is the sign-off. The original factors stay on the record. The model does not apply the override by itself. Requires human sign-off.

## 1:50 — Allocation cut line (30 seconds)

Scroll to the money. The envelope is **$579,188,087**. We fund in risk order. **22** projects are funded, **$578,681,096**. **17** are deferred, **$162,363,991** of planning cost. **$506,991** is left over. The first project that does not fit is rank **22** (BPS: Capital Maintenance, CPS25007).

Point at BPS: Capital Maintenance (CPS25007, rank 22, $22,000,000). It does not fit in what is left, so it is skipped. HVAC Repairs at Various Schools (CPS25260, rank 23, $10,000,000) is lower risk and smaller, and it is funded. That is the rule: skip, then keep going.

Call out White Stadium (CPS25133, rank 2, score 62.4, $135,000,000, funded). It is not in the 141-building school inventory, so the building factors are district medians. Most of what moves it is the published budget, which grew from $10.5 million in FY24 to $135 million. If the committee would rather hold that money for school buildings, that is an override with a name on it.

Say clearly: several study lines were $500,000 in FY27 and $10–50 million in the prior published plan. We charged the city's earlier number. We did **not** charge the simulated replacement cost. The band on the brief shows that gap when it is large, especially at Madison Park.

## 2:20 — One building program and plan set (20 seconds)

Open **South Boston Education Complex Renovation** (CPS25369, rank 1, score 64.4). `needs_building_program` is true. Show the program: design enrollment, the space list, net and gross square feet, and the standard it used. Then one sheet, **A-101 Level 1 floor plan**, and the plan-set PDF if it is there. Paths: `output/architecture/CPS25369/`. Say these are planning drawings for a conversation with the committee, not a bid set, and the assumptions are listed on the program.

## 2:40 — Close on owner impact (20 seconds)

A planner at BPS or Public Facilities can defend every number, see which inputs are simulated, change a weight, and record a human decision before anything goes to the School Committee or the City Council. That is a tool they could use next month on this same capital plan. When the real work-order system and the real condition assessment replace the simulated files, the factors stay, and the flag comes off.

## Three questions judges are likely to ask

### 1. You were told $605 million. Why is the budget different?

The $605 million figure is not in `PUBLIC_capital_plan_fy27.csv`. Filtering to Boston Public Schools and counting each `project_number` once gives **39 projects** and **$579,188,087** after rounding to the dollar. The unrounded sum is in the budget section of `output/methodology.md` and in `budget_source` inside `output/projects.json`. There are 51 BPS rows because multi-site projects repeat the full budget. Adding the rows produces about $660 million, which is also what the simulated district-context file repeats. We refused that double count. The discrepancy is written into `budget_source` so nobody has to take the presenter's word for it.

### 2. Which parts are simulated, and how do you keep that out of a public memo?

Condition, age, low-income share, energy intensity, and the capital-plan dollars are public or derived from public files. Systems, work orders, design capacity, enrollment projections, and the repair/renovate/replace ranges are simulated and labeled `source_is_simulated: true` on the factor. The brief has a Simulated column. The rule for a memo: if the flag is true, either say "simulated, for planning practice" or leave the sentence out. The methodology lists every simulated file in one section. We do not describe a simulated boiler rating as an inspection.

### 3. A project is high risk, but the community wants a different one funded. Can staff override it?

Yes. The score is a screen, not a decision. Weights can move if they still sum to 1, and the score recomputes from the stored factors. An override — fund this one anyway, or hold this one — requires a person's name, a date, and a reason, and it does not delete the original factors. Requires human sign-off. The committed outputs are the model *before* any override, so the committee can see what the data said and what the person changed.

## Data issues

Open `output/data_issues.json` before quoting a number that a judge might challenge. That file is the list of join problems, simulated inputs, and places a published figure does not match the $605 million brief. If a row there touches the project on screen, say the flag out loud and point at the source file named on the row.

## How confident is this?

Each project in `output/projects.json` has `rank_stability`: `p10_rank`, `median_rank`, `p90_rank`, `pct_in_top10`, and `pct_funded`. Rank 1 is the highest risk, so the p10 rank is the more urgent end of 2,000 seeded draws and the p90 rank is the less urgent end. `output/allocation.json` lists `robust_funded` (funded in at least 90 percent of draws) and `swing_projects` (funded in 10 to 90 percent). Read the median and the spread for the project on screen. A wide gap between p10 and p90 means the rank moves when the weights move.
