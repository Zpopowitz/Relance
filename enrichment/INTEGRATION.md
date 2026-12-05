# How to consume building enrichment

Agent E owns `enrichment/` and `output/enrichment/`. Do not edit those from another agent. Read them.

Join key: `building_id`, copied exactly from `DERIVED_school_buildings.csv`. Examples: `BPS-031`, `BPS-081A`. Keep the zeros and the letter suffix. `school_name` is the BuildBPS name and will not always match a capital-plan title. `address`, `neighborhood`, `latitude`, and `longitude` are on each building for the map. `latitude` / `longitude` are WGS84. One source row (`BPS-022C`) had a positive longitude; the file stores the corrected negative value and flags `longitude_sign_corrected_from_71.074564`.

Files:

- `output/enrichment/buildings_enrichment.json` — `{generated_at, indicators, buildings}`. Each building is `{building_id, school_name, address, neighborhood, latitude, longitude, dese_school_code, values, flags}`. `values` is keyed by `indicators[].key`.
- `output/enrichment/buildings_enrichment.csv` — the same rows. `flags` is a ` | `-separated string.
- `output/enrichment/SOURCES.md` — method, coverage, and the district dollar totals. Quote this, not a recalculation, when a number is a district total.

Null means the source did not return a value. `flags` says why. Do not treat a null as zero. Do not impute.

Simulated Grokathon files are not in this output. `source_is_simulated` for every factor below is false. `source_file` should be `output/enrichment/buildings_enrichment.json`, and the explanation should name the public source in `indicators[].source_url`.

## Three factors to add

Keep the facility-condition factors as the majority of the score. A workable split is **0.68** on the factors Agent A already computes (rescaled so they sum to 0.68) plus the three weights below. Weights still sum to 1, so the dashboard can recompute `100 * sum(weight * normalized)`.

If a building is missing one of these three, drop that factor for that building and renormalize the three external weights across the ones that exist. Leave the 0.68 facility block alone. Do not fill the gap with zero, which would make a missing BERDO report look like compliance.

### 1. `berdo_emissions_gap` — weight 0.12

Cost of leaving the building on its 2023 emissions when the next BERDO standard applies.

- Label: BERDO emissions over the next standard
- `raw_value`: `values.berdo_gap_vs_first_standard_kgco2e_sf` (kgCO2e per square foot). Positive means the 2023 intensity would miss the standard. Negative means it would pass.
- `normalized`: `min(1, max(0, gap / 4.0))`. A gap of 0 is 0. A gap of 4.0 kg/sf (about one extra standard above the 2025 Education limit of 3.9) is 1. The observed 2023 intensities run from about 2.5 to 8.2, so this cap sits near the top of the portfolio.
- Null when `berdo_gap_vs_first_standard_kgco2e_sf` is null (no 2023 report, or under 20,000 sf and not covered). Buildings of 20,000–34,999 sf are scored against the 2030 standard of 2.4, because that is the first standard the ordinance applies to them. Buildings at or above 35,000 sf are scored against 3.9.
- The dollar screen, for the project card and not for the score, is `values.berdo_acp_usd_annual_first_standard`. It is `max(0, gap) * area / 1000 * 234`, rounded to the dollar. $234 per metric ton is the ordinance's initial alternative compliance payment.
- Explanation staff can read aloud: "At its 2023 emissions, this building would owe about $X a year in BERDO alternative compliance payments once the {berdo_first_standard_period} Education standard applies, if the building and the emissions factors stay as they are."
- Shared campuses (`flags` containing `berdo_record_shared_with`) point at one BERDO row. The dollar figure is the whole property, not a split. When summing a district total, count each `values.berdo_property_key` once. The deduped totals are already in `SOURCES.md`: about **$1.97 million a year** if each property at least 35,000 sf complied alone against the 2025 standard (47 of 73 properties over 3.9 kg/sf), and about **$1.55 million** if the district were allowed to net those properties as one portfolio. Against the 2030 standard of 2.4 kg/sf, **all 99 covered properties are over**, and the standalone and netted figures are the same, about **$4.87 million a year**. Say that these are screening estimates. They hold 2023 emissions constant. They are not an invoice.

### 2. `flood_exposure` — weight 0.10

- Label: Flood exposure at the building point
- `raw_value`: `values.flood_exposure_ordinal` (0, 1, 2, or 3)
- `normalized`: ordinal / 3
- Meaning: 3 = in a FEMA special flood hazard area, or in the Climate Ready Boston 9-inch (2030s) 1% flood, or in the 21-inch high-tide layer. 2 = first reached by the 21-inch (2050s) 1% flood. 1 = first reached by the 36-inch (2070s) 1% flood. 0 = outside all of those.
- In this file, 11 buildings score 3, and all 11 are in East Boston. One of them, the Dante Alighieri Montessori (`BPS-078`), is also in FEMA zone AE. A spot check of five points against FEMA's national flood layer agreed with the city clip on whether the point is in a special flood hazard area. No building coordinate falls in the 21-inch high-tide layer: the East Boston schools are in the storm flood, not in regular tidal flooding, on these layers.
- Explanation: "This building point is inside the {earliest scenario} published by the city, so a long-lived renovation should show how flood risk is being designed for."

### 3. `deferral_equity` — weight 0.10

This is who bears a delay. It is not a defect in the building. The dashboard should label it that way and let staff set the weight to 0 in a public session. Default it to 0.10 so the choice is visible, not hidden.

- Label: High-needs share, cost of deferring this school
- `raw_value`: `values.dese_high_needs_pct` (percent of enrollment)
- `normalized`: percent / 100
- Source: DESE selected populations, school year 2025-26, field `hn_pct` (students who are low income, English learners, or students with disabilities). 111 of 141 buildings have a linked school row. The rest are flagged `no_dese_school_code` or `dese_sy2026_school_row_missing`.
- Do not substitute the census tract poverty rate when the school rate is missing. Tract income and child poverty are neighborhood context and are on the record for the map and the brief. Median high-needs share among linked schools is 88.9%. Median tract child-poverty rate is 10.6%, and some tracts are 0 or 100 with a margin of error of 20 points or more (`acs_child_poverty_margin_of_error_at_least_20_points`). Do not quote those rates without the margin (`acs_pct_children_in_poverty_moe`).

## Show these, do not score them by default

**Heat.** `heat_afternoon_heat_index_f` is populated for all 141 buildings and only spans about 93.7°F to 99.6°F. 140 are at or above 95°F. A weight on it would not change the ranking. Draw it as a map color and a one-line caption: the city's modeled afternoon heat index puts nearly every BPS building in a hot tract. That is a district fact for a hearing, not a way to pick a project.

**Transit.** `mbta_nearest_rapid_transit_m`, stop name, and line, plus `mbta_nearest_frequent_bus_m`. Frequent Bus is the MBTA's own label in the December 3, 2026 GTFS, including the Silver Line. It is the current high-frequency network, not the retired 2013 key-bus list. Distance is a straight line, so a walk is at least this long. Median distance to rapid transit is 772 meters. 18 buildings are more than 800 meters from both rapid transit and a frequent bus stop, mostly in West Roxbury. Use a badge ("770 m to Jackson Square, Orange"). Do not add a default risk weight. A school far from the T is not, by itself, a more failing building.

## Dashboard

Join `output/projects.json` to this file on `building_id`. As of the current `projects.json`, 16 of 39 projects carry a `building_id` and all 16 match a row here. The other 23 have `building_id` null, so they will not pick up flood, BERDO, or equity until that field is filled. Do not guess a building from the project title.

Map:

- Point color from `flood_exposure_ordinal` (0 gray, 1 yellow, 2 orange, 3 red). Tooltip: school name, `crb_earliest_1pct_flood`, `fema_flood_zone`, and the first-period ACP if it is not null.
- Optional second style: afternoon heat index, with the caption above so a red heat map is not read as a priority list.

Project card badges, each with the source line from `indicators[]` (label, source URL, retrieved date):

- "FEMA zone AE" when `fema_in_sfha` is 1, using `fema_flood_zone`.
- "2030s flood" when `crb_in_9in_slr_1pct_flood` is 1. "2050s flood" when the earliest 1% scenario is `2050s_21in_1pct`. "2070s flood" for `2070s_36in_1pct`.
- "BERDO, about $X/year if nothing changes" using `berdo_acp_usd_annual_first_standard` and `berdo_first_standard_period`. Hide it when the value is null. If the flag says the record is shared, say "campus payment, not this building alone."
- "High needs 89%" from `dese_high_needs_pct`.
- Transit: "{meters} m to {stop} ({line})".

A district strip, sourced from `SOURCES.md` rather than summed again in the browser: 11 East Boston buildings in the 2030s flood layer; about $2.0 million a year in standalone 2025 alternative compliance payments, about $4.9 million a year if 2023 emissions are still in place when the 2030 standard arrives.

Flags render as small audit notes, not as alarms. `berdo_address_link_fuzzy` means the organizer matched a nearby street number. `berdo_under_20000_sf_not_covered` means the emissions standard does not apply.

## Equity distribution

`python enrichment/equity_report.py` writes three files the dashboard can render without recomputing.

- `output/enrichment/equity_distribution.json` has `headlines`, then `groups` for `neighborhood`, `high_needs_quartile`, `child_poverty_quartile`, and `flood_exposure`. Each row has `funded_usd`, `deferred_usd`, `funded_share_pct`, `deferred_share_pct`, `project_count`, `mean_risk_score`, `students`, and `funded_usd_per_student`.
- `output/enrichment/equity_map.svg` and `output/enrichment/equity-map.png` are the projector map. `equity_bars.svg` and `equity-bars.png` are the high-needs bar chart. `funded_usd` in the JSON is the sum of `allocation.json` funded rows at the time `python enrichment/equity_report.py` last ran. The district pipeline runs that script after analysis, so a new ranking rewrites these files instead of leaving the previous funded total in place.
- `output/data_issues.json` is the register to hand back to BPS. `issue_count` is 25 (9 high, 14 med, 2 low). Each issue has `id`, `source_file`, `field_or_row`, `issue`, `impact`, `severity`, `suggested_fix`, and `found_by`.

Dollars are the allocation's planning cost. A project with no linked building is **district-wide** and is not divided across neighborhoods. A project with buildings is split evenly across those buildings, and each share follows that building's neighborhood, its own high-needs quartile, its own child-poverty quartile, and its own flood class. `funded_usd_per_student` is null when any building in the group has no enrollment. Q1 is the lowest concentration of need. Q4 is the highest.

Headlines to put on the district strip, in this order:

1. Schools in the highest-need quartile get **26.5% of funded dollars ($153.4 million)** and hold **35.0% of the buildings on the highest-risk projects** (7 of 20). Highest-risk means a risk score at or above the 75th percentile of the 39 projects. The cutoff is stored as `highest_risk_score_cutoff` in the JSON.
2. Those same schools have **$26,752 of funded dollars per student**, against **$5,756** in the lowest-need quartile. Both of those groups have enrollment on every served building.
3. Schools in the highest child-poverty quartile get **35.0% of funded dollars ($202.8 million)** and **$14.1 million** of what is deferred.
4. District-wide programs are **$185.5 million funded (32.1%)** and **$86.4 million deferred**, across 10 projects, in one row.
5. The 11 buildings in the 2030s flood layer are all in East Boston. They sit on **7.6% of funded dollars ($43.8 million)**. None of that class's dollars are deferred.

Say two joins out loud before treating the high-need total as final. The $50 million Ruth Batson line is on `BPS-110A` in the risk score and on `BPS-068` in the plan set. The $27 million bathroom line is titled for various schools, and only Condon is in the building table, so the whole amount sits on that school. Both are in `output/data_issues.json`.

On screen: the map on the left, the bar chart on the right or the next slide, and a link to the 25 data issues. Do not re-sum the groups in the browser. Read `funded_usd` from the JSON.
