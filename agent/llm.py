"""xAI tool-calling loop on the OpenAI-compatible chat completions API.

POST {base}/chat/completions with tools. When the model returns tool_calls,
run them locally and send the results back. Offline mode is the caller's job.
"""

from __future__ import annotations

import json

import httpx

from agent.catalog import Catalog
from agent.config import model_name
from agent.formatters import format_tool, summarize_calls
from agent.grounding import append_sources, apply_banner, collect_sources, dollar_amounts, numbers_in_obj
from agent.prompts import system_prompt
from agent.service_result import TurnResult
from agent.tools import dispatch, tool_schemas

MAX_ROUNDS = 4
DRAFT_TOOLS = {"draft_committee_memo", "draft_family_reply"}


class LiveModelError(RuntimeError):
    """The live model call failed or returned something we will not show."""


class HttpxChatClient:
    """One chat-completions call. Pass transport= in tests to avoid the network."""

    def __init__(self, api_key: str, base_url: str, timeout: float = 60, transport=None):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._transport = transport

    def complete(self, payload: dict) -> dict:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(transport=self._transport, timeout=self.timeout) as client:
                response = client.post(url, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise LiveModelError(f"request failed: {exc}") from exc
        if response.status_code >= 400:
            body = response.text[:800].replace(self.api_key, "[redacted]")
            raise LiveModelError(f"HTTP {response.status_code}: {body}")
        try:
            data = response.json()
        except Exception as exc:
            raise LiveModelError(f"response was not JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise LiveModelError("response JSON was not an object")
        return data


def sanitize_history(history: list[dict] | None) -> list[dict]:
    cleaned = []
    for message in history or []:
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        if role not in {"user", "assistant"}:
            continue
        content = str(message.get("content") or "")[:4000]
        if content.strip():
            cleaned.append({"role": role, "content": content})
    return cleaned[-8:]


def _extract_message(data: dict) -> dict:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LiveModelError("response had no choices")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    if not isinstance(message, dict):
        raise LiveModelError("response choice had no message")
    return message


def _message_text(message: dict) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
        return "\n".join(parts)
    return ""


def _parse_tool_call(tool_call: dict) -> tuple[str, dict, str]:
    function = tool_call.get("function") or {}
    name = function.get("name") or tool_call.get("name") or ""
    call_id = str(tool_call.get("id") or "call")
    raw = function.get("arguments")
    if raw is None:
        raw = tool_call.get("arguments")
    if raw is None or raw == "":
        args: dict = {}
    elif isinstance(raw, dict):
        args = raw
    elif isinstance(raw, str):
        args = json.loads(raw or "{}")
    else:
        raise ValueError("tool arguments must be a JSON object")
    if not isinstance(args, dict):
        raise ValueError("tool arguments must be a JSON object")
    if not name:
        raise ValueError("tool call is missing a name")
    return name, args, call_id


def _echo_assistant(message: dict) -> dict:
    echoed = {"role": "assistant", "content": message.get("content")}
    if message.get("tool_calls"):
        echoed["tool_calls"] = message["tool_calls"]
    if message.get("reasoning_content"):
        echoed["reasoning_content"] = message["reasoning_content"]
    return echoed


def _draft_path(calls: list[dict]) -> str | None:
    for call in calls:
        data = (call.get("result") or {}).get("data") or {}
        if isinstance(data, dict) and data.get("path"):
            return data["path"]
    return None


def _ensure_requested_draft(question: str, catalog: Catalog, calls: list[dict]) -> None:
    from agent.offline import _is_family, _is_memo, _n

    names = {call["name"] for call in calls}
    lowered = question.lower()
    if _is_memo(lowered) and "draft_committee_memo" not in names:
        args = {"n": _n(lowered, 3)}
        calls.append(
            {"name": "draft_committee_memo", "arguments": args, "result": dispatch("draft_committee_memo", args, catalog)}
        )
    if _is_family(lowered) and "draft_family_reply" not in names:
        args = {"school": question}
        calls.append(
            {"name": "draft_family_reply", "arguments": args, "result": dispatch("draft_family_reply", args, catalog)}
        )


def _ground(content: str, calls: list[dict]) -> str:
    allowed = set()
    for call in calls:
        allowed.update(numbers_in_obj(call.get("result")))
    bad = [number for number in dollar_amounts(content) if number not in allowed]
    if bad:
        return (
            "The model draft included figures that were not in the tool results, "
            "so this answer is the tool output instead.\n\n" + summarize_calls(calls)
        )
    text = (content or "").strip()
    if not text:
        return summarize_calls(calls)
    return text


def run_tool_loop(
    question: str,
    catalog: Catalog,
    client,
    *,
    history: list[dict] | None = None,
    model: str | None = None,
) -> TurnResult:
    chosen = model or model_name()
    messages: list[dict] = [
        {"role": "system", "content": system_prompt(catalog)},
        *sanitize_history(history),
        {"role": "user", "content": question},
    ]
    schemas = tool_schemas()
    calls: list[dict] = []
    final_text = ""
    for _ in range(MAX_ROUNDS):
        data = client.complete(
            {
                "model": chosen,
                "messages": messages,
                "tools": schemas,
                "tool_choice": "auto",
            }
        )
        message = _extract_message(data)
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            final_text = _message_text(message)
            break
        messages.append(_echo_assistant(message))
        for tool_call in tool_calls:
            try:
                name, args, call_id = _parse_tool_call(tool_call)
                result = dispatch(name, args, catalog)
            except Exception as exc:
                name = (tool_call.get("function") or {}).get("name") or "unknown"
                args = {}
                call_id = str(tool_call.get("id") or "call")
                result = {
                    "ok": False,
                    "error": f"{exc.__class__.__name__}: {exc}",
                    "data": None,
                    "sources": [],
                    "notes": [],
                }
            calls.append({"name": name, "arguments": args, "result": result})
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "content": json.dumps(result, default=str),
                }
            )
    else:
        final_text = ""
    _ensure_requested_draft(question, catalog, calls)
    if not calls:
        raise LiveModelError("model completed without calling a tool")
    draft_calls = [call for call in calls if call["name"] in DRAFT_TOOLS and (call.get("result") or {}).get("ok")]
    if draft_calls and (_question_wants_draft(question)):
        body = format_tool(draft_calls[-1]["name"], draft_calls[-1]["result"])
    else:
        body = _ground(final_text, calls)
    sources = collect_sources(calls)
    answer = append_sources(apply_banner(body, catalog.origin), sources)
    return TurnResult(
        answer=answer,
        sources=sources,
        tools=[{"name": call["name"], "arguments": call["arguments"]} for call in calls],
        mode="live",
        model=chosen,
        data_origin=catalog.origin,
        draft_path=_draft_path(calls),
        fallback_reason=None,
        calls=calls,
    )


def _question_wants_draft(question: str) -> bool:
    from agent.offline import _is_family, _is_memo

    lowered = question.lower()
    return _is_memo(lowered) or _is_family(lowered)
