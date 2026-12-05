"""Ask one question from the shell.

    python -m agent.cli "Which 5 projects carry the most risk and why?"
    python -m agent.cli --mode offline "Draft a memo to the School Committee on the top 3 projects"
"""

from __future__ import annotations

import argparse
import json
import sys

from agent.llm import LiveModelError
from agent.service import answer_question


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent.cli")
    parser.add_argument("question", nargs="*", help="Question to ask")
    parser.add_argument("--mode", choices=["auto", "live", "offline"], default="auto")
    parser.add_argument("--json", action="store_true", help="Print the API response as JSON")
    args = parser.parse_args(argv)
    question = " ".join(args.question).strip()
    if not question and not sys.stdin.isatty():
        question = sys.stdin.read().strip()
    if not question:
        parser.error("provide a question")
    try:
        result = answer_question(question, mode=args.mode)
    except LiveModelError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result.as_dict(), indent=2, ensure_ascii=False))
    else:
        print(result.answer, end="" if result.answer.endswith("\n") else "\n")
        if result.fallback_reason:
            print(f"\n[{result.fallback_reason}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
