"""HTTP service. Run from the repo root: python -m agent.server"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from agent.catalog import load_catalog
from agent.config import PACKAGE_DIR, REPO_ROOT, api_key, model_name, port
from agent.service import answer_question

_SUGGESTION_FALLBACK = [
    "Which 5 projects carry the most risk and why?",
    "What happens to the funded list if we weight energy use twice as much?",
    "Draft a memo to the School Committee on the top 3 projects",
    "Draft a one-paragraph answer to a family asking why their school is not funded this cycle",
    "Compare the two highest-risk projects",
]


class HistoryItem(BaseModel):
    role: str
    content: str


class ChatIn(BaseModel):
    question: str
    history: list[HistoryItem] = Field(default_factory=list)
    mode: str = "auto"


class FamilyIn(BaseModel):
    project: str | None = None
    top: int | None = None
    langs: list[str] | None = None


class MemoIn(BaseModel):
    scenario: str = "approved"


def suggestions_for(root: Path) -> list[str]:
    try:
        catalog = load_catalog(root)
    except Exception:
        return list(_SUGGESTION_FALLBACK)
    ranked = sorted(
        catalog.projects,
        key=lambda project: (project.get("risk") or {}).get("rank") or 10**6,
    )
    ideas = [
        "Which 5 projects carry the most risk and why?",
        "What happens to the funded list if we weight energy use twice as much?",
        "Draft a memo to the School Committee on the top 3 projects",
    ]
    from agent.scoring import allocate, weights_for_scoring

    document = catalog.allocation_doc
    if document is None and catalog.projects and catalog.weights:
        document = allocate(catalog.projects, weights_for_scoring(catalog.weights), catalog.budget)
    deferred_name = None
    if document is not None:
        by_id = catalog.by_id
        fallback_name = None
        for row in document.get("deferred") or []:
            project = by_id.get(str(row.get("project_id")))
            if not project or not project.get("school_name"):
                continue
            if fallback_name is None:
                fallback_name = project["school_name"]
            if project.get("building_id"):
                deferred_name = project["school_name"]
                break
        if deferred_name is None:
            deferred_name = fallback_name
    if deferred_name:
        ideas.append(
            "Draft a one-paragraph answer to a family asking why "
            f"{deferred_name} is not funded this cycle"
        )
    else:
        ideas.append(_SUGGESTION_FALLBACK[3])
    if len(ranked) >= 2:
        first = ranked[0].get("project_name")
        second = ranked[1].get("project_name")
        ideas.append(f"Compare {first} and {second}")
    else:
        ideas.append(_SUGGESTION_FALLBACK[4])
    return ideas[:5]


def create_app(root: Path | None = None) -> FastAPI:
    root = (root or REPO_ROOT).resolve()
    app = FastAPI(title="Relance agent", docs_url=None, redoc_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
    app.state.root = root

    @app.get("/")
    def index():
        return FileResponse(
            PACKAGE_DIR / "static" / "index.html",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/health")
    def health():
        catalog = load_catalog(root)
        live = api_key() is not None
        return {
            "ok": True,
            "service": "relance-agent",
            "mode": "live" if live else "offline",
            "model": model_name() if live else None,
            "default_model": "grok-4.7",
            "data_origin": catalog.origin,
            "project_count": len(catalog.projects),
            "budget_total_usd": catalog.budget,
            "projects_file": catalog.projects_file,
        }

    @app.get("/api/suggestions")
    def suggestions():
        return {"suggestions": suggestions_for(root)}

    @app.post("/api/chat")
    def chat(body: ChatIn):
        question = body.question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="question is required")
        if len(question) > 4000:
            raise HTTPException(status_code=400, detail="question is too long")
        if body.mode not in {"auto", "live", "offline"}:
            raise HTTPException(status_code=400, detail="mode must be auto, live, or offline")
        history = [{"role": item.role, "content": item.content} for item in body.history]
        result = answer_question(question, repo_root=root, history=history, mode=body.mode)
        return result.as_dict()

    def _family(body: FamilyIn):
        from agent.family import write_family_summaries

        catalog = load_catalog(root)
        try:
            result = write_family_summaries(
                catalog,
                project=body.project,
                top=body.top,
                langs=body.langs,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return result

    def _memo(body: MemoIn):
        from agent.memo import write_memo

        catalog = load_catalog(root)
        try:
            return write_memo(catalog, body.scenario)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/family")
    @app.post("/api/family")
    def family(body: FamilyIn):
        return _family(body)

    @app.post("/memo")
    @app.post("/api/memo")
    def memo(body: MemoIn):
        return _memo(body)

    return app


app = create_app()


def main() -> None:
    import uvicorn

    catalog = load_catalog(REPO_ROOT)
    live = api_key() is not None
    listen = port()
    print(f"Relance agent http://127.0.0.1:{listen}", flush=True)
    if live:
        print(f"mode: live (model {model_name()})", flush=True)
    else:
        print(
            "mode: offline (XAI_API_KEY is not set; add it to the environment or agent/.env)",
            flush=True,
        )
    print(f"data: {catalog.origin} ({catalog.projects_file})", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=listen, log_level="info")


if __name__ == "__main__":
    main()
