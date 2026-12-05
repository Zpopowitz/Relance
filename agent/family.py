"""Plain-language family summaries in English and BPS home languages.

English is written from the project files. Other languages are machine
translations from that English text when XAI_API_KEY is set. Nothing is sent
to families. Every file asks for review by the BPS Office of Language and
Communication Access.
"""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor

from agent.audit import append_audit
from agent.catalog import Catalog, load_catalog
from agent.config import (
    DRAFT_HTTP_TIMEOUT,
    REPO_ROOT,
    api_key,
    base_url,
    translate_fallback_model,
    translate_model,
)
from agent.grounding import dollar_amounts, fmt_usd, numbers_in_obj
from agent.llm import HttpxChatClient, LiveModelError
from agent.scoring import allocate, as_int_usd, weights_for_scoring

OLCA_HEADER = (
    "DRAFT, machine translation, requires review by BPS Office of Language and "
    "Communication Access before release"
)

LANGUAGES = {
    "en": "English",
    "es": "Spanish",
    "ht": "Haitian Creole",
    "kea": "Cabo Verdean Creole",
    "vi": "Vietnamese",
    "zh": "Chinese",
    "pt": "Portuguese",
}

DEFAULT_LANGS = ["es", "ht", "kea", "vi", "zh", "pt"]


def _ranked(catalog: Catalog) -> list[dict]:
    def sort_key(project: dict) -> tuple:
        rank = (project.get("risk") or {}).get("rank")
        if isinstance(rank, int):
            return (rank, str(project.get("project_id") or ""))
        return (10**9, str(project.get("project_id") or ""))

    return sorted(catalog.projects, key=sort_key)


def _status_map(catalog: Catalog) -> tuple[dict[str, dict], str]:
    document = catalog.allocation_doc
    source = catalog.allocation_file or catalog.projects_file
    if document is None:
        document = allocate(catalog.projects, weights_for_scoring(catalog.weights), catalog.budget)
        source = catalog.projects_file
    lookup: dict[str, dict] = {}
    for row in document.get("funded") or []:
        lookup[str(row.get("project_id"))] = {**row, "status": "funded"}
    for row in document.get("deferred") or []:
        lookup[str(row.get("project_id"))] = {**row, "status": "deferred"}
    return lookup, source


def _cost_row(catalog: Catalog, project_id: str) -> dict | None:
    document = catalog.cost_doc or {}
    projects = document.get("projects")
    if isinstance(projects, list):
        for row in projects:
            if isinstance(row, dict) and str(row.get("project_id")) == project_id:
                return row
    if isinstance(projects, dict):
        row = projects.get(project_id)
        if isinstance(row, dict):
            found = dict(row)
            found.setdefault("project_id", project_id)
            return found
    return None


def _building_row(catalog: Catalog, building_id: str | None) -> dict | None:
    if not building_id:
        return None
    document = catalog.enrichment_doc or {}
    piles = []
    if isinstance(document.get("buildings"), list):
        piles.extend(document["buildings"])
    for item in document.get("projects") or []:
        if isinstance(item, dict) and isinstance(item.get("buildings"), list):
            piles.extend(item["buildings"])
    for row in piles:
        if str(row.get("building_id")) == str(building_id):
            return row
    return None


def _select_projects(catalog: Catalog, project: str | None, top: int | None) -> list[dict]:
    if top is not None:
        count = max(1, min(int(top), 20))
        return _ranked(catalog)[:count]
    if not project:
        raise ValueError("Provide --project CPS##### or --top 5.")
    key = project.strip()
    found = catalog.by_id.get(key)
    if found is None:
        lowered = key.lower()
        found = next(
            (
                item
                for item in catalog.projects
                if str(item.get("project_id") or "").lower() == lowered
            ),
            None,
        )
    if found is None:
        known = ", ".join(list(catalog.by_id)[:8])
        raise ValueError(f"No project {key!r}. Ids include: {known}.")
    return [found]


def english_summary(catalog: Catalog, project: dict) -> tuple[str, list[str]]:
    """8th-grade English. Every dollar figure is copied from a tool record."""
    project_id = str(project.get("project_id"))
    risk = project.get("risk") or {}
    cost = project.get("cost") or {}
    lookup, allocation_source = _status_map(catalog)
    status = lookup.get(project_id, {})
    cost_row = _cost_row(catalog, project_id)
    building = _building_row(catalog, project.get("building_id"))
    sources = [catalog.projects_file]
    if catalog.allocation_file:
        sources.append(catalog.allocation_file)
    for source in cost.get("sources") or []:
        if source not in sources:
            sources.append(source)
    cite = catalog.projects_file
    school = project.get("school_name") or project.get("project_name")
    description = (project.get("description") or "").strip()
    if not description:
        description = (
            f"The capital plan lists this as {project.get('project_type') or 'a project'} "
            f"called {project.get('project_name')}."
        )
    lines = [
        f"This note is about {school}. The project is {project.get('project_name')} ({project_id}).",
        "",
        "What is happening",
        description,
        "",
        "When",
    ]
    plan_status = project.get("status") or (cost_row or {}).get("publish_status")
    if plan_status:
        lines.append(f"The capital plan status is \"{plan_status}\" [{cite}].")
    else:
        lines.append(f"The project file does not list a schedule [{cite}].")
    if cost_row and cost_row.get("midpoint_year"):
        year = int(float(cost_row["midpoint_year"]))
        lines.append(
            f"The cost model uses {year} as a pricing midpoint [{catalog.cost_file}]. "
            "That is not a promise of when the school will open."
        )
        if catalog.cost_file and catalog.cost_file not in sources:
            sources.append(catalog.cost_file)
    lines.append("")
    lines.append("Why")
    if status.get("status") == "funded":
        lines.append(
            f"This project is funded in the current allocation at {fmt_usd(status.get('amount_usd') or 0)} "
            f"[{allocation_source}]."
        )
    elif status.get("status") == "deferred":
        reason = status.get("reason") or "It is below the cut line for this cycle."
        lines.append(f"This project is deferred this cycle [{allocation_source}]. {reason}")
    else:
        lines.append(f"The allocation file does not list this project [{allocation_source}].")
    factors = list(risk.get("factors") or [])
    factors.sort(key=lambda factor: float(factor.get("contribution") or 0), reverse=True)
    for factor in factors[:2]:
        explanation = (factor.get("explanation") or "").strip()
        if not explanation:
            continue
        simulated = ""
        if factor.get("source_is_simulated"):
            simulated = " This part is simulated. It is not an inspection of the building."
        source = factor.get("source_file") or cite
        lines.append(f"{explanation}{simulated} [{source}]")
        if source not in sources:
            sources.append(source)
    lines.append(
        f"Published risk score {float(risk.get('score') or 0):.1f}, rank {risk.get('rank')}, "
        f"tier {risk.get('tier')} [{cite}]."
    )
    lines.append("")
    lines.append("What it costs the city")
    capital = as_int_usd(cost.get("capital_plan_usd"))
    total = as_int_usd(cost.get("total_usd"))
    lines.append(f"The published capital-plan amount is {fmt_usd(capital)} [{cite}].")
    if total and total != capital:
        lines.append(
            f"The planning cost used to rank this project is {fmt_usd(total)} [{cite}]. "
            "That can differ from the published capital-plan line."
        )
    if cost_row is not None:
        if catalog.cost_file and catalog.cost_file not in sources:
            sources.append(catalog.cost_file)
        net = cost_row.get("net_city_cost_usd")
        if net is not None:
            lines.append(
                f"The cost model estimates the net cost to the city at {fmt_usd(net)} "
                f"[{catalog.cost_file}]."
            )
        reimb = cost_row.get("msba_reimbursement_usd")
        if reimb is not None:
            lines.append(
                f"The same file lists MSBA reimbursement of {fmt_usd(reimb)} [{catalog.cost_file}]."
            )
        for extra in cost_row.get("sources") or []:
            if isinstance(extra, str) and extra not in sources:
                sources.append(extra)
    if building:
        values = building.get("values") or {}
        bits = []
        if values.get("fema_flood_zone"):
            bits.append(f"FEMA flood zone {values['fema_flood_zone']}")
        heat = values.get("heat_afternoon_heat_index_f")
        if heat is not None:
            bits.append(f"afternoon heat index {heat} F")
        if bits:
            path = catalog.enrichment_file or "output/enrichment/buildings_enrichment.json"
            lines.append("Public climate file for this building: " + "; ".join(bits) + f" [{path}].")
            if path not in sources:
                sources.append(path)
    lines.append("")
    lines.append("Who to contact")
    lines.append(
        "Ask your school's family liaison, or Boston Public Schools capital planning staff. "
        "This draft does not name a person or give a phone number, because those are not in the project files. "
        "Staff must add the public contact before anyone sends this note home."
    )
    lines.append("")
    lines.append("Sources:")
    for source in sources:
        lines.append(f"- {source}")
    return "\n".join(lines).rstrip() + "\n", sources


def _normalize_langs(langs: list[str] | None) -> list[str]:
    chosen = []
    for item in langs or DEFAULT_LANGS:
        code = str(item).strip().lower()
        if not code or code == "en":
            continue
        if code not in LANGUAGES:
            known = ", ".join(sorted(LANGUAGES))
            raise ValueError(f"Unknown language code {code!r}. Known: {known}.")
        if code not in chosen:
            chosen.append(code)
    return chosen


def _is_timeout(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "timed out" in text or "timeout" in text


def _complete_translation(client, model: str, english: str, language_name: str) -> str:
    data = client.complete(
        {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You translate a Boston Public Schools family note. "
                        "Use about an 8th-grade reading level. "
                        "Do not add facts. Copy every dollar amount exactly, including the $ sign and commas. "
                        "Return only the translation of the body."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Translate into {language_name}.\n\n{english}",
                },
            ],
        }
    )
    message = (data.get("choices") or [{}])[0].get("message") or {}
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise LiveModelError(f"empty translation for {language_name}")
    return content.strip()


def _translate_with_fallback(client, english: str, language_name: str) -> tuple[str, str]:
    """Try the translation model. On a timeout, try the fallback model once."""
    primary = translate_model()
    try:
        return _complete_translation(client, primary, english, language_name), primary
    except LiveModelError as exc:
        if not _is_timeout(exc):
            raise
    fallback = translate_fallback_model()
    return _complete_translation(client, fallback, english, language_name), fallback


def _translation_is_grounded(english: str, translated: str) -> bool:
    allowed = dollar_amounts(english)
    allowed.update(numbers_in_obj({"text": english}))
    for amount in dollar_amounts(translated):
        if amount not in allowed:
            return False
    return True


def _translate_one(
    catalog: Catalog,
    project_id: str,
    code: str,
    body: str,
    sources: list[str],
    *,
    translator,
    client,
    audit: bool,
) -> dict:
    language_name = LANGUAGES[code]
    used_model = None
    try:
        if translator is not None:
            translated = translator(body, language_name)
        else:
            translated, used_model = _translate_with_fallback(client, body, language_name)
    except Exception as exc:
        return {"project_id": project_id, "lang": code, "status": "skipped", "error": str(exc)}
    if not _translation_is_grounded(body, translated):
        return {
            "project_id": project_id,
            "lang": code,
            "status": "skipped",
            "error": "Translation included a dollar amount that was not in the English source.",
        }
    text = OLCA_HEADER + "\n\n" + translated.strip() + "\n"
    path = catalog.root / "agent" / "drafts" / "family" / project_id / f"{code}.md"
    path.write_text(text, encoding="utf-8")
    relative = path.relative_to(catalog.root).as_posix()
    if audit:
        _audit(catalog, project_id, code, text, sources, relative, "live", used_model)
    return {
        "project_id": project_id,
        "lang": code,
        "status": "written",
        "path": relative,
        "model": used_model,
    }


def write_family_summaries(
    catalog: Catalog,
    *,
    project: str | None = None,
    top: int | None = None,
    langs: list[str] | None = None,
    translator=None,
    client=None,
    audit: bool = True,
) -> dict:
    language_codes = _normalize_langs(langs)
    projects = _select_projects(catalog, project, top)
    mode = "offline"
    model = None
    note = None
    if translator is not None or client is not None:
        mode = "live"
        model = translate_model() if client is not None else None
    elif api_key():
        try:
            client = HttpxChatClient(api_key() or "", base_url(), timeout=DRAFT_HTTP_TIMEOUT)
            mode = "live"
            model = translate_model()
        except Exception as exc:
            client = None
            note = f"Live translation was not started ({exc}). Wrote English only."
            mode = "offline"
    if mode == "offline" and note is None and translator is None and client is None:
        names = ", ".join(LANGUAGES[code] for code in language_codes) or "the other home languages"
        verb = "was" if len(language_codes) == 1 else "were"
        note = (
            "Offline mode: wrote English only. "
            f"{names} {verb} not translated. Set XAI_API_KEY and run this again. "
            "Machine translations still need review before release."
        )
    files = []
    skipped = []
    languages = []
    prepared = []
    all_sources: list[str] = []
    for item in projects:
        project_id = str(item.get("project_id"))
        body, sources = english_summary(catalog, item)
        for source in sources:
            if source not in all_sources:
                all_sources.append(source)
        directory = catalog.root / "agent" / "drafts" / "family" / project_id
        directory.mkdir(parents=True, exist_ok=True)
        english_note = ""
        if note and mode == "offline":
            english_note = "\nTranslation\n" + note + "\n"
        english_text = OLCA_HEADER + "\n\n" + body + english_note
        english_path = directory / "en.md"
        english_path.write_text(english_text, encoding="utf-8")
        relative = english_path.relative_to(catalog.root).as_posix()
        files.append({"project_id": project_id, "lang": "en", "path": relative})
        languages.append({"project_id": project_id, "lang": "en", "status": "written", "path": relative})
        if audit:
            _audit(catalog, project_id, "en", english_text, sources, relative, mode, model)
        prepared.append({"project_id": project_id, "body": body, "sources": sources})
        if mode != "live":
            for code in language_codes:
                languages.append(
                    {"project_id": project_id, "lang": code, "status": "skipped", "error": note}
                )
    if mode == "live" and (translator is not None or client is not None):
        jobs = [
            (row["project_id"], code, row["body"], row["sources"])
            for row in prepared
            for code in language_codes
        ]

        def run(job: tuple) -> dict:
            project_id, code, body, sources = job
            return _translate_one(
                catalog,
                project_id,
                code,
                body,
                sources,
                translator=translator,
                client=client,
                audit=audit,
            )

        if jobs:
            with ThreadPoolExecutor(max_workers=6) as pool:
                outcomes = list(pool.map(run, jobs))
        else:
            outcomes = []
        by_key = {(item["project_id"], item["lang"]): item for item in outcomes}
        english_rows = {row["project_id"]: row for row in languages}
        languages = []
        for row in prepared:
            languages.append(english_rows[row["project_id"]])
            for code in language_codes:
                outcome = by_key[(row["project_id"], code)]
                languages.append(outcome)
                if outcome["status"] == "written":
                    files.append(
                        {
                            "project_id": outcome["project_id"],
                            "lang": code,
                            "path": outcome["path"],
                        }
                    )
                else:
                    skipped.append(
                        {
                            "project_id": outcome["project_id"],
                            "lang": code,
                            "error": outcome.get("error"),
                        }
                    )
    return {
        "ok": True,
        "data": {
            "mode": mode,
            "model": model,
            "note": note,
            "files": files,
            "languages": languages,
            "skipped": skipped,
            "project_ids": [str(item.get("project_id")) for item in projects],
            "header": OLCA_HEADER,
        },
        "sources": all_sources,
        "notes": [note] if note else [],
    }


def _audit(catalog, project_id, lang, text, sources, path, mode, model) -> None:
    try:
        append_audit(
            catalog.root,
            {
                "question": f"family summary {project_id} {lang}",
                "mode": mode,
                "model": model,
                "data_origin": catalog.origin,
                "tools": [
                    {
                        "name": "draft_family_summaries",
                        "arguments": {"project": project_id, "lang": lang},
                        "sources": sources,
                        "ok": True,
                    }
                ],
                "sources": sources,
                "answer": text,
                "draft_path": path,
            },
        )
    except Exception:
        return


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent.family")
    parser.add_argument("--project", help="Capital-plan project id, for example CPS25087")
    parser.add_argument("--top", type=int, help="Write summaries for the N highest-risk projects")
    parser.add_argument(
        "--langs",
        default=",".join(DEFAULT_LANGS),
        help="Comma-separated language codes besides English. Default: es,ht,kea,vi,zh,pt",
    )
    args = parser.parse_args(argv)
    langs = [part.strip() for part in args.langs.split(",") if part.strip()]
    try:
        catalog = load_catalog(REPO_ROOT)
        result = write_family_summaries(catalog, project=args.project, top=args.top, langs=langs)
    except (ValueError, LiveModelError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    data = result["data"]
    for item in data["files"]:
        print(f"{item['lang']}\t{item['path']}")
    if data.get("note"):
        print(data["note"])
    for skip in data.get("skipped") or []:
        print(f"SKIP {skip['project_id']} {skip['lang']}: {skip['error']}", file=sys.stderr)
    print(f"mode={data['mode']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
