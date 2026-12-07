"""Ограниченный цикл вызовов. Остановленный генератор ждёт решения в UI."""

import json
import os
from collections.abc import Callable, Generator
from dataclasses import dataclass, field
from pathlib import Path

from jsonschema import Draft202012Validator

from astma_info.privacy import ReadHook

MESSAGES = {
    "answered": "Ответ проверен.",
    "no_base": "В подходящих фрагментах нет ответа.",
    "peak_flow_date_required": "Укажите дату учебного замера. Например, 12 ноября.",
    "peak_flow_ambiguous": "Найдено несколько замеров. Укажите год и время суток — утро или вечер.",
    "out_of_scope": "Вопрос за пределами справочника.",
    "red_flag": "Обнаружен возможный тревожный признак.",
    "approval_required": "Нужно разрешение на этот вызов.",
    "declined": "Пользователь отклонил вызов.",
    "denied": "Вызов запрещён файлом прав.",
    "unknown_tool": "Инструмент отсутствует в реестре.",
    "invalid_arguments": "Аргументы не соответствуют схеме инструмента.",
    "step_limit": "Достигнут лимит шагов.",
    "citation_failed": "Проверка текста и ссылок не пройдена.",
    "tool_error": "Ошибка инструмента. Проверьте настройки запуска и доступность сервиса.",
    "source_error": "Каталоги сейчас недоступны. Поиск не завершён.",
}


@dataclass(frozen=True)
class Call:
    tool: str
    args: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Tool:
    agent: str
    schema: dict
    execute: Callable
    log_result: Callable
    log_arguments: Callable = lambda args: args


@dataclass(frozen=True)
class Stop:
    reason: str
    step: int
    tool: str
    agent: str


class Harness:
    def __init__(
        self,
        registry: dict[str, Tool],
        permissions: dict[str, str],
        flow: Generator,
        trace_path: Path,
        max_steps: int,
        hook: ReadHook,
    ):
        self.registry = registry
        self.permissions = permissions
        self.flow = flow
        self.trace_path = trace_path
        self.max_steps = max_steps
        self.hook = hook
        self.rows: list[dict] = []
        self.stop: Stop | None = None
        self.pending: Call | None = None

    @property
    def finished(self) -> bool:
        return self.stop is not None and self.pending is None

    def _record(self, call: Call, result: dict, reason: str | None = None) -> None:
        tool = self.registry.get(call.tool)
        step = len(self.rows) + 1
        agent = tool.agent if tool else "harness"
        row = {
            "step": step,
            "agent": agent,
            "tool": call.tool if tool or call.tool == "harness" else "(unknown)",
            "arguments": tool.log_arguments(call.args) if tool and reason != "invalid_arguments" else {},
            "result": result,
            "reads": self.hook.take(),
            "stop_reason": reason,
        }
        self.trace_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.trace_path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.rows.append(row)
        self.stop = Stop(reason, step, row["tool"], agent) if reason else None

    def _finish(self, call: Call, reason: str) -> None:
        self._record(call, {}, reason)
        self.flow.close()

    def run(self, approval: bool | None = None) -> None:
        if self.finished or (self.pending is not None and approval is None):
            return
        call = self.pending if self.pending is not None else next(self.flow)
        self.pending = None
        if approval is False:
            self._finish(call, "declined")
            return
        while True:
            if len(self.rows) >= self.max_steps:
                self._finish(Call("harness"), "step_limit")
                return
            tool = self.registry.get(call.tool)
            if tool is None:
                self._finish(call, "unknown_tool")
                return
            valid = Draft202012Validator(tool.schema).is_valid(call.args)
            if not valid:
                self._finish(call, "invalid_arguments")
                return
            permission = self.permissions.get(call.tool, "deny")
            if permission == "deny":
                self._finish(call, "denied")
                return
            if permission == "ask" and approval is not True:
                self.pending = call
                self._record(call, {}, "approval_required")
                return
            # Разрешение одноразовое и не применяется к следующим вызовам.
            approval = None
            try:
                value = tool.execute(**call.args)
                result = tool.log_result(value)
            except Exception:
                self._finish(call, "citation_failed" if call.tool == "check_citations" else "tool_error")
                return
            try:
                next_call = self.flow.send(value)
            except StopIteration as done:
                self._record(call, result, done.value)
                return
            self._record(call, result)
            call = next_call


def load_permissions(path: Path) -> dict[str, str]:
    permissions = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(permissions, dict) or any(
        value not in ("allow", "ask", "deny") for value in permissions.values()
    ):
        raise ValueError("В permissions.json ожидаются права allow, ask или deny.")
    return permissions
