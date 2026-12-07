"""Внешний поиск выдаёт только библиографические метаданные."""

import json
import re
from dataclasses import dataclass
from datetime import date
from html import unescape
from urllib.parse import quote, urlencode

import httpx

from astma_info.domain import Fragment
from astma_info.privacy import public_text
from astma_info.settings import ROOT

TOPICS = {
    "exercise": ("exercise", r"exercis|physical activ"),
    "smoke": ("smoke", r"smok|tobacco"),
    "air": ("air pollution", r"pollut|air quality"),
    "allergens": ("allergens", r"allergen|dust mite"),
    "thunderstorm": ("thunderstorm", r"thunderstorm"),
    "general": ("", r"asthma"),
}
EUROPE_PMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
DOAJ = "https://doaj.org/api/v4/search"


@dataclass(frozen=True)
class SourceResult:
    status: str
    fragments: list[Fragment]


def clean(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return public_text(re.sub(r"<[^>]+>", " ", unescape(value)))


def matching(title: str, topic: str) -> bool:
    title = title.casefold()
    return "asthma" in title and bool(re.search(TOPICS[topic][1], title))


def api_id(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[a-f0-9]{32,40}", value))


class SourceSearch:
    def __init__(self, mode: str):
        self.mode = mode

    def _get(self, url: str, label: str, hook, *, timeout: float = 8, **kwargs) -> dict:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            response = client.get(url, **kwargs)
            hook.after_read(label, response.text)
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError("Ответ каталога не является объектом JSON.")
            return data

    def _snapshot(self, topic: str, source: str, hook) -> SourceResult:
        text = (ROOT / "data" / "source_snapshot.json").read_text(encoding="utf-8")
        hook.after_read(source + "_snapshot", text)
        term = f"asthma {TOPICS[topic][0]}".strip()
        catalog = "Europe PMC" if source == "europe_pmc" else "DOAJ"
        url = (
            "https://europepmc.org/search?" + urlencode({"query": term})
            if source == "europe_pmc"
            else "https://doaj.org/search/articles?" + urlencode({"q": term})
        )
        fragments = [
            Fragment(
                f"DEMO-{source.upper().replace('_', '-')}-{topic.upper()}-{number}",
                catalog + " · вымышленный учебный снимок",
                "demo-v1",
                public_text(snippet),
                topic,
                url=url,
            )
            for number, snippet in enumerate(json.loads(text)[topic][source], 1)
        ]
        return SourceResult("snapshot", fragments)

    def europe_pmc(self, topic: str, hook) -> SourceResult:
        if self.mode == "snapshot":
            return self._snapshot(topic, "europe_pmc", hook)
        try:
            query = 'SRC:MED AND TITLE:asthma AND (PUB_TYPE:review OR PUB_TYPE:"systematic review")'
            if term := TOPICS[topic][0]:
                query += f' AND TITLE:"{term}"'
            response = self._get(
                EUROPE_PMC,
                "europe_pmc_api",
                hook,
                timeout=25,
                params={"query": query, "format": "json", "resultType": "lite", "pageSize": 8},
            )
            fragments = []
            for record in response.get("resultList", {}).get("result", [])[:8]:
                key, title = record.get("id"), clean(record.get("title"))
                if record.get("source") != "MED" or not isinstance(key, str) or not re.fullmatch(r"[0-9]{1,12}", key):
                    continue
                if "review" not in clean(record.get("pubType")).casefold() or not matching(title, topic):
                    continue
                year = str(record.get("pubYear", ""))
                fragments.append(Fragment(
                    f"EPMC-MED-{key}", "Europe PMC · обзор",
                    year if re.fullmatch(r"\d{4}", year) else date.today().isoformat(),
                    f"В Europe PMC найден обзор «{title}».",
                    topic, url=f"https://europepmc.org/article/MED/{key}",
                ))
            return SourceResult("live", fragments[:3])
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            return SourceResult("api_error", [])

    def doaj(self, topic: str, hook) -> SourceResult:
        if self.mode == "snapshot":
            return self._snapshot(topic, "doaj", hook)
        try:
            term = TOPICS[topic][0]
            expression = f'(asthma AND "{term}")' if term else "asthma"
            query = quote(f"bibjson.title:{expression}", safe="")
            response = self._get(f"{DOAJ}/articles/{query}", "doaj_api", hook, params={"pageSize": 8})
            fragments = []
            for record in response.get("results", [])[:8]:
                key, article = record.get("id"), record.get("bibjson", {})
                title = clean(article.get("title"))
                if not api_id(key) or not matching(title, topic):
                    continue
                journal = clean(article.get("journal", {}).get("title"))
                description = f"В DOAJ найдена статья «{title}»"
                if journal:
                    description += f" в журнале «{journal}»"
                year = str(article.get("year", ""))
                fragments.append(Fragment(
                    f"DOAJ-{key}", "DOAJ · статья по теме",
                    year if re.fullmatch(r"\d{4}", year) else date.today().isoformat(),
                    description + ".",
                    topic, url=f"https://doaj.org/article/{key}",
                ))
            return SourceResult("live", fragments[:3])
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            return SourceResult("api_error", [])
