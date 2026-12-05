"""One live tool-calling round trip.

    python -m agent.smoke

Prints PASS or FAIL. FAIL includes the error. Requires XAI_API_KEY
in the environment or in agent/.env. Does not fall back to offline mode.
"""

from __future__ import annotations

from agent.config import api_key, model_name
from agent.llm import LiveModelError
from agent.service import answer_question

QUESTION = (
    "Which single project has the highest risk score? "
    "You must call the list_projects tool and use only its numbers."
)


def main() -> int:
    if not api_key():
        print(
            "FAIL: XAI_API_KEY is not set. "
            "Copy agent/.env.example to agent/.env, set XAI_API_KEY, and rerun python -m agent.smoke"
        )
        return 1
    print(f"model={model_name()}", flush=True)
    try:
        result = answer_question(QUESTION, mode="live", fallback=False)
    except LiveModelError as exc:
        print(f"FAIL: {exc}")
        return 1
    except Exception as exc:
        print(f"FAIL: {exc.__class__.__name__}: {exc}")
        return 1
    if result.mode != "live" or not result.tools:
        print("FAIL: no tool call in the live response")
        if result.answer:
            print(result.answer[:500])
        return 1
    names = ",".join(tool["name"] for tool in result.tools)
    print("PASS")
    print(f"tools={names}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
