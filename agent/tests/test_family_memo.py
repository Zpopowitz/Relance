import json
from pathlib import Path

from fastapi.testclient import TestClient

from agent.catalog import load_catalog
from agent.config import BACKUP_MODEL, DEFAULT_MODEL, DRAFT_HTTP_TIMEOUT, translate_model
from agent.family import OLCA_HEADER, english_summary, write_family_summaries
from agent.grounding import dollar_amounts, numbers_in_obj
from agent.llm import LiveModelError
from agent.matching import projects_mentioned
from agent.memo import DRAFT_HEADER, write_memo
from agent.server import create_app

REPO = Path(__file__).resolve().parents[2]


def test_madison_park_matches_the_vocational_project():
    if not (REPO / "output" / "projects.json").is_file():
        return
    catalog = load_catalog(REPO)
    hits = projects_mentioned(catalog.projects, "What is the net city cost of Madison Park?")
    assert [item["project_id"] for item in hits] == ["CPS25051"]


def test_family_offline_writes_english_only(tmp_path):
    catalog = load_catalog(tmp_path)
    result = write_family_summaries(catalog, project="CPS25051", langs=["es", "ht"], audit=True)
    data = result["data"]
    assert data["mode"] == "offline"
    assert data["note"]
    assert "English only" in data["note"]
    assert [item["lang"] for item in data["files"]] == ["en"]
    path = tmp_path / data["files"][0]["path"]
    text = path.read_text(encoding="utf-8")
    assert text.startswith(OLCA_HEADER)
    assert "$67,500,000" in text
    assert "Who to contact" in text
    assert not (tmp_path / "agent" / "drafts" / "family" / "CPS25051" / "es.md").exists()
    body, _sources = english_summary(catalog, catalog.by_id["CPS25051"])
    allowed = numbers_in_obj(catalog.by_id["CPS25051"])
    allowed.update(numbers_in_obj(catalog.cost_doc))
    allowed.update(numbers_in_obj(catalog.allocation_doc))
    for amount in dollar_amounts(body):
        assert amount in allowed, amount
    log = tmp_path / "agent" / "logs" / "audit.jsonl"
    record = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
    assert record["question"] == "family summary CPS25051 en"
    assert record["draft_path"].endswith("en.md")


def test_translation_timeout_retries_fallback_model(monkeypatch, tmp_path):
    monkeypatch.setenv("RELANCE_TRANSLATE_MODEL", DEFAULT_MODEL)
    monkeypatch.delenv("RELANCE_TRANSLATE_FALLBACK_MODEL", raising=False)
    assert translate_model() == "grok-4.7"
    assert BACKUP_MODEL == "grok-4.20-0309-non-reasoning"
    assert DRAFT_HTTP_TIMEOUT == 180

    class Client:
        def __init__(self):
            self.models = []

        def complete(self, payload):
            self.models.append(payload["model"])
            if len(self.models) == 1:
                raise LiveModelError("request failed: The read operation timed out")
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "El costo publicado es $100,000,000.",
                        }
                    }
                ]
            }

    client = Client()
    catalog = load_catalog(tmp_path)
    result = write_family_summaries(
        catalog,
        project="CPS25051",
        langs=["es"],
        client=client,
        audit=False,
    )
    assert client.models == ["grok-4.7", "grok-4.20-0309-non-reasoning"]
    spanish = next(row for row in result["data"]["languages"] if row["lang"] == "es")
    assert spanish["status"] == "written"
    assert spanish["model"] == "grok-4.20-0309-non-reasoning"
    text = (tmp_path / spanish["path"]).read_text(encoding="utf-8")
    assert text.startswith(OLCA_HEADER)
    assert "$999,999,999" not in text


def test_translation_error_does_not_use_the_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("RELANCE_TRANSLATE_MODEL", DEFAULT_MODEL)

    class Client:
        def __init__(self):
            self.calls = 0

        def complete(self, payload):
            self.calls += 1
            raise LiveModelError("HTTP 401: unauthorized")

    client = Client()
    catalog = load_catalog(tmp_path)
    result = write_family_summaries(
        catalog,
        project="CPS25051",
        langs=["es"],
        client=client,
        audit=False,
    )
    assert client.calls == 1
    spanish = next(row for row in result["data"]["languages"] if row["lang"] == "es")
    assert spanish["status"] == "skipped"
    assert "401" in spanish["error"]


def test_family_translation_drops_invented_dollars(tmp_path):
    catalog = load_catalog(tmp_path)

    def translator(english: str, language_name: str) -> str:
        if language_name == "Spanish":
            return "El costo publicado es $100,000,000."
        return "The cost is $999,999,999."

    result = write_family_summaries(
        catalog,
        project="CPS25051",
        langs=["es", "ht"],
        translator=translator,
        audit=False,
    )
    langs = {item["lang"] for item in result["data"]["files"]}
    assert "en" in langs
    assert "es" in langs
    assert "ht" not in langs
    spanish = (tmp_path / "agent" / "drafts" / "family" / "CPS25051" / "es.md").read_text(encoding="utf-8")
    assert spanish.startswith(OLCA_HEADER)
    assert "$100,000,000" in spanish
    assert any(item["lang"] == "ht" for item in result["data"]["skipped"])


def test_memo_approved_writes_markdown_and_pdf(tmp_path):
    catalog = load_catalog(tmp_path)
    result = write_memo(catalog, "approved", audit=True)
    data = result["data"]
    markdown = (tmp_path / data["markdown_path"]).read_text(encoding="utf-8")
    pdf = (tmp_path / data["pdf_path"]).read_bytes()
    assert markdown.startswith(DRAFT_HEADER)
    assert "Scenario: approved" in markdown
    assert "Prepared by: ______________________________" in markdown
    assert "Reviewed by: ______________________________" in markdown
    assert "Approved by: ______________________________" in markdown
    assert pdf.startswith(b"%PDF")
    assert b"Prepared by" in pdf
    log = (tmp_path / "agent" / "logs" / "audit.jsonl").read_text(encoding="utf-8")
    assert "school committee memo scenario approved" in log


def test_memo_rejects_unknown_scenario(tmp_path):
    catalog = load_catalog(tmp_path)
    try:
        write_memo(catalog, "fantasy", audit=False)
    except ValueError as exc:
        assert "approved" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_family_and_memo_http(tmp_path):
    client = TestClient(create_app(tmp_path))
    family = client.post("/family", json={"project": "CPS25051", "langs": ["es"]})
    assert family.status_code == 200
    body = family.json()
    assert body["data"]["files"][0]["lang"] == "en"
    assert body["data"]["mode"] == "offline"
    statuses = {row["lang"]: row["status"] for row in body["data"]["languages"]}
    assert statuses["en"] == "written"
    assert statuses["es"] == "skipped"
    memo = client.post("/memo", json={"scenario": "approved"})
    assert memo.status_code == 200
    assert memo.json()["data"]["markdown_path"].endswith(".md")
    assert memo.json()["data"]["pdf_path"].endswith(".pdf")
    rejected = client.post("/api/memo", json={"scenario": "other"})
    assert rejected.status_code == 400
