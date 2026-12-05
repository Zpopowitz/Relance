"""Load Relance outputs, falling back to agent/fixtures when they are absent."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from agent.config import PACKAGE_DIR, REPO_ROOT
from agent.scoring import as_int_usd

FIXTURE_DIR = PACKAGE_DIR / "fixtures"


class CatalogError(RuntimeError):
    pass


def read_json(path: Path) -> dict | list:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CatalogError(f"{path} is not valid JSON: {exc}") from exc


def resolve_data_file(root: Path, relative: str) -> Path | None:
    if not relative or relative.startswith(("/", "\\")) or ".." in Path(relative).parts:
        return None
    bases = []
    for base in (root, REPO_ROOT):
        resolved = base.resolve()
        if resolved not in bases:
            bases.append(resolved)
    for base in bases:
        candidate = (base / relative).resolve()
        if base != candidate and base not in candidate.parents:
            continue
        if candidate.is_file():
            return candidate
    return None


@dataclass
class Catalog:
    root: Path
    origin: str
    projects_file: str
    projects_doc: dict
    projects: list[dict]
    allocation_doc: dict | None = None
    allocation_file: str | None = None
    architecture_doc: dict | None = None
    architecture_file: str | None = None
    enrichment_doc: dict | None = None
    enrichment_file: str | None = None
    cost_doc: dict | None = None
    cost_file: str | None = None
    sqlite_path: Path | None = None
    sqlite_file: str | None = None
    by_id: dict[str, dict] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.by_id = {}
        for project in self.projects:
            project_id = str(project.get("project_id") or "")
            if project_id:
                self.by_id[project_id] = project

    @property
    def weights(self) -> dict[str, float]:
        raw = self.projects_doc.get("weights") or {}
        return {str(key): float(value) for key, value in raw.items()}

    @property
    def budget(self) -> int:
        return as_int_usd(self.projects_doc.get("budget_total_usd") or 605_000_000)

    def factor_defs(self) -> list[dict]:
        seen: dict[str, dict] = {}
        for key, weight in self.weights.items():
            seen[key] = {
                "key": key,
                "label": key.replace("_", " ").title(),
                "weight": float(weight),
                "source_file": None,
                "source_is_simulated": False,
            }
        for project in self.projects:
            for factor in (project.get("risk") or {}).get("factors") or []:
                key = str(factor.get("key") or "")
                if not key:
                    continue
                current = seen.setdefault(
                    key,
                    {
                        "key": key,
                        "label": key.replace("_", " ").title(),
                        "weight": None,
                        "source_file": None,
                        "source_is_simulated": False,
                    },
                )
                if factor.get("label"):
                    current["label"] = factor["label"]
                if factor.get("weight") is not None:
                    current["weight"] = float(factor["weight"])
                if factor.get("source_file"):
                    current["source_file"] = factor["source_file"]
                current["source_is_simulated"] = bool(factor.get("source_is_simulated")) or current["source_is_simulated"]
        return list(seen.values())

    def factor_keys(self) -> set[str]:
        return {item["key"] for item in self.factor_defs()}


def _maybe_json(path: Path, label: str) -> tuple[dict | None, str | None]:
    if not path.is_file():
        return None, None
    payload = read_json(path)
    if not isinstance(payload, dict):
        raise CatalogError(f"{label} must be a JSON object.")
    return payload, label


def _fixture_projects(root: Path) -> tuple[dict, str, Path]:
    local = root / "agent" / "fixtures" / "projects.json"
    packaged = FIXTURE_DIR / "projects.json"
    for path, label in ((local, "agent/fixtures/projects.json"), (packaged, "agent/fixtures/projects.json")):
        if path.is_file():
            payload = read_json(path)
            if not isinstance(payload, dict):
                raise CatalogError(f"{label} must be a JSON object.")
            return payload, label, path
    raise CatalogError(
        "No project catalog found. Expected output/projects.json or agent/fixtures/projects.json."
    )


def _first_present(candidates: list[tuple[Path, str]]) -> tuple[dict | None, str | None]:
    for path, label in candidates:
        if path.is_file():
            payload = read_json(path)
            if isinstance(payload, dict):
                return payload, label
    return None, None


def _load_enrichment(directory: Path, label_prefix: str) -> tuple[dict | None, str | None]:
    index = directory / "index.json"
    if index.is_file():
        payload = read_json(index)
        if isinstance(payload, dict):
            return payload, f"{label_prefix}/index.json"
    if not directory.is_dir():
        return None, None
    projects = []
    files = []
    for path in sorted(directory.glob("*.json")):
        if path.name == "index.json":
            continue
        payload = read_json(path)
        files.append(f"{label_prefix}/{path.name}")
        if isinstance(payload, dict):
            payload.setdefault("project_id", path.stem)
            projects.append(payload)
        elif isinstance(payload, list):
            projects.extend(item for item in payload if isinstance(item, dict))
    if not projects:
        return None, None
    return {"projects": projects, "files": files}, files[0] if files else f"{label_prefix}/"


def load_catalog(root: Path | None = None) -> Catalog:
    root = (root or REPO_ROOT).resolve()
    live = root / "output" / "projects.json"
    if live.is_file():
        projects_doc = read_json(live)
        if not isinstance(projects_doc, dict):
            raise CatalogError("output/projects.json must be a JSON object.")
        origin = "output"
        projects_file = "output/projects.json"
        allocation_doc, allocation_file = _maybe_json(root / "output" / "allocation.json", "output/allocation.json")
        architecture_doc, architecture_file = _maybe_json(
            root / "output" / "architecture" / "index.json",
            "output/architecture/index.json",
        )
        enrichment_doc, enrichment_file = _load_enrichment(root / "output" / "enrichment", "output/enrichment")
        cost_doc, cost_file = _maybe_json(root / "output" / "cost_model.json", "output/cost_model.json")
        sqlite_path = root / "data" / "grokathon" / "data" / "schools" / "schools.sqlite"
        if sqlite_path.is_file():
            sqlite_file = "data/grokathon/data/schools/schools.sqlite"
        else:
            sqlite_path = None
            sqlite_file = None
    else:
        projects_doc, projects_file, _ = _fixture_projects(root)
        origin = "fixture"
        fixture_root = root / "agent" / "fixtures"
        packaged = FIXTURE_DIR
        allocation_doc, allocation_file = _first_present(
            [
                (fixture_root / "allocation.json", "agent/fixtures/allocation.json"),
                (packaged / "allocation.json", "agent/fixtures/allocation.json"),
            ]
        )
        architecture_doc, architecture_file = _first_present(
            [
                (fixture_root / "architecture" / "index.json", "agent/fixtures/architecture/index.json"),
                (packaged / "architecture" / "index.json", "agent/fixtures/architecture/index.json"),
            ]
        )
        enrichment_doc, enrichment_file = _load_enrichment(fixture_root / "enrichment", "agent/fixtures/enrichment")
        if enrichment_doc is None:
            enrichment_doc, enrichment_file = _load_enrichment(packaged / "enrichment", "agent/fixtures/enrichment")
        cost_doc, cost_file = _first_present(
            [
                (fixture_root / "cost_model.json", "agent/fixtures/cost_model.json"),
                (packaged / "cost_model.json", "agent/fixtures/cost_model.json"),
            ]
        )
        real_sqlite = root / "data" / "grokathon" / "data" / "schools" / "schools.sqlite"
        packaged_sqlite = packaged / "schools.sqlite"
        local_sqlite = fixture_root / "schools.sqlite"
        if real_sqlite.is_file():
            sqlite_path = real_sqlite
            sqlite_file = "data/grokathon/data/schools/schools.sqlite"
        elif local_sqlite.is_file():
            sqlite_path = local_sqlite
            sqlite_file = "agent/fixtures/schools.sqlite"
        elif packaged_sqlite.is_file():
            sqlite_path = packaged_sqlite
            sqlite_file = "agent/fixtures/schools.sqlite"
        else:
            sqlite_path = None
            sqlite_file = None
    projects = list(projects_doc.get("projects") or [])
    return Catalog(
        root=root,
        origin=origin,
        projects_file=projects_file,
        projects_doc=projects_doc,
        projects=projects,
        allocation_doc=allocation_doc,
        allocation_file=allocation_file,
        architecture_doc=architecture_doc,
        architecture_file=architecture_file,
        enrichment_doc=enrichment_doc,
        enrichment_file=enrichment_file,
        cost_doc=cost_doc,
        cost_file=cost_file,
        sqlite_path=sqlite_path,
        sqlite_file=sqlite_file,
    )
