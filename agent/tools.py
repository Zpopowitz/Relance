"""Tool implementations. Every handler returns ok/error, data, and sources."""

from __future__ import annotations

from agent.catalog import Catalog, resolve_data_file
from agent.drafting import draft_committee_memo, draft_family_reply
from agent.matching import find_projects
from agent.scoring import (
    allocate,
    as_int_usd,
    formula_score,
    missing_factor_keys,
    normalize_weights,
    weights_for_scoring,
)
from agent.sqltool import describe_schools_schema, query_schools

TOOL_NAMES = [
    "list_projects",
    "get_project",
    "compare_projects",
    "reweight_allocation",
    "explain_factor",
    "get_building_program",
    "get_external_context",
    "query_schools_sql",
    "describe_schools_schema",
    "draft_committee_memo",
    "draft_family_reply",
]


def _ok(data: dict, sources: list[str], notes: list[str] | None = None) -> dict:
    unique = []
    for source in sources:
        if source and source not in unique:
            unique.append(source)
    return {"ok": True, "data": data, "sources": unique, "notes": notes or []}


def _err(message: str, sources: list[str] | None = None) -> dict:
    return {"ok": False, "error": message, "data": None, "sources": sources or [], "notes": []}


def _allocation(catalog: Catalog) -> tuple[dict[str, dict], str | None, bool]:
    if catalog.allocation_doc is not None:
        document = catalog.allocation_doc
        computed = False
        source = catalog.allocation_file
    else:
        document = allocate(catalog.projects, weights_for_scoring(catalog.weights), catalog.budget)
        computed = True
        source = None
    lookup: dict[str, dict] = {}
    for row in document.get("funded") or []:
        lookup[str(row.get("project_id"))] = {**row, "status": "funded"}
    for row in document.get("deferred") or []:
        lookup[str(row.get("project_id"))] = {**row, "status": "deferred"}
    return lookup, source, computed


def _top_factors(project: dict, limit: int = 3) -> list[dict]:
    factors = []
    for factor in (project.get("risk") or {}).get("factors") or []:
        factors.append(
            {
                "key": factor.get("key"),
                "label": factor.get("label") or factor.get("key"),
                "contribution": factor.get("contribution"),
                "normalized": factor.get("normalized"),
                "raw_value": factor.get("raw_value"),
                "explanation": factor.get("explanation"),
                "source_file": factor.get("source_file"),
                "source_is_simulated": bool(factor.get("source_is_simulated")),
            }
        )
    factors.sort(key=lambda item: float(item.get("contribution") or 0), reverse=True)
    return factors[:limit]


def _cost_fields(project: dict) -> dict:
    cost = project.get("cost") or {}
    flags = list(project.get("data_flags") or [])
    return {
        "total_usd": as_int_usd(cost.get("total_usd")),
        "capital_plan_usd": as_int_usd(cost.get("capital_plan_usd")),
        "estimate_low_usd": as_int_usd(cost.get("estimate_low_usd")),
        "estimate_high_usd": as_int_usd(cost.get("estimate_high_usd")),
        "basis": cost.get("basis"),
        "cost_sources": list(cost.get("sources") or []),
        "total_is_illustrative": "illustrative_total_usd" in flags or "fixture" in flags,
    }


def _public_project(project: dict, lookup: dict[str, dict], *, factor_limit: int = 3) -> dict:
    risk = project.get("risk") or {}
    project_id = str(project.get("project_id") or "")
    status = lookup.get(project_id, {})
    row = {
        "project_id": project_id,
        "project_name": project.get("project_name"),
        "school_name": project.get("school_name"),
        "building_id": project.get("building_id"),
        "neighborhood": project.get("neighborhood"),
        "project_type": project.get("project_type"),
        "needs_building_program": bool(project.get("needs_building_program")),
        "score": risk.get("score"),
        "rank": risk.get("rank"),
        "tier": risk.get("tier"),
        "data_flags": list(project.get("data_flags") or []),
        "funding_status": status.get("status"),
        "funding_amount_usd": status.get("amount_usd"),
        "funding_reason": status.get("reason"),
        "top_factors": _top_factors(project, factor_limit),
    }
    row.update(_cost_fields(project))
    return row


def list_projects(catalog: Catalog, args: dict) -> dict:
    try:
        limit = int(args.get("limit") or 10)
    except (TypeError, ValueError):
        limit = 10
    limit = max(1, min(limit, 50))
    lookup, alloc_file, computed = _allocation(catalog)
    rows = []
    neighborhood = str(args.get("neighborhood") or "").strip().lower()
    project_type = str(args.get("project_type") or "").strip().lower()
    tier = str(args.get("tier") or "").strip().lower()
    query = str(args.get("query") or "").strip().lower()
    min_score = args.get("min_score")
    funded = args.get("funded")
    for project in catalog.projects:
        risk = project.get("risk") or {}
        if neighborhood and neighborhood not in str(project.get("neighborhood") or "").lower():
            continue
        if project_type and project_type != str(project.get("project_type") or "").lower():
            continue
        if tier and tier != str(risk.get("tier") or "").lower():
            continue
        if min_score is not None:
            try:
                if float(risk.get("score") or 0) < float(min_score):
                    continue
            except (TypeError, ValueError):
                pass
        if query:
            blob = " ".join(
                [
                    str(project.get("project_name") or ""),
                    str(project.get("school_name") or ""),
                    str(project.get("project_id") or ""),
                    str(project.get("neighborhood") or ""),
                ]
            ).lower()
            if query not in blob:
                continue
        status = lookup.get(str(project.get("project_id")), {}).get("status")
        if funded is True and status != "funded":
            continue
        if funded is False and status != "deferred":
            continue
        rows.append(project)
    def sort_key(project: dict) -> tuple:
        rank = (project.get("risk") or {}).get("rank")
        if isinstance(rank, int):
            return (0, rank, str(project.get("project_id") or ""))
        score = float((project.get("risk") or {}).get("score") or 0)
        return (1, -score, str(project.get("project_id") or ""))

    rows.sort(key=sort_key)
    selected = rows[:limit]
    payload_rows = [_public_project(project, lookup, factor_limit=3) for project in selected]
    sources = [catalog.projects_file]
    if alloc_file:
        sources.append(alloc_file)
    for row in payload_rows:
        for factor in row["top_factors"]:
            if factor.get("source_file"):
                sources.append(factor["source_file"])
        sources.extend(row.get("cost_sources") or [])
    return _ok(
        {
            "data_origin": catalog.origin,
            "projects_file": catalog.projects_file,
            "allocation_file": alloc_file,
            "allocation_computed": computed,
            "budget_total_usd": catalog.budget,
            "count": len(payload_rows),
            "matched": len(rows),
            "projects": payload_rows,
        },
        sources,
    )


def get_project(catalog: Catalog, args: dict) -> dict:
    query = str(args.get("project") or args.get("school") or "").strip()
    if not query:
        return _err("Provide a project id, project name, or school name.")
    hits = find_projects(catalog.projects, query)
    if not hits:
        sample = ", ".join(sorted(catalog.by_id)[:12])
        return _err(f"No project matched {query!r}. Known project ids include: {sample}.", [catalog.projects_file])
    lookup, alloc_file, computed = _allocation(catalog)
    rows = []
    sources = [catalog.projects_file]
    if alloc_file:
        sources.append(alloc_file)
    for project in hits:
        row = _public_project(project, lookup, factor_limit=12)
        scaled = weights_for_scoring(catalog.weights) if catalog.weights else {}
        if scaled:
            row["recomputed_score"] = round(formula_score(project, scaled), 4)
            row["missing_factors"] = missing_factor_keys(project, scaled)
        brief_path = project.get("brief_path")
        excerpt = None
        if isinstance(brief_path, str):
            path = resolve_data_file(catalog.root, brief_path)
            if path is not None:
                excerpt = path.read_text(encoding="utf-8")[:2000]
                sources.append(brief_path)
            row["brief_path"] = brief_path
        row["brief_excerpt"] = excerpt
        for factor in row["top_factors"]:
            if factor.get("source_file"):
                sources.append(factor["source_file"])
        sources.extend(row.get("cost_sources") or [])
        rows.append(row)
    return _ok(
        {
            "data_origin": catalog.origin,
            "projects_file": catalog.projects_file,
            "allocation_file": alloc_file,
            "allocation_computed": computed,
            "budget_total_usd": catalog.budget,
            "match_count": len(rows),
            "projects": rows,
        },
        sources,
    )


def compare_projects(catalog: Catalog, args: dict) -> dict:
    raw = args.get("projects") or args.get("names") or []
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list) or len(raw) < 2:
        return _err("Provide at least two project names or ids.")
    found = []
    missing = []
    seen = set()
    for name in raw:
        hits = find_projects(catalog.projects, str(name))
        if not hits:
            missing.append(str(name))
            continue
        for hit in hits:
            project_id = hit.get("project_id")
            if project_id not in seen:
                seen.add(project_id)
                found.append(hit)
    if len(found) < 2:
        return _err(
            "Need two different projects. Unmatched: " + ", ".join(missing) if missing else "Need two different projects.",
            [catalog.projects_file],
        )
    lookup, alloc_file, computed = _allocation(catalog)
    rows = [_public_project(project, lookup, factor_limit=5) for project in found]
    sources = [catalog.projects_file]
    if alloc_file:
        sources.append(alloc_file)
    for row in rows:
        for factor in row["top_factors"]:
            if factor.get("source_file"):
                sources.append(factor["source_file"])
    return _ok(
        {
            "data_origin": catalog.origin,
            "projects_file": catalog.projects_file,
            "allocation_file": alloc_file,
            "allocation_computed": computed,
            "unmatched": missing,
            "projects": rows,
        },
        sources,
    )


def _known_keys(catalog: Catalog) -> set[str]:
    return catalog.factor_keys()


def reweight_allocation(catalog: Catalog, args: dict) -> dict:
    absolute = args.get("weights")
    multiply = args.get("multiply")
    if not absolute and not multiply:
        keys = ", ".join(sorted(_known_keys(catalog)))
        return _err(f"Provide weights or multiply. Known factor keys: {keys}.")
    known = _known_keys(catalog)
    try:
        if absolute:
            if not isinstance(absolute, dict):
                return _err("weights must be an object of factor key to number.")
            unknown = [key for key in absolute if key not in known]
            if unknown:
                return _err(f"Unknown factor keys {unknown}. Known: {sorted(known)}.")
            scenario = normalize_weights({str(k): float(v) for k, v in absolute.items()})
            for key in known:
                scenario.setdefault(key, 0.0)
            scenario = normalize_weights(scenario)
        else:
            if not isinstance(multiply, dict):
                return _err("multiply must be an object of factor key to multiplier.")
            unknown = [key for key in multiply if key not in known]
            if unknown:
                return _err(f"Unknown factor keys {unknown}. Known: {sorted(known)}.")
            base = dict(catalog.weights)
            for key in known:
                base.setdefault(key, 0.0)
            for key, multiplier in multiply.items():
                number = float(multiplier)
                if number < 0:
                    return _err("Multipliers must be zero or positive.")
                base[key] = float(base.get(key) or 0) * number
            scenario = normalize_weights(base)
        baseline = weights_for_scoring(catalog.weights)
    except (TypeError, ValueError) as exc:
        return _err(str(exc))
    base_alloc = allocate(catalog.projects, baseline, catalog.budget)
    scen_alloc = allocate(catalog.projects, scenario, catalog.budget)
    base_ids = [row["project_id"] for row in base_alloc["funded"]]
    scen_ids = [row["project_id"] for row in scen_alloc["funded"]]
    base_rank = {row["project_id"]: row for row in base_alloc["funded"] + base_alloc["deferred"]}
    scen_rank = {row["project_id"]: row for row in scen_alloc["funded"] + scen_alloc["deferred"]}
    rows = []
    for project in catalog.projects:
        project_id = str(project.get("project_id") or "")
        left = base_rank.get(project_id, {})
        right = scen_rank.get(project_id, {})
        rows.append(
            {
                "project_id": project_id,
                "project_name": project.get("project_name"),
                "school_name": project.get("school_name"),
                "total_usd": as_int_usd((project.get("cost") or {}).get("total_usd")),
                "capital_plan_usd": as_int_usd((project.get("cost") or {}).get("capital_plan_usd")),
                "baseline_score": left.get("score"),
                "scenario_score": right.get("score"),
                "baseline_rank": left.get("rank"),
                "scenario_rank": right.get("rank"),
                "baseline_funded": project_id in base_ids,
                "scenario_funded": project_id in scen_ids,
            }
        )
    rows.sort(key=lambda item: (item["scenario_rank"] or 10**9, item["project_id"]))

    def detail(ids: list[str]) -> list[dict]:
        out = []
        for project_id in ids:
            row = next(item for item in rows if item["project_id"] == project_id)
            out.append(row)
        return out

    entered = [project_id for project_id in scen_ids if project_id not in base_ids]
    left = [project_id for project_id in base_ids if project_id not in scen_ids]
    official = None
    if catalog.allocation_doc is not None:
        official = [row.get("project_id") for row in catalog.allocation_doc.get("funded") or []]
    sources = [catalog.projects_file]
    if catalog.allocation_file:
        sources.append(catalog.allocation_file)
    return _ok(
        {
            "data_origin": catalog.origin,
            "projects_file": catalog.projects_file,
            "method": base_alloc["method"],
            "budget_total_usd": catalog.budget,
            "baseline_weights": {key: round(value, 6) for key, value in baseline.items()},
            "scenario_weights": {key: round(value, 6) for key, value in scenario.items()},
            "multiply": multiply if isinstance(multiply, dict) else None,
            "baseline_funded": detail(base_ids),
            "scenario_funded": detail(scen_ids),
            "entered": detail(entered),
            "left": detail(left),
            "unallocated_baseline_usd": base_alloc["unallocated_usd"],
            "unallocated_scenario_usd": scen_alloc["unallocated_usd"],
            "cut_line_rank_baseline": base_alloc["cut_line_rank"],
            "cut_line_rank_scenario": scen_alloc["cut_line_rank"],
            "official_allocation_file": catalog.allocation_file,
            "official_funded_project_ids": official,
            "rows": rows,
        },
        sources,
        ["Sensitivity only. The allocation file is not modified."],
    )


def explain_factor(catalog: Catalog, args: dict) -> dict:
    phrase = str(args.get("factor") or "").strip()
    if not phrase:
        return _err("Name a factor. Known keys: " + ", ".join(sorted(catalog.factor_keys())))
    defs = catalog.factor_defs()
    key = _match_factor(phrase, defs)
    if key is None:
        labels = ", ".join(f"{item['key']} ({item['label']})" for item in defs)
        return _err(f"No single factor matched {phrase!r}. Known factors: {labels}.", [catalog.projects_file])
    chosen = next(item for item in defs if item["key"] == key)
    values = []
    examples = []
    simulated = False
    sources = [catalog.projects_file]
    if chosen.get("source_file"):
        sources.append(chosen["source_file"])
    for project in catalog.projects:
        for factor in (project.get("risk") or {}).get("factors") or []:
            if factor.get("key") != key:
                continue
            try:
                normalized = float(factor.get("normalized") or 0)
            except (TypeError, ValueError):
                normalized = 0.0
            values.append(normalized)
            if factor.get("source_is_simulated"):
                simulated = True
            if factor.get("source_file") and factor["source_file"] not in sources:
                sources.append(factor["source_file"])
            examples.append(
                {
                    "project_id": project.get("project_id"),
                    "project_name": project.get("project_name"),
                    "raw_value": factor.get("raw_value"),
                    "normalized": normalized,
                    "explanation": factor.get("explanation"),
                    "source_is_simulated": bool(factor.get("source_is_simulated")),
                }
            )
    examples.sort(key=lambda item: item["normalized"], reverse=True)
    methodology = None
    if (catalog.root / "output" / "methodology.md").is_file():
        methodology = "output/methodology.md"
        sources.append(methodology)
    mean = sum(values) / len(values) if values else None
    return _ok(
        {
            "key": key,
            "label": chosen.get("label"),
            "weight": chosen.get("weight"),
            "source_file": chosen.get("source_file"),
            "source_is_simulated": simulated or bool(chosen.get("source_is_simulated")),
            "project_count": len(values),
            "normalized_min": min(values) if values else None,
            "normalized_max": max(values) if values else None,
            "normalized_mean": round(mean, 4) if mean is not None else None,
            "formula": "score = 100 * sum(weight * normalized), weights scaled to sum to 1, higher normalized means more risk",
            "highest_examples": examples[:3],
            "methodology_file": methodology,
            "projects_file": catalog.projects_file,
            "data_origin": catalog.origin,
        },
        sources,
    )


def _match_factor(phrase: str, defs: list[dict]) -> str | None:
    import re

    norm = re.sub(r"[^a-z0-9]+", " ", phrase.lower()).strip()
    key_form = norm.replace(" ", "_")
    for item in defs:
        if key_form == item["key"] or norm == str(item["label"]).lower():
            return item["key"]
    hits = []
    for item in defs:
        label = str(item["label"]).lower()
        key_sp = item["key"].replace("_", " ")
        if norm and (norm in label or norm in key_sp or label in norm or key_sp in norm):
            hits.append(item["key"])
    if len(hits) == 1:
        return hits[0]
    tokens = set(norm.split())
    # "energy use" in the demo question maps to energy_use or energy_intensity.
    if "energy" in tokens:
        energy = [
            item["key"]
            for item in defs
            if "energy" in item["key"] or "energy" in str(item["label"]).lower()
        ]
        if len(energy) == 1:
            return energy[0]
    if "system" in tokens:
        systems = [item["key"] for item in defs if str(item["key"]).startswith("system")]
        if len(systems) == 1:
            return systems[0]
    return None


def get_building_program(catalog: Catalog, args: dict) -> dict:
    query = str(args.get("project") or "").strip()
    hits = find_projects(catalog.projects, query) if query else []
    if len(hits) != 1:
        if not hits:
            return _err("Name one project to look up a building program.", [catalog.projects_file])
        ids = ", ".join(str(hit.get("project_id")) for hit in hits[:6])
        return _err(f"More than one project matched. Ask again with a project id. Matches: {ids}.", [catalog.projects_file])
    project = hits[0]
    project_id = str(project.get("project_id"))
    sources = [catalog.projects_file]
    if catalog.architecture_doc is None:
        return _ok(
            {
                "available": False,
                "project_id": project_id,
                "project_name": project.get("project_name"),
                "needs_building_program": bool(project.get("needs_building_program")),
                "message": (
                    "No architecture index is on this machine (output/architecture/index.json). "
                    "No program or plan set is invented."
                ),
            },
            sources,
        )
    sources.append(catalog.architecture_file or "output/architecture/index.json")
    entry = None
    for item in catalog.architecture_doc.get("projects") or []:
        if str(item.get("project_id")) == project_id:
            entry = item
            break
    if entry is None:
        return _ok(
            {
                "available": False,
                "project_id": project_id,
                "project_name": project.get("project_name"),
                "needs_building_program": bool(project.get("needs_building_program")),
                "message": (
                    f"{project.get('project_name')} is not in the architecture index. "
                    "No plan set is invented for it."
                ),
            },
            sources,
        )
    program = None
    program_path = entry.get("program_path")
    if isinstance(program_path, str):
        path = resolve_data_file(catalog.root, program_path)
        if path is not None:
            import json

            program = json.loads(path.read_text(encoding="utf-8"))
            sources.append(program_path)
    sheets = []
    for sheet in entry.get("sheets") or []:
        svg_path = sheet.get("svg_path")
        present = isinstance(svg_path, str) and resolve_data_file(catalog.root, svg_path) is not None
        sheets.append({**sheet, "file_present": present})
        if present and svg_path not in sources:
            sources.append(svg_path)
    for source in entry.get("sources") or []:
        if source not in sources:
            sources.append(source)
    return _ok(
        {
            "available": True,
            "project_id": project_id,
            "project_name": entry.get("project_name") or project.get("project_name"),
            "school_name": entry.get("school_name"),
            "design_enrollment": entry.get("design_enrollment"),
            "grades": entry.get("grades"),
            "gross_sf": entry.get("gross_sf"),
            "program_path": program_path,
            "program": program,
            "sheets": sheets,
            "planset_pdf_path": entry.get("planset_pdf_path"),
            "assumptions": entry.get("assumptions") or [],
            "entry_sources": entry.get("sources") or [],
        },
        sources,
    )


_NET_KEYS = ("net_city_cost_usd", "net_cost_usd", "city_net_cost_usd", "net_city_cost")
_DELAY_KEYS = ("cost_of_delay_usd_per_year", "delay_cost_per_year_usd", "annual_cost_of_delay_usd")
_REIMB_KEYS = ("msba_reimbursement_usd", "reimbursement_usd")
_GROSS_KEYS = ("gross_project_cost_usd", "gross_cost_usd", "total_project_cost_usd")


def _pick(record: dict, keys: tuple[str, ...]) -> tuple[str | None, int | None]:
    for key in keys:
        if key in record and record[key] is not None:
            return key, as_int_usd(record[key])
    return None, None


def _cost_records(document: dict | None) -> list[dict]:
    if not document:
        return []
    projects = document.get("projects")
    if isinstance(projects, list):
        return [item for item in projects if isinstance(item, dict)]
    if isinstance(projects, dict):
        rows = []
        for key, value in projects.items():
            if isinstance(value, dict):
                row = dict(value)
                row.setdefault("project_id", key)
                rows.append(row)
        return rows
    return []


def _enrichment_records(document: dict | None) -> list[dict]:
    if not document:
        return []
    projects = document.get("projects")
    if isinstance(projects, list):
        return [item for item in projects if isinstance(item, dict)]
    return []


def get_external_context(catalog: Catalog, args: dict) -> dict:
    query = str(args.get("project") or "").strip()
    if catalog.enrichment_doc is None and catalog.cost_doc is None:
        return _ok(
            {
                "available": False,
                "message": (
                    "External context and the net-cost file are not on this machine "
                    "(output/enrichment/ and output/cost_model.json). "
                    "Net city cost is not invented."
                ),
            },
            [catalog.projects_file],
        )
    sources = [catalog.projects_file]
    if catalog.enrichment_file:
        sources.append(catalog.enrichment_file)
    if catalog.cost_file:
        sources.append(catalog.cost_file)
    if not query:
        return _ok(
            {
                "available": True,
                "enrichment_file": catalog.enrichment_file,
                "cost_file": catalog.cost_file,
                "enrichment_project_ids": [item.get("project_id") for item in _enrichment_records(catalog.enrichment_doc)],
                "cost_project_ids": [item.get("project_id") for item in _cost_records(catalog.cost_doc)],
                "message": "Name a project to see its external notes and net city cost.",
            },
            sources,
        )
    hits = find_projects(catalog.projects, query)
    if len(hits) != 1:
        return _err("Name one project.", sources)
    project_id = str(hits[0].get("project_id"))
    enrichment = next(
        (item for item in _enrichment_records(catalog.enrichment_doc) if str(item.get("project_id")) == project_id),
        None,
    )
    cost = next((item for item in _cost_records(catalog.cost_doc) if str(item.get("project_id")) == project_id), None)
    recognized = None
    if cost is not None:
        net_key, net_value = _pick(cost, _NET_KEYS)
        delay_key, delay_value = _pick(cost, _DELAY_KEYS)
        breakdown = None
        raw_delay = cost.get("cost_of_delay_usd")
        if isinstance(raw_delay, dict):
            breakdown = {}
            for key, value in raw_delay.items():
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                breakdown[str(key)] = as_int_usd(value)
            if delay_value is None and breakdown.get("1yr") is not None:
                delay_key = "cost_of_delay_usd.1yr"
                delay_value = breakdown["1yr"]
        elif isinstance(raw_delay, (int, float)) and not isinstance(raw_delay, bool) and delay_value is None:
            delay_key = "cost_of_delay_usd"
            delay_value = as_int_usd(raw_delay)
        reimb_key, reimb_value = _pick(cost, _REIMB_KEYS)
        gross_key, gross_value = _pick(cost, _GROSS_KEYS)
        for source in cost.get("sources") or []:
            if source not in sources:
                sources.append(source)
        recognized = {
            "net_field": net_key,
            "net_city_cost_usd": net_value,
            "delay_field": delay_key,
            "cost_of_delay_usd_per_year": delay_value,
            "cost_of_delay_breakdown": breakdown,
            "reimbursement_field": reimb_key,
            "msba_reimbursement_usd": reimb_value,
            "msba_reimbursement_rate": cost.get("msba_reimbursement_rate"),
            "gross_field": gross_key,
            "gross_project_cost_usd": gross_value,
            "reimbursement_is_simulated": bool(cost.get("reimbursement_is_simulated")),
            "assumptions": cost.get("assumptions") or [],
        }
    if enrichment is not None:
        for source in enrichment.get("sources") or []:
            if isinstance(source, str) and source not in sources:
                sources.append(source)
            elif isinstance(source, dict) and source.get("path") and source["path"] not in sources:
                sources.append(source["path"])
    return _ok(
        {
            "available": enrichment is not None or cost is not None,
            "project_id": project_id,
            "project_name": hits[0].get("project_name"),
            "data_origin": catalog.origin,
            "enrichment": enrichment,
            "cost": recognized,
            "cost_record_present": cost is not None,
            "message": None
            if enrichment is not None or cost is not None
            else (
                f"{hits[0].get('project_name')} has no row in the enrichment or net-cost files. "
                "Nothing is invented for it."
            ),
        },
        sources,
    )


def _draft_family_summaries(catalog: Catalog, args: dict) -> dict:
    from agent.family import write_family_summaries

    langs = args.get("langs")
    if isinstance(langs, str):
        langs = [part.strip() for part in langs.split(",") if part.strip()]
    return write_family_summaries(
        catalog,
        project=args.get("project") or args.get("school"),
        top=args.get("top"),
        langs=langs,
    )


def _draft_allocation_memo(catalog: Catalog, args: dict) -> dict:
    from agent.memo import write_memo

    return write_memo(catalog, str(args.get("scenario") or "approved"))


def dispatch(name: str, args: dict, catalog: Catalog) -> dict:
    if not isinstance(args, dict):
        return _err("Tool arguments must be a JSON object.")
    handlers = {
        "list_projects": list_projects,
        "get_project": get_project,
        "compare_projects": compare_projects,
        "reweight_allocation": reweight_allocation,
        "explain_factor": explain_factor,
        "get_building_program": get_building_program,
        "get_external_context": get_external_context,
        "query_schools_sql": query_schools,
        "describe_schools_schema": describe_schools_schema,
        "draft_committee_memo": draft_committee_memo,
        "draft_family_reply": draft_family_reply,
        "draft_family_summaries": _draft_family_summaries,
        "draft_allocation_memo": _draft_allocation_memo,
    }
    handler = handlers.get(name)
    if handler is None:
        return _err(f"Unknown tool {name}.")
    try:
        return handler(catalog, args)
    except Exception as exc:  # tool bugs should not take down the request
        return _err(f"{name} failed: {exc.__class__.__name__}: {exc}")


def tool_schemas() -> list[dict]:
    def function(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
        schema = {
            "type": "object",
            "properties": properties,
            "additionalProperties": False,
        }
        if required:
            schema["required"] = required
        return {
            "type": "function",
            "function": {"name": name, "description": description, "parameters": schema},
        }

    return [
        function(
            "list_projects",
            "List or rank capital projects from the Relance catalog. Highest published risk first. "
            "Use this for 'which projects are riskiest' and filtered lists. Returns costs, scores, "
            "funding status, and the top risk factors with source files.",
            {
                "limit": {"type": "integer", "description": "How many projects to return. Use 5 when asked for five."},
                "neighborhood": {"type": "string"},
                "project_type": {
                    "type": "string",
                    "enum": ["new_construction", "major_renovation", "systems_repair", "other"],
                },
                "tier": {"type": "string", "enum": ["critical", "high", "medium", "low"]},
                "funded": {
                    "type": "boolean",
                    "description": "True for the funded list, false for deferred projects.",
                },
                "min_score": {"type": "number"},
                "query": {"type": "string", "description": "Substring matched against name, school, id, or neighborhood."},
            },
        ),
        function(
            "get_project",
            "Get one project: cost, published risk factors, funding status, and the project brief when the file exists.",
            {"project": {"type": "string", "description": "Project id, project name, or school name."}},
            ["project"],
        ),
        function(
            "compare_projects",
            "Compare two or more projects on cost, risk score, tier, funding status, and top factors.",
            {"projects": {"type": "array", "items": {"type": "string"}, "minItems": 2}},
            ["projects"],
        ),
        function(
            "reweight_allocation",
            "Recompute risk scores and the budget allocation for a new weighting. "
            "Does not edit output files. Use multiply {\"energy_use\": 2} when staff weight a factor twice as much. "
            "Weights are scaled to sum to 1. Score = 100 * sum(weight * normalized).",
            {
                "weights": {
                    "type": "object",
                    "description": "Absolute weights by factor key. They are rescaled to sum to 1.",
                    "additionalProperties": {"type": "number"},
                },
                "multiply": {
                    "type": "object",
                    "description": "Multiply the published weight of each named factor, then rescale.",
                    "additionalProperties": {"type": "number"},
                },
            },
        ),
        function(
            "explain_factor",
            "Explain one risk factor: weight, source file, whether it is simulated, and how it is distributed.",
            {"factor": {"type": "string", "description": "Factor key or label, such as energy_use or energy use."}},
            ["factor"],
        ),
        function(
            "get_building_program",
            "Building program and plan-set summary from the architecture index. Says when the index or the project is absent.",
            {"project": {"type": "string"}},
            ["project"],
        ),
        function(
            "get_external_context",
            "External notes and net city cost when output/enrichment and output/cost_model.json exist. "
            "Returns a clear absence message otherwise. Does not invent reimbursement.",
            {"project": {"type": "string"}},
        ),
        function(
            "describe_schools_schema",
            "List tables and columns in schools.sqlite. Call this before query_schools_sql. Personal columns are flagged.",
            {},
        ),
        function(
            "query_schools_sql",
            "Run one read-only SELECT against schools.sqlite for questions the output files do not cover. "
            "No student-level data. Personal columns are dropped. Prefer the project tools when the answer is in the catalog.",
            {
                "sql": {"type": "string"},
                "limit": {"type": "integer"},
            },
            ["sql"],
        ),
        function(
            "draft_committee_memo",
            "Draft a School Committee memo on the top N projects. Saves a local file and returns the text. "
            "The header is required. Nothing is sent.",
            {"n": {"type": "integer", "description": "How many top projects. Default 3."}},
        ),
        function(
            "draft_family_reply",
            "Draft one paragraph to a family asking why their school is not funded this cycle. "
            "Uses the allocation status, including when the school is actually funded. Saves a local file. Nothing is sent.",
            {"school": {"type": "string", "description": "School name, project name, or the family's question text."}},
            ["school"],
        ),
        function(
            "draft_family_summaries",
            "Write an 8th-grade family summary for one project or the top N projects. "
            "English is always saved. When a live model is configured, also draft the requested home languages. "
            "Files stay local and need Office of Language and Communication Access review. Nothing is sent.",
            {
                "project": {"type": "string", "description": "Project id such as CPS25087."},
                "top": {"type": "integer", "description": "If set, write the N highest-risk projects instead of one id."},
                "langs": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Language codes besides English: es, ht, kea, vi, zh, pt.",
                },
            },
        ),
        function(
            "draft_allocation_memo",
            "Draft a one-page School Committee memo for the published allocation, with blank Prepared by, "
            "Reviewed by, and Approved by lines. Saves markdown and PDF locally. Nothing is sent.",
            {"scenario": {"type": "string", "description": "Use approved."}},
        ),
    ]
