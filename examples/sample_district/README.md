# SYNTHETIC sample district

These six projects, five buildings, and dollar amounts are invented. They are not Boston Public Schools records. The files use the same column names as the BPS bundle so the pipeline can be tried without the Grokathon download.

```bash
python -m relance validate --config examples/sample_district/district.yaml
python -m relance run --config examples/sample_district/district.yaml --out /tmp/relance-sample
```

Enrichment, the cost model, and 3D are skipped because those inputs are not in this folder. The analysis still writes `projects.json`, `allocation.json`, and one brief per project.
