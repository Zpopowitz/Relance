"""Shared text helpers: money, source lists, and fixture banner."""

from __future__ import annotations

import re

FIXTURE_BANNER = (
    "FIXTURE DATA. output/projects.json is not on this machine, so these figures come from "
    "agent/fixtures, not the live Relance analysis. capital_plan_usd is the published FY27 "
    "capital-plan amount. total_usd in the fixture is an illustrative planning total, so the "
    "605 million dollar allocation has a cut line. Treat fixture scores as test values."
)

_DOLLAR = re.compile(r"\$\s*([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.\d+)?")
_MILLION = re.compile(r"(\d+(?:\.\d+)?)\s*million\b", re.I)
_COMMA_NUM = re.compile(r"(?<![\w$,])(\d{1,3}(?:,\d{3})+)(?!\d)")
_SOURCES_BLOCK = re.compile(r"\n+Sources:\s*\n(?:[ \t]*[-*].*(?:\n|$))*\s*\Z", re.I)


def fmt_usd(value) -> str:
    number = int(round(float(value)))
    return f"${number:,}"


def dollar_amounts(text: str) -> set[int]:
    found: set[int] = set()
    for match in _DOLLAR.finditer(text or ""):
        found.add(int(match.group(1).replace(",", "")))
    for match in _MILLION.finditer(text or ""):
        found.add(int(round(float(match.group(1)) * 1_000_000)))
    for match in _COMMA_NUM.finditer(text or ""):
        found.add(int(match.group(1).replace(",", "")))
    return found


def numbers_in_obj(obj) -> set[int]:
    found: set[int] = set()

    def walk(value) -> None:
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, int):
            found.add(abs(value))
            return
        if isinstance(value, float):
            found.add(abs(int(round(value))))
            found.add(abs(int(value)))
            return
        if isinstance(value, str):
            found.update(dollar_amounts(value))
            for match in re.finditer(r"\d[\d,]{2,}", value):
                token = match.group(0).replace(",", "")
                if token.isdigit():
                    found.add(int(token))
            return
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
            return
        if isinstance(value, (list, tuple)):
            for item in value:
                walk(item)

    walk(obj)
    return found


def apply_banner(text: str, origin: str) -> str:
    if origin != "fixture":
        return text
    if text.startswith("FIXTURE DATA."):
        return text
    return FIXTURE_BANNER + "\n\n" + text


def append_sources(text: str, sources: list[str]) -> str:
    body = _SOURCES_BLOCK.sub("", text or "").rstrip()
    unique: list[str] = []
    for source in sources:
        if source and source not in unique:
            unique.append(source)
    if unique:
        block = "\n".join(f"- {source}" for source in unique)
    else:
        block = "- No source file was returned by a tool for this answer."
    return f"{body}\n\nSources:\n{block}\n"


def collect_sources(calls: list[dict]) -> list[str]:
    sources: list[str] = []
    for call in calls:
        result = call.get("result") or {}
        for source in result.get("sources") or []:
            if source and source not in sources:
                sources.append(source)
    return sources
