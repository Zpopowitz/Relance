# Relance

## ▶ One-click demo

Download the ZIP or clone the repo. Double-click `Run-Relance-Demo.bat` on Windows, `Run-Relance-Demo.command` on macOS, or `run-relance-demo.sh` on Linux. The browser opens at http://localhost:5173.

Prerequisites: Python 3.11+ and Node.js LTS. An optional xAI key goes in `agent/.env`. The launcher copies `agent/.env.example` there if the file is missing, and the assistant runs offline without a key.

Relance is a decision-support tool for Boston Public Schools capital planning staff and the city's Public Facilities Department. It ranks the 39 projects in the FY27–31 capital plan, shows what the published envelope can fund, and turns the projects that need a new or rebuilt school into a program and drawings a committee can read.

Nothing here is a vote. Every figure should be traceable to a file, simulated inputs are labeled, and a person signs off before a number is used in public.

## Three parts

**Analyze** scores cost, risk, and timing.

| Folder | What it writes |
|---|---|
| `analysis/` | `output/projects.json`, `output/allocation.json`, `output/methodology.md`, `output/briefs/` |
| `costmodel/` | `output/cost_model.json` and `output/cost_model_charts/` (includes the uncertainty ranges) |
| `enrichment/` | `output/enrichment/` and `output/data_issues.json` |
| `sequencing/` | `output/sequencing.json` and `output/sequencing/` |

**Access** is how staff, families, and the committee read those files.

| Folder | What it does |
|---|---|
| `agent/` | Staff assistant on port 8787 (offline without a key), family translations, and committee-memo drafts |
| `web/` | Dashboard on port 5173: one scrolling Portfolio page. There is no tab bar. A project row still opens its detail, including drawings. |

**Architect** draws the buildings.

| Folder | What it writes |
|---|---|
| `architect/` | Building programs and 2D plan sets in `output/architecture/` (10 projects), plus Blender massing and walkthroughs when Blender is installed |
| `plans/` | 2D scope sheets and enrollment variants for all 39 projects in `output/plans/` |

`python -m relance run` calls these stages in that order. See [docs/HANDOFF.md](docs/HANDOFF.md).

## Quickstart

Prerequisites: **Python 3.11+**, **Node.js LTS**, and optionally **Blender 4.2 or 5.3** for 3D. Git is not required to run the demo.

The assistant key lives only in `agent/.env`. Copy the example and paste your key. The file is gitignored. Never commit it. With no key, the assistant stays in offline mode and answers from the files on disk.

```bash
cp agent/.env.example agent/.env
```

Windows, from the repo folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run_demo.ps1
```

Mac or Linux:

```bash
bash scripts/run_demo.sh
```

The script checks for Python and Node, creates `.venv`, installs `agent/requirements.txt` when that folder is present, starts the assistant at http://127.0.0.1:8787, then runs `npm ci` and `npm run dev` in `web/` and opens http://localhost:5173. The ranking, briefs, and drawings are already in `output/`, so the dashboard works even if you never rerun the pipelines.

## Run it for your district

Copy [config/district.example.yaml](config/district.example.yaml), point it at your CSVs and a project-to-building crosswalk, and read [docs/INPUTS.md](docs/INPUTS.md) for required and optional columns.

```bash
python -m relance validate --config config/district.example.yaml
python -m relance run --config config/your-district.yaml --out output/your-district
```

`config/bps.yaml` is the Boston default. A missing buildings file, enrichment file, cost model, or Blender install skips that stage and prints why. The capital plan is the one file the run will not start without.

`examples/sample_district/` is a **SYNTHETIC** six-project set for trying the command without the Boston download.

The dashboard reads `output/` unless you set `RELANCE_OUTPUT_DIR`:

```bash
RELANCE_OUTPUT_DIR=output/your-district npm --prefix web run dev
```

## Outputs map

| File | Written by |
|---|---|
| `output/projects.json` | `analysis/` — one record per project: cost, score, factors, rank |
| `output/allocation.json` | `analysis/` — funded, deferred, and rank-stability lists |
| `output/methodology.md` | `analysis/` — the method in plain language |
| `output/briefs/*.md` | `analysis/` — one page per project |
| `output/cost_model.json` | `costmodel/` — escalation, MSBA share, net city cost, delay, P10/P50/P90 |
| `output/cost_model_charts/` | `costmodel/` uncertainty charts |
| `output/enrichment/` | `enrichment/` — BERDO, flood, heat, transit, high-needs |
| `output/data_issues.json` | `enrichment/equity_report.py` — 25 problems to hand back to the city |
| `output/architecture/` | `architect/` — program, SVG sheets, and (where built) GLB, blend, and walkthrough |
| `output/plans/` | `plans/` — scope diagrams and enrollment variants for every project |
| `output/sequencing.json` and `output/sequencing/` | `sequencing/` — FY27–FY31 cash schedules |
| `output/run_report.json` | `python -m relance run` — which stages ran or were skipped |
| `output/agent_briefs/index.md` | `python -m relance run` — index of the analysis briefs; no API call |

## Data sources

The Boston extract is the read-only bundle at [github.com/Enlaye/Grokathon](https://github.com/Enlaye/Grokathon), folder `data/schools/`. It is not committed. `bash scripts/fetch_data.sh` clones it into `data/grokathon/` (gitignored).

- `PUBLIC_` — published data, kept as published.
- `DERIVED_` — joined or parsed from public sources. Traceable, but a join can be wrong.
- `SIMULATED_` — synthetic stand-ins for files the city holds and did not publish here. Never describe these as an inspection, a bid, or a measured condition.

## Key results

Read from `output/projects.json`, `output/allocation.json`, `output/cost_model.json`, and `output/sequencing.json` on this commit. Do not retype them from memory if you regenerate.

The FY27 file has 51 BPS rows and **39** project numbers. Counted once, the envelope is **$579,188,087**. Summing the rows double-counts to $659,927,256. The brief's $605 million matches neither total.

The risk ranking funds **22** projects for **$578,681,096** and defers **17** projects whose planning cost is **$162,363,991**. **$506,991** is left unallocated. The cut line is rank **22**. Funded plus deferred is **$741,045,087** because that sum is planning cost, not a second copy of the envelope. **$161,857,000** of the gap is six study lines charged at an earlier published budget.

Highest risk right now:

| Rank | Project | Score | Planning cost |
|---:|---|---:|---:|
| 1 | South Boston Education Complex (`CPS25369`) | 64.4 | $15,000,000 |
| 2 | White Stadium (`CPS25133`) | 62.4 | $135,000,000 |
| 3 | Blackstone (`CPS24887`) | 61.9 | $20,000,000 |
| 4 | Kenny and O'Donnell (`CPS25397`) | 61.8 | $2,962,884 |
| 5 | Roof repairs (`CPS25353`) | 61.5 | $10,000,000 |

White Stadium is rank 2 because of the cost of waiting, not because the stadium has a building-condition score. It is not in the 141-building inventory.

Across the 39 projects, the cost model escalates the published lines to **$655,708,035**, estimates **$139,724,763** of MSBA reimbursement, and **$515,983,272** net to the city. Waiting 1 / 3 / 5 years costs **$27,752,816 / $87,536,333 / $153,346,140**. Counting each building's operating cost once, the 3-year delay total is **$87,433,165**. On the funded package, net city cost is **$483,209,052 / $513,693,825 / $544,521,874** at P10 / P50 / P90 (5,000 draws, seed 20261205).

Optimized sequencing saves **$3,050,722** in escalation and delay versus the published order, at the same annual cash.

Rank stability uses 2,000 draws (seed 20261205). **17** projects are funded in at least 90 percent of draws (`robust_funded`). **17** are swing projects, funded in 10 to 90 percent.

## Known limitations

- Simulated systems, work orders, design capacity, enrollment projections, and part of the repair bill inside cost-of-delay are not city records. They are flagged `source_is_simulated`.
- Ten projects have no building id. Their facility factors use a district median, which pulls them toward the middle.
- Ruth Batson is `BPS-110A` in the risk score and `BPS-068` in the plan set. Do not treat those as the same pin.
- `GHG_MTCO2E_2023` is kilograms, not metric tons. Some BERDO totals are copied onto two buildings.
- The allocation does not spend net city cost. MSBA reimbursement is not treated as free room in the envelope.
- 3D models and walkthroughs exist only where Blender was run. The demo does not require Blender.
- Ask Relance in the dashboard is still moving in another pull request. Do not edit `web/src` for that panel from this branch.

The full register is [output/data_issues.json](output/data_issues.json): **25** issues, **9** high, **14** medium, **2** low.

## Tests

```bash
python -m pip install pyyaml pytest
python -m pytest tests enrichment/test_logic.py sequencing/test_model.py -q
python -m pytest -q
```

Agent tests use `agent/pytest.ini` (`pythonpath = ..`):

```bash
python -m pytest agent/tests -q -c agent/pytest.ini
```

Dashboard:

```bash
npm ci --prefix web
npm test --prefix web
npm run build --prefix web
```

The sample-district workflow in `.github/workflows/sample-district.yml` runs validate and `tests/test_district_pipeline.py` on pull requests.
