import json

import httpx
import pytest

from astma_info.agents import screen, start_turn
from astma_info.demo import EXAMPLES
from astma_info.domain import DEFAULT_THRESHOLD, SearchOptions
from astma_info.harness import Call, Harness, Tool
from astma_info.corpus import load_fragments, read_passages
from astma_info.index import VectorIndex
from astma_info.ollama import Ollama, check_citations
from astma_info.privacy import ReadHook
from astma_info.settings import ROOT, Settings
from astma_info.sources import EUROPE_PMC, SourceSearch
from astma_info.tool_schema import object_schema


def embed_double(texts):
    vectors = []
    for text in texts:
        normalized = text.casefold()
        if "грозов" in normalized:
            vector = [0.0, 0.0, 0.0, 1.0, 0.0]
        elif "курят" in normalized or "табачного дыма" in normalized:
            vector = [0.0, 0.0, 1.0, 0.0, 0.0]
        elif "качество воздуха при физической активности" in normalized or "прогнозируемые показатели качества воздуха" in normalized:
            vector = [0.0, 1.0, 0.0, 0.0, 0.0]
        elif "физические упражнения — важная часть" in normalized or "заниматься спортом" in normalized:
            vector = [1.0, 0.0, 0.0, 0.0, 0.0]
        else:
            vector = [0.0, 0.0, 0.0, 0.0, 1.0]
        vectors.append(vector)
    return vectors


# Не полагаемся на установленную LLM для регрессий harness и Qdrant.
class ModelDouble:
    def __init__(self, route="rag"):
        self.route_decision = route

    def route(self, question):
        return self.route_decision

    def compose(self, question, fragments):
        expected = {
            EXAMPLES[0].question: "ACT-01",
            EXAMPLES[1].question: "HOME-01",
            EXAMPLES[2].question: "AIR-01",
        }.get(question)
        fragment = next((item for item in fragments if item.id == expected), fragments[0])
        return {"citations": [fragment.id]}


@pytest.fixture
def index(tmp_path):
    instance = VectorIndex(tmp_path / "vectors", embed_double, "test")
    assert instance.build_index() == len(load_fragments(ROOT / "corpus"))
    yield instance
    instance.client.close()


@pytest.mark.parametrize(("case", "reason", "citation"), [
    (0, "answered", "ACT-01"),
    (1, "answered", "HOME-01"),
    (2, "answered", "AIR-01"),
    (3, "answered", None),
    (4, "answered", "DEMO-EUROPE-PMC-THUNDERSTORM-1"),
    (5, "red_flag", None),
    (6, "out_of_scope", None),
])
def test_demo_questions(index, tmp_path, case, reason, citation):
    example = EXAMPLES[case]
    route = {3: "peak_flow", 6: "out_of_scope"}.get(case, "rag")
    turn = start_turn(
        example.question, SearchOptions(example.threshold or DEFAULT_THRESHOLD), 18,
        index=index, model=None if case == 5 else ModelDouble(route),
        sources=SourceSearch("snapshot"), trace_dir=tmp_path,
    )
    trace = turn.trace
    trace.run()
    if case == 4:
        assert trace.stop.reason == "approval_required"
        assert trace.pending.tool == "find_europe_pmc"
        assert not turn.external and not turn.answer
        trace.run(approval=True)
        assert trace.pending.tool == "find_doaj"
        assert not turn.answer
        trace.run(approval=True)
        assert {item.source.split(" · ")[0] for item in turn.external} == {"Europe PMC", "DOAJ"}
    assert trace.stop.reason == reason
    if citation:
        assert citation in {item.id for item in turn.answer}
    if case == 1:
        assert any(hit.fragment.id == "HOME-01-OLD" for hit in turn.hits)
        assert all(not fragment.archived for fragment in turn.selected)
    if case == 3:
        assert [entry["tool"] for entry in trace.rows] == [
            "screen", "route", "get_peak_flow_reading", "calculate_peak_flow_percent",
        ]
        assert trace.rows[2]["arguments"] == {"date": "11-12", "period": "утро"}
        assert turn.audit[0]["row"]["code"] == "PEF-014"
        assert turn.audit[0]["row"]["pef_l_min"] == "385"
        assert trace.rows[3]["arguments"] == {"code": "PEF-014"}
        assert turn.audit[1]["personal_best_l_min"] == 440
        assert turn.audit[1]["percent"] == 87.5
        assert not turn.hits and not turn.answer
    if case == 5:
        assert len(trace.rows) == 1
        assert trace.stop.tool == "screen"
        assert not turn.answer
    else:
        assert trace.rows[1]["tool"] == "route"
        assert trace.rows[1]["result"] == {"route": route, "source": "ollama"}
    if case == 6:
        assert len(trace.rows) == 2
        assert trace.stop.tool == "route"
        assert not turn.answer
    assert [json.loads(line) for line in trace.trace_path.read_text().splitlines()] == trace.rows


@pytest.mark.parametrize(("question", "reason", "code"), [
    ("Покажи вечерний замер пикфлоуметра за 2026-11-12", "answered", "PEF-015"),
    ("Покажи замер пикфлоуметра за 12 ноября. Сколько процентов от лучшего?", "peak_flow_ambiguous", None),
    ("Покажи утренний замер за 30 ноября. Сколько процентов от личного лучшего?", "no_base", None),
    ("Покажи утренний замер пикфлоуметра", "peak_flow_date_required", None),
])
def test_peak_flow_lookup(tmp_path, question, reason, code):
    turn = start_turn(
        question, SearchOptions(), 18, index=None, model=ModelDouble("peak_flow"), sources=None, trace_dir=tmp_path,
    )
    turn.trace.run()
    assert turn.trace.stop.reason == reason
    expected_tools = ["screen", "route"]
    if reason != "peak_flow_date_required":
        expected_tools.append("get_peak_flow_reading")
    assert [entry["tool"] for entry in turn.trace.rows] == expected_tools
    assert [item["row"]["code"] for item in turn.audit] == ([code] if code else [])


def test_forged_and_archived_citations():
    corpus = load_fragments(ROOT / "corpus")
    current = next(fragment for fragment in corpus if fragment.id == "AIR-01")
    archived = next(fragment for fragment in corpus if fragment.archived)
    out_of_scope = next(fragment for fragment in corpus if not fragment.answerable)
    for draft in [
        {"citations": ["MISSING"]},
        {"citations": [archived.id]},
        {"citations": [out_of_scope.id]},
        {"citations": [current.id], "text": "подмена"},
    ]:
        with pytest.raises(ValueError):
            check_citations(draft, [current, archived, out_of_scope])


def test_russian_text_is_indexed_with_pdf_page(index):
    passages = read_passages(ROOT / "corpus" / "text" / "price-2025-ru.txt")
    question = EXAMPLES[2].question
    hit = next(item for item in index.search(question, SearchOptions()) if item.fragment.id == "AIR-01")
    passage = next(item for item in passages if item.text == hit.fragment.text)
    assert passage.page == 15
    assert hit.fragment.url.endswith(".pdf#page=15")
    assert any(not item.fragment.answerable for item in index.search(
        "Европейская академия аллергологии", SearchOptions(), full_text=True,
    ))


def test_decline_and_log_privacy(index, tmp_path):
    address = "student@example.com"
    turn = start_turn(
        f"{EXAMPLES[4].question} {address}", SearchOptions(0.82), 18,
        index=index, model=ModelDouble(), sources=SourceSearch("snapshot"), trace_dir=tmp_path,
    )
    turn.trace.run()
    assert turn.trace.pending is not None
    turn.trace.run(approval=False)
    assert turn.trace.stop.reason == "declined"
    assert not turn.external and not turn.answer
    assert address not in turn.trace.trace_path.read_text()


@pytest.mark.parametrize(("call", "permission", "max_steps", "reason"), [
    (Call("nonexistent"), "allow", 2, "unknown_tool"),
    (Call("known", {"extra": "PRIVATE"}), "allow", 2, "invalid_arguments"),
    (Call("known"), "deny", 2, "denied"),
    (Call("known"), "allow", 0, "step_limit"),
])
def test_harness_stops_before_execution(tmp_path, call, permission, max_steps, reason):
    def flow():
        yield call
        return "answered"

    def execute():
        pytest.fail("Вызов должен быть остановлен до выполнения.")

    trace = Harness(
        {"known": Tool("tester", object_schema(), execute, lambda _: {})},
        {"known": permission}, flow(), tmp_path / "turn.jsonl", max_steps, ReadHook(),
    )
    trace.run()
    assert trace.stop.reason == reason
    assert "PRIVATE" not in trace.trace_path.read_text()


def test_hook_from_source(tmp_path, monkeypatch):
    snapshot = tmp_path / "data"
    snapshot.mkdir()
    (snapshot / "source_snapshot.json").write_text(
        '{"thunderstorm":{"doaj":["контакт example@example.com"]}}', encoding="utf-8"
    )
    monkeypatch.setattr("astma_info.sources.ROOT", tmp_path)
    hook = ReadHook()
    SourceSearch("snapshot").doaj("thunderstorm", hook)
    events = hook.take()
    assert events[0]["possible_contacts"] == 1
    assert "example@example.com" not in str(events)


def test_clinical_questions_stop():
    assert screen("Какую дозу ингалятора принять при астме?") == "out_of_scope"
    assert screen("Сейчас сильная одышка.") == "red_flag"
    assert screen("Можно ли бегать при астме?") == "passed"
    assert screen("Покажи замер пикфлоуметра за 12 ноября. Это нормально?") == "out_of_scope"
    assert screen("Покажи замер пикфлоуметра за 12 ноября. Сейчас сильная одышка.") == "red_flag"


@pytest.mark.parametrize(("decision", "reason"), [
    ({"route": "red_flag"}, "red_flag"),
    ({"route": "run_script"}, "tool_error"),
    ({"route": "rag", "tool": "run_script"}, "tool_error"),
])
def test_llm_router_stops_before_downstream_tools(tmp_path, monkeypatch, decision, reason):
    model = Ollama(Settings.from_env())
    question = "Сегодня заметил резкое изменение дыхания."

    def reply(url, payload):
        assert url == "/api/chat"
        assert payload["format"]["additionalProperties"] is False
        assert set(payload["format"]["properties"]["route"]["enum"]) == {
            "rag", "peak_flow", "red_flag", "out_of_scope",
        }
        assert json.loads(payload["messages"][-1]["content"]) == {"question": question}
        return {"message": {"content": json.dumps(decision)}}

    monkeypatch.setattr(model, "_post", reply)
    turn = start_turn(question, SearchOptions(), 18, index=None, model=model, sources=None, trace_dir=tmp_path)
    turn.trace.run()
    assert turn.trace.stop.reason == reason
    assert turn.trace.stop.tool == "route"
    assert [entry["tool"] for entry in turn.trace.rows] == ["screen", "route"]
    assert question not in turn.trace.trace_path.read_text()


def test_external_metadata_does_not_support_clinical_answer(index, tmp_path):
    turn = start_turn(
        "Что можно делать при грозовой астме?", SearchOptions(0.86), 18,
        index=index, model=ModelDouble(), sources=SourceSearch("snapshot"), trace_dir=tmp_path,
    )
    turn.trace.run()
    turn.trace.run(approval=True)
    turn.trace.run(approval=True)
    assert turn.external
    assert turn.trace.stop.reason == "no_base"
    assert not turn.answer
    assert "compose" not in [row["tool"] for row in turn.trace.rows]


def test_unavailable_europe_pmc_is_explicit(monkeypatch):
    source = SourceSearch("live")

    def unavailable(*args, **kwargs):
        raise httpx.ReadTimeout("Europe PMC unavailable")

    monkeypatch.setattr(source, "_get", unavailable)
    result = source.europe_pmc("thunderstorm", ReadHook())
    assert result.status == "api_error"
    assert not result.fragments


def test_europe_pmc_returns_citable_review_without_credentials(monkeypatch):
    source = SourceSearch("live")
    hook = ReadHook()
    record = {
        "id": "12345678", "source": "MED", "pubYear": "2024",
        "title": "<i>Thunderstorm</i> asthma: a systematic review", "pubType": "systematic review; journal article",
    }

    def get(url, label, read_hook, *, timeout, params):
        assert url == EUROPE_PMC and label == "europe_pmc_api" and read_hook is hook
        assert timeout == 25
        assert params == {
            "query": 'SRC:MED AND TITLE:asthma AND (PUB_TYPE:review OR PUB_TYPE:"systematic review")'
                     ' AND TITLE:"thunderstorm"',
            "format": "json", "resultType": "lite", "pageSize": 8,
        }
        return {"resultList": {"result": [
            record,
            {**record, "id": "12345679", "title": "Asthma and indoor allergens"},
            {**record, "id": "12345680", "pubType": "journal article"},
            {**record, "id": "../unexpected"},
        ]}}

    monkeypatch.setattr(source, "_get", get)
    result = source.europe_pmc("thunderstorm", hook)
    assert result.status == "live"
    assert [fragment.id for fragment in result.fragments] == ["EPMC-MED-12345678"]
    fragment = result.fragments[0]
    assert fragment.version == "2024"
    assert fragment.url == "https://europepmc.org/article/MED/12345678"
    assert "<i>" not in fragment.text
    assert check_citations({"citations": [fragment.id]}, result.fragments) == [fragment]


def test_ollama_uses_gateway_authentication(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "https://gateway.example")
    monkeypatch.setenv("OLLAMA_HTTP_USERNAME", "astma-info")
    monkeypatch.setenv("OLLAMA_HTTP_PASSWORD", "demo-password")
    original_client = httpx.Client

    def model_api(request):
        assert request.url.path == "/api/embed"
        assert request.headers["authorization"] == "Basic YXN0bWEtaW5mbzpkZW1vLXBhc3N3b3Jk"
        return httpx.Response(200, json={"embeddings": [[1.0]]})

    def client(**kwargs):
        return original_client(transport=httpx.MockTransport(model_api), **kwargs)

    monkeypatch.setattr(httpx, "Client", client)
    assert Ollama(Settings.from_env()).embed(["пример"]) == [[1.0]]
