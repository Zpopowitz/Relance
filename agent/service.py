"""Choose live or offline mode and write the audit line."""

from __future__ import annotations

from pathlib import Path

from agent.audit import append_audit
from agent.catalog import CatalogError, load_catalog
from agent.config import REPO_ROOT, api_key, base_url, model_name
from agent.llm import HttpxChatClient, LiveModelError, run_tool_loop
from agent.offline import offline_answer
from agent.service_result import TurnResult


def answer_question(
    question: str,
    *,
    repo_root: Path | None = None,
    history: list[dict] | None = None,
    mode: str = "auto",
    fallback: bool = True,
    audit: bool = True,
    client=None,
) -> TurnResult:
    if mode not in {"auto", "live", "offline"}:
        raise ValueError("mode must be auto, live, or offline")
    root = (repo_root or REPO_ROOT).resolve()
    try:
        catalog = load_catalog(root)
    except CatalogError as exc:
        result = TurnResult(
            answer=str(exc) + "\n\nSources:\n- (catalog unavailable)\n",
            sources=[],
            tools=[],
            mode="offline",
            model=None,
            data_origin="missing",
            fallback_reason=str(exc),
        )
        return result
    reason = None
    result: TurnResult | None = None
    if mode == "offline":
        result = offline_answer(question, catalog)
    else:
        live_client = client
        should_try = live_client is not None or mode == "live" or (mode == "auto" and api_key())
        if should_try and live_client is None:
            key = api_key()
            if not key:
                if not fallback:
                    raise LiveModelError(
                        "XAI_API_KEY is not set. Copy agent/.env.example to agent/.env and set the key."
                    )
                reason = "XAI_API_KEY is not set. Answered in offline mode."
                should_try = False
            else:
                live_client = HttpxChatClient(key, base_url(), timeout=60)
        if should_try and live_client is not None:
            try:
                result = run_tool_loop(question, catalog, live_client, history=history, model=model_name())
            except Exception as exc:
                if not fallback:
                    raise
                result = offline_answer(question, catalog)
                result.fallback_reason = (
                    f"Live mode failed ({exc}). Answered in offline mode from the tools."
                )
                result.mode = "offline"
                result.model = None
        else:
            result = offline_answer(question, catalog)
            if reason:
                result.fallback_reason = reason
    if result is None:
        result = offline_answer(question, catalog)
    if audit:
        _write_audit(root, question, result)
    return result


def _write_audit(root: Path, question: str, result: TurnResult) -> None:
    tools = []
    source_calls = result.calls or []
    if source_calls:
        for call in source_calls:
            payload = call.get("result") or {}
            tools.append(
                {
                    "name": call.get("name"),
                    "arguments": call.get("arguments"),
                    "sources": payload.get("sources") or [],
                    "ok": payload.get("ok"),
                }
            )
    else:
        tools = result.tools
    try:
        append_audit(
            root,
            {
                "question": question,
                "mode": result.mode,
                "model": result.model,
                "data_origin": result.data_origin,
                "tools": tools,
                "sources": result.sources,
                "answer": result.answer,
                "draft_path": result.draft_path,
                "fallback_reason": result.fallback_reason,
            },
        )
    except Exception:
        # The answer still returns if the log cannot be written.
        return
