# What each FY27 project should cost the city

This note is for a School Committee member or a city councilor. The dollars live in `output/cost_model.json`. The script that builds them is `costmodel/run.py`. Every assumption in the JSON has a source. Simulated numbers are marked.

The question this answers, for every Boston Public Schools project in the FY27–31 capital plan:

1. What the project costs in the year construction is in full swing, after construction prices have moved.
2. What the Massachusetts School Building Authority (MSBA) can be expected to pay back, when the project is in the MSBA pipeline or is budgeted as an MSBA project.
3. What is left for the city (the net cost).
4. What it costs to wait 1, 3, or 5 years.

## Which projects

The capital plan file has 51 rows for Boston Public Schools and 39 project numbers. When a project names two schools, the file repeats the full budget on each row. Adding those rows counts the same money twice and produces $659.9 million. That double-counted total is also the figure in the simulated district-context file.

This model keeps one row per project number. The 39 projects total **$579,188,087**. The "$605 million" figure in the product brief is a round number. It is not the total of this file.

`project_id` is the capital plan's own project number, such as `CPS25051`.

## From the capital-plan dollar to a midpoint cost

The capital-plan dollar is treated as a 2026 price. Construction prices move every year. The model moves the budget forward to the midpoint of the work.

The rate is **5.1 percent a year**. That is the year-to-year change in the U.S. Commerce new school buildings index, July 2025 to July 2026, published in ENR's third-quarter 2026 cost report. The local data folder does not contain an escalation rate. MSBA staff, in an August 2025 memo, plan with 3.25 percent a year. That lower rate is stored in the assumptions and is not used in the dollars. Using the school-building index keeps the cost of waiting tied to what school buildings have actually been doing.

A budget grows like compound interest. Two years at 5.1 percent is a factor of 1.051 × 1.051, about 10.5 percent.

The midpoint depends on where the project already is:

| Where the plan says the project is | When the midpoint falls |
| --- | --- |
| Annual program (the five-year FY27–31 programs) | 2029, the middle of that window |
| Study or design money | The year that study money is spent: 2028 if it is in design, 2028.5 if a study is underway, 2030 if it is still to be scheduled |
| Repair already in construction | About 2026.4 (the job is underway; a typical repair takes 1.5 years and is treated as halfway along) |
| Renovation already in construction | About 2026.8 |
| New building already in construction | About 2027.1 |
| Repair, renovation, or new building still in design | Construction starts in 2028. The midpoint is halfway through a 1.5-year repair, a 3-year renovation, or a 4.5-year new building |
| Same, with a study underway | Construction starts in 2029, then the same halfway point |
| Same, still to be scheduled | Construction starts in 2030 |

The 1.5 / 3 / 4.5 year lengths line up with the duration bands in the simulated cost-options file (repairs about 1–2 years, renovations about 2–3, replacements about 4–5). The simulated file is not used for any dollar. It only supports the schedule.

Study lines are escalated to the year the study is spent. They are not escalated out to a future building that is not yet in the capital plan.

## What MSBA pays

MSBA pays a percentage of eligible project costs. The law starts every district at 31 points. Boston's income, property wealth, and student poverty then move that rate. MSBA can add incentive points later (up to 5 for a renovation that adds no new building, up to 2 for maintenance, up to 3 for energy efficiency, up to 1 for indoor air). No single incentive can exceed 6 points, the incentives together cannot exceed 18, and the rate cannot exceed 80 percent. Those rules are in 963 CMR 2.10, in `rules/PUBLIC_963_cmr_2_msba_regulations.pdf`.

This model does not add incentive points on its own. It uses the rate MSBA has already posted on Boston's own projects (district code 0035 on the MSBA project list):

| Work | Rate | Why this rate |
| --- | --- | --- |
| Accelerated Repair projects, and the $50 million Accelerated Repair reserve | 58.94% | The rate posted on Boston's 2024 repair projects (Adams, Everett, Gardner, Kenny, Lyndon, Murphy, O'Donnell) |
| Madison Park (Core program) | 61.89% | Posted on MSBA ID 202500350537 |
| Ruth Batson Academy design (Core) | 61.89% | Posted on MSBA ID 202400350179. 61.89% of the $2.5 million line is MSBA's posted $1,547,250 grant, before escalation |
| Shaw-Taylor feasibility (Core) | 58.31% | Posted on MSBA ID 202300350014. 58.31% of $2,200,000 is MSBA's posted $1,282,820 grant, before escalation |

The local MSBA spreadsheet has the pipeline, the phase, and the scope. It does not have rates. Pipeline membership comes from that file. The rate comes from MSBA's published Boston project list.

The rate is applied to the **escalated** budget. If prices rise before the grant is set, the state share rises with them, until a funding cap binds. The cap used here is the one in effect for approvals on or after January 1, 2026: $605 per eligible square foot for the building, plus $73 for sitework (12 percent of the building limit), plus soft costs up to 20 percent of construction, plus $42 per square foot for demolition and abatement. On this capital plan the cap does not reduce any line. Madison Park's $100 million is well under the cap for a building of about 672,000 square feet. A full vocational-school project, later, would hit it.

MSBA's final audit still takes out costs the rules put on the city: legal fees, permit fees, financing, swing space, land, and most utility work. The capital plan does not split those out, so the reimbursement here is a planning estimate. It will come in somewhat lower after audit.

City maintenance lines (roofs, bathrooms, cameras, envelopes) get **no** reimbursement, even when the scope looks like an Accelerated Repair project. Reimbursement is booked when the capital plan puts the line in an MSBA category or the school is already in the pipeline for that work. A roof the city is paying for itself stays a city cost.

The $50 million Accelerated Repair reserve is eligible at 58.94 percent, and it is not a named school. Several Boston schools are already in the MSBA pipeline without their own capital-plan line (listed in `data_problems`). The reserve may be for them. Their grants are not booked a second time.

## Net cost to the city

Net cost = escalated cost at the midpoint, minus MSBA reimbursement.

For the whole plan, in the current run:

- Capital plan, counted once: **$579,188,087**
- Escalated to each project's midpoint: **$655,708,035**
- Expected MSBA reimbursement: **$139,724,763**
- Net cost to the city: **$515,983,272**

Money already expended is reported on each project and is not subtracted. The net figure is the cost of the work, not the unpaid balance.

## The cost of waiting

Waiting does four things. The 3-year stack is in `delay_drivers`. The same stack for 1 and 5 years is in `delay_drivers_by_horizon`. The pieces add up to `cost_of_delay_usd`.

**1. Construction prices keep rising.** The city's extra capital cost is the growth in the net cost, not the growth in the gross cost. When MSBA is paying 59 percent, the city feels about 41 percent of the escalation. When MSBA is paying nothing, the city feels all of it.

**2. Emergency repairs continue.** The work-order file is simulated. It is flagged `is_simulated: true` on every repair driver. Tickets marked Emergency or High, for 2022 through 2025 (the complete years in the file), are priced with materials from the file plus labor hours at $27.87 an hour. That wage is the May 2024 median for general maintenance workers in the Boston-Cambridge-Newton area from the U.S. Bureau of Labor Statistics. Benefits are not included, so this piece is a floor. If a building's repair bill rose from 2022 to 2025, the rise is carried forward, and it is capped at 12 percent a year so a short simulated series cannot run away. A full renovation is assumed to retire 75 percent of those tickets. A roof project retires roofing tickets. A camera project retires none.

**3. The old building keeps using more energy than a relatively efficient one.** Real utility bills for 2023–2025 (electric, gas, and oil; water is left out) are matched to buildings by the account's site name. The comparison point is the 10th percentile of BPS 2023 site energy intensity in the building file: about **50.9 kBtu per square foot per year**. That is a level the more efficient tenth of BPS buildings already reach. It is not a net-zero school.

Only the share of that gap the project can actually touch is counted:

- A full Core renovation: 70 percent of the gap
- HVAC or geothermal: 50 percent
- Roof plus heat pumps: 55 percent
- Roof, windows, or envelope: 25 percent
- Studies, cameras, technology, alarms, yards, pools: none

Those shares are planning judgments. They are listed in the assumptions. They are not metered savings. Where the 2023 energy-intensity field is blank, intensity is computed from the utility bills themselves, and the source line says so.

**4. BERDO penalties keep coming due.** Boston's Building Emissions Reduction and Disclosure Ordinance charges an alternative compliance payment of **$234 per metric ton** of CO2e over the education standard. The education standard is 3.9 kg per square foot through 2029, then 2.4 through 2034, then lower, reaching zero in 2050. Buildings under 20,000 square feet are outside the rule. Buildings between 20,000 and 35,000 square feet come under it in 2030.

The building file labels its greenhouse-gas column as metric tons. The values are kilograms (they match the 2023 BERDO extract, and they land near 4 to 10 kg per square foot, which is the right range). The model divides by 1,000. Using the column as tons would multiply the penalty by about a thousand.

Where one BERDO total was copied onto two buildings, the kilograms are split by floor area.

A project is charged the same share of the penalty as of the energy gap. A renovated building is treated as meeting the standard for that share.

Adding the cost of waiting across all 39 projects double-counts a building that sits on more than one project (the Kennedy school is on the geothermal project, a roof project, and a fire-alarm project). `totals.cost_of_delay_3yr_usd` is the straight sum. `totals.cost_of_delay_3yr_buildings_once_usd` keeps each building's operating cost on only one project. Escalation is never double-counted, because each capital dollar is in one project. In the current run those two 3-year totals are $87.5 million and $87.4 million. Escalation is most of the plan-wide total. On a small repair at a large, inefficient building, energy and BERDO are most of that project's total.

## One project, walked through

**Shaw-Taylor feasibility (`CPS25255`).** The capital plan is $2,200,000, in design. The study midpoint is 2028, two years out. 2,200,000 × 1.051 × 1.051 = **$2,430,122**. MSBA posts 58.31 percent. 58.31 percent of the escalated amount is **$1,417,004**. The city net is **$1,013,118**. Before escalation, 58.31 percent of $2,200,000 is $1,282,820, which is the grant MSBA posts today. The higher grant in this file is the same rate applied after two years of school-construction inflation. This is design money, so the repair and energy bills of the two buildings are not added. Those bills belong to the construction project, which is not yet a capital-plan line.

**White Stadium (`CPS25133`).** $135 million, in construction, a new east grandstand. It is in the school department's plan and it is an athletics project, so MSBA pays nothing. The midpoint is about 2027.1 and the escalated cost is **$142,769,955**. Waiting three years, at 5.1 percent, adds **$22,976,776**, all of it city money. That is the largest 3-year cost of waiting in the plan, because it is a large budget with no state share.

**Roofs and heat pumps at three schools (`CPS25399`).** The capital plan line is $1.1 million. Three years of city escalation is about $83,000. Three years of extra utility cost and BERDO payments, for the share a roof-and-heat-pump job is assumed to remove, are about $1.2 million. On a small repair in a large inefficient building, the cost of waiting is the bills, not the bid.

## What staff should treat as a judgment

- The 5.1 percent escalation rate, versus MSBA's 3.25 percent planning rate.
- The energy shares (70 / 55 / 50 / 25 percent).
- The 75 percent of emergency tickets a full renovation is assumed to retire.
- Mapping "South Boston Education Complex" to Excel High at 95 G Street, and "Farragut" to the Kennedy Academy building at 10 Fenwood.
- Ruth Batson Academy's MSBA ID points at the McCormack building. The current DESE name Ruth Batson Academy sits on a different building. The design line is joined to the McCormack building and flagged.

## How to rebuild the file

```bash
bash scripts/fetch_data.sh
python costmodel/run.py
```

The script reads `data/grokathon/data/schools` and writes `output/cost_model.json`. It uses only the Python standard library. If `output/enrichment/` later contains a JSON list of buildings with `building_id` and `annual_acp_usd`, that payment is used for buildings that have no emissions figure in the school file.
