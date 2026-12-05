"""Find projects named in a question without fuzzy guessing."""

from __future__ import annotations

import re

_STOP = {
    "school",
    "schools",
    "elementary",
    "academy",
    "project",
    "projects",
    "design",
    "high",
    "south",
    "north",
    "east",
    "west",
    "boston",
    "street",
    "complex",
    "renovation",
    "improvements",
    "envelope",
}


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def unique_tokens(projects: list[dict]) -> dict[str, str]:
    owners: dict[str, set[str]] = {}
    for project in projects:
        project_id = str(project.get("project_id") or "")
        blob = " ".join(
            [
                str(project.get("project_name") or ""),
                str(project.get("school_name") or ""),
            ]
        )
        for token in _tokens(blob):
            if len(token) < 5 or token in _STOP:
                continue
            owners.setdefault(token, set()).add(project_id)
    return {token: next(iter(ids)) for token, ids in owners.items() if len(ids) == 1 and next(iter(ids))}


def projects_mentioned(projects: list[dict], text: str) -> list[dict]:
    """Return projects whose name, school, id, or unique token appears in text."""
    if not text:
        return []
    low = text.lower()
    by_id = {str(project.get("project_id") or ""): project for project in projects}
    spans: list[tuple[int, int, str]] = []
    tokens = unique_tokens(projects)
    for project in projects:
        project_id = str(project.get("project_id") or "")
        if not project_id:
            continue
        phrases = [
            str(project.get("project_name") or ""),
            str(project.get("school_name") or ""),
        ]
        for phrase in phrases:
            needle = phrase.strip().lower()
            if len(needle) < 4:
                continue
            start = low.find(needle)
            if start >= 0:
                spans.append((start, start + len(needle), project_id))
        if re.search(rf"\b{re.escape(project_id.lower())}\b", low):
            match = re.search(rf"\b{re.escape(project_id.lower())}\b", low)
            if match:
                spans.append((match.start(), match.end(), project_id))
    for token, project_id in tokens.items():
        match = re.search(rf"\b{re.escape(token)}\b", low)
        if match:
            spans.append((match.start(), match.end(), project_id))
    # "Madison Park" is the start of one project name and also appears inside another.
    # A leading phrase of a single project name is enough to identify it.
    for project in projects:
        project_id = str(project.get("project_id") or "")
        for phrase in (project.get("project_name"), project.get("school_name")):
            words = [word for word in re.split(r"\s+", str(phrase or "").strip()) if word]
            for count in range(min(len(words), 4), 1, -1):
                prefix = " ".join(words[:count]).lower()
                if len(prefix) < 8 or prefix not in low:
                    continue
                owners = []
                for other in projects:
                    other_names = [
                        str(other.get("project_name") or "").lower(),
                        str(other.get("school_name") or "").lower(),
                    ]
                    if any(name.startswith(prefix) for name in other_names):
                        owners.append(str(other.get("project_id") or ""))
                if owners == [project_id]:
                    start = low.find(prefix)
                    spans.append((start, start + len(prefix), project_id))
                break
    if not spans:
        return []
    kept = []
    for span in spans:
        inside = False
        for other in spans:
            if other[2] == span[2] and other is not span:
                continue
            if span[0] >= other[0] and span[1] <= other[1] and (span[1] - span[0]) < (other[1] - other[0]):
                inside = True
                break
        if not inside:
            kept.append(span)
    ordered: list[dict] = []
    seen: set[str] = set()
    for _, _, project_id in sorted(kept, key=lambda item: (item[0], -(item[1] - item[0]))):
        if project_id in seen or project_id not in by_id:
            continue
        seen.add(project_id)
        ordered.append(by_id[project_id])
    return ordered


def find_projects(projects: list[dict], query: str) -> list[dict]:
    text = (query or "").strip()
    if not text:
        return []
    lowered = text.lower()
    exact = [project for project in projects if str(project.get("project_id") or "").lower() == lowered]
    if exact:
        return exact
    mentioned = projects_mentioned(projects, text)
    if mentioned:
        return mentioned
    hits = []
    for project in projects:
        blob = " ".join(
            [
                str(project.get("project_name") or ""),
                str(project.get("school_name") or ""),
                str(project.get("project_id") or ""),
                str(project.get("neighborhood") or ""),
            ]
        ).lower()
        if lowered in blob:
            hits.append(project)
    return hits
