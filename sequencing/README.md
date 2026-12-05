# Sequencing

When each of the 39 BPS capital projects spends cash in FY27–FY31.

```bash
bash scripts/fetch_data.sh
python sequencing/run.py
```

Writes `output/sequencing.json` and the SVG charts in `output/sequencing/`.

- [METHOD.md](METHOD.md) — how to read the schedule, in plain language
- [INTEGRATION.md](INTEGRATION.md) — how the dashboard should load the file

Custom annual limits, as JSON with keys FY27 through FY31:

```bash
python sequencing/run.py --limits limits.json
```
