# Enrichment (Agent E)

Public-data indicators for every BPS building, for capital risk and for explaining a decision in public. This folder does not score projects. Agent A consumes the indicators as optional risk factors. Agent C draws them on the map and as badges. See `INTEGRATION.md`.

## Run

From the repo root, after `bash scripts/fetch_data.sh`:

```bash
pip install -r enrichment/requirements.txt
python enrichment/run.py
```

Outputs (committed so the dashboard does not need a rerun):

- `output/enrichment/buildings_enrichment.json`
- `output/enrichment/buildings_enrichment.csv`
- `output/enrichment/SOURCES.md`

Raw downloads are cached in `enrichment/cache/` and gitignored. Pass `--refresh` to ignore the cache and download again.

`python enrichment/test_logic.py` checks the BERDO payment math, flood ordinal, and distance formula without the network.

`python enrichment/equity_report.py` reads `output/allocation.json` at run time and rewrites `equity_distribution.json`, `equity_map.svg`, `equity-map.png`, `equity_bars.svg`, and `equity-bars.png`. `python -m relance run` calls the same script after the score and the allocation exist, so the equity dollars follow the current funded set.

## What is in v1

Every building keeps `building_id` from `DERIVED_school_buildings.csv` (for example `BPS-031`), the BuildBPS school name, address, neighborhood, and the coordinates already in that file. Nothing was geocoded.

1. Climate. Point-in-polygon against Boston Maps' current FEMA flood-hazard clip and Climate Ready Boston sea-level-rise layers (9-inch / 2030s, 21-inch / 2050s, 36-inch / 2070s), plus census-tract afternoon and evening heat from the city's CT Mean Heat Index.
2. BERDO 2.0. 2023 reported emissions compared with the Education emissions standards and the $234/mtCO2e alternative compliance payment. Size thresholds follow the ordinance (35,000 sf starts in 2025; 20,000–34,999 sf starts with 2030 emissions).
3. Equity. ACS 2020–2024 median household income and percent of children in poverty for the census tract, and DESE SY2025-26 high-needs and low-income shares for the linked school.
4. Access. Walking distance to the nearest MBTA rapid transit stop and the nearest stop on a route the current GTFS marks as Frequent Bus (the redesign's successor to key bus routes, including the Silver Line).

A null value means that source did not return a number. The building's `flags` list says why. Simulated Grokathon files are not used.
