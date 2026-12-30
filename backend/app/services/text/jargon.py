"""Medical term detection using the sourced glossary plus a small jargon list."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..medical.glossary import glossary

DATA = Path(__file__).resolve().parents[2] / "data"
# Everyday or ambiguous words that would create false matches.
_SKIP = {"k", "na", "ca", "cl", "tg", "t3", "t4", "stroke", "differential", "fasting", "infection", "infections", "blood sugar", "heart attack", "high blood pressure", "low blood pressure", "red blood cells", "white blood cells", "red blood cell", "white blood cell", "shortness of breath", "red cells", "acid reflux", "blood clot", "blood clots", "normal range"}


@lru_cache
def plain_words() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((DATA / "plain_words.json").read_text(encoding="utf-8"))
    return data


@lru_cache
def _pattern() -> tuple[re.Pattern[str], dict[str, str | None]]:
    lookup: dict[str, str | None] = {w: None for w in plain_words()["jargon"]}
    lookup.update({w: None for w in plain_words()["replacements"] if w in {"renal", "hepatic", "cardiac", "pulmonary", "cutaneous", "febrile", "afebrile", "pruritus", "emesis", "erythema", "etiology", "myalgia", "arthralgia", "syncope", "vertigo", "asymptomatic", "comorbidities"}})
    for t in glossary().terms:
        for name in (t.term, *t.aliases):
            lookup[name.lower()] = t.id
    keys = sorted((k for k in lookup if k not in _SKIP), key=len, reverse=True)
    return re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, keys)) + r")(?![\w])", re.I), lookup


def find_jargon(text: str) -> list[dict[str, Any]]:
    pattern, lookup = _pattern()
    found: dict[str, dict[str, Any]] = {}
    for m in pattern.finditer(text):
        key = m.group(1).lower()
        tid = lookup[key]
        # Short abbreviations must be written in capitals ("ALT", not "alt").
        if len(key) <= 3 and not m.group(1)[0].isupper():
            continue
        item = found.setdefault(key, {"text": m.group(1), "term_id": tid, "count": 0, "simple": None})
        item["count"] += 1
        if tid:
            item["simple"] = glossary().by_id[tid].simple
    return sorted(found.values(), key=lambda h: (-h["count"], h["text"].lower()))
