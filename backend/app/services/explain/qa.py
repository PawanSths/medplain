"""Question answering from verified results and the sourced glossary, without AI."""
from __future__ import annotations

import re
from typing import Any

from ..medical.glossary import Term, glossary, lab_index, norm
from .report import Verified, define
from .safety import question_kind
from .strings import t


def find_terms(question: str) -> list[Term]:
    q = f" {norm(question)} "
    names = dict(glossary().by_name)
    out: list[tuple[int, Term]] = []
    from ..medical.glossary import lab_tests

    for alias, tid in lab_index().items():
        names.setdefault(alias, glossary().by_id[lab_tests()[tid].glossary_id])
    for name in sorted(names, key=len, reverse=True):
        if len(name) < 2:
            continue
        i = q.find(f" {name} ")
        if i >= 0:
            q = q[:i] + " " + "\0" * len(name) + q[i + 1 + len(name) :]
            if names[name].id not in [x.id for _, x in out]:
                out.append((i, names[name]))
    return [x for _, x in sorted(out, key=lambda p: p[0])]


def _fact(r: Verified, lang: str) -> str:
    pos, why = r.position
    line = t(lang, "qa_your", name=r.name, value=r.value, unit=r.unit, range=r.range or t(lang, "qa_no_range")).replace(" .", ".")
    return line + " " + (t(lang, f"pos_{pos}") if pos != "undetermined" else t(lang, f"und_{why}"))


def answer(question: str, results: list[Verified], lang: str, level: str) -> dict[str, Any]:
    q = question.lower()
    text: list[str] = []
    refs: list[Verified] = []
    terms = find_terms(question)
    matching = [r for r in results if r.term and r.term.id in {x.id for x in terms}]
    matching += [r for r in results if r.term is None and norm(r.name) and f" {norm(r.name)} " in f" {norm(question)} "]
    basis = "report"
    sources: dict[str, dict[str, str]] = {}
    kind = question_kind(question)

    def cite(ts: list[Term]) -> None:
        for x in ts:
            sources.update({s.url: s.model_dump() for s in x.sources})

    above = re.search(r"\b(above|high|higher|raised|elevated|over)\b|माथि|बढी", q)
    below = re.search(r"\b(below|low|lower|under|reduced)\b|तल|कम", q)
    outside = re.search(r"\b(outside|out of (?:the )?(?:printed |reference )?range|out-of-range|abnormal|flagged|not normal)\b|बाहिर", q)
    within = re.search(r"\b(inside|within|in range|in the range|normal)\b|भित्र", q)
    listing = re.search(r"\b(which|what|any|list|are there|show|how many)\b|कुन|कति", q) and re.search(r"\b(values?|results?|tests?|ones|anything|range)\b|नतिजा|परीक्षण", q)

    if kind:
        text.append(t(lang, f"qa_{kind}"))
        refs = matching
        text += [_fact(r, lang) for r in refs]
        basis = "report" if refs else "not_available"
    elif re.search(r"\b(missing|no|without|not have)\b.*\brange", q) and listing:
        refs = [r for r in results if r.position[1] == "missing_range"]
        text.append(t(lang, "gap_missing_range", names=", ".join(r.name for r in refs)) if refs else t(lang, "qa_no_missing"))
    elif listing and not matching and (above or below or outside or within):
        want = [k for k, on in (("above", above or outside), ("below", below or outside)) if on] or ["within"]
        for w in want:
            hits = [r for r in results if r.position[0] == w]
            refs += hits
            if hits:
                text.append(t(lang, f"qa_list_{w}"))
                text += [f"• {r.name}: {r.value} {r.unit} ({r.range})" for r in hits]
            elif not (outside and not (above or below)):
                text.append(t(lang, f"qa_none_{w}") if w != "within" else t(lang, "qa_unavailable"))
        if outside and not refs:
            text.append(t(lang, "qa_none_outside"))
        n = sum(r.position[0] == "undetermined" for r in results)
        if n:
            text.append(t(lang, "qa_not_compared", n=n))
    elif terms or matching:
        basis = "both" if matching else "general"
        for x in terms[:3]:
            label = f"{x.term} — {x.ne.term}" if lang != "en" else x.term
            text.append(f"{label}: {define(x, lang, level if len(terms) == 1 else 'detailed')}")
        cite(terms[:3])
        refs = matching
        text += [_fact(r, lang) for r in refs]
        if not matching and re.search(r"\bmy\b|मेरो", q):
            text.append(t(lang, "qa_not_in_report", name=terms[0].term))
    else:
        basis = "not_available"
        text.append(t(lang, "qa_unavailable"))
    return {"text": text, "basis": basis, "sources": list(sources.values()), "generator": "template", "language": lang,
            "results": [{"id": r.id, "name": r.name, "value": r.value, "unit": r.unit, "range": r.range, "page": r.page} for r in refs]}
