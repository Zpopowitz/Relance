# Relance

Relance is a capital-planning tool for Boston Public Schools staff and the city's Public Facilities Department. The district has 141 aging buildings. The FY27–31 capital plan lists 39 BPS projects. Relance does three things:

1. It prices every project and scores the risk of waiting, with every factor traced to a source file and simulated inputs labeled.
2. It ranks projects from highest risk to lowest and allocates the published BPS envelope in that order, skipping a project that does not fit and recording why.
3. For projects that need a new or substantially renovated building, it can write a building program and a 2D plan set (the architecture pipeline) and show the result to staff (the dashboard).

Outputs are written for the School Committee, the City Council, and families. A score or a dollar figure is not a vote. Requires human sign-off.

This repository was built for the Grok Bot Hackathon, Schools track. It is not Boston Public Schools policy and it is not an official condition assessment. Simulated files are practice data.

## Run it for your district

Copy `config/district.example.yaml`, point it at your capital-plan CSV, building CSV, and a project-to-building crosswalk, then:

```bash
python -m relance validate --config config/your-district.yaml
python -m relance run --config config/your-district.yaml --out output/your-district
```

`scripts/run_all.sh` and `scripts/run_all.ps1` do the same thing and default to `config/bps.yaml`, which reproduces the Boston run. The capital plan is required. If buildings, cost options, enrichment, or the cost model are missing, that stage is skipped and the command says so instead of stopping. Column rules are in `docs/INPUTS.md`.

`examples/sample_district/` is a SYNTHETIC six-project set, not Boston data, for trying the command without the Grokathon download. The dashboard reads `output/` unless `RELANCE_OUTPUT_DIR` points somewhere else.

```bash
RELANCE_OUTPUT_DIR=output/your-district npm --prefix web run dev
```

## Run the analysis

The schools data is fetched into `data/grokathon/` and is not committed (some files are very large).

```bash
bash scripts/fetch_data.sh
python analysis/run.py
```

`analysis/run.py` uses only the Python standard library. It rewrites:

- `output/projects.json` — cost, risk score, factors, rank, tier
- `output/allocation.json` — funded and deferred projects
- `output/methodology.md` — the method in plain language
- `output/briefs/<project_id>.md` — one page per project
- `docs/DEMO_SCRIPT.md` — a three-minute walkthrough

The committed copies of those files are what the dashboard reads, so it works without rerunning the pipeline.

## Run the architecture pipeline

Owned by the architecture work. From the repo root, after the analysis outputs exist, run the command documented in `architect/` (expected shape: a Python entry point that reads `output/projects.json` and writes `output/architecture/`). Projects with `needs_building_program: true` get a space program and plan sheets. Treat those drawings as a conversation with the committee, not a bid set.

## Run the demo

The demo PC is Windows 11. Python 3.11+ and Node.js may already be installed. Git is not required. From the repo folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run_demo.ps1
```

On macOS or Linux:

```bash
bash scripts/run_demo.sh
```

Each script checks for Python and Node and prints an install link if either is missing. It creates `.venv`, installs `agent/requirements.txt` when that file is present, and starts the assistant on port 8787 in a new window. If `agent/.env` exists, `XAI_API_KEY` is read from it and is not printed. The script then runs `npm ci` and `npm run dev` in `web/` and opens http://localhost:5173. If the `agent/` folder is not in this copy, the dashboard still starts and the script says the assistant was skipped.

## Run the dashboard

Owned by the dashboard work. `web/` is a Vite app on port 5173. It reads the committed files under `output/`. Staff can read the ranking, open a factor, move weights (they must still sum to 1), record an override with a name, and see the allocation cut line. Use the demo script above to start it.

## Repository layout

| Path | What it is |
|---|---|
| `analysis/` | Cost, risk, rank, and allocation. `python analysis/run.py`. |
| `architect/` | Building programs and plan sets. |
| `web/` | Staff dashboard. |
| `output/` | Committed pipeline outputs, including `projects.json`, `allocation.json`, `methodology.md`, and `briefs/`. |
| `output/architecture/` | Programs and sheets from the architecture pipeline. |
| `docs/DEMO_SCRIPT.md` | Finals walkthrough and likely judge questions. |
| `scripts/fetch_data.sh` | Clones the Grokathon schools data. |
| `scripts/run_demo.ps1` | Windows demo launcher (assistant on 8787, dashboard on 5173). |
| `scripts/run_demo.sh` | Same launcher for macOS or Linux. |
| `CONTRACTS.md` | Shared JSON shapes for all three parts. |
| `data/grokathon/` | Local clone of the source data. Gitignored. |

## Data provenance

Source data is the read-only schools bundle at [github.com/Enlaye/Grokathon](https://github.com/Enlaye/Grokathon), folder `data/schools/`. Read `data/schools/README.md` and `DATA_DICTIONARY.md` there before trusting a column.

Prefixes:

- `PUBLIC_` — published data, kept as published.
- `DERIVED_` — joined or parsed from public sources by the organizers. Traceable, but the join can be wrong. This pipeline hits one of those joins (a DESE code pasted onto two different schools) and refuses to use that headcount.
- `SIMULATED_` — synthetic stand-ins for data the district holds internally. Never describe these as an inspection or a bid.

The analysis reads the CSVs, not a hand-copied extract:

- `PUBLIC_capital_plan_fy27.csv` for the project list and the FY27 budget. Department = Boston Public Schools. One `total_budget` per `project_number` (39 projects, **$579,188,086.80** before rounding to **$579,188,087**). The file has 51 BPS rows because multi-site projects repeat the full budget; summing the rows double-counts to about $660 million. The hackathon brief's $605 million is not in the file. Both discrepancies are in `budget_source`.
- `capital_plan_history/` for FY24, FY25, and FY26, used for cost swings and for study lines that were cut far below a previously published budget.
- `DERIVED_school_buildings.csv` for BuildBPS condition, year built, neighborhood, DESE enrollment, low-income share, and BERDO 2023 energy intensity. The original BuildBPS CSV is not valid UTF-8, so the derived master is the file we read.
- `PUBLIC_enrollment_history.csv` for the 2016-to-2026 trend.
- `DERIVED_msba_project_list.csv` for active MSBA phase, as a flag, not as a score.
- `SIMULATED_building_systems.csv`, `SIMULATED_work_orders.csv`, `SIMULATED_building_attributes.csv`, `SIMULATED_enrollment_projection.csv`, and `SIMULATED_cost_options.csv` for the factors and bands marked simulated.

The method, weights, and gaps are in `output/methodology.md`.

If `output/cost_model.json` is present (the cost-model pipeline, joined on the same `CPS` project number), the analysis adds net cost to the city and a "cost of waiting 3 years" factor. The allocation still spends the published planning cost, not the net after MSBA reimbursement. The $605 million brief figure matches neither the deduplicated plan total nor the double-counted row sum.
