# Relance

Capital planning tool for Boston Public Schools and the Public Facilities Department.

This repository is under active hackathon build. See `CONTRACTS.md` for the shared output schema.

## Layout

- `analysis/` — cost, risk score, ranking, and budget allocation (Agent A)
- `architect/` — building programs and plan sets (Agent B)
- `web/` — staff dashboard (Agent C)
- `output/` — committed pipeline outputs
- `scripts/fetch_data.sh` — clones the Grokathon schools data into `data/grokathon/` (gitignored)
- `docs/` — demo script

## Run

```bash
bash scripts/fetch_data.sh
python analysis/run.py
```

Data provenance and the full methodology land with the analysis pipeline.
