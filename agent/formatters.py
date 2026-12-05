"""Turn tool payloads into staff-readable answers. Figures come only from the payload."""

from __future__ import annotations

from agent.grounding import fmt_usd


def _cite(path: str | None) -> str:
    return f" [{path}]" if path else ""


def _cost_sentence(row: dict, cite: str) -> str:
    total = int(row.get("total_usd") or 0)
    capital = int(row.get("capital_plan_usd") or 0)
    if row.get("total_is_illustrative") and capital and capital != total:
        return (
            f"Illustrative planning total {fmt_usd(total)} and published capital-plan amount "
            f"{fmt_usd(capital)}{_cite(cite)}."
        )
    if capital and capital != total:
        return f"Total cost {fmt_usd(total)}; capital-plan amount {fmt_usd(capital)}{_cite(cite)}."
    return f"Total cost {fmt_usd(total)}{_cite(cite)}."


def _score(value) -> str:
    try:
        return f"{float(value):.1f}"
    except (TypeError, ValueError):
        return "unavailable"


def _factors_block(factors: list[dict]) -> list[str]:
    lines = []
    for factor in factors or []:
        simulated = " Simulated source, not an inspection." if factor.get("source_is_simulated") else ""
        explanation = factor.get("explanation") or factor.get("label") or factor.get("key")
        source = factor.get("source_file")
        lines.append(f"- {factor.get('label')}: {explanation}{simulated}{_cite(source)}.")
    return lines


def _funding_line(row: dict, alloc: str | None) -> str:
    status = row.get("funding_status")
    where = _cite(alloc)
    if status == "funded":
        amount = row.get("funding_amount_usd")
        amount_text = f" at {fmt_usd(amount)}" if amount is not None else ""
        return f"Funded this cycle{amount_text}{where}."
    if status == "deferred":
        reason = row.get("funding_reason") or "Deferred this cycle."
        return f"Deferred this cycle{where}. {reason}"
    return "The allocation list does not include this project."


def format_list(result: dict) -> str:
    if not result.get("ok"):
        return result.get("error") or "The project list could not be read."
    data = result["data"]
    cite = data.get("projects_file")
    alloc = data.get("allocation_file")
    lines = [f"Highest published risk first. {data.get('count')} projects shown{_cite(cite)}."]
    if data.get("allocation_computed"):
        lines.append("Funded or deferred status was computed with the contract formula because no allocation file is present.")
    if not data.get("projects"):
        lines.append("No project matched these filters.")
        return "\n".join(lines)
    for row in data["projects"]:
        lines.append("")
        lines.append(f"**{row.get('rank')}. {row.get('project_name')}** ({row.get('project_id')})")
        place = ", ".join(part for part in [row.get("school_name"), row.get("neighborhood")] if part)
        if place:
            lines.append(place)
        lines.append(
            f"Risk score {_score(row.get('score'))}, tier {row.get('tier')}{_cite(cite)}. "
            + _cost_sentence(row, cite)
        )
        lines.append(_funding_line(row, alloc))
        lines.append("Why this score:")
        lines.extend(_factors_block(row.get("top_factors") or []))
    return "\n".join(lines).rstrip()


def format_project(result: dict) -> str:
    if not result.get("ok"):
        return result.get("error") or "The project could not be read."
    data = result["data"]
    projects = data.get("projects") or []
    if len(projects) != 1:
        lines = ["More than one project matched. Ask again with a project id."]
        for row in projects:
            lines.append(
                f"- {row.get('project_name')} ({row.get('project_id')}), score {_score(row.get('score'))}."
            )
        if not projects:
            return result.get("error") or "No project matched."
        return "\n".join(lines)
    row = projects[0]
    cite = data.get("projects_file")
    alloc = data.get("allocation_file")
    lines = [
        f"**{row.get('project_name')}** ({row.get('project_id')})",
        ", ".join(part for part in [row.get("school_name"), row.get("neighborhood"), row.get("project_type")] if part),
        f"Risk score {_score(row.get('score'))}, rank {row.get('rank')}, tier {row.get('tier')}{_cite(cite)}.",
        _cost_sentence(row, cite),
        _funding_line(row, alloc),
        "Risk factors:",
    ]
    lines.extend(_factors_block(row.get("top_factors") or []))
    basis = row.get("basis")
    if basis:
        lines.append(f"Cost basis: {basis}")
    excerpt = row.get("brief_excerpt")
    if excerpt:
        lines.append("")
        lines.append("Project brief:")
        lines.append(excerpt.strip())
    return "\n".join(line for line in lines if line is not None).rstrip()


def format_compare(result: dict) -> str:
    if not result.get("ok"):
        return result.get("error") or "Those projects could not be compared."
    data = result["data"]
    cite = data.get("projects_file")
    alloc = data.get("allocation_file")
    lines = [f"Comparison from the catalog{_cite(cite)}."]
    if data.get("unmatched"):
        lines.append("Unmatched names: " + ", ".join(data["unmatched"]) + ".")
    for row in data.get("projects") or []:
        lines.append("")
        lines.append(f"**{row.get('project_name')}** ({row.get('project_id')})")
        lines.append(
            f"Score {_score(row.get('score'))}, rank {row.get('rank')}, tier {row.get('tier')}. "
            + _cost_sentence(row, cite)
        )
        lines.append(_funding_line(row, alloc))
        lines.append("Top factors:")
        lines.extend(_factors_block(row.get("top_factors") or []))
    return "\n".join(lines).rstrip()


def _names(rows: list[dict]) -> str:
    if not rows:
        return "none"
    return "; ".join(
        f"{row.get('project_name')} ({row.get('project_id')}, {fmt_usd(row.get('total_usd') or 0)})"
        for row in rows
    )


def format_reweight(result: dict) -> str:
    if not result.get("ok"):
        return result.get("error") or "The weighting could not be recomputed."
    data = result["data"]
    cite = data.get("projects_file")
    lines = [
        "What-if on weights and the allocation. This sensitivity leaves the published files as they are.",
        "Scores are 100 times the weighted sum of normalized factors. Whole projects are funded in that order until the budget is used.",
        "",
        "Baseline weights: " + _weights(data.get("baseline_weights") or {}) + ".",
        "Scenario weights: " + _weights(data.get("scenario_weights") or {}) + ".",
        "",
        f"Baseline funded{_cite(cite)}: {_names(data.get('baseline_funded') or [])}.",
        f"Scenario funded: {_names(data.get('scenario_funded') or [])}.",
        "",
    ]
    if data.get("entered"):
        lines.append("Joins the funded list: " + _names(data["entered"]) + ".")
    else:
        lines.append("No project joins the funded list.")
    if data.get("left"):
        lines.append("Leaves the funded list: " + _names(data["left"]) + ".")
    else:
        lines.append("No project leaves the funded list.")
    lines.append(
        f"Unallocated in the scenario {fmt_usd(data.get('unallocated_scenario_usd') or 0)}. "
        f"Cut line rank {data.get('cut_line_rank_scenario')} "
        "(rank of the last project that still receives funding)."
    )
    if data.get("official_allocation_file"):
        lines.append(
            f"The adopted allocation remains {data['official_allocation_file']}. "
            "This answer does not edit it."
        )
    lines.append("")
    lines.append("Funding changes and the largest rank moves:")
    notable = []
    for row in data.get("rows") or []:
        funding_changed = row.get("baseline_funded") != row.get("scenario_funded")
        try:
            rank_delta = abs(int(row.get("baseline_rank") or 0) - int(row.get("scenario_rank") or 0))
        except (TypeError, ValueError):
            rank_delta = 0
        if funding_changed or rank_delta >= 3:
            notable.append((0 if funding_changed else 1, -rank_delta, row))
    notable.sort(key=lambda item: (item[0], item[1]))
    if not notable:
        lines.append("Ranks and the funded set stay the same under this weighting.")
    for _, _, row in notable[:12]:
        lines.append(
            f"- {row.get('project_name')} ({row.get('project_id')}): "
            f"rank {row.get('baseline_rank')} to {row.get('scenario_rank')}, "
            f"score {_score(row.get('baseline_score'))} to {_score(row.get('scenario_score'))}, "
            f"cost {fmt_usd(row.get('total_usd') or 0)}{_cite(cite)}."
        )
    return "\n".join(lines).rstrip()


def _weights(weights: dict) -> str:
    parts = [f"{key} {float(value):.3f}" for key, value in weights.items()]
    return ", ".join(parts) if parts else "none"


def format_factor(result: dict) -> str:
    if not result.get("ok"):
        return result.get("error") or "That factor is not in the catalog."
    data = result["data"]
    simulated = "Yes. It is simulated data, not an inspection." if data.get("source_is_simulated") else "No. The source is not marked simulated."
    lines = [
        f"**{data.get('label')}** (`{data.get('key')}`).",
        f"Published weight {data.get('weight')}{_cite(data.get('projects_file'))}.",
        f"Source file: {data.get('source_file') or 'not recorded'}.",
        f"Simulated source: {simulated}",
        data.get("formula") or "",
    ]
    if data.get("project_count"):
        lines.append(
            f"Across {data['project_count']} projects, normalized values run from "
            f"{data.get('normalized_min')} to {data.get('normalized_max')} "
            f"(mean {data.get('normalized_mean')}). Higher means more risk."
        )
    if data.get("data_origin") == "fixture":
        lines.append("These normalized values are fixture indexes for the test catalog, not live measurements.")
    if data.get("methodology_file"):
        lines.append(f"Methodology write-up: {data['methodology_file']}.")
    lines.append("Highest examples:")
    for example in data.get("highest_examples") or []:
        lines.append(
            f"- {example.get('project_name')} ({example.get('project_id')}): "
            f"{example.get('explanation')}"
        )
    return "\n".join(lines).rstrip()


def format_program(result: dict) -> str:
    if not result.get("ok"):
        return result.get("error") or "The building program could not be read."
    data = result["data"]
    if not data.get("available"):
        return data.get("message") or "No building program is available."
    program = data.get("program") or {}
    lines = [
        f"Building program for {data.get('project_name')} ({data.get('project_id')}).",
        f"Design enrollment {data.get('design_enrollment')}, grades {data.get('grades')}, "
        f"gross square feet {data.get('gross_sf')}.",
    ]
    if program:
        lines.append(
            f"Program total NSF {program.get('total_nsf')}, grossing factor {program.get('grossing_factor')}, "
            f"gross SF {program.get('gross_sf')}. Standard: {program.get('standard')}."
        )
        lines.append("Spaces:")
        for space in (program.get("spaces") or [])[:12]:
            lines.append(
                f"- {space.get('name')} ({space.get('category')}): count {space.get('count')}, "
                f"NSF each {space.get('nsf_each')}, NSF total {space.get('nsf_total')}."
            )
    if data.get("assumptions"):
        lines.append("Assumptions:")
        for item in data["assumptions"]:
            lines.append(f"- {item}")
    if data.get("sheets"):
        lines.append("Sheets:")
        for sheet in data["sheets"]:
            present = "file is on disk" if sheet.get("file_present") else "path is listed; file is not on disk"
            lines.append(f"- {sheet.get('sheet_number')} {sheet.get('title')} ({present}) {sheet.get('svg_path') or ''}".rstrip())
    return "\n".join(lines).rstrip()


def format_external(result: dict) -> str:
    if not result.get("ok"):
        return result.get("error") or "External context could not be read."
    data = result["data"]
    if not data.get("available"):
        return data.get("message") or "External context is not available."
    if data.get("message") and data.get("cost") is None and data.get("enrichment") is None:
        return data["message"]
    lines = [f"External context for {data.get('project_name')} ({data.get('project_id')})."]
    enrichment = data.get("enrichment") or {}
    if enrichment.get("summary"):
        lines.append(str(enrichment["summary"]))
    cost = data.get("cost")
    if cost:
        if cost.get("net_city_cost_usd") is not None:
            lines.append(f"Net city cost {fmt_usd(cost['net_city_cost_usd'])}.")
        if cost.get("gross_project_cost_usd") is not None:
            lines.append(f"Gross project cost {fmt_usd(cost['gross_project_cost_usd'])}.")
        if cost.get("msba_reimbursement_usd") is not None:
            rate = cost.get("msba_reimbursement_rate")
            rate_text = f" at rate {rate}" if rate is not None else ""
            lines.append(f"MSBA reimbursement {fmt_usd(cost['msba_reimbursement_usd'])}{rate_text}.")
        breakdown = cost.get("cost_of_delay_breakdown") or {}
        if breakdown:
            parts = [f"{label} {fmt_usd(amount)}" for label, amount in breakdown.items()]
            lines.append("Cost of delay: " + ", ".join(parts) + ".")
        elif cost.get("cost_of_delay_usd_per_year") is not None:
            lines.append(f"Cost of delay {fmt_usd(cost['cost_of_delay_usd_per_year'])} per year.")
        if cost.get("reimbursement_is_simulated"):
            lines.append("The reimbursement rate is a simulated assumption, not an MSBA vote for this project.")
        for assumption in cost.get("assumptions") or []:
            lines.append(f"Assumption: {assumption}")
    elif data.get("message"):
        lines.append(data["message"])
    if not enrichment and not cost:
        lines.append(data.get("message") or "No external row was found for this project.")
    return "\n".join(lines).rstrip()


def format_sql(result: dict) -> str:
    if not result.get("ok"):
        return result.get("error") or "The query could not be run."
    data = result["data"]
    lines = [
        f"Read-only query on {data.get('database')} returned {data.get('row_count')} row(s)."
    ]
    if data.get("omitted_columns"):
        lines.append(
            "Columns withheld because they can identify a person: " + ", ".join(data["omitted_columns"]) + "."
        )
    columns = data.get("columns") or []
    if columns:
        lines.append("Columns: " + ", ".join(columns) + ".")
    for row in data.get("rows") or []:
        parts = [f"{key}={value}" for key, value in row.items()]
        lines.append("- " + "; ".join(parts))
    if data.get("truncated"):
        lines.append(f"Results stopped at the limit of {data.get('limit')} rows.")
    return "\n".join(lines).rstrip()


def format_schema(result: dict) -> str:
    if not result.get("ok"):
        return result.get("error") or "The database schema could not be read."
    data = result["data"]
    lines = [f"Tables in {data.get('database')}:"]
    for table in data.get("tables") or []:
        cols = ", ".join(column["name"] for column in table.get("columns") or [])
        lines.append(f"- {table.get('name')}: {cols}")
    return "\n".join(lines).rstrip()


def format_draft(result: dict) -> str:
    if not result.get("ok"):
        return result.get("error") or "The draft could not be written."
    markdown = (result.get("data") or {}).get("markdown")
    return markdown or "The draft tool returned no text."


def format_tool(name: str, result: dict) -> str:
    if name == "list_projects":
        return format_list(result)
    if name == "get_project":
        return format_project(result)
    if name == "compare_projects":
        return format_compare(result)
    if name == "reweight_allocation":
        return format_reweight(result)
    if name == "explain_factor":
        return format_factor(result)
    if name == "get_building_program":
        return format_program(result)
    if name == "get_external_context":
        return format_external(result)
    if name == "query_schools_sql":
        return format_sql(result)
    if name == "describe_schools_schema":
        return format_schema(result)
    if name in {"draft_committee_memo", "draft_family_reply"}:
        return format_draft(result)
    if not result.get("ok"):
        return result.get("error") or "The tool failed."
    return "The tool returned data. See the sources list."


def summarize_calls(calls: list[dict]) -> str:
    parts = []
    for call in calls:
        parts.append(format_tool(call.get("name") or "", call.get("result") or {}))
    return "\n\n".join(part for part in parts if part)
