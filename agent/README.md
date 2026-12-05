"""Relance assistant: ask the capital plan, with sources.

Staff questions are answered from `output/` when those files exist, and from
`agent/fixtures/` until they do. Live mode calls xAI when `XAI_API_KEY` is set.
Offline mode answers the built-in question types from the same tools if the key
is missing or the model call fails.

Run everything from the repository root.

## Drop in the key

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r agent/requirements.txt
cp agent/.env.example agent/.env
```

Open `agent/.env` and set the key on its own line:

```bash
XAI_API_KEY=your_key_here
XAI_MODEL=grok-4.7
```

Or export it in the shell (the shell wins over the file):

```bash
export XAI_API_KEY=your_key_here
export XAI_MODEL=grok-4.7
```

The default chat model is `grok-4.7`. Family-summary translation uses
`RELANCE_TRANSLATE_MODEL`, which defaults to `grok-4.20-0309-non-reasoning`, so a
long translation does not sit on the chat model. If `grok-4.7` misbehaves for
chat, switch the chat model and restart:

```bash
XAI_MODEL=grok-4.20-0309-non-reasoning
```

That backup id is commented in `agent/.env.example`. Do not commit `agent/.env`.

Check the live tool-calling path (one real round trip, no offline fallback):

```bash
python -m agent.smoke
```

`PASS` means the model accepted the tools and called one. `FAIL` prints the error.

## Run

```bash
python -m agent.server
```

Open http://127.0.0.1:8787 . The page shows Live mode or Offline mode.
Default port is 8787 (`RELANCE_AGENT_PORT` changes it).
CORS allows `http://localhost:5173` so the dashboard can call the API.

```bash
python -m agent.cli "Which 5 projects carry the most risk and why?"
python -m agent.cli --mode offline "What happens to the funded list if we weight energy use twice as much?"
python -m agent.cli "Draft a memo to the School Committee on the top 3 projects"
```

Family summaries (English from the files; other languages only when `XAI_API_KEY` is set):

```bash
python -m agent.family --project CPS25087 --langs es,ht,kea,vi,zh,pt
python -m agent.family --top 5 --langs es,ht,kea,vi,zh,pt
```

School Committee memo for the published allocation, with blank signature lines and a PDF:

```bash
python -m agent.memo --scenario approved
```

`--mode auto` (the default) uses live mode when `XAI_API_KEY` is set and falls
back to offline mode if the call fails. `--mode offline` never calls the API.
`--mode live` calls the API and still falls back unless you are running the smoke test.

## Tests

```bash
python -m pytest agent/tests -q
```

## What it will not do

- Invent a cost, score, or enrollment the tools did not return.
- Present simulated inputs as an inspection. Tool results flag `source_is_simulated`.
- Send a draft. Memos and family replies are saved under `agent/drafts/` with the header
  `DRAFT, prepared by Relance, requires staff review and sign-off`.
- Return student-level or personal columns from `schools.sqlite`. The SQL tool is read-only.

Every answer ends with a Sources list. Every question is appended to `agent/logs/audit.jsonl`
(timestamp, question, tools and arguments, sources, answer). The API key is not logged.

When `output/projects.json` is absent the service says so and uses the fixture.
`total_usd` in the fixture is illustrative. `capital_plan_usd` is the published FY27 amount.
Replace nothing by hand: drop the real output files in `output/` and the service switches.
