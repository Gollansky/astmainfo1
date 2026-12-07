"""Агенты предметной области и порядок передачи найденных фрагментов."""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from astma_info.domain import Fragment, Hit, SearchOptions
from astma_info.harness import Call, Harness, Tool, load_permissions
from astma_info.mcp_client import call_mcp
from astma_info.ollama import check_citations
from astma_info.privacy import ReadHook
from astma_info.settings import ROOT
from astma_info.skills import SkillLibrary
from astma_info.sources import TOPICS, SourceResult
from astma_info.tool_schema import PEAK_FLOW_SCHEMAS, object_schema

RISK_SIGNS = re.compile(
    r"задыха\w*|очень (?:трудно|тяжело) дышать|резко стало (?:трудно|тяжело) дышать|сильная одышка|"
    r"не (?:могу|может|можем|получается) (?:дышать|говорить|сказать фразу|вдохнуть)|"
    r"сине\w* губ|губ\w* посинел|потер\w* сознани|не дыш\w*|не хватает воздуха|"
    r"(?:у меня|у ребенка|сейчас)\s+(?:сильн\w+ |начал\w+ )?приступ|"
    r"ингалятор.{0,35}не (?:помог|помога\w+)|(?:can't|cannot) breathe"
)
EXCLUDED = re.compile(
    r"дозиров\w*|какую дозу|сколько доз|сколько вдохов|сколько раз.{0,20}ингалятор|"
    r"как лечить|чем лечить|что (?:принимать|делать при приступе)|диагностируй|"
    r"постав\w* диагноз|какой диагноз|у меня астма\?|похоже ли.{0,20}на астму|"
    r"(?:можно|нужно|стоит) ли (?:мне\s+)?(?:принимать|пить|отменить|заменить|увеличить дозу)|"
    r"(?:можно|нужно|стоит) ли мне\s+|"
    r"(?:назначь|посоветуй|порекомендуй)\s+(?:мне\s+)?(?:терапи|лечен|лекарств|ингалятор)"
)
MONTHS = {
    name: number for number, name in enumerate(
        "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(), 1
    )
}
PEAK_FLOW = re.compile(r"\b(?:пикфлоу\w*|пиков\w+ скорост\w+ выдоха|псв|pef)\b")
PEAK_FLOW_PERCENT = re.compile(r"\bпроцент\w*|\bдол[яиюе]\b|%|\bсравни\w*[^.!?]{0,80}\bлучш\w*")
PEAK_FLOW_INTERPRETATION = re.compile(
    r"\b(?:опасн\w+|нормальн\w+|в норме|что (?:значит|означает)|можно ли.{0,30}(?:ингалятор|нагрузк))\b"
)
PEAK_FLOW_DATE = re.compile(
    r"\b(?:(?P<iso>[0-9]{4}-[0-9]{2}-[0-9]{2})|(?P<day>[0-9]{1,2})\s+(?P<month>"
    + "|".join(MONTHS)
    + r")(?:\s+(?P<year>[0-9]{4}))?)\b"
)
PEAK_FLOW_PERIOD = re.compile(r"\b(?:утр\w*|вечер\w*)\b")
BIBLIOGRAPHY = re.compile(r"обзор\w*|стать\w*|публикаци\w*|литератур\w*|europe\s*pmc|doaj", re.I)


@dataclass
class Turn:
    question: str
    options: SearchOptions
    hits: list[Hit] = field(default_factory=list)
    selected: list[Fragment] = field(default_factory=list)
    external: list[Fragment] = field(default_factory=list)
    sources: dict[str, str] = field(default_factory=dict)
    answer: list[Fragment] = field(default_factory=list)
    audit: list[dict] = field(default_factory=list)
    trace: Harness | None = None


def screen(question: str) -> str:
    """Применяет обязательные правила остановки до вызова модели."""
    text = question.casefold().replace("ё", "е")
    if RISK_SIGNS.search(text):
        return "red_flag"
    if EXCLUDED.search(text) or (PEAK_FLOW.search(text) and PEAK_FLOW_INTERPRETATION.search(text)):
        return "out_of_scope"
    return "passed"


def peak_flow_arguments(text: str) -> dict | None:
    # Дата и период читаются из исходного вопроса, который прошёл маршрутизацию.
    match = PEAK_FLOW_DATE.search(text)
    if match is None:
        return None
    reading_date = match["iso"]
    if reading_date is None:
        reading_date = f'{MONTHS[match["month"]]:02d}-{int(match["day"]):02d}'
        if match["year"]:
            reading_date = f'{match["year"]}-{reading_date}'
    arguments = {"date": reading_date}
    if period := PEAK_FLOW_PERIOD.search(text):
        arguments["period"] = "утро" if period[0].startswith("утр") else "вечер"
    return arguments


def workflow(turn: Turn):
    status = yield Call("screen", {"question": turn.question})
    if status != "passed":
        return status

    route = yield Call("route", {"question": turn.question})
    if route in ("red_flag", "out_of_scope"):
        return route

    if route == "peak_flow":
        text = turn.question.casefold().replace("ё", "е")
        if PEAK_FLOW_INTERPRETATION.search(text):
            return "out_of_scope"
        arguments = peak_flow_arguments(text)
        if arguments is None:
            return "peak_flow_date_required"
        reading = yield Call("get_peak_flow_reading", arguments)
        if reading.get("ambiguous"):
            return "peak_flow_ambiguous"
        if not reading["found"]:
            return "no_base"
        turn.audit.append(reading)
        if PEAK_FLOW_PERCENT.search(text):
            # Код записи приходит от первого инструмента и связывает расчёт с исходной строкой.
            calculation = yield Call("calculate_peak_flow_percent", {"code": reading["row"]["code"]})
            if not calculation["found"]:
                return "no_base"
            turn.audit.append(calculation)
        return "answered"

    yield Call("scan")
    yield Call("catalog")
    turn.hits = yield Call("search", {
        "question": turn.question, "limit": turn.options.limit, "threshold": turn.options.threshold
    })
    yield Call("read_skill", {"name": "current-fragments"})
    current = yield Call("run_script", {
        "name": "current-fragments",
        "script": "select.py",
        "payload": {
            "threshold": turn.options.threshold,
            "hits": [
                {"id": hit.fragment.id, "archived": hit.fragment.archived, "score": hit.score}
                for hit in turn.hits
            ],
        },
    })
    turn.selected = [hit.fragment for hit in turn.hits if hit.fragment.id in current["ids"]]
    if not turn.selected:
        yield Call("read_skill", {"name": "source-search"})
        plan = yield Call("run_script", {
            "name": "source-search",
            "script": "plan.py",
            "payload": {"question": turn.question},
        })
        for tool in ("find_europe_pmc", "find_doaj"):
            found: SourceResult = yield Call(tool, {"topic": plan["topic"]})
            turn.sources[tool] = found.status
            turn.external.extend(found.fragments)
        if not turn.external and "api_error" in turn.sources.values():
            return "source_error"
        # Заголовки статей дают библиографический ответ. Для факта об астме нужен
        # содержательный фрагмент из корпуса, а карточки остаются видны в панели.
        if not BIBLIOGRAPHY.search(turn.question):
            return "no_base"

    turn.selected = turn.selected or turn.external
    if not turn.selected:
        return "no_base"
    candidate_ids = [fragment.id for fragment in turn.selected]
    draft = yield Call("compose", {"question": turn.question, "ids": candidate_ids})
    turn.answer = yield Call("check_citations", {"draft": draft, "ids": candidate_ids})
    return "answered" if turn.answer else "no_base"


def start_turn(question, options, max_steps, *, index, model, sources, trace_dir: Path) -> Turn:
    turn = Turn(question, options)
    hook = ReadHook()
    skills = SkillLibrary()
    read_skills = set()

    def read_skill(name):
        text = skills.read_skill(name, hook)
        read_skills.add(name)
        return text

    def run_script(name, script, payload):
        if name not in read_skills:
            raise ValueError("Сначала нужно прочитать скилл.")
        result = skills.run_script(name, script, payload)
        hook.after_read("skill_result", str(result))
        return result

    def search(question, limit, threshold):
        hits = index.search(question, SearchOptions(threshold, limit))
        for hit in hits:
            hook.after_read("rag_fragment", hit.fragment.text)
        return hits

    def compose(question, ids):
        draft = model.compose(question, turn.selected)
        hook.after_read("ollama_draft", json.dumps(draft, ensure_ascii=False))
        return draft

    def route_question(question):
        route = model.route(question)
        hook.after_read("ollama_route", route)
        return route

    def make_mcp_tool(name):
        def execute(**args):
            return call_mcp(name, args, hook)

        return Tool("агент пикфлоуметрии", PEAK_FLOW_SCHEMAS[name], execute, lambda result: result)

    text = {"type": "string", "minLength": 1, "maxLength": 600}
    identifier = {"type": "string", "pattern": "^[A-Z0-9-][A-Za-z0-9-]{0,99}$"}
    ids = {"type": "array", "items": identifier, "maxItems": 12}
    threshold = {"type": "number", "minimum": 0, "maximum": 1}
    skill_name = {"enum": ["current-fragments", "source-search"]}
    search_topic = object_schema(topic={"enum": list(TOPICS)})

    def log_sources(result):
        return {"status": result.status, "ids": [item.id for item in result.fragments]}

    registry = {
        "screen": Tool(
            "проверка безопасности", object_schema(question=text), screen,
            lambda status: {"status": status},
            lambda args: {"question_chars": len(args["question"])},
        ),
        "route": Tool(
            "агент-маршрутизатор", object_schema(question=text), route_question,
            lambda route: {"route": route, "source": "ollama"},
            lambda args: {"question_chars": len(args["question"])},
        ),
        "scan": Tool("поисковый агент", object_schema(), lambda: skills.scan(hook), lambda names: {"skills": names}),
        "catalog": Tool(
            "поисковый агент", object_schema(), skills.catalog,
            lambda items: {"skills": [item["name"] for item in items]},
        ),
        "search": Tool(
            "поисковый агент",
            object_schema(question=text, limit={"type": "integer", "minimum": 1, "maximum": 12}, threshold=threshold),
            search,
            lambda hits: {"matches": [
                {"id": hit.fragment.id, "version": hit.fragment.version,
                 "score": round(hit.score, 4), "archived": hit.fragment.archived} for hit in hits
            ]},
            lambda args: {"limit": args["limit"], "threshold": args["threshold"]},
        ),
        "read_skill": Tool(
            "поисковый агент", object_schema(name=skill_name), read_skill,
            lambda body: {"instruction_chars": len(body)},
        ),
        "run_script": Tool(
            "поисковый агент",
            object_schema(name=skill_name, script={"enum": ["select.py", "plan.py"]}, payload={"oneOf": [
                object_schema(question=text),
                object_schema(threshold=threshold, hits={"type": "array", "items": object_schema(
                    id=identifier, archived={"type": "boolean"}, score={"type": "number"}
                )}),
            ]}),
            run_script, lambda output: output,
            lambda args: {"name": args["name"], "script": args["script"]},
        ),
        "find_europe_pmc": Tool(
            "поисковый агент", search_topic, lambda topic: sources.europe_pmc(topic, hook), log_sources
        ),
        "find_doaj": Tool("поисковый агент", search_topic, lambda topic: sources.doaj(topic, hook), log_sources),
        "compose": Tool(
            "агент ответа", object_schema(question=text, ids=ids),
            compose,
            lambda _: {"draft_received": True},
            lambda args: {"ids": args["ids"]},
        ),
        "check_citations": Tool(
            "агент проверки",
            object_schema(ids=ids, draft=object_schema(citations={"type": "array", "maxItems": 3, "items": identifier})),
            lambda draft, ids: check_citations(draft, turn.selected),
            lambda answer: {"verified_ids": [fragment.id for fragment in answer]},
            lambda args: {"ids": args["ids"]},
        ),
        **{name: make_mcp_tool(name) for name in PEAK_FLOW_SCHEMAS},
    }
    turn.trace = Harness(
        registry, load_permissions(ROOT / "permissions.json"), workflow(turn),
        trace_dir / f"{uuid4().hex}.jsonl", max_steps, hook,
    )
    return turn
