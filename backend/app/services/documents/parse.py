"""Turn positioned words (from a PDF text layer or OCR) into structured results.

Rows are parsed in two independent ways: by column position when a table header
is found, and by token order. If they disagree the row is marked for review.
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from typing import Any

from . import checks
from .values import looks_like_value, normalize_flag, normalize_unit, parse_date, parse_range, position


@dataclass
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    conf: float | None = None
    row_y: float = 0.0  # vertical centre after skew correction

    def __post_init__(self) -> None:
        if not self.row_y:
            self.row_y = (self.y0 + self.y1) / 2


@dataclass
class Cell:
    words: list[Word]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def x0(self) -> float:
        return self.words[0].x0

    @property
    def x1(self) -> float:
        return self.words[-1].x1


@dataclass
class Row:
    cells: list[Cell]

    @property
    def words(self) -> list[Word]:
        return [w for c in self.cells for w in c.words]

    @property
    def text(self) -> str:
        return "  ".join(c.text for c in self.cells)


@dataclass
class Parsed:
    name: str
    value: str
    unit: str = ""
    range: str = ""
    flag: str = ""


@dataclass
class PageResult:
    results: list[dict[str, Any]] = field(default_factory=list)
    sections: list[dict[str, Any]] = field(default_factory=list)
    text: str = ""


HEADERS = {
    "name": {"test", "tests", "investigation", "investigations", "parameter", "parameters", "analyte", "description", "examination", "component", "test name"},
    "value": {"result", "results", "value", "observed", "observation", "your result", "finding"},
    "unit": {"unit", "units"},
    "range": {"reference", "range", "ref", "interval", "normal", "biological", "reference range", "limits"},
    "flag": {"flag", "status", "remark", "remarks", "abnormal"},
}
_NOT_RESULT = re.compile(
    r"\b(?:page|age|dob|date|phone|tel|fax|address|patient|sample\s*(?:no|id)|specimen|report(?:ed)?\s*(?:no|id|on|date)|collected|received|printed|doctor|referred|reg|registration|mrn|uhid|lab\s*(?:no|id)|pan|vat|email|www|ward|bed|time|method|note|street|road|box|version|sex|gender|accession|barcode|invoice|bill)\b",
    re.I,
)
_SAMPLE = re.compile(r"\b(?:urine|urinalysis|stool|faec\w+|fec\w+|csf|cerebrospinal|semen|sputum|saliva|pleural|ascitic)\b", re.I)
_SECTION = re.compile(r"\b(?:blood count|cbc|haematology|hematology|biochemistry|chemistry|lipid|kidney|renal|liver|hepatic|thyroid|glucose|sugar|diabet\w+|differential|electrolytes?|urine|urinalysis|stool|profile|panel|function tests?|immunology|serology)\b", re.I)
_QUALITATIVE = {"negative", "positive", "reactive", "non-reactive", "nonreactive", "non reactive", "nil", "trace", "present", "absent", "detected", "not detected", "pending", "normal", "abnormal", "clear", "yellow"}


def make_rows(words: list[Word]) -> list[Row]:
    words = [w for w in words if w.text.strip()]
    if not words:
        return []
    height = statistics.median(w.y1 - w.y0 for w in words) or 1
    rows: list[list[Word]] = []
    for w in sorted(words, key=lambda w: w.row_y):
        if rows and abs(w.row_y - statistics.mean(x.row_y for x in rows[-1])) < height * 0.55:
            rows[-1].append(w)
        else:
            rows.append([w])
    out = []
    for r in rows:
        r.sort(key=lambda w: w.x0)
        cells = [Cell([r[0]])]
        for prev, w in zip(r, r[1:], strict=False):
            if w.x0 - prev.x1 > height * 0.85:
                cells.append(Cell([w]))
            else:
                cells[-1].words.append(w)
        out.append(Row(cells))
    return out


def _header(row: Row) -> dict[str, tuple[float, float]] | None:
    cols: dict[str, tuple[float, float]] = {}
    for c in row.cells:
        if any(ch.isdigit() for ch in c.text):
            return None
        toks = set(re.findall(r"[a-z]+", c.text.lower()))
        full = " ".join(re.findall(r"[a-z]+", c.text.lower()))
        for kind, vocab in HEADERS.items():
            joined = kind not in cols and any(len(v) >= 5 and v in full.replace(" ", "") for v in vocab)  # "ObservedValue"
            if kind not in cols and (full in vocab or toks & vocab or joined):
                cols[kind] = (c.x0, c.x1)
                break
    return cols if "value" in cols and "name" in cols and len(cols) >= 2 else None


def _split_value(text: str) -> tuple[str, str, str]:
    """Split a result cell such as '11.2 g/dL L' into (value, unit, flag)."""
    toks = text.split()
    value = flag = ""
    unit: list[str] = []
    for i, t in enumerate(toks):
        m = re.fullmatch(r"([<>≤≥]?\d[\d.,]*)([HL*])", t)
        if not value and t in {"<", ">", "≤", "≥"} and i + 1 < len(toks):
            toks[i + 1] = t + toks[i + 1]
        elif not value and m:
            value, flag = m.group(1), m.group(2)
        elif not value and looks_like_value(t):
            value = t
        elif value and not flag and normalize_flag(t):
            flag = t
        elif not value and normalize_flag(t) and i == 0 and len(toks) > 1:
            flag = t
        elif value:
            unit.append(t)
        else:
            m2 = re.fullmatch(r"([<>≤≥]?\d[\d.,]*)(\D\S*)", t)
            if m2 and normalize_unit(m2.group(2)):
                value, unit = m2.group(1), [m2.group(2)]
    return value, " ".join(unit), flag


def _by_columns(row: Row, cols: dict[str, tuple[float, float]]) -> tuple[Parsed | None, dict[str, str]]:
    placed: dict[str, list[str]] = {k: [] for k in cols}
    for c in row.cells:
        def distance(k: str, c: Cell = c) -> float:
            a, b = cols[k]
            overlap = min(b, c.x1) - max(a, c.x0)
            return -overlap if overlap > 0 else max(a - c.x1, c.x0 - b)

        placed[min(cols, key=distance)].append(c.text)
    got = {k: " ".join(v).strip() for k, v in placed.items()}
    name, cell = got.get("name", ""), got.get("value", "")
    if not name or not cell or not re.search(r"[A-Za-z]{1,}", name):
        return None, got
    value, unit, flag = _split_value(cell)
    if not value:
        if cell.lower() not in _QUALITATIVE:
            return None, got
        value = cell
    rng, unit_col, flag_col = got.get("range", ""), got.get("unit", ""), got.get("flag", "")
    if "flag" not in cols and rng:  # flag printed after the range
        parts = rng.split()
        if len(parts) > 1 and normalize_flag(parts[-1]) and parse_range(" ".join(parts[:-1])).kind != "unclear":
            rng, flag_col = " ".join(parts[:-1]), parts[-1]
    return Parsed(name, value, unit_col or unit, rng, flag_col or flag), got


_RANGE_TEXT = re.compile(
    r"[(\[]?\s*(?:(?:<=|>=|[<>≤≥]|less than|more than|greater than|up\s?to|below|above)\s*\d[\d,.]*|\d[\d,.]*\s*(?:-|–|—|to)\s*\d[\d,.]*)\s*[)\]]?", re.I)


def _by_tokens(row: Row) -> Parsed | None:
    toks = [w.text for w in row.words]
    # Join a separated comparator with its number: "< 0.5".
    joined: list[str] = []
    for t in toks:
        if joined and joined[-1] in {"<", ">", "≤", "≥"} and re.match(r"\d", t):
            joined[-1] += t
        else:
            joined.append(t)
    start = None
    for i, t in enumerate(joined):
        if i and (looks_like_value(t) or re.fullmatch(r"[<>≤≥]?\d[\d.,]*[HL*]", t)):
            start = i
            break
    if start is None:
        return None
    name_toks = joined[:start]
    flag = ""
    if len(name_toks) > 1 and normalize_flag(name_toks[-1]) and name_toks[-1] in {"H", "L", "*", "HH", "LL", "↑", "↓"}:
        flag = name_toks.pop()
    name = " ".join(name_toks).strip(" :-.")
    if not re.search(r"[A-Za-z]", name):
        return None
    m = re.fullmatch(r"([<>≤≥]?\d[\d.,]*)([HL*])", joined[start])
    value = m.group(1) if m else joined[start]
    flag = flag or (m.group(2) if m else "")
    rest = joined[start + 1 :]
    if rest and rest[0] in {"-", "–", "to"}:  # the first number is itself a range
        return None
    tail = " ".join(rest)
    # Protect digits that belong to units before looking for a range.
    unit = ""
    um = re.match(r"(?:[(\[]\s*)?((?:[x×*]?\s?10\s?[\^³⁶⁹*e]?\s?\d{0,2}\s?/\s?\w+)|(?:mL/min(?:/1\.73\s?m\s?[2²^]*)?))", tail, re.I)
    if um and normalize_unit(um.group(1)):
        unit, tail = um.group(1), tail[um.end() :]
    rm = _RANGE_TEXT.search(tail)
    rng = ""
    if rm:
        rng = rm.group(0).strip()
        tail = tail[: rm.start()] + " " + tail[rm.end() :]
        if len(_RANGE_TEXT.findall(tail)):
            rng, tail = " ".join(rest), ""
        if rng.count("(") < rng.count(")"):
            rng = rng.replace(")", "")
    left = tail.split()
    keep = []
    for t in left:
        if not flag and normalize_flag(t) and len(t) <= 8 and normalize_unit(t) is None:
            flag = t
        else:
            keep.append(t)
    if not rng and (bare := next((t for t in keep if re.fullmatch(r"\d[\d.,]*", t)), None)):
        # A lone number here is probably a range that lost its symbol. Keep it, so it is flagged.
        rng = bare
        keep.remove(bare)
    if not unit:
        joined_unit = " ".join(keep)
        unit = joined_unit if normalize_unit(joined_unit) else next((t for t in keep if normalize_unit(t)), joined_unit if len(joined_unit) < 16 else "")
    return Parsed(name, value, unit, rng, flag)


def _value_missed(row: Row) -> Parsed | None:
    """A line that names a known test and prints a unit or range, but whose value the scan
    reader missed. It is kept without a value, so the reader is asked for it."""
    first = row.cells[0].text
    name, _, after = first.partition(":")
    rest = [after.strip(), *(c.text for c in row.cells[1:])]
    if not checks.match_test(name)[1]:
        return None
    rng = next((c for c in rest if _RANGE_TEXT.fullmatch(c.strip())), "")
    unit = next((c for c in rest if normalize_unit(c)), "")
    return Parsed(name.strip(), "", unit, rng) if rng or unit else None


def parse_page(words: list[Word], width: float, height: float, page: int, method: str) -> PageResult:
    rows = make_rows(words)
    page_out = PageResult(text="\n".join(r.text for r in rows))
    cols: dict[str, tuple[float, float]] | None = None
    section, sample_other = "", False
    for row in rows:
        head = _header(row)
        if head:
            cols = head
            continue
        if len(row.cells) == 1 and not re.search(r"\d", row.text.replace("25", "")) and _SECTION.search(row.text) and len(row.text) < 70:
            section = row.text
            sample_other = bool(_SAMPLE.search(section))
            page_out.sections.append({"title": section, "y": round(row.words[0].y0 / height, 4)})
            continue
        got: dict[str, str] = {}
        by_col = None
        if cols:
            by_col, got = _by_columns(row, cols)
            filled = {k for k, v in got.items() if v}
            if filled and filled <= {"range"} and page_out.results and page_out.results[-1]["_table"]:
                prev = page_out.results[-1]  # a reference range that continues on the next line
                prev["range"] = (prev["range"] + "; " + got["range"]).strip("; ")
                prev["raw_row"] += "\n" + row.text
                _refresh(prev)
                continue
        by_tok = _by_tokens(row)
        chosen = by_col or by_tok
        if chosen is None and method.startswith("ocr"):
            chosen = _value_missed(row)
        if chosen is None:
            continue
        test_id, exact = checks.match_test(chosen.name)
        if by_col and by_tok and test_id is None:
            alt, alt_exact = checks.match_test(by_tok.name)
            if alt and alt_exact:
                chosen, test_id, exact = by_tok, alt, alt_exact
        evidence = bool(chosen.range or normalize_unit(chosen.unit))
        if test_id is None and (not evidence or _NOT_RESULT.search(chosen.name) or len(chosen.name) > 60):
            continue
        if test_id is not None and not cols and not evidence and len(row.words) > 6:
            continue  # prose that happens to mention a test and a number
        other_sample = sample_other or bool(_SAMPLE.search(chosen.name))
        if other_sample:
            test_id, exact = None, False
        ws = row.words
        confs = [w.conf for w in ws if w.conf is not None]
        item: dict[str, Any] = {
            "page": page,
            "bbox": [round(min(w.x0 for w in ws) / width, 4), round(min(w.y0 for w in ws) / height, 4), round(max(w.x1 for w in ws) / width, 4), round(max(w.y1 for w in ws) / height, 4)],
            "section": section,
            "method": method,
            "confidence": round(min(confs), 3) if confs else None,
            "raw_row": row.text,
            "name": chosen.name, "value": chosen.value, "unit": chosen.unit, "range": chosen.range, "flag": chosen.flag,
            "test_id": test_id, "_exact": exact, "_sample": other_sample, "_table": bool(cols),
            "_layout": not (by_col and by_tok and by_col.value != by_tok.value),
        }
        if method.startswith("ocr"):
            _tidy(item)
        _refresh(item)
        page_out.results.append(item)
    if any(normalize_flag(r["flag"]) in ("H", "L", "HH", "LL") for r in page_out.results):
        for r in page_out.results:  # this laboratory prints flags, so one may have been missed here
            if not r["flag"] and position(r["value"], r["range"])[0] in ("above", "below"):
                r["reasons"].append("flag_not_read")
    return page_out


def _tidy(item: dict[str, Any]) -> None:
    """Remove specks read as punctuation. The untouched text stays in `raw_row`."""
    if re.fullmatch(r"[<>]?\d+\.\d+[.,']", item["value"]):
        item["value"] = item["value"][:-1]
    for k in ("unit", "flag"):
        item[k] = item[k].strip(" .,'`_-")


def _refresh(item: dict[str, Any]) -> None:
    item["reasons"] = checks.reasons(
        test_id=item["test_id"], exact_name=item["_exact"], value=item["value"], unit=item["unit"], range_text=item["range"],
        flag=item["flag"], confidence=item["confidence"], layout_ok=item["_layout"], unsupported_sample=item["_sample"])


_LAB = re.compile(r"\b(?:laborator(?:y|ies)|labs?|diagnostics?|hospital|clinic|patholog\w+|medical (?:center|centre)|health (?:center|centre))\b", re.I)


def metadata(page_texts: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"laboratory": None, "collected": None, "reported": None}
    lines = [ln for t in page_texts for ln in t.splitlines()]
    for ln in lines[:8]:
        if _LAB.search(ln) and not re.search(r"synthetic|not a real|lab\s*(?:no|id)", ln, re.I):
            out["laboratory"] = ln.strip()[:120]
            break
    for key, pat in (("collected", r"collect(?:ed|ion)|sample\s*date|drawn"), ("reported", r"report(?:ed)?\s*(?:date|on|:)|date\s*of\s*report|reported")):
        for ln in lines:
            m = re.search(pat, ln, re.I)
            if m and (d := parse_date(ln[m.end() : m.end() + 45])):
                out[key] = {"raw": d[0], "iso": d[1]}
                break
    return out
