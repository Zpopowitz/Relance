"""python -m relance validate|run"""

from __future__ import annotations

import argparse
from pathlib import Path

from relance.config import ROOT
from relance.pipeline import run_pipeline
from relance.validate import main as validate_main


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m relance")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("validate", help="Check a district config and its input columns")
    check.add_argument("--config", type=Path, required=True)

    run = sub.add_parser("run", help="Build analysis and the later stages that have inputs")
    run.add_argument("--config", type=Path, required=True)
    run.add_argument("--out", type=Path, default=ROOT / "output")
    run.add_argument(
        "--stages",
        nargs="*",
        default=None,
        help="Optional subset. Default is every stage, skipping any that lack inputs.",
    )

    args = parser.parse_args(argv)
    if args.command == "validate":
        return validate_main(["--config", str(args.config)])
    out = args.out if args.out.is_absolute() else (ROOT / args.out)
    return run_pipeline(args.config, out, args.stages)
