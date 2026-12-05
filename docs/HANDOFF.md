# Handoff

This is for the next person who has to change Relance, not for a School Committee hearing. The front door for everyone else is the root [README.md](../README.md).

## Layout

| Path | Role |
|---|---|
| `analysis/` | Risk score, rank, allocation, briefs, methodology |
| `costmodel/` | Escalation, MSBA share, net city cost, delay, uncertainty ranges |
| `enrichment/` | BERDO, flood, heat, transit, high-needs, and `output/data_issues.json` |
| `sequencing/` | FY27–FY31 cash schedules |
| `architect/` | Building program, SVG sheets, Blender 3D and walkthroughs |
| `plans/` | Scope diagrams and enrollment variants for every project |
| `agent/` | Staff assistant, family translations, committee memo drafts |
| `web/` | Dashboard: one scrolling Portfolio page, with no tab bar. Project rows open a detail page. Another author is still changing the Ask Relance panel in `web/src`. Leave that panel alone unless you are that author. |
| `relance/` | `python -m relance validate` and `python -m relance run` |
| `config/` | `bps.yaml` (Boston default) and `district.example.yaml` |
| `examples/sample_district/` | SYNTHETIC six-project set. Not Boston. |
| `output/` | Committed results the dashboard copies into `web/public/data` |
| `CONTRACTS.md` | JSON shapes shared by analysis, architecture, and the dashboard |

## How the pieces connect

`CONTRACTS.md` is the schema. `analysis` writes `output/projects.json` and `output/allocation.json`. Later stages read those files. They do not invent a second project id. `project_id` is the capital plan's `project_number` (`CPS25133` and the rest).

`costmodel` joins on `project_id` and writes `output/cost_model.json`. `analysis` reads that file back for net city cost and the cost-of-waiting factor when it is present. `enrichment` joins on `building_id`. `plans` and `architect` read `projects.json` plus the schools CSVs. `sequencing` reads `projects.json` and `cost_model.json`. `agent` reads `output/` (or `agent/fixtures` if `projects.json` is missing). `web` does not import Python. `web/scripts/sync-data.mjs` copies `output/` (or `RELANCE_OUTPUT_DIR`) into `web/public/data`.

`config/bps.yaml` points at the Boston CSVs and `config/bps_crosswalk.yaml`. The crosswalk matches the catalog that used to live only in `analysis/catalog.py`. Set `RELANCE_CROSSWALK` and the analysis process loads the YAML instead. A normal `python analysis/run.py` with no environment variable still uses the embedded catalog.

## Regenerate everything

From the repo root, after `bash scripts/fetch_data.sh` if `data/grokathon/` is missing:

```bash
python -m relance validate --config config/bps.yaml
python -m relance run --config config/bps.yaml --out output
```

`scripts/run_all.sh` and `scripts/run_all.ps1` call that with `config/bps.yaml` unless you pass `--config` / `-Config`. Stages that lack an input print `skip` and the command continues. Order: analysis, cost model, uncertainty (inside the cost model), enrichment (uses the file named in the config; it does not refetch the public endpoints), plans, architecture, sequencing, agent brief index.

A side folder does not run the cost model, because that stage still writes `output/cost_model.json` in the repo. Run it in place when you intend to replace that file:

```bash
python costmodel/run.py
```

## Re-render 3D

2D sheets do not need Blender:

```bash
python architect/run.py
python architect/run.py --layouts-only
python plans/run.py
```

3D, from the repo root, with Blender 4.2 or 5.3 on `PATH` or at the Windows path in `architect/blender/README.md`:

```bash
blender -b -P architect/blender/build_3d.py -- --all
blender -b -P architect/blender/build_3d.py -- --project CPS25087
blender -b output/architecture/CPS25087/model.blend -P architect/blender/walkthrough.py -- --project CPS25087
```

`--all` writes `model.blend`, `model.glb`, `render.png`, and `render_cutaway.png`. Allston (`CPS25087`) and Madison Park (`CPS25051`) also get a turntable. The walkthrough writes `walkthrough.mp4` and `walkthrough_poster.png`. These are concept models, not construction documents.

## Where models and prompts live

| What | Where |
|---|---|
| Assistant system prompt | `agent/prompts.py` (`SYSTEM_PROMPT`). Numbers have to come from tools. |
| Model id, key load, port 8787 | `agent/config.py` and `agent/.env.example`. `agent/llm.py` calls the API. The key is never logged. |
| Offline answers | `agent/offline.py` |
| Committee memo and family reply tools | `agent/drafting.py`, `agent/memo.py`, `agent/family.py` |
| Tool definitions | `agent/tools.py` |
| HTTP server | `agent/server.py` |
| Risk weights and score | `analysis/run.py` (`WEIGHTS`, then the 0.9 and 0.68 scales) |
| Escalation 5.1% and uncertainty draws | `costmodel/run.py`, `costmodel/uncertainty.py` |
| Sequence solver | `sequencing/model.py` |

## CI

| Workflow | What it does |
|---|---|
| `.github/workflows/sample-district.yml` | On pull requests and pushes to `main`: install PyYAML and pytest, validate the sample config, run `tests/test_district_pipeline.py` |
| `.github/workflows/delete-merged-branch.yml` | Deletes the head branch after a merge |

The sample workflow does not have the Grokathon clone, so it does not rerun Boston. `tests/test_district_pipeline.py` skips the Boston allocation compare when `data/grokathon/` is absent.

## Tests

```bash
python -m pip install pyyaml pytest
python -m pytest tests enrichment/test_logic.py sequencing/test_model.py -q
python -m pytest -q -c agent/pytest.ini agent/tests
npm ci --prefix web && npm test --prefix web && npm run build --prefix web
```

## First five things to do next

1. Replace `SIMULATED_building_systems.csv`, `SIMULATED_work_orders.csv`, `SIMULATED_building_attributes.csv`, and `SIMULATED_enrollment_projection.csv` with city extracts, and turn `source_is_simulated` off only for the factors that are no longer synthetic.
2. Pick one building id for Ruth Batson. The risk score uses `BPS-110A`. The plan set and part of the cost model use `BPS-068`. `output/data_issues.json` DI-008 is the write-up.
3. Sit with capital budget staff on the six study lines whose planning cost is an earlier published budget (Shaw-Taylor, Ruth Batson, Blackstone, Mel King, West Roxbury, Allston). That choice is why funded plus deferred is about $741 million while the FY27 envelope is $579,188,087.
4. Let the dashboard author finish the Ask Relance panel in `web/src` before editing those files. The data path is `RELANCE_OUTPUT_DIR` in `web/scripts/sync-data.mjs` and `web/vite.config.ts`.
5. Run `python -m relance validate` on a second district's CSVs. Fix column names in their files, not by special-casing Boston inside `relance/validate.py`.
