"""Веб-чат и наблюдение за одним ходом harness."""

import json
from html import escape

import streamlit as st

from astma_info.agents import Turn, start_turn
from astma_info.demo import EXAMPLES
from astma_info.domain import DEFAULT_THRESHOLD, Fragment, SearchOptions
from astma_info.harness import MESSAGES
from astma_info.index import VectorIndex
from astma_info.ollama import Ollama
from astma_info.settings import RUNTIME, Settings
from astma_info.sources import SourceSearch

st.set_page_config(page_title="astma-info · Повседневная жизнь при астме", layout="wide")


@st.cache_resource
def resources(settings: Settings):
    model = Ollama(settings)
    return VectorIndex(RUNTIME / "vectors", model.embed, settings.embed_model), model


def cite(fragment_id: str) -> str:
    safe = escape(fragment_id, quote=True)
    return f'<a href="#fragment-{safe}">[{safe}]</a>'


def anchor(fragment_id: str) -> None:
    st.html(f'<div id="fragment-{escape(fragment_id, quote=True)}"></div>')


def render_peak_flow_result(item: dict) -> None:
    source = cite(item["fragment_id"])
    if "row" in item:
        row = item["row"]
        st.dataframe(
            [{"Код": row["code"], "Дата": row["date"], "Время": row["time"], "ПСВ, л/мин": row["pef_l_min"]}],
            hide_index=True,
        )
        st.html(f"<p>Учебный замер {source}</p>")
    else:
        percent = f'{item["percent"]:.1f}'.replace(".", ",")
        st.html(
            f'<p><b>{percent}%</b> от личного лучшего значения '
            f'({item["personal_best_l_min"]} л/мин). {source}</p>'
        )


def render_assistant(turn: Turn) -> None:
    trace = turn.trace
    stop = trace.stop
    if stop.reason == "answered":
        for fragment in turn.answer:
            st.html(f"<p>{escape(fragment.text)} {cite(fragment.id)}</p>")
        for item in turn.audit:
            render_peak_flow_result(item)
    elif stop.reason in {"out_of_scope", "no_base"}:
        st.write("нет в базе")

    if stop.reason != "answered":
        status = f"Шаг {stop.step} · {stop.agent} / {stop.tool}"
        message = MESSAGES[stop.reason]
        if trace.pending is not None:
            st.warning(f"{message}  \n{status}")
            approve, decline = st.columns(2)
            with approve:
                if st.button("Разрешить один вызов", key=f"allow_{trace.trace_path.stem}", type="primary"):
                    with st.spinner("Поиск в каталоге…"):
                        trace.run(approval=True)
                    st.rerun()
            with decline:
                if st.button("Отклонить и остановить", key=f"deny_{trace.trace_path.stem}"):
                    trace.run(approval=False)
                    st.rerun()
        else:
            st.info(f"{message}  \nОстановка · {status}")


def render_fragment(fragment: Fragment, detail: str, expanded: bool) -> None:
    anchor(fragment.id)
    with st.expander(f"{fragment.id} · v{fragment.version} · {detail}", expanded=expanded):
        st.caption(fragment.source)
        if fragment.section:
            st.caption(fragment.section.removesuffix(" · перевод"))
        st.html(f"<p>{escape(fragment.text)}</p>")
        if fragment.url:
            st.link_button("Открыть источник", fragment.url)


def render_evidence(turn: Turn) -> None:
    selected = {fragment.id for fragment in turn.selected}
    cited = {fragment.id for fragment in turn.answer}
    if not turn.audit:
        st.caption(f"Косинусное сходство · порог {turn.options.threshold:.2f} · top‑k {turn.options.limit}")
    if turn.hits:
        for hit in turn.hits:
            fragment = hit.fragment
            if fragment.archived:
                status = "архив"
            elif fragment.id in cited:
                status = "в ответе"
            elif fragment.id in selected:
                status = "в контексте модели"
            elif hit.score < turn.options.threshold:
                status = "ниже порога"
            else:
                status = "найден"
            render_fragment(fragment, f"{hit.score:.3f} · {status}", fragment.id in cited)
    elif not turn.audit:
        st.caption("Нет результатов векторного поиска для этого хода.")

    if turn.sources:
        st.markdown("**Поиск в каталогах**")
        labels = {
            "snapshot": "учебный снимок", "live": "живой запрос",
            "api_error": "API недоступен",
        }
        for tool, status in turn.sources.items():
            catalog = "Europe PMC" if tool == "find_europe_pmc" else "DOAJ"
            st.caption(f"{catalog} · {labels[status]}")
    for fragment in turn.external:
        status = "в ответе" if fragment.id in cited else "метаданные"
        render_fragment(fragment, status, fragment.id in cited)
    if turn.trace.stop.reason == "answered":
        for item in turn.audit:
            anchor(item["fragment_id"])
            with st.expander(f'{item["fragment_id"]} · {item["version"]} · MCP'):
                st.caption("Учебные данные пикфлоуметрии")
                st.json(item, expanded=False)


def render_trace(turn: Turn) -> None:
    trace = turn.trace
    stop = trace.stop
    st.caption(f"Шаг {stop.step} · {stop.tool} · {MESSAGES[stop.reason]}")
    data = trace.trace_path.read_text(encoding="utf-8")
    for row in trace.rows:
        status = f' · {row["stop_reason"]}' if row["stop_reason"] else ""
        with st.expander(f'{row["step"]} · {row["agent"]} / {row["tool"]}{status}'):
            st.json(row, expanded=True)
    st.download_button("Скачать JSONL", data, "astma-info-trace.jsonl", mime="application/x-ndjson")


def main() -> None:
    # Первое чтение загружает верхнеуровневые секреты Community Cloud в окружение.
    try:
        st.secrets.to_dict()
    except FileNotFoundError:
        pass
    settings = Settings.from_env()
    turns = st.session_state.setdefault("turns", [])
    latest = turns[-1] if turns else None
    waiting = latest is not None and latest.trace.pending is not None
    prompt = None

    with st.sidebar:
        st.header("Настройки поиска")
        threshold = st.slider("Минимальное косинусное сходство", 0.0, 1.0, DEFAULT_THRESHOLD, 0.01)
        top_k = st.slider("Число найденных фрагментов", 1, 12, 6)
        max_steps = st.slider("Лимит шагов harness", 1, 24, 18)
        st.caption(f"Локальная модель · {settings.chat_model}")
        st.divider()
        st.subheader("Демо")
        for example in EXAMPLES:
            if st.button(example.label, width="stretch", disabled=waiting):
                prompt = example.question
                if example.threshold is not None:
                    threshold = example.threshold

    st.title("astma-info")
    chat, panel = st.columns([1.55, 1], gap="large")

    with chat:
        st.subheader("Чат")
        chat_input = st.chat_input("Спросите о повседневной жизни при астме", disabled=waiting, max_chars=600)
        question = (prompt or chat_input or "").strip()
        if question and not waiting:
            index, model = resources(settings)
            turn = start_turn(
                question, SearchOptions(threshold, top_k), max_steps,
                index=index, model=model, sources=SourceSearch(settings.source_mode),
                trace_dir=RUNTIME / "traces",
            )
            turns.append(turn)
            with st.spinner("Обрабатываю вопрос…"):
                turn.trace.run()
            st.rerun()

        if not turns:
            st.info("Задайте вопрос по теме или выберите сценарий в меню «Демо».")
        for turn in turns:
            with st.chat_message("user"):
                st.text(turn.question)
            with st.chat_message("assistant"):
                render_assistant(turn)

    with panel:
        st.subheader("Фрагменты и трасса")
        if not turns:
            st.caption("Здесь появятся найденные фрагменты и шаги обработки вопроса.")
            return
        if len(turns) == 1:
            inspected = turns[0]
        else:
            index = st.selectbox(
                "Ход диалога", list(range(len(turns) - 1, -1, -1)),
                key=f"inspect_{len(turns)}", format_func=lambda i: f"{i + 1} · {turns[i].question[:64]}",
            )
            inspected = turns[index]
        evidence, trace_tab = st.tabs(["Фрагменты", "Трасса"])
        with evidence:
            render_evidence(inspected)
        with trace_tab:
            render_trace(inspected)


if __name__ == "__main__":
    main()
