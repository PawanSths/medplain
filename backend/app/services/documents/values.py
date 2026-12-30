"""Deterministic reading of numbers, units, flags and printed reference ranges."""
from __future__ import annotations

import re
from dataclasses import dataclass

NUM = r"\d+(?:,\d{2,3})*(?:\.\d+)?|\.\d+"
_PLAIN = re.compile(r"^(<=|>=|[<>≤≥])?\s*(\d+(?:\.\d+)?|\.\d+)$")
_GROUPED = re.compile(r"^(<=|>=|[<>≤≥])?\s*((?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d+)?)$")


@dataclass(frozen=True)
class Number:
    value: float
    comparator: str = ""  # "", "<", "<=", ">", ">="


def parse_number(text: str) -> Number | None:
    """Parse a result exactly as printed. Anything ambiguous returns None (never a guess)."""
    t = text.strip().rstrip("*").strip()
    m = _PLAIN.match(t) or _GROUPED.match(t)
    if not m:
        return None
    comp = {"≤": "<=", "≥": ">="}.get(m.group(1) or "", m.group(1) or "")
    return Number(float(m.group(2).replace(",", "")), comp)


def looks_like_value(token: str) -> bool:
    """Numeric-looking, including OCR confusions such as '1O.5' that need review."""
    t = token.strip("*").strip()
    if parse_number(t) is not None:
        return True
    return bool(re.fullmatch(r"[<>≤≥]?[\dOoIl|SB.,]*\d[\dOoIl|SB.,]*", t)) and len(t) >= 2


# ---------------------------------------------------------------- units
_UNITS: dict[str, tuple[str, ...]] = {
    "g/dL": ("g/dl", "gm/dl", "gms/dl", "g/100ml", "gm%", "g%"),
    "g/L": ("g/l", "gm/l"),
    "mg/dL": ("mg/dl", "mgs/dl", "mg/100ml", "mg%"),
    "mg/L": ("mg/l",),
    "mmol/L": ("mmol/l", "mmol/lt", "mmoles/l"),
    "mmol/mol": ("mmol/mol",),
    "umol/L": ("umol/l", "micromol/l", "mcmol/l"),
    "mEq/L": ("meq/l",),
    "U/L": ("u/l", "iu/l", "units/l", "u/lt"),
    "%": ("%", "percent"),
    "fL": ("fl", "femtoliter", "cu.micron"),
    "pg": ("pg", "picogram", "picograms"),
    "10^3/uL": ("10^3/ul", "10^3/mm3", "10^3/cumm", "k/ul", "thou/ul", "thou/mm3", "thousand/ul", "10^3/mm^3", "103/ul", "10e3/ul"),
    "10^5/uL": ("lakh/cumm", "lakhs/cumm", "lakhs/ul", "lac/cumm", "lacs/cumm", "10^5/ul", "lakh/ul"),
    "10^6/uL": ("10^6/ul", "m/ul", "mill/cumm", "million/cumm", "millions/cumm", "mil/ul", "million/ul", "mill/mm3", "10^6/mm3", "10^6/cumm", "106/ul", "10e6/ul", "mill/ul"),
    "10^9/L": ("10^9/l", "109/l", "10e9/l", "g/l*"),
    "10^12/L": ("10^12/l", "1012/l", "10e12/l", "t/l"),
    "/uL": ("/ul", "/cumm", "/mm3", "cells/ul", "cells/cumm", "cells/mm3", "/cu.mm", "cells/cu.mm", "/mm^3"),
    "L/L": ("l/l",),
    "mm/hr": ("mm/hr", "mm/h", "mm/1sthr", "mm/1sthour", "mm/hour"),
    "uIU/mL": ("uiu/ml", "ulu/ml", "uu/ml", "microiu/ml", "mciu/ml"),
    "mIU/L": ("miu/l", "mlu/l", "mu/l"),
    "ng/dL": ("ng/dl",),
    "ng/mL": ("ng/ml",),
    "pg/mL": ("pg/ml",),
    "pmol/L": ("pmol/l",),
    "nmol/L": ("nmol/l",),
    "mL/min/1.73m2": ("ml/min/1.73m2", "ml/min/1.73m^2", "ml/min/1.73sqm", "ml/min/1.73sq.m", "ml/min/1.73"),
    "mL/min": ("ml/min",),
    "sec": ("sec", "seconds", "secs"),
    "ratio": ("ratio",),
}
_UNIT_LOOKUP = {v: canon for canon, variants in _UNITS.items() for v in variants if not v.endswith("*")}


def _unit_key(raw: str) -> str:
    s = raw.strip().strip("()[]").lower()
    for a, b in (("µ", "u"), ("μ", "u"), ("²", "2"), ("³", "^3"), ("⁶", "^6"), ("⁹", "^9"), ("¹²", "^12"), ("×", "x"), (" ", ""), ("**", "^")):
        s = s.replace(a, b)
    s = re.sub(r"^[x*](?=10)", "", s)
    s = re.sub(r"^10\*", "10^", s)
    return s.rstrip(".")


def normalize_unit(raw: str) -> str | None:
    """Canonical spelling of a recognised unit. Values are never converted."""
    return _UNIT_LOOKUP.get(_unit_key(raw)) if raw.strip() else None


# ---------------------------------------------------------------- flags
_FLAGS = {"h": "H", "high": "H", "hi": "H", "↑": "H", "hh": "HH", "l": "L", "low": "L", "lo": "L", "↓": "L", "ll": "LL", "a": "A", "abnormal": "A", "abn": "A", "*": "*", "n": "N", "normal": "N", "crit": "C", "critical": "C", "borderline": "B"}


def normalize_flag(raw: str) -> str | None:
    return _FLAGS.get(raw.strip().strip("()[]").lower())


# ---------------------------------------------------------------- ranges
@dataclass(frozen=True)
class Range:
    kind: str  # between | max | min | multiple | missing | unclear
    low: float | None = None
    high: float | None = None
    low_inclusive: bool = True
    high_inclusive: bool = True


_BETWEEN = re.compile(rf"({NUM})\s*(?:-|–|—|~|to)\s*({NUM})", re.I)
_ONE = re.compile(rf"(<=|>=|[<>≤≥]|less\s+than|more\s+than|greater\s+than|up\s*to|upto|below|under|above|over)\s*({NUM})", re.I)
_POWER = re.compile(r"[x×*]?\s*10\s*(?:\^\s*\d+|[³⁶⁹]|¹²)\s*(?:/\s*\w+)?|/\s*1\.73\s*(?:m\s*[2²]?|sq\.?\s*m)?|(?:/|per)\s*100\s*ml", re.I)
_GROUP_WORDS = re.compile(r"\b(?:m|f|male|female|men|women|adult|adults|child|children|pregnan\w*|years?|yrs?|months?|newborn|trimester|borderline|desirable|optimal|prediabet\w*|diabet\w*)\b", re.I)


def _f(s: str) -> float:
    return float(s.replace(",", ""))


def parse_range(text: str) -> Range:
    t = _POWER.sub(" ", text).strip().strip("()[]")
    if not re.search(r"\w", t) or t.lower() in {"na", "n/a", "nil", "not established", "not available", "none"}:
        return Range("missing")
    betweens = list(_BETWEEN.finditer(t))
    rest = _BETWEEN.sub(" ", t)
    ones = list(_ONE.finditer(rest))
    count = len(betweens) + len(ones)
    if count > 1:
        return Range("multiple")
    leftover = _ONE.sub(" ", rest)
    if count == 0 or re.search(r"\d", re.sub(r"\bm2\b", "", leftover)):
        return Range("unclear")
    # A range that applies only to one named group cannot be assumed to fit this person.
    if re.search(r"\b(?:male|female|men|women|m|f)\b\s*:?", leftover, re.I) or re.search(r"\b(?:pregnan\w*|child\w*|newborn)\b", leftover, re.I):
        return Range("multiple")
    if betweens:
        lo, hi = _f(betweens[0].group(1)), _f(betweens[0].group(2))
        return Range("between", lo, hi) if lo < hi else Range("unclear")
    word, num = re.sub(r"\s+", " ", ones[0].group(1).lower()), _f(ones[0].group(2))
    if word in {"<", "less than", "below", "under"}:
        return Range("max", high=num, high_inclusive=False)
    if word in {"<=", "≤", "up to", "upto"}:
        return Range("max", high=num)
    if word in {">", "more than", "greater than", "above", "over"}:
        return Range("min", low=num, low_inclusive=False)
    return Range("min", low=num)


def position(value: str, range_text: str) -> tuple[str, str]:
    """Compare a printed value with its printed range.

    Returns (position, reason): position is below | within | above | undetermined.
    """
    n, r = parse_number(value), parse_range(range_text)
    if r.kind != "between" and r.kind not in ("max", "min"):
        return "undetermined", {"missing": "missing_range", "multiple": "multiple_ranges"}.get(r.kind, "unclear_range")
    if n is None:
        return "undetermined", "non_numeric"
    v, lo, hi = n.value, r.low, r.high
    below = lo is not None and (v < lo or (v == lo and not r.low_inclusive))
    above = hi is not None and (v > hi or (v == hi and not r.high_inclusive))
    if n.comparator in ("<", "<="):
        if lo is not None and (v < lo or (v == lo and n.comparator == "<")):
            return "below", ""
        if lo is None and hi is not None and (v <= hi if n.comparator == "<" or r.high_inclusive else v < hi):
            return "within", ""
        return "undetermined", "limit_value"
    if n.comparator in (">", ">="):
        if hi is not None and (v > hi or (v == hi and n.comparator == ">")):
            return "above", ""
        if hi is None and lo is not None and (v >= lo if n.comparator == ">" or r.low_inclusive else v > lo):
            return "within", ""
        return "undetermined", "limit_value"
    return ("below" if below else "above" if above else "within"), ""


# ---------------------------------------------------------------- dates
_MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def parse_date(text: str) -> tuple[str, str | None] | None:
    """Return (text as printed, ISO date or None when day/month order is ambiguous)."""
    m = re.search(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b", text)
    if m:
        return m.group(0), _iso(int(m[1]), int(m[2]), int(m[3]))
    m = re.search(r"\b(\d{1,2})[\s-]*([A-Za-z]{3})[a-z]*[\s,-]*(\d{4})\b", text)
    if m and m[2].lower() in _MONTHS:
        return m.group(0), _iso(int(m[3]), _MONTHS[m[2].lower()], int(m[1]))
    m = re.search(r"\b([A-Za-z]{3})[a-z]*\s+(\d{1,2}),?\s+(\d{4})\b", text)
    if m and m[1].lower() in _MONTHS:
        return m.group(0), _iso(int(m[3]), _MONTHS[m[1].lower()], int(m[2]))
    m = re.search(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b", text)
    if m:
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        if a > 12:
            return m.group(0), _iso(y, b, a)
        if b > 12:
            return m.group(0), _iso(y, a, b)
        return m.group(0), _iso(y, a, b) if a == b else None
    return None


def _iso(y: int, m: int, d: int) -> str | None:
    from datetime import date

    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None
