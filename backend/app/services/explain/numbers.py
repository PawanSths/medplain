"""Checks that numbers and units survive simplification."""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

from ..documents.values import normalize_unit

_DEV = str.maketrans("०१२३४५६७८९", "0123456789")
_NUM = re.compile(r"(?<![\w.])(?:\d+(?:,\d{2,3})*(?:\.\d+)?)(?!\w*\d)")
_MEASURE = re.compile(r"(\d+(?:,\d{2,3})*(?:\.\d+)?)\s*(%|[A-Za-zµμ]+(?:/[A-Za-z0-9.^]+)*)")


def numbers(text: str) -> Counter[str]:
    t = re.sub(r"\b1\.73\s*m\S*", " ", text.translate(_DEV))
    t = re.sub(r"(?m)^\s*\d{1,2}[.)]\s", " ", t)  # list numbering
    # Names such as T4, B12 or A1c contain digits but are not measurements.
    return Counter(n.replace(",", "") for n in _NUM.findall(re.sub(r"\b[A-Za-z]+\d+\w*", " ", t)))


def measures(text: str) -> set[tuple[str, str]]:
    out = set()
    for n, u in _MEASURE.findall(text.translate(_DEV)):
        canon = normalize_unit(u)
        if canon:
            out.add((n.replace(",", ""), canon))
    return out


def check(original: str, simplified: str) -> dict[str, Any]:
    """`added` numbers are never acceptable; `missing` ones are shown to the reader."""
    a, b = numbers(original), numbers(simplified)
    added = sorted(set(b) - set(a))
    missing = sorted(set(a) - set(b))
    units_changed = sorted({f"{n} {u}" for n, u in measures(simplified) if (n, u) not in measures(original) and any(n == m for m, _ in measures(original))})
    return {"ok": not added and not missing and not units_changed, "added": added, "missing": missing, "units_changed": units_changed}
