# Relance data contracts

All three agents follow this contract exactly. Generated outputs under `output/` are committed so the dashboard works without rerunning pipelines.

## Project identity

`project_id` is the capital plan's own project identifier column if `PUBLIC_capital_plan_fy27.csv` has one (see `data/schools/DATA_DICTIONARY.md`); otherwise a lowercase kebab-case slug of the project name as it appears in that file. Always also carry `project_name`, `school_name` and `building_id` (the BPS building key used across the data folder, per the README's join keys) so consumers can join on any of them.

## `output/projects.json` (Agent A)

```json
{
  "generated_at": "ISO-8601",
  "budget_total_usd": 605000000,
  "budget_source": "file + note",
  "weights": { "<factor_key>": 0.0 },
  "projects": [
    {
      "project_id": "string",
      "project_name": "string",
      "school_name": "string",
      "building_id": "string|null",
      "neighborhood": "string|null",
      "project_type": "new_construction|major_renovation|systems_repair|other",
      "needs_building_program": true,
      "cost": {
        "total_usd": 0,
        "capital_plan_usd": 0,
        "estimate_low_usd": 0,
        "estimate_high_usd": 0,
        "basis": "plain-English explanation of how total was derived",
        "sources": ["data/schools/<file>"]
      },
      "risk": {
        "score": 0,
        "rank": 1,
        "tier": "critical|high|medium|low",
        "factors": [
          {
            "key": "string",
            "label": "string",
            "weight": 0.0,
            "raw_value": "number|string",
            "normalized": 0.0,
            "contribution": 0.0,
            "source_file": "data/schools/<file>",
            "source_is_simulated": false,
            "explanation": "one sentence a planner can read aloud"
          }
        ]
      },
      "data_flags": ["string"],
      "brief_path": "output/briefs/<project_id>.md"
    }
  ]
}
```

Rules: `risk.score` is 0-100 = 100 * sum(weight * normalized) with weights summing to 1, so the dashboard can recompute scores client-side when staff change weights. `normalized` is 0-1, higher = more risk.

## `output/allocation.json` (Agent A)

```json
{
  "budget_total_usd": 0,
  "method": "string",
  "funded": [{"project_id": "", "amount_usd": 0, "cumulative_usd": 0, "rank": 1}],
  "deferred": [{"project_id": "", "amount_usd": 0, "rank": 1, "reason": ""}],
  "cut_line_rank": 0,
  "unallocated_usd": 0
}
```

## `output/architecture/index.json` (Agent B)

```json
{
  "generated_at": "ISO-8601",
  "projects": [
    {
      "project_id": "",
      "project_name": "",
      "school_name": "",
      "building_id": "",
      "design_enrollment": 0,
      "grades": "",
      "gross_sf": 0,
      "program_path": "output/architecture/<project_id>/program.json",
      "program_md_path": "output/architecture/<project_id>/program.md",
      "sheets": [
        {"sheet_number": "A-101", "title": "Level 1 Floor Plan", "svg_path": "output/architecture/<project_id>/A-101.svg"}
      ],
      "planset_pdf_path": "output/architecture/<project_id>/planset.pdf",
      "sources": [],
      "assumptions": []
    }
  ]
}
```

## `output/architecture/<project_id>/program.json` (Agent B)

```json
{
  "project_id": "",
  "design_enrollment": 0,
  "standard": "e.g. MSBA space summary guidelines + source",
  "spaces": [
    {"category": "", "name": "", "count": 0, "nsf_each": 0, "nsf_total": 0, "notes": ""}
  ],
  "total_nsf": 0,
  "grossing_factor": 0,
  "gross_sf": 0,
  "assumptions": [],
  "sources": []
}
```

## Ownership

- Agent A (analysis): repo scaffold, `README.md`, root `.gitignore`, `scripts/fetch_data.sh`, `analysis/`, `output/projects.json`, `output/allocation.json`, `output/methodology.md`, `output/briefs/`, `docs/DEMO_SCRIPT.md`.
- Agent B (architecture): `architect/`, `output/architecture/`.
- Agent C (dashboard): `web/`.

Never edit another agent's folders.
