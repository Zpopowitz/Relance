import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent.catalog import load_catalog
from agent.config import BACKUP_MODEL, DEFAULT_MODEL, PACKAGE_DIR, model_name
from agent.grounding import dollar_amounts, numbers_in_obj
from agent.llm import HttpxChatClient, LiveModelError
from agent.scoring import allocate, formula_score, weights_for_scoring
from agent.server import create_app
from agent.service import answer_question
from agent.smoke import main as smoke_main
from agent.tools import dispatch, reweight_allocation, tool_schemas

REPO = Path(__file__).resolve().parents[2]
HEADER = "DRAFT, prepared by Relance, requires staff review and sign-off"


def test_default_model_and_example_file():
    assert DEFAULT_MODEL == "grok-4.7"
    text = (PACKAGE_DIR / ".env.example").read_text(encoding="utf-8")
    assert "XAI_MODEL=grok-4.7" in text
    assert BACKUP_MODEL in text
    assert BACKUP_MODEL == "grok-4.20-0309-non-reasoning"
    assert re.search(rf"^XAI_MODEL={re.escape(BACKUP_MODEL)}", text, re.M) is None
    assert "XAI_API_KEY=" in text


def test_model_override(monkeypatch):
    monkeypatch.setenv("XAI_MODEL", BACKUP_MODEL)
    assert model_name() == BACKUP_MODEL


def test_env_file_supplies_key_without_overriding_shell(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("XAI_API_KEY=from-file\nXAI_MODEL=from-file-model\n", encoding="utf-8")
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("XAI_MODEL", raising=False)
    monkeypatch.setattr("agent.config._env_loaded", False)
    monkeypatch.setattr("agent.config.ENV_FILE", env_file)
    from agent.config import api_key

    assert api_key() == "from-file"
    assert model_name() == "from-file-model"
    monkeypatch.setenv("XAI_API_KEY", "from-env")
    monkeypatch.setattr("agent.config._env_loaded", False)
    assert api_key() == "from-env"


def test_fixture_scores_match_formula(tmp_path):
    catalog = load_catalog(tmp_path)
    assert catalog.origin == "fixture"
    weights = weights_for_scoring(catalog.weights)
    assert abs(sum(weights.values()) - 1) < 1e-9
    for project in catalog.projects:
        got = formula_score(project, weights)
        assert abs(got - float(project["risk"]["score"])) < 0.02
    computed = allocate(catalog.projects, catalog.weights, catalog.budget)
    assert [row["project_id"] for row in computed["funded"]] == [
        row["project_id"] for row in catalog.allocation_doc["funded"]
    ]
    assert computed["unallocated_usd"] == catalog.allocation_doc["unallocated_usd"]


def test_energy_double_changes_who_is_funded(tmp_path):
    catalog = load_catalog(tmp_path)
    result = reweight_allocation(catalog, {"multiply": {"energy_use": 2}})
    assert result["ok"]
    entered = {row["project_id"] for row in result["data"]["entered"]}
    left = {row["project_id"] for row in result["data"]["left"]}
    assert "CPS24887" in entered
    assert "CPS25134" in entered
    assert "CPS25369" in left
    assert "CPS25252" in left


def test_top_five_offline_is_grounded(tmp_path):
    result = answer_question(
        "Which 5 projects carry the most risk and why?",
        repo_root=tmp_path,
        mode="offline",
        audit=False,
    )
    assert result.mode == "offline"
    assert result.tools[0]["name"] == "list_projects"
    assert result.tools[0]["arguments"]["limit"] == 5
    assert "Mattahunt School" in result.answer
    assert "Simulated" in result.answer
    assert "Sources:" in result.answer
    allowed = set()
    for call in result.calls:
        allowed.update(numbers_in_obj(call["result"]))
    for amount in dollar_amounts(result.answer):
        assert amount in allowed


def test_reweight_question_offline(tmp_path):
    result = answer_question(
        "What happens to the funded list if we weight energy use twice as much?",
        repo_root=tmp_path,
        mode="offline",
        audit=False,
    )
    assert result.tools[0]["name"] == "reweight_allocation"
    assert result.tools[0]["arguments"]["multiply"]["energy_use"] == 2
    assert "Blackstone" in result.answer
    assert "Sources:" in result.answer


def test_memo_and_family_drafts(tmp_path):
    memo = answer_question(
        "Draft a memo to the School Committee on the top 3 projects",
        repo_root=tmp_path,
        mode="offline",
        audit=False,
    )
    memo_file = tmp_path / memo.draft_path
    memo_text = memo_file.read_text(encoding="utf-8")
    assert memo_text.startswith(HEADER)
    assert "has not been sent" in memo_text.lower()
    catalog = load_catalog(tmp_path)
    for project in sorted(catalog.projects, key=lambda item: item["risk"]["rank"])[:3]:
        assert project["project_name"] in memo_text

    family = answer_question(
        "Draft a one-paragraph answer to a family asking why the Mather School is not funded this cycle",
        repo_root=tmp_path,
        mode="offline",
        audit=False,
    )
    family_text = (tmp_path / family.draft_path).read_text(encoding="utf-8")
    assert family_text.startswith(HEADER)
    assert "deferred this cycle" in family_text.lower()
    assert "$4,420,000" in family_text
    assert "has not been sent" in family_text.lower()

    funded = answer_question(
        "Draft a one-paragraph answer to a family asking why the Mattahunt School is not funded this cycle",
        repo_root=tmp_path,
        mode="offline",
        audit=False,
    )
    funded_text = (tmp_path / funded.draft_path).read_text(encoding="utf-8").lower()
    assert "funded this cycle" in funded_text
    assert "deferred this cycle" not in funded_text


def test_explain_compare_program_and_net_cost(tmp_path):
    explained = answer_question("Explain the system condition factor", repo_root=tmp_path, mode="offline", audit=False)
    assert "SIMULATED_building_systems.csv" in explained.answer
    assert "simulated" in explained.answer.lower()

    program = answer_question(
        "What is the building program for Madison Park?",
        repo_root=tmp_path,
        mode="offline",
        audit=False,
    )
    assert program.tools[0]["name"] == "get_building_program"
    assert "1350" in program.answer or "1,350" in program.answer

    missing = answer_question(
        "What is the building program for Brighton High?",
        repo_root=tmp_path,
        mode="offline",
        audit=False,
    )
    assert "not in the architecture index" in missing.answer.lower()

    net = answer_question(
        "What is the net city cost of Madison Park?",
        repo_root=tmp_path,
        mode="offline",
        audit=False,
    )
    assert "$67,500,000" in net.answer
    assert "simulated" in net.answer.lower()


def test_output_mode_does_not_invent_missing_enrichment(tmp_path):
    out = tmp_path / "output"
    out.mkdir()
    payload = {
        "budget_total_usd": 605000000,
        "weights": {"energy_use": 1},
        "projects": [
            {
                "project_id": "CPS1",
                "project_name": "Example School Project",
                "school_name": "Example School",
                "building_id": None,
                "project_type": "other",
                "needs_building_program": False,
                "cost": {"total_usd": 1000, "capital_plan_usd": 1000, "estimate_low_usd": 900, "estimate_high_usd": 1100, "basis": "test", "sources": []},
                "risk": {
                    "score": 10,
                    "rank": 1,
                    "tier": "low",
                    "factors": [
                        {
                            "key": "energy_use",
                            "label": "Energy use",
                            "weight": 1,
                            "raw_value": "1",
                            "normalized": 0.1,
                            "contribution": 0.1,
                            "source_file": "data/schools/DERIVED_school_buildings.csv",
                            "source_is_simulated": False,
                            "explanation": "Test factor.",
                        }
                    ],
                },
                "data_flags": [],
                "brief_path": "output/briefs/CPS1.md",
            }
        ],
    }
    (out / "projects.json").write_text(json.dumps(payload), encoding="utf-8")
    catalog = load_catalog(tmp_path)
    assert catalog.origin == "output"
    assert catalog.cost_doc is None
    assert catalog.enrichment_doc is None
    external = dispatch("get_external_context", {"project": "Example School"}, catalog)
    assert external["ok"]
    assert external["data"]["available"] is False
    assert "not invented" in external["data"]["message"].lower()


def test_sql_is_read_only_and_drops_personal_columns(tmp_path):
    catalog = load_catalog(tmp_path)
    counted = dispatch(
        "query_schools_sql",
        {"sql": "SELECT COUNT(*) AS building_count FROM DERIVED_school_buildings"},
        catalog,
    )
    assert counted["ok"]
    assert counted["data"]["rows"][0]["building_count"] >= 1
    blocked = dispatch("query_schools_sql", {"sql": "DELETE FROM DERIVED_school_buildings"}, catalog)
    assert blocked["ok"] is False
    personal = dispatch("query_schools_sql", {"sql": "SELECT * FROM buildbps_sample"}, catalog)
    assert personal["ok"]
    assert "BPS_Principal" in personal["data"]["omitted_columns"]
    assert "Example Person" not in json.dumps(personal["data"]["rows"])


def test_audit_log_records_question(tmp_path):
    answer_question("Which 5 projects carry the most risk and why?", repo_root=tmp_path, mode="offline", audit=True)
    log = tmp_path / "agent" / "logs" / "audit.jsonl"
    line = json.loads(log.read_text(encoding="utf-8").strip().splitlines()[-1])
    assert "risk" in line["question"]
    assert line["tools"][0]["name"] == "list_projects"
    assert line["sources"]
    assert "XAI_API_KEY" not in log.read_text(encoding="utf-8")


def test_tool_schema_covers_the_contract():
    names = [item["function"]["name"] for item in tool_schemas()]
    for required in (
        "list_projects",
        "get_project",
        "compare_projects",
        "reweight_allocation",
        "explain_factor",
        "get_building_program",
        "get_external_context",
        "query_schools_sql",
        "draft_committee_memo",
        "draft_family_reply",
    ):
        assert required in names


class _Scripted:
    def __init__(self, final_text=None):
        self.payloads = []
        self.final_text = final_text

    def complete(self, payload):
        self.payloads.append(payload)
        if len(self.payloads) == 1:
            return {
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_abc",
                                    "type": "function",
                                    "function": {
                                        "name": "list_projects",
                                        "arguments": "{\"limit\": 1}",
                                    },
                                }
                            ],
                        },
                    }
                ]
            }
        if self.final_text is not None:
            content = self.final_text
        else:
            tool_payload = json.loads(payload["messages"][-1]["content"])
            cost = tool_payload["data"]["projects"][0]["total_usd"]
            content = f"The highest-risk project costs ${cost:,}."
        return {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": content}}]}


def test_tool_loop_posts_tool_result(monkeypatch, tmp_path):
    monkeypatch.delenv("XAI_MODEL", raising=False)
    client = _Scripted()
    result = answer_question(
        "Which project has the highest risk?",
        repo_root=tmp_path,
        mode="live",
        client=client,
        audit=False,
        fallback=False,
    )
    assert result.mode == "live"
    assert result.model == "grok-4.7"
    assert result.tools[0]["name"] == "list_projects"
    assert len(client.payloads) == 2
    first = client.payloads[0]
    assert first["model"] == "grok-4.7"
    assert first["tools"]
    assert any(tool["function"]["name"] == "reweight_allocation" for tool in first["tools"])
    tool_messages = [message for message in client.payloads[1]["messages"] if message["role"] == "tool"]
    assert tool_messages[0]["tool_call_id"] == "call_abc"
    assert "Sources:" in result.answer
    assert "$160,000,000" in result.answer


def test_invented_dollar_is_replaced(tmp_path):
    client = _Scripted(final_text="The project costs $999,999,999.")
    result = answer_question(
        "Which project has the highest risk?",
        repo_root=tmp_path,
        mode="live",
        client=client,
        audit=False,
    )
    assert "999,999,999" not in result.answer
    assert "tool output" in result.answer.lower()
    assert "Sources:" in result.answer


class _Boom:
    def complete(self, payload):
        raise LiveModelError("HTTP 401: unauthorized")


def test_live_failure_falls_back_offline():
    result = answer_question(
        "Which 5 projects carry the most risk and why?",
        repo_root=REPO,
        mode="live",
        client=_Boom(),
        audit=False,
        fallback=True,
    )
    assert result.mode == "offline"
    assert "401" in result.fallback_reason
    assert "Sources:" in result.answer
    with pytest.raises(LiveModelError):
        answer_question(
            "Which 5 projects carry the most risk and why?",
            repo_root=REPO,
            mode="live",
            client=_Boom(),
            audit=False,
            fallback=False,
        )


def test_http_client_uses_chat_completions_and_redacts_the_key():
    import httpx

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content.decode())
        return httpx.Response(401, text="bad key test-secret-value")

    client = HttpxChatClient(
        "test-secret-value",
        "https://api.x.ai/v1",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(LiveModelError) as caught:
        client.complete({"model": "grok-4.7", "messages": []})
    assert seen["url"] == "https://api.x.ai/v1/chat/completions"
    assert seen["auth"] == "Bearer test-secret-value"
    assert seen["body"]["model"] == "grok-4.7"
    assert "test-secret-value" not in str(caught.value)
    assert "401" in str(caught.value)


def test_smoke_fails_closed_without_a_key(capsys):
    code = smoke_main()
    assert code == 1
    assert "FAIL" in capsys.readouterr().out


def test_real_outputs_answer_without_the_fixture_banner():
    if not (REPO / "output" / "projects.json").is_file():
        pytest.skip("output/projects.json is not on this checkout")
    catalog = load_catalog(REPO)
    assert catalog.origin == "output"
    assert len(catalog.projects) >= 30
    ranked = answer_question(
        "Which 5 projects carry the most risk and why?",
        repo_root=REPO,
        mode="offline",
        audit=False,
    )
    assert "FIXTURE DATA" not in ranked.answer
    assert "output/projects.json" in ranked.sources
    assert ranked.tools[0]["name"] == "list_projects"
    allowed = set()
    for call in ranked.calls:
        allowed.update(numbers_in_obj(call["result"]))
    for amount in dollar_amounts(ranked.answer):
        assert amount in allowed
    reweighted = answer_question(
        "What happens to the funded list if we weight energy use twice as much?",
        repo_root=REPO,
        mode="offline",
        audit=False,
    )
    assert "energy_intensity" in reweighted.tools[0]["arguments"]["multiply"]
    assert "output/projects.json" in reweighted.sources
    program = dispatch("get_building_program", {"project": "CPS24887"}, catalog)
    assert program["data"]["available"] is True
    assert program["data"]["design_enrollment"]
    external = dispatch("get_external_context", {"project": "CPS25051"}, catalog)
    assert external["data"]["cost"]["net_city_cost_usd"]
    assert external["data"]["cost"]["cost_of_delay_breakdown"]


def test_server_chat_and_cors(tmp_path):
    client = TestClient(create_app(tmp_path))
    health = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert health.status_code == 200
    assert health.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert health.json()["data_origin"] == "fixture"
    assert health.json()["mode"] == "offline"
    page = client.get("/")
    assert page.status_code == 200
    assert "Relance assistant" in page.text
    chat = client.post(
        "/api/chat",
        json={"question": "Which 5 projects carry the most risk and why?", "mode": "offline"},
    )
    assert chat.status_code == 200
    body = chat.json()
    assert body["mode"] == "offline"
    assert "Sources:" in body["answer"]
    assert body["tools"][0]["name"] == "list_projects"
    suggestions = client.get("/api/suggestions")
    assert len(suggestions.json()["suggestions"]) == 5
