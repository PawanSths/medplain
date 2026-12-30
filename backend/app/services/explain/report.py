"""Template-based report explanation. Works without AI and never leaves the device.

Every number shown comes from the verified results; every definition comes from the
sourced glossary; every comparison uses only the range printed in the report.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from ..documents.checks import MUST_CHECK
from ..documents.values import normalize_unit, position
from ..medical.glossary import Term, glossary, lab_tests
from .strings import t


@dataclass(frozen=True)
class Verified:
    """One user-verified result, detached from the database."""

    id: str
    test_id: str | None
    name: str
    value: str
    unit: str
    range: str
    flag: str
    page: int | None
    status: str
    review_reasons: tuple[str, ...]

    @property
    def position(self) -> tuple[str, str]:
        return position(self.value, self.range)

    @property
    def term(self) -> Term | None:
        return glossary().by_id[lab_tests()[self.test_id].glossary_id] if self.test_id else None


def define(term: Term, lang: str, level: str) -> str:
    if lang == "ne":
        return term.ne.simple
    text = term.simple if level != "detailed" else f"{term.simple} {term.detail}"
    if level == "very_simple":
        text = term.simple.split(". ")[0].rstrip(".") + "."
    if lang == "en_ne":
        text += f" ({term.ne.term}: {term.ne.simple})"
    return text


def term_label(term: Term, lang: str) -> str:
    return term.term if lang == "en" else f"{term.term} — {term.ne.term}"


def explain_result(r: Verified, lang: str, level: str) -> dict[str, Any]:
    pos, why = r.position
    term = r.term
    limits = []
    if term is None:
        limits.append(t(lang, "limit_unknown"))
    if r.test_id and r.unit and normalize_unit(r.unit) not in lab_tests()[r.test_id].units:
        limits.append(t(lang, "limit_unit"))
    if pos in ("above", "below"):
        limits.append(t(lang, "limit_out"))
    elif pos == "within":
        limits.append(t(lang, "limit_in"))
    limits.append(t(lang, "limit_alone"))
    return {
        "id": r.id, "test_id": r.test_id, "name": r.name, "value": r.value, "unit": r.unit, "range": r.range, "flag": r.flag, "page": r.page,
        "position": pos, "position_text": t(lang, f"pos_{pos}") if pos != "undetermined" else t(lang, f"und_{why}"),
        "measures": define(term, lang, level) if term else None,
        "term": {"id": term.id, "label": term_label(term, lang)} if term else None,
        "limitations": limits if level != "very_simple" else limits[-2:],
        "sources": [s.model_dump() for s in term.sources] if term else [],
        "ai_text": None,
    }


def build(results: list[Verified], report_type: str, excluded: int, lang: str, level: str) -> dict[str, Any]:
    items = [explain_result(r, lang, level) for r in results]
    count = Counter(i["position"] for i in items)
    names = {k: ", ".join(i["name"] for i in items if i["position"] in v) for k, v in {"out": ("above", "below")}.items()}
    why = {r.id: r.position[1] for r in results}
    missing = [r.name for r in results if why[r.id] == "missing_range"]
    ranges = [r.name for r in results if why[r.id] in ("multiple_ranges", "unclear_range")]
    unknown = [r.name for r in results if r.term is None]
    uncertain = [r.name for r in results if set(r.review_reasons) & MUST_CHECK]
    gaps = []
    if missing:
        gaps.append(t(lang, "gap_missing_range", names=", ".join(missing)))
    if ranges:
        gaps.append(t(lang, "gap_ranges", names=", ".join(ranges)))
    if unknown:
        gaps.append(t(lang, "gap_unknown", names=", ".join(unknown)))
    if uncertain:
        gaps.append(t(lang, "gap_uncertain", names=", ".join(uncertain)))
    if excluded:
        gaps.append(t(lang, "gap_excluded", n=excluded))
    gaps += [t(lang, k) for k in ("gap_cause", "gap_history", "gap_verdict")]
    questions = [t(lang, "q_history")]
    if names["out"]:
        questions.append(t(lang, "q_out", names=names["out"]))
    if ranges or missing:
        questions.append(t(lang, "q_range", names=", ".join(ranges + missing)))
    questions += [t(lang, "q_repeat"), t(lang, "q_other")]
    terms: dict[str, Term] = {r.term.id: r.term for r in results if r.term}
    terms["reference-range"] = glossary().by_id["reference-range"]
    sources = {s.url: s.model_dump() for x in terms.values() for s in x.sources}
    return {
        "summary": [
            t(lang, "summary_kind", kind=t(lang, f"kind_{report_type}")),
            t(lang, "summary_count", n=len(items)),
            t(lang, "summary_positions", **{k: count.get(k, 0) for k in ("within", "above", "below", "undetermined")}),
            t(lang, "summary_no_verdict"),
        ],
        "ai_summary": None, "ai_notice": None,
        "results": items,
        "terms": [{"id": x.id, "term": x.term, "abbreviations": [a.upper() if len(a) <= 5 else a for a in x.aliases if len(a) <= 6 and " " not in a][:3], "label": term_label(x, lang), "simple": define(x, lang, "simple")} for x in terms.values()],
        "gaps": gaps, "questions": questions, "sources": list(sources.values()),
        "disclaimer": t(lang, "disclaimer"), "language": lang, "level": level, "generator": "template",
        "glossary_version": glossary().version, "translation_notice": lang != "en",
    }
