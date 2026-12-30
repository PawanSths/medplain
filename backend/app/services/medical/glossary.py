"""Curated glossary and laboratory-test catalogue, loaded from packaged data."""
from __future__ import annotations

import json
import re
from functools import cached_property, lru_cache
from pathlib import Path

from pydantic import BaseModel

DATA = Path(__file__).resolve().parents[2] / "data"


class Source(BaseModel):
    name: str
    title: str
    url: str


class Nepali(BaseModel):
    term: str
    simple: str


class Term(BaseModel):
    id: str
    term: str
    aliases: list[str]
    category: str
    simple: str
    detail: str
    refers_to: str
    why_used: str
    example: str
    related: list[str]
    sources: list[Source]
    ne: Nepali


class LabTest(BaseModel):
    id: str
    name: str
    aliases: list[str]
    panel: str
    loinc: str | None
    glossary_id: str
    units: list[str]


class Glossary:
    def __init__(self) -> None:
        raw = json.loads((DATA / "glossary.json").read_text(encoding="utf-8"))
        self.version: str = raw["version"]
        self.reviewed: str = raw["reviewed"]
        self.terms = [Term.model_validate(t) for t in raw["terms"]]
        self.by_id = {t.id: t for t in self.terms}

    @cached_property
    def by_name(self) -> dict[str, Term]:
        out: dict[str, Term] = {}
        for t in self.terms:
            for n in (t.term, *t.aliases, t.ne.term):
                out.setdefault(norm(n), t)
        return out

    def search(self, query: str = "", category: str | None = None, letter: str | None = None) -> list[Term]:
        q = norm(query)
        scored: list[tuple[int, str, Term]] = []
        for t in self.terms:
            if category and t.category != category:
                continue
            if letter and not t.term.upper().startswith(letter.upper()):
                continue
            names = [norm(n) for n in (t.term, *t.aliases, t.ne.term)]
            if not q or q in names:
                rank = 0
            elif any(n.startswith(q) for n in names):
                rank = 1
            elif len(q) >= 3 and any(q in n for n in names):
                rank = 2
            elif len(q) >= 4 and q in norm(t.simple):
                rank = 3
            else:
                continue
            scored.append((rank, t.term.lower(), t))
        return [t for *_, t in sorted(scored, key=lambda x: x[:2])]


def norm(s: str) -> str:
    s = re.sub(r"[^\w%\u0900-\u097f]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


@lru_cache
def glossary() -> Glossary:
    return Glossary()


@lru_cache
def lab_tests() -> dict[str, LabTest]:
    raw = json.loads((DATA / "lab_tests.json").read_text(encoding="utf-8"))
    return {t["id"]: LabTest.model_validate(t) for t in raw["tests"]}


@lru_cache
def lab_index() -> dict[str, str]:
    out: dict[str, str] = {}
    for t in lab_tests().values():
        for n in (t.name, *t.aliases):
            key = norm(n)
            if out.setdefault(key, t.id) != t.id:
                raise ValueError(f"alias {key!r} is used by two tests")
    return out
