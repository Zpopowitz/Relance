# How Relance scores and funds the BPS capital plan

This note is for a School Committee member who wants to see the math without opening the code. Relance reads the city's FY27–31 capital plan, prices each Boston Public Schools project, scores how risky it is to wait, and then spends the published BPS envelope in that order.

Nothing in this file is a vote. A person has to sign off before a score or a dollar figure is used in public.

## Which projects, and which budget

There are **39** Boston Public Schools projects. The identifier is the city's own `project_number` (for example `CPS25051`) in `PUBLIC_capital_plan_fy27.csv`, keeping only rows whose department is Boston Public Schools.

The file has **51** BPS rows, not 39. Some projects are listed once per building, and each of those rows repeats the full project budget. Counting rows, and adding those repeated budgets, produces 51 and **$659,927,256.10**. That is the figure stored in `SIMULATED_district_context.json`. It double-counts. This analysis counts each project number once.

The 39 published budgets sum to **$579,188,086.80** before rounding. Two lines are not whole dollars (`CPS25132` at $499,999.50 and `CPS25319` at $25,192,387.30). Rounded half-up, the envelope used here is **$579,188,087**.

The **$605 million** figure in the hackathon brief matches neither total. It is not the deduplicated project-number total of **$579,188,087**, and it is not the double-counted row sum of **$659,927,256**. The same note is stored in `budget_source` on `output/projects.json`. Each project carries `sites`, the capital-plan location names, with the budget counted once. `project_id` is the capital-plan project number (`CPS25133` and the rest) so it joins `output/cost_model.json`.

## What "total cost" means

Each project has three money figures.

- **FY27 capital plan line** (`capital_plan_usd`). The `total_budget` printed for that project number, once.
- **Planning cost** (`total_usd`). This is what the allocation spends. It equals the FY27 line, except in one case: the FY27 status is still To Be Scheduled, Study Underway, In Design, or New Project, and the FY27 dollars are less than half of the highest budget the city published for the **same project number** in the FY24, FY25, or FY26 capital plans. Then we charge that earlier published budget. The building did not get a new low bid in this file. The line was cut back toward a study. Annual programs and projects already in construction keep the FY27 number even if an older year was higher.
- **Estimate band** (`estimate_low_usd` to `estimate_high_usd`). The low and high of the published budgets across the years we have. If the project is a new school or a major renovation and we could match a building, the band is widened with the matching row in `SIMULATED_cost_options.csv` (replace, or renovate in place). **That simulated range is not charged and is not a city estimate.** It is there so a member can see when the published line would not actually build the school.

Dollars already marked expended are noted in the brief and are not subtracted. The plan total is the appropriation being ranked.

## The risk score

9 factors. Weights sum to 1. Each factor is scaled from 0 to 1. Higher means more reason not to wait.

**Score = 100 × the sum of weight times value.**

The same formula is stored on every project, so a dashboard can recompute the score when staff move the weights, without a new data pull. Changing weights is not official until someone signs their name.

When a project names more than one building, each factor uses the **average** of those buildings. The sentence still names the weakest building, so a poor school inside a package is visible, but a six-school door-alarm job does not inherit the worst reading on every factor from six different buildings. When a project is not tied to a building (a districtwide reserve, White Stadium, a field house, a new school with no site), the factor uses the **median school** in the 141-building inventory, and the brief says so.

Tiers, from the score alone:

| Tier | Score |
|---|---|
| Critical | 60 and above |
| High | 45 up to 60 |
| Medium | 30 up to 45 |
| Low | below 30 |

This run: 3 critical, 25 high, 11 medium, 0 low.

### Factors, weights, and sources

| Factor | Weight | What a high score means | Source file | Simulated? |
|---|---:|---|---|---|
| Building condition | 18.0% | BuildBPS rated the building Poor (1.00), Fair (0.70), not assessed or missing (0.55), Good (0.35), or Excellent (0.10) | `data/schools/DERIVED_school_buildings.csv` | No. The rating was published in BuildBPS 2015-16. The derived table is the joined copy we could read as text. |
| Systems condition and remaining life | 16.2% | Boilers, roofs, windows, and the other 15 systems are in poor condition, past their expected life, or marked urgent | `data/schools/SIMULATED_building_systems.csv` | **Yes.** The file ages the real 2015 ratings forward to 2026. It is not an inspection. |
| Work-order frequency and cost trend | 10.8% | Many recent tickets, a high share of emergency and high priority, or material cost rising versus the prior two years | `data/schools/SIMULATED_work_orders.csv` | **Yes.** Synthetic maintenance tickets, Dec 2021–Nov 2026. |
| Enrollment versus capacity | 10.8% | The school is over about 90% of design capacity now or in the 2032 projection (full risk at 130%), or the projection falls under 65% and enrollment is declining | `data/schools/SIMULATED_enrollment_projection.csv` | **Yes** when capacity or the projection is used. Capacity is `SIMULATED_building_attributes.csv`. The actual headcount is public DESE enrollment on the building table and in `PUBLIC_enrollment_history.csv`. If capacity is missing, the factor uses only that public trend and is marked not simulated. |
| Building age | 9.0% | Effective age, divided by 110 years and capped at 1. Effective age is 2026 minus the later of year built and the MSBA renovation year | `data/schools/DERIVED_school_buildings.csv` | No. Year built comes from BuildBPS. |
| Equity | 9.0% | A higher share of low-income students in SY2026. The share itself is the 0–1 score | `data/schools/DERIVED_school_buildings.csv` | No. The figure is the DESE low-income share carried on the building table. Labels use the BuildBPS name, because Kenny (BPS-037) and UP Academy Holland (BPS-121) share the DESE name Holland Elementary. |
| Cost uncertainty | 9.0% | The published budget for this project number has swung widely across FY24–FY27. The score is (high − low) / high. A project that exists only in FY27 is set to 0.30 | FY24, FY25, and FY26 files in `data/schools/capital_plan_history/`, compared with `PUBLIC_capital_plan_fy27.csv` | No. These are the city's published plans. |
| Energy intensity | 7.2% | Higher site energy use in 2023. 50 kBtu per square foot is the bottom of the scale and 120 is the top | `data/schools/DERIVED_school_buildings.csv` | No. The intensity is the BERDO 2023 figure joined onto the building table. Some buildings share one copied BERDO total (Madison Park with the O'Bryant, Muñoz with Mission Hill, the two West Roxbury records). The column `GHG_MTCO2E_2023` is kilograms, not metric tons, and it is not used in this score. |
| Cost of waiting 3 years | 10.0% | Three-year cost of delay divided by the largest three-year delay in this plan | `output/cost_model.json` | Only when that project's delay stack includes a simulated repair-bill slice. |

Cost of waiting is joined from `output/cost_model.json` on `project_id`. It is a factor. It is not added into the planning cost the allocation spends.

Why these weights: condition and systems lead, because a failed roof or boiler is why a project is urgent. Work orders show the building is already generating repairs. Enrollment catches both overcrowding and a school that is emptying, which the planning context says not to pour capital into. Age and the low-income share follow the stated priority for the oldest buildings and the highest-need schools. Cost uncertainty flags a number that has already moved, which is a delivery risk. Energy is smaller on purpose: a high bill matters for the Green New Deal goal, and it is not the same thing as a failed boiler. Cost of waiting, when the cost model is present, is 10 percent. The other weights are scaled by 0.9 so they keep the same order of importance. White Stadium leads this risk list because of the cost of waiting, not because of building condition. The same sentence is on every brief. The allocation does not spend `net_city_cost_usd`. That figure is the escalated gross minus modeled MSBA reimbursement, shown beside the planning cost. Whether reimbursement frees room in the capital envelope is a treasury question, not something this screen assumes.

Work-order volume is divided by **66 orders per year**, the 90th percentile among the 141 buildings, so an ordinary building does not all score as the maximum.

Across those buildings the 2015-16 condition counts are 3 Poor, 59 Fair, 57 Good, 12 Excellent, 10 Not Assessed.

## How the money is allocated

Rank the 39 BPS project numbers by risk score, highest first, breaking ties by project number. Walk down that list and fund a project when its planning cost fits in what remains of the FY27 BPS envelope ($579,188,087). Planning cost is the FY27 published total_budget, counted once per project number, except when the FY27 status is still a study or design line and that amount is less than half the highest budget the city published for the same project number in FY24, FY25, or FY26. In that case the earlier published budget is charged, because the line was cut back toward a study and the building did not get cheaper in this file. If a project does not fit, skip it, record the remaining balance in the reason, and try the next project. Simulated repair, renovation, and replacement ranges are not charged. Escalated cost and net cost to the city are not charged either. This is a screen for the School Committee, not a vote. See reconciliation for why funded dollars plus deferred dollars exceed the envelope: those lists sum planning costs, and six study lines are charged above their FY27 appropriation.

### Why funded plus deferred is larger than the envelope

No project is in both lists. Funded planning cost $579,143,308 plus what is left unallocated $44,779 equals the FY27 envelope $579,188,087. Funded planning cost plus deferred planning cost $161,901,779 equals $741,045,087, the sum of planning costs, not a second copy of the envelope. Deferred amounts are not escalated construction costs and they are not the MSBA net. The planning-cost total is $161,857,000 above the envelope because 6 study or design lines are charged at a higher budget the city already published in FY24, FY25, or FY26 (CPS24887 (+$19,500,000), CPS25087 (+$9,650,000), CPS25132 (+$17,650,000), CPS25134 (+$19,757,000), CPS25252 (+$47,500,000), CPS25255 (+$47,800,000)). Those restored dollars are inside the funded list, which is why other projects' planning costs do not fit. Adding the 22 funded dollars to the 17 deferred dollars and comparing the sum to the envelope mixes the envelope with the larger planning-cost total.

| Check | Amount |
|---|---:|
| FY27 envelope (deduped capital-plan lines) | $579,188,087 |
| Funded planning cost | $579,143,308 |
| Left unallocated | $44,779 |
| Funded + unallocated (equals the envelope) | $579,188,087 |
| Deferred planning cost | $161,901,779 |
| Funded + deferred (equals every project's planning cost, once) | $741,045,087 |
| Planning cost above the FY27 line (restored study budgets) | $161,857,000 |

Result against the **$579,188,087** envelope:

- **Funded:** 22 projects, $579,143,308 of planning cost.
- **Deferred:** 17 projects, $161,901,779 of planning cost that did not fit. These dollars are not escalated, and none of these projects is also in the funded list.
- **Left unallocated:** $44,779.
- **Cut line:** the first deferred project is risk rank 20. Projects below that rank are still funded when their planning cost fits in what remains. The reason on each deferred row says how much was left.

White Stadium (CPS25133) ranks 1 of 39 because of its cost of waiting, not because of building condition. The stadium is not in the 141-building inventory, so condition and systems use the district median. What puts it first is the size of the line ($135,000,000) and the cost of delay. Waiting three years adds $22,976,776.

### Why each deferred project is deferred

| Rank | Project | Name | Planning cost | Reason |
|---|---|---|---|---:|---|
| 20 | CPS25007 | BPS: Capital Maintenance | $22,000,000 | Planning cost of $22,000,000 does not fit in the $4,136,991 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 22 | CPS25260 | HVAC Repairs at Various Schools | $10,000,000 | Planning cost of $10,000,000 does not fit in the $2,936,991 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 23 | CPS25235 | Building Envelope Repairs at Various Schools | $10,000,000 | Planning cost of $10,000,000 does not fit in the $2,936,991 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 24 | CPS25376 | preK Expansion Districtwide | $3,000,000 | Planning cost of $3,000,000 does not fit in the $2,936,991 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 25 | CPS25172 | Security Cameras | $25,000,000 | Planning cost of $25,000,000 does not fit in the $2,936,991 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 26 | CPS25085 | Technology Infrastructure | $14,000,000 | Planning cost of $14,000,000 does not fit in the $2,936,991 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 28 | CPS25313 | School Yard Improvements | $6,000,000 | Planning cost of $6,000,000 does not fit in the $1,936,991 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 29 | CPS24979 | Drinking Water Upgrades at Various Schools | $10,360,000 | Planning cost of $10,360,000 does not fit in the $1,936,991 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 30 | CPS25238 | Pool Upgrades and Repairs at Various Schools | $10,000,000 | Planning cost of $10,000,000 does not fit in the $1,936,991 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 31 | CPS24970 | Mattahunt School | $16,000,000 | Planning cost of $16,000,000 does not fit in the $1,936,991 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 32 | CPS25366 | Dorchester Field House Site Improvements | $2,000,000 | Planning cost of $2,000,000 does not fit in the $1,936,991 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 33 | CPS24969 | Radiator Covers at Various Schools | $3,000,000 | Planning cost of $3,000,000 does not fit in the $1,936,991 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 35 | CPS25234 | Elevator Upgrades at Various Schools | $6,000,000 | Planning cost of $6,000,000 does not fit in the $44,779 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 36 | CPS25399 | ARP 2025: Roof and Heat Pumps at 3 Schools | $1,100,000 | Planning cost of $1,100,000 does not fit in the $44,779 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 37 | CPS25314 | Security and Life Safety System Upgrades at Various Schools | $7,200,000 | Planning cost of $7,200,000 does not fit in the $44,779 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 38 | CPS25398 | ARP 2024: Lyndon & Gardner Improvements | $10,961,779 | Planning cost of $10,961,779 does not fit in the $44,779 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |
| 39 | CPS25370 | Frederick School Renovation | $5,280,000 | Planning cost of $5,280,000 does not fit in the $44,779 still unallocated after higher-risk projects were funded from the $579,188,087 FY27 BPS envelope. Skipped, not a judgment that the project is unworthy. The next project that fits is still considered. |

## Full ranking

| Rank | Project | Name | Score | Tier | Planning cost | Decision |
|---|---|---|---:|---|---:|---|
| 1 | CPS25133 | White Stadium Renovation | 62.4 | critical | $135,000,000 | Funded |
| 2 | CPS25255 | Shaw School and Taylor School Study and Design | 60.9 | critical | $50,000,000 | Funded |
| 3 | CPS25369 | South Boston Education Complex Renovation | 60.5 | critical | $15,000,000 | Funded |
| 4 | CPS25319 | Renew Boston Trust Phase 3C | 59.3 | high | $25,192,387 | Funded |
| 5 | CPS24887 | Blackstone School Renovation | 57.0 | high | $20,000,000 | Funded |
| 6 | CPS25397 | ARP 2024: Kenny & O'Donnell Improvements | 55.3 | high | $2,962,884 | Funded |
| 7 | CPS25395 | ARP 2024: Adams School Improvements | 54.6 | high | $19,996,706 | Funded |
| 8 | CPS25051 | Madison Park Technical Vocational High School Design | 53.5 | high | $100,000,000 | Funded |
| 9 | CPS25396 | ARP 2024: Everett & Murphy Improvements | 53.5 | high | $6,422,119 | Funded |
| 10 | CPS25367 | Brighton High School | 52.9 | high | $10,000,000 | Funded |
| 11 | CPS25134 | Mel King Academy Design | 52.4 | high | $20,257,000 | Funded |
| 12 | CPS25306 | Bathroom Improvements at Various Schools | 52.4 | high | $27,000,000 | Funded |
| 13 | CPS24683 | BPS: MSBA ARP Reserve | 51.7 | high | $50,000,000 | Funded |
| 14 | CPS25353 | Roof Repairs at Various Schools | 51.0 | high | $10,000,000 | Funded |
| 15 | CPS25090 | Roxbury Elementary School Study | 50.4 | high | $500,000 | Funded |
| 16 | CPS25087 | Allston Elementary School Design | 50.2 | high | $10,150,000 | Funded |
| 17 | CPS25252 | Ruth Batson Academy | 50.1 | high | $50,000,000 | Funded |
| 18 | CPS25132 | West Roxbury Education Complex | 48.9 | high | $18,150,000 | Funded |
| 19 | CPS25043 | Mather School Envelope | 48.7 | high | $4,420,000 | Funded |
| 20 | CPS25007 | BPS: Capital Maintenance | 48.5 | high | $22,000,000 | Deferred |
| 21 | CPS25233 | Door Alarms Upgrades at 6 Schools | 48.2 | high | $1,200,000 | Funded |
| 22 | CPS25260 | HVAC Repairs at Various Schools | 48.0 | high | $10,000,000 | Deferred |
| 23 | CPS25235 | Building Envelope Repairs at Various Schools | 47.1 | high | $10,000,000 | Deferred |
| 24 | CPS25376 | preK Expansion Districtwide | 47.0 | high | $3,000,000 | Deferred |
| 25 | CPS25172 | Security Cameras | 46.1 | high | $25,000,000 | Deferred |
| 26 | CPS25085 | Technology Infrastructure | 45.2 | high | $14,000,000 | Deferred |
| 27 | CPS25140 | John F. Kennedy School Fire Alarms | 45.0 | high | $1,000,000 | Funded |
| 28 | CPS25313 | School Yard Improvements | 45.0 | high | $6,000,000 | Deferred |
| 29 | CPS24979 | Drinking Water Upgrades at Various Schools | 44.9 | medium | $10,360,000 | Deferred |
| 30 | CPS25238 | Pool Upgrades and Repairs at Various Schools | 44.9 | medium | $10,000,000 | Deferred |
| 31 | CPS24970 | Mattahunt School | 44.2 | medium | $16,000,000 | Deferred |
| 32 | CPS25366 | Dorchester Field House Site Improvements | 44.2 | medium | $2,000,000 | Deferred |
| 33 | CPS24969 | Radiator Covers at Various Schools | 43.0 | medium | $3,000,000 | Deferred |
| 34 | CPS25056 | Kennedy Academy Envelope | 42.9 | medium | $1,892,212 | Funded |
| 35 | CPS25234 | Elevator Upgrades at Various Schools | 42.1 | medium | $6,000,000 | Deferred |
| 36 | CPS25399 | ARP 2025: Roof and Heat Pumps at 3 Schools | 41.0 | medium | $1,100,000 | Deferred |
| 37 | CPS25314 | Security and Life Safety System Upgrades at Various Schools | 38.9 | medium | $7,200,000 | Deferred |
| 38 | CPS25398 | ARP 2024: Lyndon & Gardner Improvements | 38.5 | medium | $10,961,779 | Deferred |
| 39 | CPS25370 | Frederick School Renovation | 32.4 | medium | $5,280,000 | Deferred |

## What is simulated, in one place

Treat these as practice data, never as a finding about a real school:

- `SIMULATED_building_systems.csv` — system-by-system condition, life, and urgency.
- `SIMULATED_work_orders.csv` — maintenance tickets.
- `SIMULATED_building_attributes.csv` — design capacity and facility condition index.
- `SIMULATED_enrollment_projection.csv` — enrollment through 2036, built from the real history but still marked simulated.
- `SIMULATED_cost_options.csv` — repair, renovate, addition, and replacement ranges.
- `SIMULATED_district_context.json` — planning notes. Its project count and dollar total repeat the double-counted row sum. We did not use that total.

Public or derived-from-public, and not simulated: the FY27 capital plan, the FY24–FY26 plans, BuildBPS condition and year built (via the derived building table), DESE enrollment and low-income share, BERDO energy intensity, and the MSBA project list (derived from a published PDF; school names in that file are messy).

Every factor on every project carries `source_file` and `source_is_simulated`. If the flag is true, say "simulated" out loud before you quote it.

## Known gaps

- **$605 million matches neither total.** The deduplicated FY27 BPS total is $579,188,086.80 ($579,188,087 in whole dollars). The 51-row sum is $659,927,256.10 and double-counts. The brief's $605 million is neither number.
- **`GHG_MTCO2E_2023` is kilograms, not metric tons.** The name says metric tons. The values are about the right size in kilograms per square foot. This score does not use the column. Treating it as tons would overstate a BERDO penalty about a thousand-fold.
- **Some BERDO totals are copied onto two buildings** (same energy intensity and the same greenhouse-gas figure): Madison Park with the O'Bryant, the Muñoz Academy with Mission Hill, and the two West Roxbury complex records. The energy factor flags those buildings. It does not pretend the copied intensity is a separate meter.
- **`PUBLIC_schools_buildbps_2015-16.csv` is not valid UTF-8**, so condition, year built, enrollment, low-income share, and energy intensity are read from `DERIVED_school_buildings.csv`. The schools README says that table was joined from BuildBPS, DESE, and BERDO. Check the original when a single rating will be quoted in a vote.
- **The capital plan does not carry building ids.** Matches are a name crosswalk in `analysis/catalog.py`, and each brief lists the buildings used. Boston Collaborative High School is in the state directory and not in the 141-building table. White Stadium is not a school building in that table. The new Roxbury preK-6 project names no site.
- **Some derived DESE names disagree with the BuildBPS name** (Kenny / Holland on BPS-037). The crosswalk follows the capital plan and the BuildBPS name. Where one DESE code is pasted onto two schools that are not a lower/upper pair, enrollment is not used for those buildings. A real lower/upper campus (Curley, Eliot, Kilmer, Roosevelt, Warren-Prescott) keeps one headcount compared with the sum of the buildings' simulated capacities.
- **A handful of FY27 lines are study money sitting where an earlier plan had a construction budget** (Blackstone, Allston, West Roxbury, Mel King, Ruth Batson, Shaw-Taylor). The slip rule restores the city's own earlier number. It does not restore a full simulated replacement cost. Madison Park's published line is $100 million; the simulated renovate-in-place range for that building is several times larger and is shown only as a band.
- **Mel King's FY27 text describes envelope and window work**, while FY24–FY26 published about $20 million. The slip rule charges the older number and the brief tells a planner to confirm the scope.
- **West Roxbury** has two building records (BPS-011A and BPS-011B). The simulated replacement band sums them and may overstate one shared structure.
- **Thirty simulated facility-condition PDFs** are in the data folder and were not parsed. The systems CSV is the structured stand-in, and it is simulated.
- **Monthly utility invoices** (about 151,000 rows) were not re-aggregated. Energy uses the BERDO 2023 site intensity already joined to the building table. A few buildings have no intensity; those factors use the district median.
- **Expended dollars are not a remaining-balance view.** We rank the published project total.
- **MSBA status is a flag, not a factor.** Active rows from the derived October 2026 list are copied onto the brief. Closed-out repairs are not treated as a current partnership.

## How to rerun

```bash
bash scripts/fetch_data.sh
python analysis/run.py
```

The script rewrites `output/projects.json`, `output/allocation.json`, `output/methodology.md`, `output/briefs/`, and `docs/DEMO_SCRIPT.md`. It checks project count, weight sum, score formula, allocation arithmetic, and that every factor has a source. No extra Python packages are required.

## Human sign-off

The model does not apply overrides. If staff disagree, the dashboard should keep the original factors, let them change weights only when the weights still sum to 1, and record the person's name, the date, and the reason before anything is exported for the School Committee or the City Council. Requires human sign-off.
