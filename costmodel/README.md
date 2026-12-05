# Cost model

Net cost to the city and the cost of waiting, for every FY27 Boston Public Schools capital project.

```bash
bash scripts/fetch_data.sh
python costmodel/run.py
```

Writes `output/cost_model.json`.

- [METHOD.md](METHOD.md) — how the dollars are built, in plain language
- [INTEGRATION.md](INTEGRATION.md) — how the scoring pipeline and the dashboard should read the file
