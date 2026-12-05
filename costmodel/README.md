# Cost model

Net cost to the city and the cost of waiting, for every FY27 Boston Public Schools capital project.

```bash
bash scripts/fetch_data.sh
python costmodel/run.py
```

Writes `output/cost_model.json` and `output/cost_model_charts/tornado.svg`.

Needs NumPy for the 5,000-draw ranges (`pip install numpy` if it is missing). The point estimates use only the Python standard library.

- [METHOD.md](METHOD.md) — how the dollars are built, in plain language
- [INTEGRATION.md](INTEGRATION.md) — how the scoring pipeline and the dashboard should read the file
