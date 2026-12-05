# Integrating the Relance assistant

Agent D owns `agent/` only. The dashboard and the scoring pipeline read this service.
They do not import it, and they do not send the xAI key.

## Run

From the repository root, with `pip install -r agent/requirements.txt`:

```bash
python -m agent.server
```

Listens on `http://127.0.0.1:8787` (override with `RELANCE_AGENT_PORT`).
CORS allows origin `http://localhost:5173` (and `http://127.0.0.1:5173`) for
`GET`, `POST`, and `OPTIONS`, header `Content-Type`.

Live mode is automatic when `XAI_API_KEY` is set in the environment or in
`agent/.env`. Model defaults to `grok-4.7` (`XAI_MODEL` overrides it).
Backup model, if 4.7 misbehaves: `grok-4.20-0309-non-reasoning`.
If the key is missing or the call fails, the same request is answered offline
from the tools. The response field `mode` is `live` or `offline`.
`fallback_reason` is set when live mode was skipped or failed.

## Embed in the dashboard (Agent C)

Iframe, full page, no build step:

```html
<iframe
  src="http://localhost:8787/"
  title="Relance assistant"
  style="width: 100%; height: 720px; border: 0;">
</iframe>
```

Or call the API from the Vite app. The browser on port 5173 is allowed by CORS.
Do not proxy the API key. The key stays in this process.

`GET /api/health`

```json
{
  "ok": true,
  "service": "relance-agent",
  "mode": "live",
  "model": "grok-4.7",
  "default_model": "grok-4.7",
  "data_origin": "output",
  "project_count": 39,
  "budget_total_usd": 605000000,
  "projects_file": "output/projects.json"
}
```

`mode` is `offline` and `model` is null when `XAI_API_KEY` is unset.
`data_origin` is `fixture` until `output/projects.json` exists.

`GET /api/suggestions` returns five questions built from the loaded catalog.

`POST /api/chat`

```json
{
  "question": "Which 5 projects carry the most risk and why?",
  "history": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}],
  "mode": "auto"
}
```

`mode` is optional: `auto` (default), `live`, or `offline`.

```json
{
  "answer": "…\n\nSources:\n- output/projects.json\n",
  "sources": ["output/projects.json"],
  "tools": [{"name": "list_projects", "arguments": {"limit": 5}}],
  "mode": "live",
  "model": "grok-4.7",
  "data_origin": "output",
  "draft_path": null,
  "fallback_reason": null
}
```

`draft_path` is set when a memo or family reply was saved, for example
`agent/drafts/20261205T170000Z-school-committee-memo.md`. The file starts with
`DRAFT, prepared by Relance, requires staff review and sign-off`. Nothing is emailed.

Show `answer` as the message. The text already ends with Sources.
Show `mode`, `data_origin`, and `fallback_reason` so staff can see whether the
figure came from the model or from the offline tools, and whether the catalog
is the live output or the fixture.

Audit log for reviewers: `agent/logs/audit.jsonl`. One JSON object per line with
`timestamp`, `question`, `tools` (name, arguments, sources, ok), `sources`,
`answer`, `mode`, `model`, `draft_path`. Do not ship this log to the browser.

## What scoring should keep stable (Agent A)

The assistant reads, and never writes:

- `output/projects.json`
- `output/allocation.json`
- `output/briefs/<project_id>.md` when `brief_path` points there
- `output/methodology.md` when present (cited from the factor explainer)

Current-state answers use published `risk.score`, `risk.rank`, `risk.tier`, and
the funded / deferred lists in `output/allocation.json`.

What-if reweighting recomputes. It does not edit those files.

```text
score = 100 * sum(weight_i * normalized_i)
```

Weights are scaled to sum to 1 when they do not already. `normalized` is 0–1,
higher means more risk. A missing factor on a project contributes 0.

Allocation method `greedy_whole_project_by_risk_desc`:

- sort by recomputed score descending, then `project_id` ascending
- cost is `cost.total_usd`, or `cost.capital_plan_usd` when total is missing or zero
- fund the whole cost while the remaining budget covers it
- do not fund a fraction of a project
- a later cheaper project can still be funded
- `cut_line_rank` is the risk rank of the last funded project

Keep factor `key` values stable. A key or label containing "energy" is what the
question "weight energy use twice as much" resolves. Put the same keys on
`weights` and on every project's `risk.factors`.

Set `source_is_simulated` true and `source_file` to the `SIMULATED_` path when
the input is synthetic. The assistant repeats that in the same sentence as the figure.

`project_id` should be the capital plan `project_number` when that column exists.
Also keep `project_name`, `school_name`, and `building_id`.

## Architecture, enrichment, and net cost (Agents B, E, F)

Read-only, and optional. Missing files produce a sentence that says the file is
absent. The assistant does not invent a program, a reimbursement, or a net cost.

- `output/architecture/index.json` and the `program_path` it names
- `output/enrichment/index.json`, or one JSON file per project in `output/enrichment/`
- `output/cost_model.json`

Recognized net-cost fields, any one of them: `net_city_cost_usd`, `net_cost_usd`,
`city_net_cost_usd`, `net_city_cost`. Delay: `cost_of_delay_usd_per_year`.
Reimbursement: `msba_reimbursement_usd`. Gross: `gross_project_cost_usd`.
Set `reimbursement_is_simulated` when the rate is an assumption.
Extra fields are kept on the record and shown only if the model quotes a number
that was actually in the file.

The cost file may be `{ "projects": [ { "project_id": "..." } ] }` or
`{ "projects": { "<project_id>": { } } }`.

## Family summaries and the School Committee memo

These two calls write local drafts. They do not email anyone. The dashboard should
show the returned paths and the review header. Do not treat the files as released.

`POST /family` (also `POST /api/family`)

```json
{"project": "CPS25087", "langs": ["es", "ht", "kea", "vi", "zh", "pt"]}
```

Or the five highest-risk projects:

```json
{"top": 5, "langs": ["es", "ht", "kea", "vi", "zh", "pt"]}
```

English is always written from the project, allocation, and cost-model files.
Chat and tool calling stay on `grok-4.7` (`XAI_MODEL`). Translation uses
`RELANCE_TRANSLATE_MODEL`, default `grok-4.20-0309-non-reasoning`, with a 180
second timeout. If that call times out, the service retries once with
`RELANCE_TRANSLATE_FALLBACK_MODEL` (same fast model when unset) and then skips
the language. A translation that introduces a dollar amount the English text
does not contain is dropped. Languages for one run are translated together,
six at a time. Offline mode writes English only and returns `note`.

Read `data.languages` for a row per requested language. `status` is `written`
or `skipped`. `path` is set when the file was written.

```json
{
  "ok": true,
  "data": {
    "mode": "offline",
    "model": null,
    "note": "Offline mode: wrote English only. ...",
    "files": [{"project_id": "CPS25087", "lang": "en", "path": "agent/drafts/family/CPS25087/en.md"}],
    "languages": [
      {"project_id": "CPS25087", "lang": "en", "status": "written", "path": "agent/drafts/family/CPS25087/en.md"},
      {"project_id": "CPS25087", "lang": "es", "status": "skipped", "error": "Offline mode: wrote English only. ..."}
    ],
    "skipped": [],
    "project_ids": ["CPS25087"],
    "header": "DRAFT, machine translation, requires review by BPS Office of Language and Communication Access before release"
  },
  "sources": ["output/projects.json", "output/allocation.json", "output/cost_model.json"]
}
```

Each file starts with that header. Paths:

- `agent/drafts/family/<project_id>/en.md`
- `agent/drafts/family/<project_id>/es.md` (and `ht`, `kea`, `vi`, `zh`, `pt` when live translation succeeds)

The same command from the repo root:

```bash
python -m agent.family --project CPS25087 --langs es,ht,kea,vi,zh,pt
python -m agent.family --top 5 --langs es,ht,kea,vi,zh,pt
```

Every written file is appended to `agent/logs/audit.jsonl`.

`POST /memo` (also `POST /api/memo`)

```json
{"scenario": "approved"}
```

`approved` means the published `output/allocation.json`. Other scenario names return 400.

```json
{
  "ok": true,
  "data": {
    "scenario": "approved",
    "markdown_path": "agent/drafts/memo_2026-12-05.md",
    "pdf_path": "agent/drafts/memo_2026-12-05.pdf",
    "markdown": "...",
    "header": "DRAFT, prepared by Relance, requires staff review and sign-off"
  },
  "sources": ["output/projects.json", "output/allocation.json"]
}
```

The memo is about one page: the budget, how many projects are funded and deferred,
the five highest published risks, data caveats (including simulated inputs), and a
sign-off block with blanks:

```text
Prepared by: ______________________________  Date: ______________
Reviewed by: ______________________________  Date: ______________
Approved by: ______________________________  Date: ______________
```

```bash
python -m agent.memo --scenario approved
```

The PDF is the same text. The dashboard can link `markdown_path` and `pdf_path`.
Staff fill the three signature lines before the memo goes to the School Committee.

## Source database

Read-only SQL uses `data/grokathon/data/schools/schools.sqlite` when
`scripts/fetch_data.sh` has been run. Personal columns (principal, email, name,
date of birth, and similar) are dropped from results. The fixture database
`agent/fixtures/schools.sqlite` is used only while the catalog itself is the fixture.
