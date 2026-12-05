"""Deterministic answers when the model is unavailable."""

from __future__ import annotations

import re

from agent.catalog import Catalog
from agent.formatters import format_tool
from agent.grounding import append_sources, apply_banner, collect_sources
from agent.matching import projects_mentioned
from agent.service_result import TurnResult
from agent.tools import dispatch


def _n(text: str, default: int) -> int:
    for pattern in (r"\btop\s+(\d+)\b", r"\bwhich\s+(\d+)\b", r"\b(\d+)\s+projects\b"):
        match = re.search(pattern, text)
        if match:
            return max(1, min(int(match.group(1)), 20))
    return default


def _is_memo(text: str) -> bool:
    return "draft" in text and ("memo" in text or "school committee" in text)


def _is_family(text: str) -> bool:
    return ("draft" in text and "family" in text) or ("family" in text and ("not funded" in text or "why" in text))


def _parse_reweight(text: str, catalog: Catalog) -> tuple[str | None, float] | None:
    if not re.search(r"\b(weight|reweight|re-weight|twice|double|half)\b", text):
        return None
    if "explain" in text and "what happens" not in text and "if we" not in text and "what if" not in text:
        return None
    multiplier = 2.0
    if re.search(r"\b(half|halve)\b", text):
        multiplier = 0.5
    elif match := re.search(r"\b(\d+(?:\.\d+)?)\s*times\b", text):
        multiplier = float(match.group(1))
    elif re.search(r"\b(twice|double|two times|2x)\b", text):
        multiplier = 2.0
    phrase = None
    match = re.search(
        r"weight(?:ing)?\s+(?:the\s+)?(.+?)\s+(?:twice|double|half|by\b|\d)",
        text,
    )
    if match:
        phrase = match.group(1)
    if phrase is None:
        match = re.search(r"double\s+(?:the\s+)?(.+?)\s+weight", text)
        if match:
            phrase = match.group(1)
    if phrase is None:
        return None
    phrase = re.sub(r"\b(factor|score|weight|the)\b", " ", phrase)
    phrase = re.sub(r"\s+", " ", phrase).strip(" .")
    from agent.tools import _match_factor

    key = _match_factor(phrase, catalog.factor_defs())
    return key, multiplier


def _help(catalog: Catalog) -> str:
    names = []
    ranked = sorted(
        catalog.projects,
        key=lambda project: (project.get("risk") or {}).get("rank") or 10**6,
    )
    for project in ranked[:5]:
        names.append(f"{project.get('project_name')} ({project.get('project_id')})")
    sample = "; ".join(names) or "no projects loaded"
    return (
        "I answer from the Relance capital-plan files. I can rank projects, explain a risk factor, "
        "compare projects, recompute the allocation if you change a weight, open a building program, "
        "read net city cost when that file exists, run a read-only SQL query, and draft a School Committee "
        "memo or a family reply for staff to review. Drafts are saved on this machine and are not sent.\n\n"
        f"Projects at the top of the current list: {sample}.\n\n"
        "Try: Which 5 projects carry the most risk and why? "
        "What happens to the funded list if we weight energy use twice as much? "
        "Draft a memo to the School Committee on the top 3 projects."
    )


def offline_answer(question: str, catalog: Catalog) -> TurnResult:
    text = question.strip()
    lowered = text.lower()
    tool = None
    args: dict = {}
    help_text = None

    if _is_memo(lowered):
        tool, args = "draft_committee_memo", {"n": _n(lowered, 3)}
    elif _is_family(lowered):
        tool, args = "draft_family_reply", {"school": text}
    else:
        reweight = _parse_reweight(lowered, catalog)
        if reweight is not None:
            key, multiplier = reweight
            if key is None:
                labels = ", ".join(f"{item['key']} ({item['label']})" for item in catalog.factor_defs())
                help_text = f"I could not tell which factor to reweight. Known factors: {labels}."
            else:
                tool, args = "reweight_allocation", {"multiply": {key: multiplier}}
        elif re.search(r"\b(compare|versus|vs\.?)\b", lowered):
            mentioned = projects_mentioned(catalog.projects, text)
            if len(mentioned) < 2:
                help_text = "Name two projects to compare, using the project name or school name."
            else:
                tool, args = "compare_projects", {
                    "projects": [project.get("project_name") or project.get("project_id") for project in mentioned]
                }
        elif re.search(r"\b(building program|plan set|floor plan|architectural|architecture)\b", lowered):
            mentioned = projects_mentioned(catalog.projects, text)
            if len(mentioned) != 1:
                help_text = "Name one project and I will look up its building program."
            else:
                tool, args = "get_building_program", {"project": mentioned[0].get("project_id")}
        elif re.search(r"\b(net city cost|cost of delay|reimbursement|external context)\b", lowered):
            mentioned = projects_mentioned(catalog.projects, text)
            tool, args = "get_external_context", {
                "project": mentioned[0].get("project_id") if len(mentioned) == 1 else ""
            }
        elif re.search(r"\b(explain|what does|what is)\b", lowered) and re.search(r"\bfactor\b", lowered):
            phrase = re.sub(r"^.*\b(?:explain|what does|what is)\b", "", lowered)
            phrase = re.sub(r"\b(the|factor|mean|means)\b", " ", phrase).strip(" ?.")
            tool, args = "explain_factor", {"factor": phrase or text}
        elif re.match(r"(?is)^(select|with)\b", text):
            tool, args = "query_schools_sql", {"sql": text}
        elif re.search(r"\b(what tables|schema|sqlite)\b", lowered):
            tool, args = "describe_schools_schema", {}
        elif re.search(r"\bhow many buildings\b", lowered):
            tool, args = "query_schools_sql", {
                "sql": "SELECT COUNT(*) AS building_count FROM DERIVED_school_buildings"
            }
        elif re.search(r"\b(which|top|most risk|highest risk|rank|funded list|deferred|list)\b", lowered):
            funded = None
            if re.search(r"\bdeferred\b", lowered) and "funded list" not in lowered:
                funded = False
            elif re.search(r"\bfunded\b", lowered) and "not funded" not in lowered and "deferred" not in lowered:
                funded = True
            limit = _n(lowered, 5 if "risk" in lowered or "which" in lowered else 10)
            args = {"limit": limit}
            if funded is not None:
                args["funded"] = funded
            tool = "list_projects"
        else:
            mentioned = projects_mentioned(catalog.projects, text)
            if len(mentioned) == 1 and re.search(r"\b(why|deferred|not funded|unfunded|tell me|about|cost)\b", lowered):
                tool, args = "get_project", {"project": mentioned[0].get("project_id")}
            elif len(mentioned) == 1:
                tool, args = "get_project", {"project": mentioned[0].get("project_id")}
            else:
                help_text = _help(catalog)

    calls = []
    if tool:
        result = dispatch(tool, args, catalog)
        calls.append({"name": tool, "arguments": args, "result": result})
        body = format_tool(tool, result)
    else:
        body = help_text or _help(catalog)
    sources = collect_sources(calls)
    if not sources:
        sources = [catalog.projects_file]
    draft_path = None
    for call in calls:
        data = (call.get("result") or {}).get("data") or {}
        if isinstance(data, dict) and data.get("path"):
            draft_path = data["path"]
    answer = append_sources(apply_banner(body, catalog.origin), sources)
    return TurnResult(
        answer=answer,
        sources=sources,
        tools=[{"name": call["name"], "arguments": call["arguments"]} for call in calls],
        mode="offline",
        model=None,
        data_origin=catalog.origin,
        draft_path=draft_path,
        fallback_reason=None,
        calls=calls,
    )
