from datetime import date, timedelta
import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from scout.analysis import annual_pay, valid_skills
from scout.graph import BATCH_SIZE, build_graph, initial_state
from scout.jobs import adzuna_search
from scout.models import (
    BatchSkills, HiringRequest, IntakeDecision, Posting, PostingSkills, Query, TitleVariants,
)
from scout.service import RunConflict, ScoutService
from scout.web import app


@pytest.fixture
def service(tmp_path):
    scout = ScoutService(tmp_path / "test.db")
    yield scout
    scout.close()


def test_clear_request_and_evidence(service):
    result = service.start(HiringRequest(role="Data Analyst", location="Bangalore"), "demo")
    assert result["status"] == "complete"
    brief = result["brief"]
    assert brief["run_notes"]["clarifications"] == []
    ids = {row["id"] for row in brief["evidence"]}
    assert len(ids) == brief["run_notes"]["postings_analysed"] == 58
    assert all(set(item["evidence_ids"]) <= ids for item in brief["insights"])
    assert all(item["postings"] == len(item["evidence_ids"]) for item in brief["insights"])
    assert "## Hiring outlook" in result["markdown"]


def test_restart_review_and_stale_submission(tmp_path):
    path = tmp_path / "state.db"
    original = ScoutService(path)
    try:
        original.currency("visitor", "INR")
        paused = original.start(HiringRequest(role="Engineer", location="Texas", review_plan=True), "demo")
    finally:
        original.close()
    assert paused["status"] == "paused"
    assert [q["field"] for q in paused["pause"]["questions"]] == ["role", "location"]
    reopened = ScoutService(path)
    try:
        assert reopened.currency("visitor") == "INR"
        assert reopened.currency("different-visitor") == ""
        thread = paused["thread_id"]
        assert reopened.status(thread) == paused
        plan = reopened.resume(thread, paused["pause_id"], answers={"role": "Software", "location": "Austin"})
        assert plan["pause"]["kind"] == "plan"
        with pytest.raises(RunConflict):
            reopened.resume(thread, paused["pause_id"], answers={})
        edited = dict(plan["pause"]["plan"], target=20, minimum=15)
        result = reopened.resume(thread, plan["pause_id"], plan=edited)
        assert result["thread_id"] == thread
        assert result["brief"]["run_notes"]["plan_review"] == "edited"
        assert result["brief"]["run_notes"]["postings_analysed"] == 20
    finally:
        reopened.close()


@pytest.mark.parametrize("location", ["Texas", " texas ", "statewide", "Texas, USA"])
def test_confirm_texas_search(service, location):
    run = service.start(HiringRequest(role="Engineer", location="Texas"), "demo")
    assert [q["field"] for q in run["pause"]["questions"]] == ["role", "location"]
    done = service.resume(run["thread_id"], run["pause_id"],
                          answers={"role": "Software Engineer", "location": location})
    assert done["status"] == "complete"
    assert done["brief"]["market"]["location"] == "Texas"
    assert {p["location"] for p in done["brief"]["evidence"]} == {
        "Austin, Texas", "Dallas, Texas", "Houston, Texas"
    }


def test_vague_answers_end_without_guessing(service):
    run = service.start(HiringRequest(role="Engineer", location="Texas"), "demo")
    for _ in range(3):
        run = service.resume(run["thread_id"], run["pause_id"], answers={"role": "any"})
    assert run["status"] == "unresolved"
    assert len(run["clarifications"]) == 6


def test_empty_market_broadens_twice(service):
    result = service.start(HiringRequest(role="Glassblower", location="Toronto, Canada"), "demo")
    brief = result["brief"]
    assert brief["run_notes"]["postings_analysed"] == 0
    assert brief["run_notes"]["retries"] == 2
    assert brief["recommendations"]["salary_band"] is None
    assert [row["query"]["days"] for row in brief["run_notes"]["searches"]] == [30, 60, 90]


def test_large_market_parallel_merge(monkeypatch):
    jobs = [
        Posting(id=str(i), title="Data Analyst", company=f"Employer {i}", location="Bangalore",
                posted=date(2026, 12, 1) - timedelta(days=i % 15), snippet="SQL, Postgres and PostgreSQL.")
        for i in range(225)
    ]

    def fetch(args):
        start = (args["page"] - 1) * 50
        return {"query": args, "provider_count": len(jobs), "postings": jobs[start:start + 50]}

    monkeypatch.setattr("scout.graph.make_search_tool", lambda *args, **kwargs: SimpleNamespace(invoke=fetch))
    graph = build_graph("demo", InMemorySaver())
    state = graph.invoke(initial_state(HiringRequest(role="Data Analyst", location="Bangalore"), "demo"),
                         {"configurable": {"thread_id": "large"}, "max_concurrency": 4})
    brief = state["brief"]
    assert brief["run_notes"]["postings_analysed"] == 225
    assert brief["run_notes"]["batches"] == (225 + BATCH_SIZE - 1) // BATCH_SIZE
    assert {row["name"]: row["postings"] for row in brief["metrics"]["skills"]} == {
        "PostgreSQL": 225, "SQL": 225,
    }
    assert brief["outlook"]["label"] == "Hard to fill"


def test_salary_and_skill_validation():
    row = Posting(id="a", title="Analyst", snippet="Postgres, PostgreSQL, and Excel.",
                  salary_min=40, salary_max=60, salary_period="hourly", salary_currency="USD")
    assert annual_pay(row, "USD") == 104_000
    assert annual_pay(row, "INR") is None
    assert annual_pay(row.model_copy(update={"salary_predicted": True}), "USD") is None
    assert annual_pay(row.model_copy(update={"salary_min": 65}), "USD") is None
    assert annual_pay(row.model_copy(update={"salary_period": "weekly"}), "USD") == 2600
    assert valid_skills([row], [PostingSkills(posting_id="a", skills=["postgres", "SQL", "Rust"])])[0].skills == [
        "Microsoft Excel", "PostgreSQL",
    ]


def test_retry_then_invalid_rows():
    calls = []
    waits = []

    def response(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(200, json={"count": 2, "results": [
            {"id": "123", "title": "Data Analyst", "salary_is_predicted": "1", "salary_min": 100},
            {"id": "missing-title"},
        ]})

    query = Query(country="us", location="Austin", title="Data Analyst", days=30, page=1)
    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        result = adzuna_search(query, "app", "dummy-test-key", client, waits.append)
    assert len(calls) == 2 and waits == [1]
    assert result.provider_count == 2 and len(result.postings) == 1
    assert result.postings[0].salary_predicted
    assert "dummy-test-key" not in result.model_dump_json()


def test_timeout_is_bounded():
    def timeout(request):
        raise httpx.ReadTimeout("provider timeout")

    waits = []
    query = Query(country="us", location="Austin", title="Data Analyst", days=30, page=1)
    with httpx.Client(transport=httpx.MockTransport(timeout)) as client:
        result = adzuna_search(query, "app", "dummy-test-key", client, waits.append)
    assert "timed out" in result.issue
    assert waits == [.5, 1]


def test_web_placeholder_keys_and_resume(monkeypatch, tmp_path):
    monkeypatch.setenv("SCOUT_DB", str(tmp_path / "app.db"))
    monkeypatch.setenv("SCOUT_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "your_gemini_api_key")
    monkeypatch.setenv("OPENAI_API_KEY", "your_openai_api_key")
    with TestClient(app) as client:
        assert client.get("/api/config").json()["live_enabled"] is False
        assert client.get("/api/example").json()["snapshot"] is True
        payload = {"mode": "live", "request": {"role": "Engineer", "location": "Texas"}}
        assert client.post("/api/runs", json=payload).status_code == 400
        payload["mode"] = "demo"
        run = client.post("/api/runs", json=payload).json()
        path = "/api/runs/" + run["thread_id"]
        assert client.get(path).json()["pause_id"] == run["pause_id"]
        answers = {"pause_id": run["pause_id"], "answers": {"role": "Software Engineer", "location": "Austin"}}
        done = client.post(path + "/resume", json=answers)
        assert done.json()["brief"]["run_notes"]["retries"] == 1
        assert client.post(path + "/resume", json=answers).status_code == 409


def test_live_tool_routing_and_model_fallback():
    class Model:
        def bind_tools(self, tools, tool_choice):
            assert tools[0].name == tool_choice == "search_jobs"

            def choose(messages):
                option = json.loads(messages[-1][1])["options"][0]
                return SimpleNamespace(tool_calls=[{"name": tool_choice, "args": option}])

            return SimpleNamespace(invoke=choose)

        def with_structured_output(self, schema, method):
            assert schema in (TitleVariants, BatchSkills, IntakeDecision)
            return SimpleNamespace(invoke=lambda messages: {"malformed": True})

    def provider(req):
        assert req.url.path == "/v1/api/jobs/in/search/1"
        assert req.url.params["what"] == "Data Analyst"
        return httpx.Response(200, json={"results": [
            {"id": str(i), "title": "Data Analyst", "location": {"display_name": "Bengaluru"},
             "company": {"display_name": f"Team {i}"}, "description": "Python and SQL",
             "salary_min": 900000, "salary_max": 1100000, "salary_is_predicted": "0"}
            for i in range(28)
        ]})

    with httpx.Client(transport=httpx.MockTransport(provider)) as client:
        graph = build_graph("live", InMemorySaver(), model=Model(), client=client)
        state = graph.invoke(initial_state(HiringRequest(role="Data Analyst", location="Bangalore"), "live"),
                             {"configurable": {"thread_id": "fake-provider"}})
    assert len(state["searches"]) == 1
    assert state["brief"]["recommendations"]["salary_band"]["median"] == 1000000
    assert state["brief"]["metrics"]["skills"][0]["postings"] == 28
    assert state["batches"][0]["fallback"]


def test_call_limit_includes_transport_retries(monkeypatch):
    monkeypatch.setenv("ADZUNA_MAX_CALLS", "2")
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph = build_graph("live", InMemorySaver(), client=client)
        out = graph.invoke(initial_state(HiringRequest(role="Data Analyst", location="Bangalore"), "live"),
                           {"configurable": {"thread_id": "test-budget"}})
    assert len(calls) == 2
    assert out["searches"][0]["attempts"] == 2
    assert out["searches"][0]["issue"] and not out["postings"]


def test_repeated_query_after_restart_uses_disk_cache(tmp_path):
    from scout.jobs import make_search_tool
    import os

    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"results": [
            {"id": "421", "title": "Analyst", "redirect_url": "https://www.adzuna.in/details/421?app_key=private"}
        ]})

    args = dict(title="Analyst", location="Bangalore", country="in", days=30, page=1)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        def lookup():
            tool = make_search_tool("live", "app", "private", client, cache_dir=tmp_path, remaining=1)
            return tool.invoke(args)

        assert lookup()["attempts"] == 1
        result = lookup()
        assert result["cached"] and result["attempts"] == 0 and len(calls) == 1
        cached = next(tmp_path.glob("*.json"))
        assert "private" not in cached.read_text()
        os.utime(cached, (0, 0))
        assert lookup()["attempts"] == 1 and len(calls) == 2


def test_live_thin_market_broadens_within_budget(monkeypatch):
    monkeypatch.setenv("ADZUNA_MAX_CALLS", "3")
    days = []

    def handle(request):
        days.append(int(request.url.params["max_days_old"]))
        return httpx.Response(200, json={"results": []})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        graph = build_graph("live", InMemorySaver(), client=client)
        out = graph.invoke(initial_state(HiringRequest(role="Data Analyst", location="Bangalore"), "live"),
                           {"configurable": {"thread_id": "thin"}})
    assert days == [30, 60, 90] and out["retries"] == 2


@pytest.mark.parametrize("provider", ["gemini", "openai"])
def test_credentials_are_scoped_to_provider(provider, monkeypatch, service):
    monkeypatch.setenv("SCOUT_PROVIDER", provider)
    for name in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        monkeypatch.setenv(name, f"fake-{name}")
    captured = {}
    monkeypatch.setattr("scout.service.ChatOpenAI", lambda **opts: captured.update(opts))
    service.graph("live")
    assert captured["api_key"] == "fake-" + provider.upper() + "_API_KEY"
    assert httpx.URL(captured["base_url"]).host == (
        "generativelanguage.googleapis.com" if provider == "gemini" else "api.openai.com")


def test_invalid_model_call_cannot_crowd_out_a_valid_call():
    from scout.intake import baseline
    from scout.models import SearchPlan
    from scout.research import choose_queries

    market = baseline(HiringRequest(role="Software Engineer", location="Austin")).market
    plan = SearchPlan(titles=["Application Developer"], days=90, target=50, minimum=25)
    option = dict(title="Application Developer", location="Austin, Texas", country="us", days=90, page=1)
    response = SimpleNamespace(tool_calls=[
        {"name": "search_jobs", "args": {"invalid": 1}},
        {"name": "search_jobs", "args": dict(option, location="Houston")},
        {"name": "search_jobs", "args": option},
    ])
    model = SimpleNamespace(bind_tools=lambda *a, **k: SimpleNamespace(invoke=lambda _: response))
    queries, issue = choose_queries(SimpleNamespace(name="search_jobs"), model, market, plan, set())
    assert not issue and [q.model_dump() for q in queries] == [option]


@pytest.mark.parametrize("case,expected_questions", [("clear", 0), ("ambiguous", 2)])
def test_saved_examples_have_traceable_evidence(case, expected_questions, tmp_path, monkeypatch):
    from scout.settings import ROOT
    from scout.models import Brief
    from scout.render import markdown

    monkeypatch.setenv("SCOUT_DB", str(tmp_path / "examples.db"))
    with TestClient(app) as client:
        data = client.get("/api/example", params={"case": case}).json()
    assert data["snapshot"] and data["mode"] == "live"
    brief = Brief.model_validate(data["brief"])
    folder = ROOT / "samples" / case
    assert markdown(brief) == (folder / "brief.md").read_text(encoding="utf-8")
    history = json.loads((folder / "interaction.json").read_text(encoding="utf-8"))
    assert history["clarifications"] == brief.run_notes.model_dump()["clarifications"]
    assert len(history["clarifications"]) == expected_questions
    ids = {row["id"] for row in brief.evidence}
    assert len(ids) == len(brief.evidence) == brief.run_notes.postings_analysed
    assert all(row["url"] and row["id"].startswith("adzuna-") for row in brief.evidence)
    for item in brief.insights:
        assert set(item.evidence_ids) <= ids
        assert len(set(item.evidence_ids)) == item.postings
