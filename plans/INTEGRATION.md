# How to wire `output/plans` into the dashboard and the score

Agent C owns `web/`. Agent A owns scoring. This file is the contract. Do not treat these drawings as bids, and do not write the variant cost back into the allocation.

## Files

`output/plans/index.json` has one entry for every `project_id` in `output/projects.json`, in that order.

```json
{
  "generated_at": "ISO-8601",
  "projects": [
    {
      "project_id": "CPS25043",
      "project_name": "Mather School Envelope",
      "school_name": "Mather School",
      "building_id": "BPS-055",
      "kind": "single_building_scope",
      "sheets": [
        {"id": "S-101", "title": "Existing building & scope", "path": "output/plans/CPS25043/S-101.svg"}
      ],
      "planset_pdf_path": "output/plans/CPS25043/planset.pdf",
      "variants_path": null,
      "architecture_index_ref": false,
      "simulated_inputs": ["data/schools/SIMULATED_building_systems.csv"]
    }
  ]
}
```

`kind` is one of `new_or_major`, `single_building_scope`, `multi_site`, `district_program`, `athletics`.

`architecture_index_ref` is true only for the ten projects in `output/architecture/index.json`. Those projects also have a concept plan set (G-001, A-001, A-101, …). Show both. The architecture set is the base design. The plans set is the enrollment range around it.

`variants_path` is `output/plans/<project_id>/variants.json` for those ten, and null otherwise. Each variant object has `key` (`low`, `base`, `high`), `enrollment`, `basis`, `program_summary` (classrooms, program_rooms, total_nsf, stories, grade_counts, category_totals), `gsf`, `cost_est_usd`, `cost_basis`, and `sheets`. The file also has `takeaway`, `volatility`, `comparison_sheet`, and `simulated_inputs`.

Sheet paths are repo-relative, the same way `output/architecture/index.json` stores `svg_path`. The existing sheet viewer reads `sheet_number` and `svg_path`. Map `id` → `sheet_number` and `path` → `svg_path` when you hand a plans sheet to that viewer. Map `planset_pdf_path` the same way as `planset_pdf_path` on an architecture record.

## Drawings tab

On every project page, add a **Drawings** tab.

- Read the project's entry from `output/plans/index.json`.
- List `sheets` in order. Opening one shows the SVG. Offer `planset_pdf_path` as the download.
- If `simulated_inputs` is not empty, show a persistent banner: "Simulated inputs: …" using those paths. The SVGs already carry the same flag. Do not strip it.
- If `architecture_index_ref` is true, link "Base concept plan set" to the architecture sheets for the same `project_id`. Label the plans sheets as the enrollment variants, not as a replacement for A-101.
- Empty `variants_path` means there is no Low/Base/High toggle. Do not invent one.

The tab is a view of committed files. The dashboard does not need to run `plans/run.py`.

## Variants toggle

When `variants_path` is set, put a **Variants** control on the Drawings tab with three positions: Low, Base, High. Default to Base.

- The comparison table is the three `variants` rows: enrollment, classrooms (`program_summary.classrooms`), gross SF, cost (`cost_est_usd`), and floors (`program_summary.stories`).
- Print `takeaway` above the table, as one sentence.
- Under the table, print each variant's `basis` in smaller type. That is the audit trail (which percentile, which file, which structural break was excluded).
- Print `cost_basis` once. The dollars are gross SF times the $605/sf MSBA cap. They are not the capital-plan budget and they are not `output/cost_model.json` net city cost.
- While Low is selected, show that variant's `sheets` (the `V-10x-L` plans) plus the comparison sheet `V-001`. Same for Base (`V-10x-B`) and High (`V-10x-H`). `V-001` stays visible in every position.
- If `simulated_inputs` names `SIMULATED_enrollment_projection.csv`, the banner stays up on all three positions. Low and high scale a simulated base. Allston (`CPS25087`), Roxbury (`CPS25090`), and West Roxbury (`CPS25132`) do not use that file. Their banners stay off unless some other simulated path is listed.

## What Agent A should do

Do not read `cost_est_usd` into `output/projects.json`, the risk score, or `output/allocation.json`. The allocation keeps the capital-plan dollar. The $605/sf figure answers a different question: what the program would cost, at the MSBA cap, if enrollment moved.

A brief may link `output/plans/<project_id>/` and may quote `takeaway`. If it quotes an enrollment, it must keep the simulated flag that `variants.json` already sets. Scope-sheet risk scores are the scores A already published. A does not need to recompute them from these drawings.

## Regenerate

`python plans/run.py` rewrites `output/plans/` from the current inputs. Commit the generated SVGs, PDFs, `variants.json`, and `index.json` so the dashboard works without the Grokathon clone. Do not commit `data/grokathon/`.
