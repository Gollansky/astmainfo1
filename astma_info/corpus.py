"""Read Russian article translations and preserve PDF page references."""

from dataclasses import dataclass
from pathlib import Path
import re

import yaml

from astma_info.domain import Fragment

TEXT_LIMIT = 1000
PAGE_HEADER = re.compile(r"^=== Страница PDF (\d+) ===$", re.MULTILINE)


@dataclass(frozen=True)
class Passage:
    text: str
    page: int


def read_passages(path: Path) -> list[Passage]:
    """Page headers identify the source. Blank lines separate paragraphs."""
    if not path.is_file():
        raise ValueError(f"Не найден файл перевода {path}.")
    preface, *pages = PAGE_HEADER.split(path.read_text(encoding="utf-8-sig"))
    if preface.strip() or not pages:
        raise ValueError(f"В {path.name} нужен заголовок «=== Страница PDF N ===».")

    passages = []
    for page, body in zip(pages[::2], pages[1::2], strict=True):
        for paragraph in re.split(r"\n[ \t]*\n", body):
            if text := " ".join(paragraph.split()):
                passages.append(Passage(text, int(page)))
    if not passages:
        raise ValueError(f"В {path.name} нет текста для индексации.")
    return passages


def text_chunks(text: str):
    """Keep sentences together when they fit within the chunk limit."""
    current = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if current and len(current) + len(sentence) + 1 > TEXT_LIMIT:
            yield current
            current = ""
        while len(sentence) > TEXT_LIMIT:
            split_at = sentence.rfind(" ", 0, TEXT_LIMIT + 1)
            if split_at < 1:
                split_at = TEXT_LIMIT
            yield sentence[:split_at]
            sentence = sentence[split_at:].lstrip()
        if sentence:
            current = f"{current} {sentence}".strip()
    if current:
        yield current


def load_fragments(directory: Path) -> list[Fragment]:
    manifest = yaml.safe_load((directory / "articles.yml").read_text(encoding="utf-8"))
    fragments = []
    for article in manifest["articles"]:
        archived = article.get("archived", False)
        passages = read_passages(directory / "text" / article["file"])
        rules = article.get("answers", [])
        registered = set()
        for position, passage in enumerate(passages, 1):
            url = f"{article['url']}#page={passage.page}"
            section = f"Страница PDF {passage.page} · перевод"
            # Только просмотренные абзацы могут стать ответом в учебном чате.
            rule = next((item for item in rules if passage.text.startswith(item["paragraph_start"])), None)
            if rule:
                if len(passage.text) > TEXT_LIMIT:
                    raise ValueError(f"Фрагмент {rule['id']} превышает лимит {TEXT_LIMIT} символов.")
                registered.add(rule["id"])
            for part, text in enumerate(text_chunks(passage.text), 1):
                fragment_id = rule["id"] if rule else f"{article['id']}-P{position:04d}-{part}"
                fragments.append(Fragment(
                    fragment_id, article["source"], str(article["version"]), text,
                    rule["topic"] if rule else article["id"], archived=archived,
                    url=url, section=section, answerable=rule is not None,
                ))
        if missing := {rule["id"] for rule in rules} - registered:
            raise ValueError(f"В {article['file']} не найдены абзацы: {', '.join(sorted(missing))}.")

    if not fragments or len({fragment.id for fragment in fragments}) != len(fragments):
        raise ValueError("У фрагментов корпуса должны быть уникальные идентификаторы.")
    return fragments
