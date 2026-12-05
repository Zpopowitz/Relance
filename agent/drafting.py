"""Deterministic drafts. They are saved locally and never sent."""

from __future__ import annotations

from datetime import datetime, timezone

from agent.catalog import Catalog, resolve_data_file
from agent.grounding import fmt_usd
from agent.matching import find_projects, projects_mentioned
from agent.scoring import as_int_usd

HEADER = "DRAFT, prepared by Relance, requires staff review and sign-off"


def _factors(project: dict) -> list[dict]:
    factors = list((project.get("risk") or {}).get("factors") or [])
    factors.sort(key=lambda factor: float(factor.get("contribution") or 0), reverse=True)
    return factors


def _cost_bits(project: dict, cite: str) -> str:
    cost = project.get("cost") or {}
    total = as_int_usd(cost.get("total_usd"))
    capital = as_int_usd(cost.get("capital_plan_usd"))
    flags = project.get("data_flags") or []
    illustrative = "illustrative_total_usd" in flags or "fixture" in flags
    if illustrative and capital and capital != total:
        return (
            f"illustrative planning total {fmt_usd(total)} and published capital-plan amount "
            f"{fmt_usd(capital)} [{cite}]"
        )
    if capital and capital != total:
        return f"total cost {fmt_usd(total)} and capital-plan amount {fmt_usd(capital)} [{cite}]"
    return f"total cost {fmt_usd(total)} [{cite}]"


def _factor_sentence(factor: dict) -> str:
    source = factor.get("source_file") or "the project file"
    simulated = ""
    if factor.get("source_is_simulated"):
        simulated = " This input is simulated and is not an inspection."
    explanation = (factor.get("explanation") or factor.get("label") or factor.get("key") or "a risk factor").rstrip(".")
    return f"{explanation}.{simulated} [{source}]"


def _ranked(catalog: Catalog) -> list[dict]:
    def sort_key(project: dict) -> tuple:
        rank = (project.get("risk") or {}).get("rank")
        if isinstance(rank, int):
            return (rank, str(project.get("project_id") or ""))
        score = float((project.get("risk") or {}).get("score") or 0)
        return (10**9 - score, str(project.get("project_id") or ""))

    return sorted(catalog.projects, key=sort_key)


def _allocation_lookup(catalog: Catalog) -> dict[str, dict]:
    from agent.scoring import allocate, weights_for_scoring

    document = catalog.allocation_doc
    if document is None:
        document = allocate(catalog.projects, weights_for_scoring(catalog.weights), catalog.budget)
    lookup = {}
    for row in document.get("funded") or []:
        lookup[row["project_id"]] = {**row, "status": "funded"}
    for row in document.get("deferred") or []:
        lookup[row["project_id"]] = {**row, "status": "deferred"}
    return lookup


def _save(catalog: Catalog, kind: str, body: str) -> str:
    directory = catalog.root / "agent" / "drafts"
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = directory / f"{stamp}-{kind}.md"
    # Avoid clobbering if two drafts land in the same second.
    suffix = 1
    while path.exists():
        path = directory / f"{stamp}-{kind}-{suffix}.md"
        suffix += 1
    path.write_text(body, encoding="utf-8")
    relative = path.relative_to(catalog.root).as_posix()
    return relative


def _sources_block(sources: list[str]) -> str:
    lines = "\n".join(f"- {source}" for source in sources)
    return f"Sources:\n{lines}\n"


def draft_committee_memo(catalog: Catalog, args: dict) -> dict:
    try:
        count = int(args.get("n") or 3)
    except (TypeError, ValueError):
        count = 3
    count = max(1, min(count, 10))
    if not catalog.projects:
        return _err("No projects are loaded, so there is nothing to recommend.")
    chosen = _ranked(catalog)[:count]
    lookup = _allocation_lookup(catalog)
    cite = catalog.projects_file
    sources = [cite]
    if catalog.allocation_file:
        sources.append(catalog.allocation_file)
    today = datetime.now(timezone.utc).strftime("%d %B %Y").lstrip("0")
    lines = [
        HEADER,
        "",
        "To: Boston School Committee",
        "From: Capital planning staff, with Relance (draft only)",
        f"Date: {today}",
        f"Subject: Highest-risk projects under the current weights (top {count})",
        "",
        (
            "This is a staff working draft for discussion. It is not a vote, a funding commitment, "
            "or an official condition assessment. It has not been sent. Staff review and sign-off "
            "are required before it is placed on an agenda."
        ),
        "",
        (
            f"The capital budget used here is {fmt_usd(catalog.budget)} [{cite}]. "
            "Projects below are the highest published risk scores. "
            "Each figure is followed by the file it came from."
        ),
        "",
    ]
    for index, project in enumerate(chosen, start=1):
        risk = project.get("risk") or {}
        project_id = project.get("project_id")
        status = lookup.get(project_id, {})
        lines.append(f"{index}. {project.get('project_name')} ({project_id})")
        lines.append(
            f"School: {project.get('school_name') or 'not recorded'}. "
            f"Published risk score {float(risk.get('score') or 0):.1f}, "
            f"rank {risk.get('rank')}, tier {risk.get('tier')} [{cite}]. "
            f"Cost: {_cost_bits(project, cite)}."
        )
        if status.get("status") == "funded":
            alloc_cite = catalog.allocation_file or cite
            if catalog.allocation_file and catalog.allocation_file not in sources:
                sources.append(catalog.allocation_file)
            lines.append(
                f"Allocation status: funded this cycle at {fmt_usd(status.get('amount_usd') or 0)} [{alloc_cite}]."
            )
        elif status.get("status") == "deferred":
            alloc_cite = catalog.allocation_file or cite
            lines.append(
                f"Allocation status: deferred this cycle [{alloc_cite}]. {status.get('reason') or ''}".rstrip()
            )
        lines.append("Risk factors staff can read aloud:")
        for factor in _factors(project)[:3]:
            lines.append(f"- {_factor_sentence(factor)}")
            source = factor.get("source_file")
            if source and source not in sources:
                sources.append(source)
        for source in (project.get("cost") or {}).get("sources") or []:
            if source not in sources:
                sources.append(source)
        brief_path = project.get("brief_path")
        if isinstance(brief_path, str) and resolve_data_file(catalog.root, brief_path):
            lines.append(f"Project brief: {brief_path}.")
            if brief_path not in sources:
                sources.append(brief_path)
        lines.append("")
    lines.append(
        "Recommendation for discussion: review these projects first because they carry the highest "
        f"published risk scores under the weights in {cite}. Changing a weight changes both the "
        "scores and which projects the $605 million budget can cover. Relance can show that "
        "sensitivity. This draft does not change the allocation file."
    )
    lines.append("")
    lines.append("Staff should open the source files before this text is used in public.")
    lines.append("")
    body = "\n".join(lines).rstrip() + "\n\n" + _sources_block(sources)
    if not body.startswith(HEADER):
        body = HEADER + "\n\n" + body
    relative = _save(catalog, "school-committee-memo", body)
    return {
        "ok": True,
        "data": {
            "markdown": body,
            "path": relative,
            "project_ids": [project.get("project_id") for project in chosen],
            "header": HEADER,
        },
        "sources": sources + [relative],
        "notes": ["Saved locally. Not sent."],
    }


def draft_family_reply(catalog: Catalog, args: dict) -> dict:
    query = str(args.get("school") or args.get("project") or "").strip()
    hits = projects_mentioned(catalog.projects, query) if query else []
    if len(hits) != 1:
        hits = find_projects(catalog.projects, query) if query else []
    if len(hits) != 1:
        lookup = _allocation_lookup(catalog)
        deferred = []
        for project in _ranked(catalog):
            status = lookup.get(project.get("project_id"), {})
            if status.get("status") == "deferred" and project.get("school_name"):
                deferred.append(f"{project.get('school_name')} ({project.get('project_id')})")
        sample = "; ".join(deferred[:8]) or "no deferred school is listed"
        return _err(
            "Name the school so the reply stays tied to one project. "
            f"Deferred this cycle includes: {sample}."
        )
    project = hits[0]
    project_id = project.get("project_id")
    lookup = _allocation_lookup(catalog)
    status = lookup.get(project_id, {})
    cite = catalog.projects_file
    alloc = catalog.allocation_file or cite
    sources = [cite]
    if catalog.allocation_file:
        sources.append(catalog.allocation_file)
    risk = project.get("risk") or {}
    factors = _factors(project)[:2]
    factor_text = " ".join(_factor_sentence(factor) for factor in factors)
    for factor in factors:
        source = factor.get("source_file")
        if source and source not in sources:
            sources.append(source)
    school = project.get("school_name") or project.get("project_name")
    score = float(risk.get("score") or 0)
    rank = risk.get("rank")
    cost_text = _cost_bits(project, cite)
    if status.get("status") == "funded":
        funding = (
            f"Under the current allocation this project is funded this cycle at "
            f"{fmt_usd(status.get('amount_usd') or 0)} [{alloc}]."
        )
    elif status.get("status") == "deferred":
        reason = status.get("reason") or "It sits below the cut line for this cycle."
        funding = (
            f"Under the current allocation it is deferred this cycle [{alloc}]. {reason} "
            f"The budget in this calculation is {fmt_usd(catalog.budget)} [{cite}]. "
            "Whole projects are funded in risk order, and this project's cost does not fit in what remains."
        )
    else:
        funding = f"The allocation file does not list this project [{alloc}]."
    simulated = any(factor.get("source_is_simulated") for factor in factors)
    simulated_sentence = (
        " Where a factor is marked simulated, it is not an inspection of the building."
        if simulated
        else ""
    )
    paragraph = (
        f"{school} ({project.get('project_name')}, {project_id}) has published risk rank {rank} "
        f"and score {score:.1f} [{cite}], with {cost_text}. {funding} "
        f"The factors contributing most to the score: {factor_text}{simulated_sentence} "
        "A different weighting, or a later budget, can move the cut line. "
        "This reply is a draft for staff to edit. It has not been sent to any family, "
        "and it requires staff review and sign-off before anyone shares it."
    )
    body = HEADER + "\n\n" + paragraph + "\n\n" + _sources_block(sources)
    relative = _save(catalog, "family-reply", body)
    return {
        "ok": True,
        "data": {
            "markdown": body,
            "path": relative,
            "project_id": project_id,
            "funding_status": status.get("status"),
            "header": HEADER,
        },
        "sources": sources + [relative],
        "notes": ["Saved locally. Not sent."],
    }


def _err(message: str) -> dict:
    return {"ok": False, "error": message, "data": None, "sources": [], "notes": []}
