"""One-page School Committee memo for the published allocation.

The file is a draft. It leaves Prepared by, Reviewed by, and Approved by blank.
Nothing is sent.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone

from agent.audit import append_audit
from agent.catalog import Catalog, load_catalog
from agent.config import REPO_ROOT
from agent.grounding import fmt_usd
from agent.pdftext import text_to_pdf
from agent.scoring import allocate, weights_for_scoring

DRAFT_HEADER = "DRAFT, prepared by Relance, requires staff review and sign-off"


def _ranked(catalog: Catalog) -> list[dict]:
    return sorted(
        catalog.projects,
        key=lambda project: (
            (project.get("risk") or {}).get("rank")
            if isinstance((project.get("risk") or {}).get("rank"), int)
            else 10**9,
            str(project.get("project_id") or ""),
        ),
    )


def _allocation(catalog: Catalog) -> tuple[dict, str]:
    if catalog.allocation_doc is not None:
        return catalog.allocation_doc, catalog.allocation_file or "output/allocation.json"
    document = allocate(catalog.projects, weights_for_scoring(catalog.weights), catalog.budget)
    return document, catalog.projects_file


def memo_markdown(catalog: Catalog, scenario: str) -> tuple[str, list[str]]:
    if scenario != "approved":
        raise ValueError("Only scenario 'approved' is available. It uses the published allocation file.")
    document, allocation_source = _allocation(catalog)
    cite = catalog.projects_file
    sources = [cite]
    if allocation_source not in sources:
        sources.append(allocation_source)
    funded = document.get("funded") or []
    deferred = document.get("deferred") or []
    by_id = catalog.by_id
    today = datetime.now(timezone.utc).strftime("%d %B %Y").lstrip("0")
    lines = [
        DRAFT_HEADER,
        "",
        "To: Boston School Committee",
        "From: Capital planning staff (Relance draft; not sent)",
        f"Date: {today}",
        "Subject: Approved capital allocation and highest-risk projects",
        "Scenario: approved",
        "",
        (
            f"This draft describes the allocation as published. "
            f"The budget in the project file is {fmt_usd(catalog.budget)} [{cite}]. "
            f"It funds {len(funded)} projects and defers {len(deferred)}. "
            f"Unallocated balance {fmt_usd(document.get('unallocated_usd') or 0)}. "
            f"Cut line rank {document.get('cut_line_rank')} [{allocation_source}]."
        ),
        "",
        "Highest published risk",
    ]
    for project in _ranked(catalog)[:5]:
        risk = project.get("risk") or {}
        project_id = str(project.get("project_id"))
        amount = next((row.get("amount_usd") for row in funded if row.get("project_id") == project_id), None)
        state = "funded" if amount is not None else "deferred"
        amount_text = f" at {fmt_usd(amount)}" if amount is not None else ""
        factors = list(risk.get("factors") or [])
        factors.sort(key=lambda factor: float(factor.get("contribution") or 0), reverse=True)
        why = ""
        if factors:
            top = factors[0]
            why = " " + (top.get("explanation") or "").strip()
            if top.get("source_is_simulated"):
                why += " This factor is simulated, not an inspection."
            source = top.get("source_file")
            if source:
                why += f" [{source}]"
                if source not in sources:
                    sources.append(source)
        lines.append(
            f"- {project.get('project_name')} ({project_id}), score {float(risk.get('score') or 0):.1f}, "
            f"rank {risk.get('rank')}, {state}{amount_text} [{allocation_source}].{why}"
        )
    lines.extend(
        [
            "",
            "Data caveats",
            (
                "Scores are a weighted model for staff discussion. They are not a building inspection "
                f"and they do not replace the project files [{cite}]."
            ),
            (
                "Where a sentence says simulated, the figure comes from a SIMULATED_ file. "
                "Do not describe it as a recorded condition."
            ),
            "Read each project's data_flags in the project file before this draft is used in public.",
            "This draft does not change the allocation file. It has not been sent.",
            "",
            "Sign-off",
            "Prepared by: ______________________________  Date: ______________",
            "Reviewed by: ______________________________  Date: ______________",
            "Approved by: ______________________________  Date: ______________",
            "",
            "Sources:",
        ]
    )
    for source in sources:
        lines.append(f"- {source}")
    return "\n".join(lines).rstrip() + "\n", sources


def write_memo(catalog: Catalog, scenario: str = "approved", *, audit: bool = True) -> dict:
    text, sources = memo_markdown(catalog, scenario)
    directory = catalog.root / "agent" / "drafts"
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    markdown_path = directory / f"memo_{stamp}.md"
    pdf_path = directory / f"memo_{stamp}.pdf"
    suffix = datetime.now(timezone.utc).strftime("%H%M%S")
    if markdown_path.exists() or pdf_path.exists():
        markdown_path = directory / f"memo_{stamp}_{suffix}.md"
        pdf_path = directory / f"memo_{stamp}_{suffix}.pdf"
    markdown_path.write_text(text, encoding="utf-8")
    pdf_path.write_bytes(text_to_pdf(text))
    md_rel = markdown_path.relative_to(catalog.root).as_posix()
    pdf_rel = pdf_path.relative_to(catalog.root).as_posix()
    if audit:
        try:
            append_audit(
                catalog.root,
                {
                    "question": f"school committee memo scenario {scenario}",
                    "mode": "offline",
                    "model": None,
                    "data_origin": catalog.origin,
                    "tools": [
                        {
                            "name": "draft_allocation_memo",
                            "arguments": {"scenario": scenario},
                            "sources": sources,
                            "ok": True,
                        }
                    ],
                    "sources": sources,
                    "answer": text,
                    "draft_path": md_rel,
                },
            )
        except Exception:
            pass
    return {
        "ok": True,
        "data": {
            "scenario": scenario,
            "markdown_path": md_rel,
            "pdf_path": pdf_rel,
            "markdown": text,
            "header": DRAFT_HEADER,
        },
        "sources": sources,
        "notes": ["Saved locally. Not sent."],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent.memo")
    parser.add_argument("--scenario", required=True, help="Use 'approved' for the published allocation.")
    args = parser.parse_args(argv)
    try:
        catalog = load_catalog(REPO_ROOT)
        result = write_memo(catalog, args.scenario)
    except ValueError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    data = result["data"]
    print(data["markdown_path"])
    print(data["pdf_path"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
