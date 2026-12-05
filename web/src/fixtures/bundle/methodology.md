# Methodology

**SAMPLE DATA.** This note describes the fixture loaded when `output/projects.json` is not in the repo yet. It is not the analysis pipeline's methodology. When Agent A publishes `output/methodology.md`, this page renders that file instead and this sample note disappears.

## What this screen is for

Relance ranks Boston Public Schools capital projects so capital-planning staff can see what the $605 million budget covers, what it does not, and who signed off.

## Score

Each project has factors. Every factor has a normalized value from 0 to 1. Higher means more risk or more need.

`score = 100 × Σ (weight × normalized)`

Published weights in this fixture:

| Factor | Weight | Source | Provenance |
| --- | --- | --- | --- |
| Building condition | 28% | `SIMULATED_building_systems.csv` | Simulated |
| Building age | 14% | `DERIVED_school_buildings.csv` | Derived from public records |
| Educational suitability | 18% | `PUBLIC_schools_buildbps_2015-16.csv` | Published (2015) |
| Enrollment pressure | 12% | `SIMULATED_enrollment_projection.csv` | Simulated |
| Energy intensity | 12% | `energy_berdo/PUBLIC_berdo_schools_2023.csv` | Published |
| Equity need | 16% | `DERIVED_school_buildings.csv` (low-income share) | Derived |

Weights sum to 1. The dashboard recomputes scores in the browser when staff move the sliders, using the stored `normalized` values. Staff do not need to rerun the pipeline to see a new rank.

Tiers on the published fixture, and the tiers the dashboard uses after a weight change:

- **Critical** — 60 to 100
- **High** — 45 up to 60
- **Medium** — 30 up to 45
- **Low** — below 30

Until someone edits weights, the screen keeps the tier stored on each project.

## Allocation

Budget: **$605,000,000**, from the shared contract for this exercise.

The rule is deliberate: walk the list from highest risk score to lowest, fund a project when its full cost still fits, and **skip** a project that does not fit so a smaller one behind it can still be funded. The sample set is built so White Stadium ($135 million) does not fit after the higher-ranked schools, while the smaller HVAC bundle does.

Reviewer overrides happen only in the browser:

- A **score override** replaces the model score before ranking. It requires a name and a written reason.
- **Defer** keeps a project out even when the dollars would fit.
- **Fund** reserves the project first. It still has to fit in the budget. It does not create new money.

Nothing in the override log is uploaded. It stays in this browser until someone exports it.

## Cost

`capital_plan_usd` is the FY27–31 published line from `PUBLIC_capital_plan_fy27.csv`. `total_usd` on most fixture rows is **illustrative**, so the portfolio is large enough to show a cut line. The basis sentence on every project says which number is which. Do not read a sample total as a bid or as the capital-plan appropriation.

## Identity

`project_id` is the capital plan's `project_number` (for example `CPS25051`). `building_id` is the BPS building key (`BPS-116`) from `DERIVED_school_buildings.csv`. Districtwide lines and White Stadium have a null building id because the capital plan does not give them one.

## Architecture fixture

Madison Park (`CPS25051`) and Brighton High (`CPS25367`) include a sample program, SVG sheets, and a one-page PDF. Blackstone is flagged as needing a program and has **no** architecture entry, so the empty state is visible. Sheets are stamped sample and are not for construction.

## Provenance

- `PUBLIC_` files are published data, kept as published.
- `DERIVED_` files were built by the dataset organizers from public sources.
- `SIMULATED_` files are synthetic stand-ins. The dashboard badges every factor with `source_is_simulated: true`. Simulated findings are not real conditions.
