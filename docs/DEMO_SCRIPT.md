# Relance demo script (about 3 minutes)

Presenter: BPS capital planning or Public Facilities. Have the dashboard open on the ranking. If the dashboard is not up, the same figures are in `output/projects.json`, `output/allocation.json`, and `output/briefs/`. Do not quote a simulated factor without saying it is simulated.

## 0:00 — The problem (20 seconds)

Boston Public Schools has 141 buildings and **39** projects in the FY27–31 capital plan. The published school lines, counted once per project number, add up to **$579,188,087**. The brief's $605 million is not in the file, and adding every location row double-counts multi-site projects up to about $660 million. Staff cannot see, in one place, which project is riskiest to delay, or what falls off when the envelope runs out. Relance does that, and every number points at a file.

## 0:20 — Ranking (30 seconds)

Open the ranking, highest risk first.

Point at **Shaw School and Taylor School Study and Design** (CPS25255). Score **67.5**, tier **critical**, rank **1** of 39. Planning cost **$50,000,000**. Say: the score is 0 to 100. It is a weighted sum of eight factors. Nothing in the score is a hidden adjustment.

## 0:50 — Factor drill-down (30 seconds)

Open that project.

Lead factor: **Building condition (BuildBPS 2015-16)**, 14.00 points. Read this sentence: "Across the 2 buildings with a reading, the average on this factor is 0.70, and the weakest is Shaw, Pauline A. Elementary (BPS-088) because the 2015-16 BuildBPS assessment rated it Fair, a weak mid-scale rating." Source: `data/schools/DERIVED_school_buildings.csv`. Simulated: no.

Second factor: **Enrollment versus capacity**. Only Shaw, Pauline A. Elementary (BPS-088) had a usable reading among the buildings named in this project, and it has 469 students now (235% of capacity) and a simulated 2032 projection of 549 (274% of capacity), against a simulated design capacity of 200, which is tight or over capacity on a scale that reaches maximum at 130 percent. Simulated: yes.

If you want a single building with a public Poor rating, open **ARP 2024: Adams School Improvements** (CPS25395, rank 6, score 60.0). Building condition (BuildBPS 2015-16) is 1.00 (20.00 points, public or derived). For Adams, Samuel Elementary (BPS-031), the 2015-16 BuildBPS assessment rated it Poor, the worst category in that public file.

## 1:20 — Weight change and override with sign-off (30 seconds)

Move **energy** from 8% to 4% and **equity** from 10% to 14%. The weights still sum to 1. The screen should recompute from the stored 0–1 values. No new data pull.

On the committed scores, that shift moves **Shaw School and Taylor School Study and Design** from 67.5 to **71.0**, and **Allston Elementary School Design** from 55.7 to **54.7**. Say those two names if the dashboard matches. If it does not, stop and use the committed ranking. Do not invent a third number.

Then override one project, for example mark Shaw School and Taylor School Study and Design "fund even if the score drops," or the reverse. The screen asks for a **name and a reason**. That is the sign-off. The original eight factors stay on the record. The model does not apply the override by itself. Requires human sign-off.

## 1:50 — Allocation cut line (30 seconds)

Scroll to the money. The envelope is **$579,188,087**. We fund in risk order. **22** projects are funded, **$579,143,308**. **17** are deferred, **$161,901,779** of planning cost. **$44,779** is left over. The first project that does not fit is rank **21** (HVAC Repairs at Various Schools, CPS25260).

Point at HVAC Repairs at Various Schools (CPS25260, rank 21, $10,000,000). It does not fit in what is left, so it is skipped. John F. Kennedy School Fire Alarms (CPS25140, rank 25, $1,000,000) is lower risk and smaller, and it is funded. That is the rule: skip, then keep going.

Call out White Stadium (CPS25133, rank 8, score 58.2, $135,000,000, funded). It is not in the 141-building school inventory, so the building factors are district medians. Most of what moves it is the published budget, which grew from $10.5 million in FY24 to $135 million. If the committee would rather hold that money for school buildings, that is an override with a name on it.

Say clearly: several study lines were $500,000 in FY27 and $10–50 million in the prior published plan. We charged the city's earlier number. We did **not** charge the simulated replacement cost. The band on the brief shows that gap when it is large, especially at Madison Park.

## 2:20 — One building program and plan set (20 seconds)

Open **Shaw School and Taylor School Study and Design** (CPS25255, rank 1, score 67.5). `needs_building_program` is true. Show the program: design enrollment, the space list, net and gross square feet, and the standard it used. Then one sheet, **A-101 Level 1 floor plan**, and the plan-set PDF if it is there. Paths: `output/architecture/CPS25255/`. Say these are planning drawings for a conversation with the committee, not a bid set, and the assumptions are listed on the program.

## 2:40 — Close on owner impact (20 seconds)

A planner at BPS or Public Facilities can defend every number, see which inputs are simulated, change a weight, and record a human decision before anything goes to the School Committee or the City Council. That is a tool they could use next month on this same capital plan. When the real work-order system and the real condition assessment replace the simulated files, the factors stay, and the flag comes off.

## Three questions judges are likely to ask

### 1. You were told $605 million. Why is the budget different?

The $605 million figure is not in `PUBLIC_capital_plan_fy27.csv`. Filtering to Boston Public Schools and counting each `project_number` once gives **39 projects** and **$579,188,087** after rounding to the dollar. The unrounded sum is in the budget section of `output/methodology.md` and in `budget_source` inside `output/projects.json`. There are 51 BPS rows because multi-site projects repeat the full budget. Adding the rows produces about $660 million, which is also what the simulated district-context file repeats. We refused that double count. The discrepancy is written into `budget_source` so nobody has to take the presenter's word for it.

### 2. Which parts are simulated, and how do you keep that out of a public memo?

Condition, age, low-income share, energy intensity, and the capital-plan dollars are public or derived from public files. Systems, work orders, design capacity, enrollment projections, and the repair/renovate/replace ranges are simulated and labeled `source_is_simulated: true` on the factor. The brief has a Simulated column. The rule for a memo: if the flag is true, either say "simulated, for planning practice" or leave the sentence out. The methodology lists every simulated file in one section. We do not describe a simulated boiler rating as an inspection.

### 3. A project is high risk, but the community wants a different one funded. Can staff override it?

Yes. The score is a screen, not a decision. Weights can move if they still sum to 1, and the score recomputes from the stored factors. An override — fund this one anyway, or hold this one — requires a person's name, a date, and a reason, and it does not delete the original factors. Requires human sign-off. The committed outputs are the model *before* any override, so the committee can see what the data said and what the person changed.
