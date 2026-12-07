from dataclasses import dataclass

DEFAULT_THRESHOLD = 0.55


@dataclass(frozen=True)
class Fragment:
    id: str
    source: str
    version: str
    text: str
    provision: str
    archived: bool = False
    url: str | None = None
    section: str = ""
    answerable: bool = True


@dataclass(frozen=True)
class Hit:
    fragment: Fragment
    score: float


@dataclass(frozen=True)
class SearchOptions:
    threshold: float = DEFAULT_THRESHOLD
    limit: int = 6
