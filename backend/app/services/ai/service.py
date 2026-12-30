"""All AI use goes through here: consent, minimisation, validation and audit."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from ...core import prefs
from ...core.errors import AppError
from ...core.models import AiRecord
from ...core.redaction import redact
from ..explain import grounding, numbers, safety
from ..explain.report import Verified
from ..medical.glossary import Term, glossary
from ..text.jargon import find_jargon
from ..text.readability import analyze
from ..text.segment import detect_language
from . import providers
from .prompts import PROMPT_VERSION, system
from .schemas import AnswerOut, ReportOut, SimplifyOut, Strict, TermOut

ENGLISH_ONLY = ("AI text about a report is checked word by word, and that check works only in English. MedPlain's own Nepali explanation is not affected.")


def rejected() -> AppError:
    # A new exception each time: a shared one would keep earlier prompts alive in its traceback.
    return AppError("ai_rejected", "The AI answer did not pass our safety and accuracy checks, so it is not shown.", 422)


class Rejected(Exception):
    """Model output failed a check. The reason is a code, never model text."""


def get_provider(db: Session) -> providers.Provider:
    p = prefs.load(db)
    provider = providers.from_prefs(p)
    if provider is None:
        raise AppError("ai_not_set_up", "No AI model is set up. You can still use the basic tools.", 409)
    if p.local_only and not provider.is_local:
        raise AppError("local_only", "Local-only mode is on, so nothing can be sent to an online AI service. You can change this in privacy settings.", 409)
    return provider


def identity(provider: providers.Provider) -> str:
    return f"{provider.name}:{provider.model}"


def consent_token(provider: providers.Provider, payload: dict[str, Any]) -> str:
    """Agreement is tied to this service, model, address and exact content. Any change asks again."""
    return hashlib.sha256(json.dumps([provider.name, provider.model, provider.endpoint, payload], sort_keys=True).encode()).hexdigest()


def _run[M: Strict](db: Session, provider: providers.Provider, task: str, system_text: str, payload: dict[str, Any], model: type[M], validate: Any, document_id: str | None = None) -> M:
    user = json.dumps(payload, ensure_ascii=False)
    outcome = "error"
    try:
        for attempt in (1, 2):
            again = "" if attempt == 1 else f"\n\nA first answer was rejected by an automatic check ({outcome.removeprefix('rejected:')}). Follow the rules more closely."
            raw = provider.complete(system_text + again, user, model.model_json_schema())
            raw = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw)
            try:
                out = model.model_validate_json(raw)
                if out.safety_class == "unsafe":  # type: ignore[attr-defined]
                    raise Rejected("model_declined")
                validate(out)
                outcome = "accepted" if attempt == 1 else "accepted_on_retry"
                return out
            except (ValidationError, Rejected) as e:
                outcome = f"rejected:{e}" if isinstance(e, Rejected) else "rejected:schema"
        raise rejected()
    finally:
        db.add(AiRecord(document_id=document_id, task=task, provider=provider.name, model=provider.model, prompt_version=PROMPT_VERSION, outcome=outcome[:40]))
        db.commit()


def _language_ok(text: str, lang: str, declared: str) -> None:
    if declared != lang:
        raise Rejected("language")
    if lang == "ne" and detect_language(text) != "ne":
        raise Rejected("language")
    if lang == "en" and detect_language(text) == "ne":
        raise Rejected("language")


def _glossary_for(text: str) -> list[dict[str, str]]:
    ids = [h["term_id"] for h in find_jargon(text) if h["term_id"]]
    return [{"term": x.term, "meaning": x.simple, "nepali": x.ne.term} for x in (glossary().by_id[i] for i in dict.fromkeys(ids))][:25]


def text_payload(text: str) -> tuple[dict[str, Any], int]:
    clean, removed = redact(text)
    return {"text": clean, "glossary": _glossary_for(clean)}, removed


def simplify(db: Session, provider: providers.Provider, text: str, level: str, lang: str) -> dict[str, Any]:
    payload, removed = text_payload(text)
    source = payload["text"]

    def validate(o: SimplifyOut) -> None:
        if not o.simplified.strip():
            raise Rejected("empty")
        _language_ok(o.simplified, lang, o.language)
        n = numbers.check(source, o.simplified)
        if n["added"] or n["units_changed"]:
            raise Rejected("numbers_changed")
        if safety.violations(o.simplified, source):
            raise Rejected("safety")

    out = _run(db, provider, "simplify", system("simplify", level, lang), payload, SimplifyOut, validate)
    text_out = out.simplified
    if lang == "en" and level != "detailed":
        grade = next((s["value"] for s in analyze(text_out)["scores"] if s["id"] == "flesch_kincaid_grade"), 0)
        if grade > 8:
            before = numbers.check(source, text_out)["missing"]

            def keep_facts(o: SimplifyOut) -> None:
                validate(o)
                if set(numbers.check(source, o.simplified)["missing"]) - set(before):
                    raise Rejected("numbers_lost")

            try:
                text_out = _run(db, provider, "readability", system("readability", level, lang), {"text": text_out, "original": source}, SimplifyOut, keep_facts).simplified
            except AppError:
                pass  # the first version already passed every check
    known = {h["text"].lower() for h in find_jargon(source)}

    def passes(t: str) -> bool:
        return not safety.violations(t, source) and not numbers.check(source, t)["added"]

    terms = [{"term": x.term, "meaning": x.meaning} for x in out.terms if x.term.lower() in source.lower() and x.term.lower() not in known and passes(x.term + ". " + x.meaning)]
    uncertain = [x for x in out.uncertain if passes(x)]
    return {"simplified": text_out, "source_text": source, "terms": terms, "uncertain": uncertain, "removed_identifiers": removed, "generator": identity(provider), "prompt_version": PROMPT_VERSION}


def explain_term(db: Session, provider: providers.Provider, term: Term, level: str, lang: str) -> dict[str, Any]:
    payload = {"term": term.term, "nepali": term.ne.term, "definition": term.simple, "detail": term.detail, "glossary": [{"term": term.term, "nepali": term.ne.term}]}

    def validate(o: TermOut) -> None:
        if not o.explanation.strip():
            raise Rejected("empty")
        _language_ok(o.explanation, lang, o.language)
        if numbers.check(json.dumps(payload), o.explanation)["added"]:
            raise Rejected("numbers_changed")
        if safety.violations(o.explanation, term.simple + " " + term.detail):
            raise Rejected("safety")

    out = _run(db, provider, "term", system("term", level, lang), payload, TermOut, validate)
    return {"explanation": out.explanation, "generator": identity(provider), "prompt_version": PROMPT_VERSION}


COMPARISON = {"within": "inside the printed range", "above": "above the printed range", "below": "below the printed range", "undetermined": "cannot be compared with a printed range"}


def report_payload(results: list[Verified], lang: str) -> dict[str, Any]:
    """The minimum needed: verified rows only. No name, dates, laboratory or page text."""
    rows = []
    for i, r in enumerate(results, 1):
        term = r.term
        rows.append({"result_id": f"r{i}", "test": redact(r.name)[0], "value": redact(r.value)[0], "unit": redact(r.unit)[0], "printed_range": redact(r.range)[0], "printed_flag": redact(r.flag)[0],
                     "comparison": COMPARISON[r.position[0]], "verified_meaning": term.simple if term else None} | ({"nepali_name": term.ne.term} if term and lang != "en" else {}))
    return {"results": rows}


_OPPOSITE = {
    "within": re.compile(r"\b(?:above|below|outside|higher than|lower than)\s+(?:the|its|this)\s+(?:printed|reference|normal)?\s*(?:reference\s+)?range", re.I),
    "above": re.compile(r"\b(?:below|inside|within|lower than)\s+(?:the|its|this)\s+(?:printed|reference|normal)?\s*(?:reference\s+)?range", re.I),
    "below": re.compile(r"\b(?:above|inside|within|higher than)\s+(?:the|its|this)\s+(?:printed|reference|normal)?\s*(?:reference\s+)?range", re.I),
    "undetermined": re.compile(r"\bis\s+(?:above|below|inside|within|outside)\s+(?:the|its|this)\s+(?:printed|reference|normal)?\s*(?:reference\s+)?range", re.I),
}


def explain_report(db: Session, provider: providers.Provider, results: list[Verified], level: str, lang: str, document_id: str) -> dict[str, Any]:
    if lang == "ne":
        raise AppError("ai_language", ENGLISH_ONLY, 409)
    payload = report_payload(results, lang)
    facts, names = json.dumps(payload, ensure_ascii=False), _names(results)
    by_id = {f"r{i}": r for i, r in enumerate(results, 1)}
    rows = {r["result_id"]: json.dumps(r, ensure_ascii=False) for r in payload["results"]}

    def validate(o: ReportOut) -> None:
        if sorted(i.result_id for i in o.items) != sorted(by_id):
            raise Rejected("result_ids")
        if not o.summary.strip():
            raise Rejected("empty")
        _language_ok(" ".join([o.summary, *(i.text for i in o.items)]), lang, o.language)
        allowed = set(numbers.numbers(json.dumps(payload))) | {str(n) for n in range(len(rows) + 1)}
        if set(numbers.numbers(o.summary)) - allowed:
            raise Rejected("numbers_changed")
        if why := grounding.problem(o.summary, facts, names):
            raise Rejected(why)
        for i in o.items:
            chk = numbers.check(rows[i.result_id], i.text)
            if chk["added"] or chk["units_changed"]:
                raise Rejected("numbers_changed")
            if why := grounding.problem(i.text, rows[i.result_id], names):
                raise Rejected(why)
            if _OPPOSITE[by_id[i.result_id].position[0]].search(i.text):
                raise Rejected("contradicts_range")

    out = _run(db, provider, "report", system("report", level, lang), payload, ReportOut, validate, document_id)
    return {"summary": out.summary, "items": {by_id[i.result_id].id: i.text for i in out.items}, "generator": identity(provider), "prompt_version": PROMPT_VERSION}


def _names(results: list[Verified]) -> list[str]:
    return [n.lower() for r in results for n in (r.name, r.term.term if r.term else "", *(r.term.aliases if r.term else []))]


def question_payload(question: str, results: list[Verified], terms: list[Term], lang: str) -> tuple[dict[str, Any], dict[str, dict[str, str]]]:
    used = {x.id: x for x in [*terms, *(r.term for r in results if r.term)]}
    sources = {f"s{i}": x for i, x in enumerate(used.values(), 1)}
    payload = {"question": redact(question)[0], **report_payload(results, lang), "sources": [{"source_id": k, "term": x.term, "text": f"{x.simple} {x.detail}"} for k, x in sources.items()]}
    return payload, {k: x.sources[0].model_dump() for k, x in sources.items()}


def ask(db: Session, provider: providers.Provider, question: str, results: list[Verified], terms: list[Term], level: str, lang: str, document_id: str) -> dict[str, Any]:
    if lang == "ne":
        raise AppError("ai_language", ENGLISH_ONLY, 409)
    payload, sources = question_payload(question, results, terms, lang)
    by_id = {f"r{i}": r for i, r in enumerate(results, 1)}

    def validate(o: AnswerOut) -> None:
        if not o.answer.strip():
            raise Rejected("empty")
        if set(o.result_ids) - set(by_id) or set(o.source_ids) - set(sources):
            raise Rejected("unknown_reference")
        if o.basis in ("report", "both") and not o.result_ids:
            raise Rejected("missing_reference")
        if o.basis in ("general", "both") and not o.source_ids:
            raise Rejected("missing_source")
        _language_ok(o.answer, lang, o.language)
        # Numbers in the question itself are not evidence, so they are not allowed as facts.
        facts = json.dumps({k: v for k, v in payload.items() if k != "question"}, ensure_ascii=False)
        chk = numbers.check(facts, o.answer)
        if chk["added"] or chk["units_changed"]:
            raise Rejected("numbers_changed")
        if why := grounding.problem(o.answer, facts, _names(results)):
            raise Rejected(why)

    out = _run(db, provider, "question", system("question", level, lang), payload, AnswerOut, validate, document_id)
    refs = [by_id[i] for i in dict.fromkeys(out.result_ids)]
    return {"text": [p for p in out.answer.split("\n") if p.strip()], "basis": out.basis, "language": lang, "generator": identity(provider),
            "sources": list({sources[i]["url"]: sources[i] for i in out.source_ids}.values()),
            "results": [{"id": r.id, "name": r.name, "value": r.value, "unit": r.unit, "range": r.range, "page": r.page} for r in refs]}
