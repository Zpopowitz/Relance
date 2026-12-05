"""Committee-facing markdown: briefs, methodology, and the finals demo script."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from catalog import CATALOG

WEIGHTS_ALT = {
    "building_condition": Decimal("0.20"),
    "systems_health": Decimal("0.18"),
    "building_age": Decimal("0.10"),
    "work_order_pressure": Decimal("0.12"),
    "enrollment_mismatch": Decimal("0.12"),
    "energy_intensity": Decimal("0.04"),
    "cost_uncertainty": Decimal("0.10"),
    "equity_need": Decimal("0.14"),
}


def usd(amount: int) -> str:
    return f"${amount:,.0f}"


def money_exact(value: Decimal) -> str:
    quantized = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"${quantized:,.2f}"


def alt_weights(project: dict) -> tuple[dict[str, Decimal], Decimal]:
    """Move 4 percentage points from energy to equity, leaving every other weight put."""
    weights = {factor["key"]: factor["weight"] for factor in project["risk"]["factors"]}
    shift = min(Decimal("0.04"), weights.get("energy_intensity", Decimal("0")))
    weights["energy_intensity"] = weights["energy_intensity"] - shift
    weights["equity_need"] = weights["equity_need"] + shift
    return weights, shift


def rescore(project: dict, weights: dict[str, Decimal]) -> Decimal:
    total = sum(
        (weights[factor["key"]] * factor["normalized"] for factor in project["risk"]["factors"]),
        Decimal("0"),
    )
    return (total * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def top_drivers(project: dict, limit: int = 3) -> list[dict]:
    return sorted(project["risk"]["factors"], key=lambda factor: factor["contribution"], reverse=True)[:limit]


def stadium_note(projects: list[dict]) -> str:
    stadium = next((project for project in projects if project["project_id"] == "CPS25133"), None)
    if stadium is None:
        return (
            "This run is not the Boston capital plan, so there is no White Stadium row. "
            "Read each project's own factors, and treat simulated inputs as labeled."
        )
    delay = stadium["cost"].get("cost_of_delay_3yr_usd")
    delay_bit = f" Waiting three years adds {usd(delay)}." if delay is not None else ""
    return (
        f"White Stadium (CPS25133) ranks {stadium['risk']['rank']} of {len(projects)} "
        f"because of its cost of waiting, not because of building condition. "
        f"The stadium is not in the 141-building inventory, so condition and systems use the district median. "
        f"What keeps the score high is the size of the line ({usd(stadium['cost']['total_usd'])}) and the cost of delay."
        f"{delay_bit}"
    )


def write_documents(
    root: Path,
    projects: list[dict],
    allocation: dict,
    meta: dict,
    budget_source: str,
    out_dir: Path | None = None,
) -> None:
    by_id = {project["project_id"]: project for project in projects}
    funded_ids = {item["project_id"] for item in allocation["funded"]}
    decision = {}
    for item in allocation["funded"]:
        decision[item["project_id"]] = ("Funded", item)
    for item in allocation["deferred"]:
        decision[item["project_id"]] = ("Deferred", item)

    output_dir = out_dir or (root / "output")
    briefs = output_dir / "briefs"
    briefs.mkdir(parents=True, exist_ok=True)
    note = stadium_note(projects)
    for project in projects:
        status, item = decision[project["project_id"]]
        text = render_brief(project, status, item, len(projects), note)
        (briefs / f"{project['project_id']}.md").write_text(text, encoding="utf-8")

    (output_dir / "methodology.md").write_text(
        render_methodology(projects, allocation, meta, budget_source, by_id),
        encoding="utf-8",
    )
    # A district run that writes somewhere other than the repo output/ must not
    # replace the committed demo script.
    if output_dir.resolve() == (root / "output").resolve():
        (root / "docs").mkdir(parents=True, exist_ok=True)
        (root / "docs" / "DEMO_SCRIPT.md").write_text(
            render_demo(projects, allocation, by_id),
            encoding="utf-8",
        )


def render_brief(project: dict, status: str, item: dict, total_projects: int, stadium_line: str) -> str:
    cost = project["cost"]
    risk = project["risk"]
    drivers = top_drivers(project)
    driver_text = "; ".join(
        f"{factor['label']} ({factor['contribution']} points)" for factor in drivers
    )
    program = (
        "This project needs a building program (new school or substantial renovation). "
        "The architecture pipeline writes that program and the plan sheets under output/architecture/."
        if project["needs_building_program"]
        else "This project does not need a new building program. It is a repair, a partial upgrade, a reserve, or a non-school scope."
    )
    description = project["description"] or "No description was published in the FY27 capital plan."
    locations = "; ".join(project["locations"]) if project["locations"] else "not named on the location field"
    neighborhood = project["neighborhood"] or "not assigned"
    building = project["building_id"] or "none (see flags when more than one building is in scope)"
    rows = []
    for factor in risk["factors"]:
        simulated = "Yes" if factor["source_is_simulated"] else "No"
        rows.append(
            "| {label} | {weight:.0%} | {raw} | {norm:.2f} | {points} | {sim} | {why} |".format(
                label=factor["label"],
                weight=float(factor["weight"]),
                raw=str(factor["raw_value"]).replace("|", "/"),
                norm=float(factor["normalized"]),
                points=factor["contribution"],
                sim=simulated,
                why=factor["explanation"].replace("|", "/"),
            )
        )
    if status == "Funded":
        decision_line = (
            f"**Funded.** {usd(item['amount_usd'])} fits in the FY27 BPS envelope. "
            f"After this project the running total is {usd(item['cumulative_usd'])}. "
            f"Risk rank {item['rank']}."
        )
    else:
        decision_line = f"**Deferred.** {item['reason']}"
    extra_lines = []
    if "net_city_cost_usd" in cost:
        extra_lines.append(f"| Net cost to the city | {usd(cost['net_city_cost_usd'])} |")
        extra_lines.append(f"| Escalated gross | {usd(cost['escalated_usd'])} |")
        extra_lines.append(f"| Expected MSBA reimbursement | {usd(cost['msba_reimbursement_usd'])} |")
        extra_lines.append(f"| Cost of waiting 3 years | {usd(cost['cost_of_delay_3yr_usd'])} |")
    if project.get("cost_of_delay_3yr_rank"):
        extra_lines.append(f"| Rank on 3-year cost of waiting | {project['cost_of_delay_3yr_rank']} of {total_projects} |")
    extra_cost_rows = "\n".join(extra_lines)
    berdo_dollars = project.get("berdo_acp_usd_annual")
    if berdo_dollars is None:
        berdo_line = (
            "BERDO: no annual alternative-compliance figure is tied to this project. "
            "Where the factor is missing it is left out of the score and the weights are renormalized. It is not entered as zero."
        )
    else:
        campus = " The figure is a campus payment where the BERDO row is shared, and each property is counted once." if project.get("berdo_payment_is_campus") else ""
        count = project.get("berdo_property_count") or 1
        scope = f" across {count} properties, each BERDO property counted once," if count > 1 else ""
        berdo_line = (
            f"BERDO: about {usd(int(berdo_dollars))} a year{scope} if 2023 emissions stay in place "
            f"when the first Education standard applies. This is a screening estimate, not an invoice.{campus}"
        )
    display = project.get("display") or {}
    heat = display.get("heat_afternoon_heat_index_f")
    meters = display.get("mbta_nearest_rapid_transit_m")
    stop = display.get("mbta_nearest_rapid_transit_stop")
    line = display.get("mbta_nearest_rapid_transit_line")
    if heat is None and meters is None:
        place_line = "Heat index and transit distance are not on this card because the project has no building pin. Neither field has a score weight."
    else:
        heat_bit = f"Afternoon heat index at the pin: {heat}°F." if heat is not None else "Afternoon heat index is not on the pin."
        if meters is not None and stop:
            transit_bit = f"Transit: {int(round(float(meters)))} m to {stop} ({line}), straight-line."
        elif meters is not None:
            transit_bit = f"Transit: {int(round(float(meters)))} m to the nearest rapid-transit stop, straight-line."
        else:
            transit_bit = "Transit distance is not on the pin."
        place_line = f"{heat_bit} {transit_bit} Display only. No weight. A hot tract and a long walk are not, by themselves, a more failing building."
    stability = project.get("rank_stability") or {}
    if stability:
        pct_funded = stability["pct_funded"]
        if pct_funded >= 90:
            band = "It is in the robust funded set (funded in at least 90 percent of draws)."
        elif pct_funded >= 10:
            band = "It is a swing project: funded in between 10 and 90 percent of draws."
        else:
            band = "It is funded in fewer than 10 percent of draws."
        stability_line = (
            f"Across 2,000 seeded draws, each weight moves by up to 25 percent and then the weights are scaled "
            f"back to 1, and each simulated factor moves by up to 10 percent. This project's rank runs from "
            f"{stability['p10_rank']} to {stability['p90_rank']} (median {stability['median_rank']}; rank 1 is highest risk). "
            f"It is in the top 10 in {stability['pct_in_top10']} percent of draws and funded in {pct_funded} percent. {band}"
        )
    else:
        stability_line = "Rank stability was not computed for this run."
    sources = "\n".join(f"- `{path}`" for path in cost["sources"])
    flags = "\n".join(f"- {flag}" for flag in project["data_flags"]) or "- None."
    factor_sources = "\n".join(
        f"- `{factor['source_file']}` ({factor['label']})"
        + (" — simulated" if factor["source_is_simulated"] else " — public or derived from public data")
        for factor in risk["factors"]
    )
    return f"""# {project['project_id']} — {project['project_name']}

Requires human sign-off.

{stadium_line}

{berdo_line}

{place_line}

## How stable is this ranking?

{stability_line}

## What it is

**School:** {project['school_name']}
**Neighborhood:** {neighborhood}
**Building id:** {building}
**Type:** {project['project_type'].replace('_', ' ')}
**FY27 status:** {project['status']} ({project['sub_category']})
**Sites (capital-plan locations, budget counted once):** {locations}

{description}

{program}

## Cost and basis

| | |
|---|---|
| Planning cost charged to the allocation | {usd(cost['total_usd'])} |
| FY27 capital plan line | {usd(cost['capital_plan_usd'])} |
| Estimate band | {usd(cost['estimate_low_usd'])} – {usd(cost['estimate_high_usd'])} |
{extra_cost_rows}

{cost['basis']}

Sources for the cost:

{sources}

## Risk score

**{risk['score']}** out of 100. Rank **{risk['rank']}** of {total_projects}. Tier **{risk['tier']}**.

Top drivers: {driver_text}.

The score is 100 times the sum of weight times the 0–1 factor. A higher factor means more reason not to let the project wait.

| Factor | Weight | Reading | Risk 0–1 | Points | Simulated | Why |
|---|---:|---|---:|---:|---|---|
{chr(10).join(rows)}

## Funded or deferred

{decision_line}

## Flags a planner should read

{flags}

## Where the numbers come from

{factor_sources}

Requires human sign-off before this score or this dollar figure is used in a School Committee vote or a City Council appropriation. The reviewer's name, date, and any override belong in the decision record. This file is the analysis, not the decision.
"""


def render_methodology(projects: list[dict], allocation: dict, meta: dict, budget_source: str, by_id: dict) -> str:
    funded_sum = sum(item["amount_usd"] for item in allocation["funded"])
    deferred_sum = sum(item["amount_usd"] for item in allocation["deferred"])
    tiers: dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for project in projects:
        tiers[project["risk"]["tier"]] += 1
    counts = meta["condition_counts"]
    condition_bits = ", ".join(
        f"{counts.get(name, 0)} {name}" for name in ("Poor", "Fair", "Good", "Excellent", "Not Assessed")
    )
    ranking_rows = []
    for project in projects:
        state = "Funded" if project["project_id"] in {item["project_id"] for item in allocation["funded"]} else "Deferred"
        ranking_rows.append(
            f"| {project['risk']['rank']} | {project['project_id']} | {project['project_name']} | "
            f"{project['risk']['score']} | {project['risk']['tier']} | {usd(project['cost']['total_usd'])} | {state} |"
        )
    deferred_rows = []
    for item in allocation["deferred"]:
        project = by_id[item["project_id"]]
        deferred_rows.append(
            f"| {item['rank']} | {item['project_id']} | {project['project_name']} | {usd(item['amount_usd'])} | {item['reason']} |"
        )
    weight_by_key = {key: value for key, value in (meta.get("weights") or {}).items()}
    if not weight_by_key:
        weight_by_key = {factor["key"]: factor["weight"] for factor in projects[0]["risk"]["factors"]}

    def wp(key: str) -> str:
        value = weight_by_key.get(key)
        if value is None:
            return "n/a"
        return f"{float(value) * 100:.1f}%"

    stadium_line = stadium_note(projects)
    robust_lines = "\n".join(
        f"- {item['project_id']} (base rank {item['base_rank']}, funded in {item['pct_funded']} percent of draws, median rank {item['median_rank']})"
        for item in allocation.get("robust_funded") or []
    ) or "- None."
    swing_lines = "\n".join(
        f"- {item['project_id']} (base rank {item['base_rank']}, funded in {item['pct_funded']} percent of draws, median rank {item['median_rank']})"
        for item in allocation.get("swing_projects") or []
    ) or "- None."
    if "cost_of_delay_3yr" in weight_by_key:
        delay_row = (
            f"| Cost of waiting 3 years | {wp('cost_of_delay_3yr')} | "
            "Three-year cost of delay divided by the largest three-year delay in this plan | "
            "`output/cost_model.json` | Only when that project's delay stack includes a simulated repair-bill slice. |"
        )
        delay_note = (
            "Cost of waiting is joined from `output/cost_model.json` on `project_id`. "
            "It is a factor. It is not added into the planning cost the allocation spends."
        )
    else:
        delay_row = ""
        delay_note = (
            "`output/cost_model.json` was not in the tree for this run, so net city cost and "
            "the cost of waiting are not in the score. Rerun `python analysis/run.py` after that file lands."
        )
    return f"""# How Relance scores and funds the BPS capital plan

This note is for a School Committee member who wants to see the math without opening the code. Relance reads the city's FY27–31 capital plan, prices each Boston Public Schools project, scores how risky it is to wait, and then spends the published BPS envelope in that order.

Nothing in this file is a vote. A person has to sign off before a score or a dollar figure is used in public.

## Which projects, and which budget

There are **{len(projects)}** Boston Public Schools projects. The identifier is the city's own `project_number` (for example `CPS25051`) in `PUBLIC_capital_plan_fy27.csv`, keeping only rows whose department is Boston Public Schools.

The file has **{meta['row_count_bps']}** BPS rows, not 39. Some projects are listed once per building, and each of those rows repeats the full project budget. Counting rows, and adding those repeated budgets, produces 51 and **$659,927,256.10**. That is the figure stored in `SIMULATED_district_context.json`. It double-counts. This analysis counts each project number once.

The 39 published budgets sum to **{money_exact(meta['unrounded_bps_sum'])}** before rounding. Two lines are not whole dollars (`CPS25132` at $499,999.50 and `CPS25319` at $25,192,387.30). Rounded half-up, the envelope used here is **{usd(meta['budget_total_usd'])}**.

The **$605 million** figure in the hackathon brief matches neither total. It is not the deduplicated project-number total of **{usd(meta['budget_total_usd'])}**, and it is not the double-counted row sum of **$659,927,256**. The same note is stored in `budget_source` on `output/projects.json`. Each project carries `sites`, the capital-plan location names, with the budget counted once. `project_id` is the capital-plan project number (`CPS25133` and the rest) so it joins `output/cost_model.json`.

## What "total cost" means

Each project has three money figures.

- **FY27 capital plan line** (`capital_plan_usd`). The `total_budget` printed for that project number, once.
- **Planning cost** (`total_usd`). This is what the allocation spends. It equals the FY27 line, except in one case: the FY27 status is still To Be Scheduled, Study Underway, In Design, or New Project, and the FY27 dollars are less than half of the highest budget the city published for the **same project number** in the FY24, FY25, or FY26 capital plans. Then we charge that earlier published budget. The building did not get a new low bid in this file. The line was cut back toward a study. Annual programs and projects already in construction keep the FY27 number even if an older year was higher.
- **Estimate band** (`estimate_low_usd` to `estimate_high_usd`). The low and high of the published budgets across the years we have. If the project is a new school or a major renovation and we could match a building, the band is widened with the matching row in `SIMULATED_cost_options.csv` (replace, or renovate in place). **That simulated range is not charged and is not a city estimate.** It is there so a member can see when the published line would not actually build the school.

Dollars already marked expended are noted in the brief and are not subtracted. The plan total is the appropriation being ranked.

## The risk score

{len(projects[0]['risk']['factors'])} factors. Weights sum to 1. Each factor is scaled from 0 to 1. Higher means more reason not to wait.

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

This run: {tiers['critical']} critical, {tiers['high']} high, {tiers['medium']} medium, {tiers['low']} low.

### Factors, weights, and sources

| Factor | Weight | What a high score means | Source file | Simulated? |
|---|---:|---|---|---|
| Building condition | {wp('building_condition')} | BuildBPS rated the building Poor (1.00), Fair (0.70), not assessed or missing (0.55), Good (0.35), or Excellent (0.10) | `data/schools/DERIVED_school_buildings.csv` | No. The rating was published in BuildBPS 2015-16. The derived table is the joined copy we could read as text. |
| Systems condition and remaining life | {wp('systems_health')} | Boilers, roofs, windows, and the other 15 systems are in poor condition, past their expected life, or marked urgent | `data/schools/SIMULATED_building_systems.csv` | **Yes.** The file ages the real 2015 ratings forward to 2026. It is not an inspection. |
| Work-order frequency and cost trend | {wp('work_order_pressure')} | Many recent tickets, a high share of emergency and high priority, or material cost rising versus the prior two years | `data/schools/SIMULATED_work_orders.csv` | **Yes.** Synthetic maintenance tickets, Dec 2021–Nov 2026. |
| Enrollment versus capacity | {wp('enrollment_mismatch')} | The school is over about 90% of design capacity now or in the 2032 projection (full risk at 130%), or the projection falls under 65% and enrollment is declining | `data/schools/SIMULATED_enrollment_projection.csv` | **Yes** when capacity or the projection is used. Capacity is `SIMULATED_building_attributes.csv`. The actual headcount is public DESE enrollment on the building table and in `PUBLIC_enrollment_history.csv`. If capacity is missing, the factor uses only that public trend and is marked not simulated. |
| Building age | {wp('building_age')} | Effective age, divided by 110 years and capped at 1. Effective age is 2026 minus the later of year built and the MSBA renovation year | `data/schools/DERIVED_school_buildings.csv` | No. Year built comes from BuildBPS. |
| Equity | {wp('equity_need')} | A higher share of low-income students in SY2026. The share itself is the 0–1 score | `data/schools/DERIVED_school_buildings.csv` | No. The figure is the DESE low-income share carried on the building table. Labels use the BuildBPS name, because Kenny (BPS-037) and UP Academy Holland (BPS-121) share the DESE name Holland Elementary. |
| Cost uncertainty | {wp('cost_uncertainty')} | The published budget for this project number has swung widely across FY24–FY27. The score is (high − low) / high. A project that exists only in FY27 is set to 0.30 | FY24, FY25, and FY26 files in `data/schools/capital_plan_history/`, compared with `PUBLIC_capital_plan_fy27.csv` | No. These are the city's published plans. |
| Energy intensity | {wp('energy_intensity')} | Higher site energy use in 2023. 50 kBtu per square foot is the bottom of the scale and 120 is the top | `data/schools/DERIVED_school_buildings.csv` | No. The intensity is the BERDO 2023 figure joined onto the building table. Some buildings share one copied BERDO total (Madison Park with the O'Bryant, Muñoz with Mission Hill, the two West Roxbury records). The column `GHG_MTCO2E_2023` is kilograms, not metric tons, and it is not used in this score. |
| BERDO emissions over the next standard | {wp('berdo_emissions_gap')} | 2023 emissions intensity above the next Education standard that applies. A gap of 4 kg per square foot is the top of the scale. | `output/enrichment/buildings_enrichment.json` | No. Public BERDO reports. The annual dollar figure on each brief is the screening payment, not part of the score. |
| Flood exposure at the building point | {wp('flood_exposure')} | 0 outside the mapped floods, 1 first reached in the 2070s, 2 in the 2050s, 3 in the 2030s flood or a FEMA special flood hazard area. | `output/enrichment/buildings_enrichment.json` | No. Climate Ready Boston and FEMA. |
| High-needs share, who bears a delay | {wp('deferral_equity')} | Share of students who are low income, English learners, or students with disabilities. This is who bears a delay. It is not a defect in the building. | `output/enrichment/buildings_enrichment.json` | No. DESE 2025-26 high-needs share. Census tract poverty is not used when the school rate is missing. |
{delay_row}

The facility factors above are 68 percent of the default score, rescaled so they keep the same relative size. Building condition remains the largest single weight. BERDO, flood, and high-needs are the other 32 percent (0.12, 0.10, and 0.10). If a matched building is missing one of those three, that factor is left out and only those three weights are renormalized. The 68 percent block stays put. A project with no building (cameras, the repair reserve, drinking water, pools, technology, capital maintenance, preK expansion, White Stadium, the Dorchester field house, the Roxbury study with no site) leaves all three out and renormalizes the facility weights to 1. A missing reading is never stored as zero.

For a project with more than one matched building, `building_id` is the campus primary when one was already set, otherwise the largest building by floor area, so the map has one pin. The three enrichment factors use the **maximum** across those buildings, so the worst site is not averaged away. The annual BERDO dollars on the brief add each BERDO property once. Heat index and distance to rapid transit are on the project as display fields only. They have no weight: nearly every building is in a hot tract, and a long walk is not itself a failing building.

{delay_note}

Why these weights: condition and systems lead, because a failed roof or boiler is why a project is urgent. Work orders show the building is already generating repairs. Enrollment catches both overcrowding and a school that is emptying, which the planning context says not to pour capital into. Age and the low-income share follow the stated priority for the oldest buildings and the highest-need schools. Cost uncertainty flags a number that has already moved, which is a delivery risk. Energy is smaller on purpose: a high bill matters for the Green New Deal goal, and it is not the same thing as a failed boiler. Cost of waiting, when the cost model is present, is 10 percent. The other weights are scaled by 0.9 so they keep the same order of importance. White Stadium leads this risk list because of the cost of waiting, not because of building condition. The same sentence is on every brief. The allocation does not spend `net_city_cost_usd`. That figure is the escalated gross minus modeled MSBA reimbursement, shown beside the planning cost. Whether reimbursement frees room in the capital envelope is a treasury question, not something this screen assumes.

Work-order volume is divided by **{meta['rate_cap']:.0f} orders per year**, the 90th percentile among the {meta['building_count']} buildings, so an ordinary building does not all score as the maximum.

Across those buildings the 2015-16 condition counts are {condition_bits}.

## How the money is allocated

{allocation['method']}

### Why funded plus deferred is larger than the envelope

{allocation.get('reconciliation', '')}

| Check | Amount |
|---|---:|
| FY27 envelope (deduped capital-plan lines) | {usd(allocation['budget_total_usd'])} |
| Funded planning cost | {usd(allocation['funded_planning_cost_usd'])} |
| Left unallocated | {usd(allocation['unallocated_usd'])} |
| Funded + unallocated (equals the envelope) | {usd(allocation['funded_planning_cost_usd'] + allocation['unallocated_usd'])} |
| Deferred planning cost | {usd(allocation['deferred_planning_cost_usd'])} |
| Funded + deferred (equals every project's planning cost, once) | {usd(allocation['planning_cost_total_usd'])} |
| Planning cost above the FY27 line (restored study budgets) | {usd(allocation['restored_above_fy27_usd'])} |

Result against the **{usd(allocation['budget_total_usd'])}** envelope:

- **Funded:** {len(allocation['funded'])} projects, {usd(funded_sum)} of planning cost.
- **Deferred:** {len(allocation['deferred'])} projects, {usd(deferred_sum)} of planning cost that did not fit. These dollars are not escalated, and none of these projects is also in the funded list.
- **Left unallocated:** {usd(allocation['unallocated_usd'])}.
- **Cut line:** the first deferred project is risk rank {allocation['cut_line_rank']}. Projects below that rank are still funded when their planning cost fits in what remains. The reason on each deferred row says how much was left.

{stadium_line}

## How stable is this ranking?

The published rank is one draw with the default weights. Around it, the pipeline reruns the score and the same skip-if-it-does-not-fit allocation **2,000** times with seed **20261205**. Each weight is multiplied by a uniform number between 0.75 and 1.25, then the weights are scaled so they still sum to 1. Each simulated factor's 0–1 value is multiplied by a uniform number between 0.90 and 1.10 and kept inside 0 to 1. Public factors do not move. Rank 1 stays the highest risk, so a p10 rank is the more urgent end of that project's draws and a p90 rank is the less urgent end.

A project is **robust funded** when it is funded in at least 90 percent of draws. It is a **swing project** when it is funded in 10 to 90 percent of draws. Those lists are `robust_funded` and `swing_projects` in `output/allocation.json`. Each project also stores `rank_stability` with p10, median, and p90 rank, plus the percent of draws in the top 10 and the percent funded.

Robust funded:

{robust_lines}

Swing projects:

{swing_lines}

### Why each deferred project is deferred

| Rank | Project | Name | Planning cost | Reason |
|---|---|---|---|---:|---|
{chr(10).join(deferred_rows)}

## Full ranking

| Rank | Project | Name | Score | Tier | Planning cost | Decision |
|---|---|---|---:|---|---:|---|
{chr(10).join(ranking_rows)}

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

- **$605 million matches neither total.** The deduplicated FY27 BPS total is {money_exact(meta['unrounded_bps_sum'])} ({usd(meta['budget_total_usd'])} in whole dollars). The 51-row sum is $659,927,256.10 and double-counts. The brief's $605 million is neither number.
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
"""


def render_demo(projects: list[dict], allocation: dict, by_id: dict) -> str:
    top = projects[0]
    drivers = top_drivers(top, limit=2)
    lead = drivers[0]
    second = drivers[1]
    program = next(project for project in projects if project["needs_building_program"])
    contrast = by_id.get("CPS25395", projects[min(1, len(projects) - 1)])
    funded_sum = sum(item["amount_usd"] for item in allocation["funded"])
    deferred_sum = sum(item["amount_usd"] for item in allocation["deferred"])
    first_deferred = by_id[allocation["deferred"][0]["project_id"]] if allocation["deferred"] else None
    funded_ranks = {item["rank"]: item for item in allocation["funded"]}
    skip_sentence = (
        "In this run, once a project does not fit, nothing cheaper below it fits in the remainder either. "
        "Say that the rule is still skip, not stop: the reason text on each deferred row says how many dollars were left, "
        "and a smaller project further down would have been funded if it had fit."
    )
    if first_deferred is not None:
        later = [
            item
            for item in allocation["funded"]
            if item["rank"] > first_deferred["risk"]["rank"]
        ]
        if later:
            nxt = by_id[later[0]["project_id"]]
            skip_sentence = (
                f"Point at {first_deferred['project_name']} ({first_deferred['project_id']}, "
                f"rank {first_deferred['risk']['rank']}, {usd(first_deferred['cost']['total_usd'])}). "
                f"It does not fit in what is left, so it is skipped. "
                f"{nxt['project_name']} ({nxt['project_id']}, rank {nxt['risk']['rank']}, "
                f"{usd(nxt['cost']['total_usd'])}) is lower risk and smaller, and it is funded. "
                f"That is the rule: skip, then keep going."
            )

    alt, shift = alt_weights(projects[0])
    energy_from = projects[0]["risk"]["factors"]
    energy_now = next(factor["weight"] for factor in energy_from if factor["key"] == "energy_intensity")
    equity_now = next(factor["weight"] for factor in energy_from if factor["key"] == "equity_need")
    moves = []
    for project in projects:
        updated = rescore(project, alt)
        moves.append((updated - project["risk"]["score"], project, updated))
    moves.sort(key=lambda item: item[0])
    down = moves[0]
    up = moves[-1]

    def factor_line(project: dict, key: str) -> str:
        factor = next(item for item in project["risk"]["factors"] if item["key"] == key)
        kind = "simulated" if factor["source_is_simulated"] else "public or derived"
        return (
            f"{factor['label']} is {float(factor['normalized']):.2f} "
            f"({factor['contribution']} points, {kind}). {factor['explanation']}"
        )

    stadium = by_id.get("CPS25133")
    stadium_line = ""
    if stadium is not None:
        stadium_state = "funded" if any(
            item["project_id"] == "CPS25133" for item in allocation["funded"]
        ) else "deferred"
        stadium_line = (
            f"Call out White Stadium ({stadium['project_id']}, rank {stadium['risk']['rank']}, "
            f"score {stadium['risk']['score']}, {usd(stadium['cost']['total_usd'])}, {stadium_state}). "
            f"It is not in the 141-building school inventory, so the building factors are district medians. "
            f"Most of what moves it is the published budget, which grew from $10.5 million in FY24 to $135 million. "
            f"If the committee would rather hold that money for school buildings, that is an override with a name on it."
        )

    deferred_name = first_deferred["project_name"] if first_deferred else "the first project that does not fit"
    deferred_id = first_deferred["project_id"] if first_deferred else ""
    cut = allocation["cut_line_rank"]
    return f"""# Relance demo script (about 3 minutes)

Presenter: BPS capital planning or Public Facilities. Have the dashboard open on the ranking. If the dashboard is not up, the same figures are in `output/projects.json`, `output/allocation.json`, and `output/briefs/`. Do not quote a simulated factor without saying it is simulated.

## 0:00 — The problem (20 seconds)

Boston Public Schools has 141 buildings and **39** projects in the FY27–31 capital plan. The published school lines, counted once per project number, add up to **{usd(allocation['budget_total_usd'])}**. The brief's $605 million is not in the file, and adding every location row double-counts multi-site projects up to about $660 million. Staff cannot see, in one place, which project is riskiest to delay, or what falls off when the envelope runs out. Relance does that, and every number points at a file.

## 0:20 — Ranking (30 seconds)

Open the ranking, highest risk first.

Point at **{top['project_name']}** ({top['project_id']}). Score **{top['risk']['score']}**, tier **{top['risk']['tier']}**, rank **{top['risk']['rank']}** of 39. Planning cost **{usd(top['cost']['total_usd'])}**. Say: the score is 0 to 100. It is a weighted sum of {len(top['risk']['factors'])} factors. Nothing in the score is a hidden adjustment. White Stadium can sit at the top because waiting on a $135 million line is expensive, not because the stadium is a failing school. That is why the cost-of-waiting weight is separate and an override needs a name.

## 0:50 — Factor drill-down (30 seconds)

Open that project.

Lead factor: **{lead['label']}**, {lead['contribution']} points. Read this sentence: "{lead['explanation']}" Source: `{lead['source_file']}`. Simulated: {"yes" if lead["source_is_simulated"] else "no"}.

Second factor: **{second['label']}**. {second['explanation']} Simulated: {"yes" if second["source_is_simulated"] else "no"}.

If you want a single building with a public Poor rating, open **{contrast['project_name']}** ({contrast['project_id']}, rank {contrast['risk']['rank']}, score {contrast['risk']['score']}). {factor_line(contrast, 'building_condition')}

## 1:20 — Weight change and override with sign-off (30 seconds)

Move **energy** from {float(energy_now)*100:.1f}% to {float(energy_now - shift)*100:.1f}% and **equity** from {float(equity_now)*100:.1f}% to {float(equity_now + shift)*100:.1f}%. The weights still sum to 1. The screen should recompute from the stored 0–1 values. No new data pull.

On the committed scores, that shift moves **{up[1]['project_name']}** from {up[1]['risk']['score']} to **{up[2]}**, and **{down[1]['project_name']}** from {down[1]['risk']['score']} to **{down[2]}**. Say those two names if the dashboard matches. If it does not, stop and use the committed ranking. Do not invent a third number.

Then override one project, for example mark {top['project_name']} "fund even if the score drops," or the reverse. The screen asks for a **name and a reason**. That is the sign-off. The original factors stay on the record. The model does not apply the override by itself. Requires human sign-off.

## 1:50 — Allocation cut line (30 seconds)

Scroll to the money. The envelope is **{usd(allocation['budget_total_usd'])}**. We fund in risk order. **{len(allocation['funded'])}** projects are funded, **{usd(funded_sum)}**. **{len(allocation['deferred'])}** are deferred, **{usd(deferred_sum)}** of planning cost. **{usd(allocation['unallocated_usd'])}** is left over. The first project that does not fit is rank **{cut}**{f" ({deferred_name}, {deferred_id})" if deferred_id else ""}.

{skip_sentence}

{stadium_line}

Say clearly: several study lines were $500,000 in FY27 and $10–50 million in the prior published plan. We charged the city's earlier number. We did **not** charge the simulated replacement cost. The band on the brief shows that gap when it is large, especially at Madison Park.

## 2:20 — One building program and plan set (20 seconds)

Open **{program['project_name']}** ({program['project_id']}, rank {program['risk']['rank']}, score {program['risk']['score']}). `needs_building_program` is true. Show the program: design enrollment, the space list, net and gross square feet, and the standard it used. Then one sheet, **A-101 Level 1 floor plan**, and the plan-set PDF if it is there. Paths: `output/architecture/{program['project_id']}/`. Say these are planning drawings for a conversation with the committee, not a bid set, and the assumptions are listed on the program.

## 2:40 — Close on owner impact (20 seconds)

A planner at BPS or Public Facilities can defend every number, see which inputs are simulated, change a weight, and record a human decision before anything goes to the School Committee or the City Council. That is a tool they could use next month on this same capital plan. When the real work-order system and the real condition assessment replace the simulated files, the factors stay, and the flag comes off.

## Three questions judges are likely to ask

### 1. You were told $605 million. Why is the budget different?

The $605 million figure is not in `PUBLIC_capital_plan_fy27.csv`. Filtering to Boston Public Schools and counting each `project_number` once gives **39 projects** and **{money_exact_from_allocation(allocation)}** after rounding to the dollar. The unrounded sum is in the budget section of `output/methodology.md` and in `budget_source` inside `output/projects.json`. There are 51 BPS rows because multi-site projects repeat the full budget. Adding the rows produces about $660 million, which is also what the simulated district-context file repeats. We refused that double count. The discrepancy is written into `budget_source` so nobody has to take the presenter's word for it.

### 2. Which parts are simulated, and how do you keep that out of a public memo?

Condition, age, low-income share, energy intensity, and the capital-plan dollars are public or derived from public files. Systems, work orders, design capacity, enrollment projections, and the repair/renovate/replace ranges are simulated and labeled `source_is_simulated: true` on the factor. The brief has a Simulated column. The rule for a memo: if the flag is true, either say "simulated, for planning practice" or leave the sentence out. The methodology lists every simulated file in one section. We do not describe a simulated boiler rating as an inspection.

### 3. A project is high risk, but the community wants a different one funded. Can staff override it?

Yes. The score is a screen, not a decision. Weights can move if they still sum to 1, and the score recomputes from the stored factors. An override — fund this one anyway, or hold this one — requires a person's name, a date, and a reason, and it does not delete the original factors. Requires human sign-off. The committed outputs are the model *before* any override, so the committee can see what the data said and what the person changed.

## Data issues

Open `output/data_issues.json` before quoting a number that a judge might challenge. That file is the list of join problems, simulated inputs, and places a published figure does not match the $605 million brief. If a row there touches the project on screen, say the flag out loud and point at the source file named on the row.

## How confident is this?

Each project in `output/projects.json` has `rank_stability`: `p10_rank`, `median_rank`, `p90_rank`, `pct_in_top10`, and `pct_funded`. Rank 1 is the highest risk, so the p10 rank is the more urgent end of 2,000 seeded draws and the p90 rank is the less urgent end. `output/allocation.json` lists `robust_funded` (funded in at least 90 percent of draws) and `swing_projects` (funded in 10 to 90 percent). Read the median and the spread for the project on screen. A wide gap between p10 and p90 means the rank moves when the weights move.
"""


def money_exact_from_allocation(allocation: dict) -> str:
    return usd(allocation["budget_total_usd"])
