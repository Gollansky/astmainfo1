"""Трасса получает проекции по схеме, от текста сохраняется только статистика чтения."""

import re
from dataclasses import dataclass, field

PERSONAL = re.compile(
    r"\b[\w.+-]+@[\w.-]+\.[a-zа-я]{2,}\b"
    r"|(?<!\w)(?:\+?[78][ -]?)?(?:\(\d{3}\)|\d{3})[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?!\w)",
    re.IGNORECASE,
)


@dataclass
class ReadHook:
    events: list[dict] = field(default_factory=list)

    def after_read(self, source: str, text: str) -> None:
        # Не сохраняем текст даже после очистки: регулярные выражения не распознают все ПД.
        self.events.append(
            {"source": source, "characters": len(text), "possible_contacts": len(PERSONAL.findall(text))}
        )

    def take(self) -> list[dict]:
        events, self.events = self.events, []
        return events


def public_text(text: str) -> str:
    return " ".join(PERSONAL.sub("[скрыто]", text).split())[:400]
