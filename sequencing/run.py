#!/usr/bin/env python3
"""Schedule the 39 BPS capital projects across FY27–FY31.

Reads output/projects.json and output/cost_model.json. Writes
output/sequencing.json and the SVG charts under output/sequencing/.

    python sequencing/run.py
    python sequencing/run.py --preset even
    python sequencing/run.py --limits path/to/limits.json

limits.json is an object with FY27 through FY31 dollar amounts. The same
file the command writes can be edited and passed back, under cash_limits_by_fy.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sequencing.charts import write_charts
from sequencing.model import PLAN_YEARS, ROOT, build_document


def _load_limits(path: Path) -> dict[str, int]:
    payload = json.loads(path.read_text())
    if "cash_limits_by_fy" in payload and isinstance(payload["cash_limits_by_fy"], dict):
        payload = payload["cash_limits_by_fy"]
    missing = [year for year in PLAN_YEARS if year not in payload]
    if missing:
        raise SystemExit(f"{path} is missing {', '.join(missing)}")
    return {year: int(round(float(payload[year]))) for year in PLAN_YEARS}


def main() -> None:
    parser = argparse.ArgumentParser(description="Sequence BPS capital projects across FY27–FY31.")
    parser.add_argument(
        "--preset",
        choices=["published_phasing", "even"],
        default="published_phasing",
        help="Annual cash shape used when --limits is not set.",
    )
    parser.add_argument("--limits", type=Path, help="JSON cash limits for FY27–FY31.")
    parser.add_argument("--cut", type=float, default=0.10, help="Budget cut for the cut scenario.")
    parser.add_argument("--risk-rate", type=float, default=0.02, help="Exposure rate per year of slip.")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--out", type=Path, default=ROOT / "output" / "sequencing.json")
    parser.add_argument("--charts", type=Path, default=ROOT / "output" / "sequencing")
    parser.add_argument(
        "--skip-alternatives",
        action="store_true",
        help="Do not also solve the even-split limits.",
    )
    args = parser.parse_args()

    custom = _load_limits(args.limits) if args.limits else None
    document = build_document(
        risk_rate=args.risk_rate,
        seed=args.seed,
        cut=args.cut,
        active_preset=args.preset,
        custom_limits=custom,
        with_alternative=not args.skip_alternatives and custom is None,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(document, indent=2) + "\n")
    charts = write_charts(document, args.charts)

    summary = document["summary"]
    print(document["headline"])
    print(f"Solver: {document['solver']}")
    print(f"Wrote {args.out}")
    for name, path in charts.items():
        print(f"Wrote {path}")
    for key in ("published", "risk_first", "optimized", "cut_10pct"):
        block = summary[key]
        print(
            f"{key:12} delay ${block['total_delay_cost_usd']:>14,.0f}  "
            f"exposure ${block['total_risk_exposure_usd']:>12,.0f}  "
            f"peak {block['peak_year']} ${block['peak_year_spend_usd']:,.0f}  "
            f"slipped {block['projects_slipped_count']}  "
            f"pulled {block['projects_pulled_forward_count']}  "
            f"fits {block['within_cash_limits']}"
        )


if __name__ == "__main__":
    main()
