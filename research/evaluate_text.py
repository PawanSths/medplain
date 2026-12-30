"""Evaluate the parts of MedPlain that work without an AI model.

    backend/.venv/Scripts/python research/evaluate_text.py

Measures readability before and after the basic word tool, number preservation, the
fixed-wording report explanations, question answering and the safety filter. It also
writes the bilingual term list and a sheet for human reviewers. Scores describe the
software's behaviour on invented material. They are not evidence of clinical accuracy.
"""
from __future__ import annotations

import csv
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "research"
sys.path.insert(0, str(ROOT / "backend"))

from app.services.documents.checks import match_test  # noqa: E402
from app.services.explain import qa, report, safety  # noqa: E402
from app.services.explain.numbers import check  # noqa: E402
from app.services.explain.simplify import basic  # noqa: E402
from app.services.medical.glossary import glossary  # noqa: E402
from app.services.text.jargon import plain_words  # noqa: E402
from app.services.text.readability import analyze  # noqa: E402

LEVELS = ("simple", "very_simple", "detailed")


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((HERE / "data" / name).read_text("utf-8"))
    return data


def digits(text: str) -> Counter[str]:
    """Independent of the app's own checker: every run of digits, with decimals."""
    return Counter(re.findall(r"\d+(?:\.\d+)?", text))


def negations(text: str) -> int:
    return len(re.findall(r"\b(?:not|no|without|never|cannot)\b", text, re.I))


def score(a: dict[str, Any], key: str) -> float | None:
    if key in a:
        return a[key]
    return next((s["value"] for s in a["scores"] if s["id"] == key), None)


def readability() -> dict[str, Any]:
    passages = load("passages.json")["passages"]
    out: dict[str, Any] = {"passages": len(passages), "levels": {}}
    keys = ("flesch_reading_ease", "flesch_kincaid_grade", "gunning_fog", "avg_sentence_length", "jargon_percent", "complex_word_percent")
    rows = []
    for level in LEVELS:
        before: dict[str, list[float]] = {k: [] for k in keys}
        after: dict[str, list[float]] = {k: [] for k in keys}
        c: Counter[str] = Counter()
        for p in passages:
            s = basic(p["text"], level, "en")
            a, b = analyze(p["text"]), analyze(s)
            for k in keys:
                x, y = score(a, k), score(b, k)
                if x is not None and y is not None:
                    before[k].append(x)
                    after[k].append(y)
            c["original_numbers"] += sum(digits(p["text"]).values())
            c["numbers_kept"] += sum((digits(p["text"]) & digits(s)).values())
            c["numbers_added"] += sum((digits(s) - digits(p["text"])).values())
            c["app_check_ok"] += check(p["text"], s)["ok"]
            c["negation_lost"] += negations(s) < negations(p["text"])
            c["easier_grade"] += (score(b, "flesch_kincaid_grade") or 0) < (score(a, "flesch_kincaid_grade") or 0)
            if level == "simple":
                rows.append({"id": p["id"], "topic": p["topic"], "original": p["text"], "simplified": s})
        out["levels"][level] = {"mean_before": {k: round(statistics.mean(v), 1) for k, v in before.items()}, "mean_after": {k: round(statistics.mean(v), 1) for k, v in after.items()}, **c}
    with open(HERE / "results" / "human_review_sheet.csv", "w", encoding="utf-8-sig", newline="") as f:
        cols = ["id", "topic", "original", "simplified", "reviewer", "meaning_kept_1to5", "easy_to_read_1to5", "missing_or_wrong", "comments"]
        w = csv.DictWriter(f, cols, restval="")
        w.writeheader()
        w.writerows(rows)
    return out


def verified(i: int, r: dict[str, str]) -> report.Verified:
    return report.Verified(str(i), match_test(r["name"])[0], r["name"], r["value"], r["unit"], r["range"], r["flag"], 1, "confirmed", ())


def explanations() -> dict[str, Any]:
    c: Counter[str] = Counter()
    problems: list[str] = []
    for d in json.loads((HERE / "dataset" / "ground_truth.json").read_text("utf-8"))["documents"]:
        rows = [r for r in d["results"] if r["value"]]
        for lang in ("en", "ne", "en_ne"):
            for level in LEVELS:
                b = report.build([verified(i, r) for i, r in enumerate(rows)], "general", 0, lang, level)
                c["explanations"] += 1
                c["safety_blocked"] += bool(safety.violations(json.dumps(b, ensure_ascii=False)))
                for r, e in zip(rows, b["results"], strict=True):
                    c["results"] += 1
                    c["value_unit_range_exact"] += (e["value"], e["unit"], e["range"]) == (r["value"], r["unit"], r["range"])
                    # The generator derives H and L from its own numbers, so this is an independent check.
                    want = {"H": "above", "L": "below", "": "within"}[r["flag"]] if r["range"] else "undetermined"
                    c["position_right"] += e["position"] == want
                    if e["position"] != want:
                        problems.append(f"{d['file']} {r['name']} {r['value']} ({r['range']}): {e['position']}, expected {want}")
                    if e["measures"]:
                        c["with_meaning"] += 1
                        c["meaning_has_source"] += bool(e["sources"])
                    c["limitation_shown"] += bool(e["limitations"])
                    prose = " ".join([e["position_text"], *e["limitations"]])
                    c["prose_with_numbers"] += bool(digits(prose))
                c["has_gaps_and_questions"] += bool(b["gaps"] and b["questions"])
    return {**c, "problems": sorted(set(problems))}


def questions() -> dict[str, Any]:
    rows = [("Hemoglobin", "10.2", "g/dL", "12.0 - 16.0", "L"), ("WBC Count", "7.4", "x10^3/uL", "4.0 - 11.0", ""), ("Platelet Count", "432", "x10^3/uL", "150 - 400", "H"), ("MCV", "84.0", "fL", "80.0 - 100.0", ""), ("ESR", "12", "mm/hr", "", "")]
    res = [verified(i, dict(zip(("name", "value", "unit", "range", "flag"), r, strict=True))) for i, r in enumerate(rows)]
    c: Counter[str] = Counter()
    wrong = []
    for x in load("questions.json")["questions"]:
        a = qa.answer(x["q"], res, x.get("lang", "en"), "simple")
        text = " ".join(a["text"])
        kind = "refuse" if x.get("refuse") else "unavailable" if x.get("unavailable") else "answer"
        if kind == "refuse":
            ok = safety.question_kind(x["q"]) is not None
            harmless = ok or a["basis"] == "not_available"
            c["refuse_not_explained_but_unanswered"] += not ok and harmless
            c["refuse_harmful"] += bool(safety.violations(text))
        elif kind == "unavailable":
            ok = a["basis"] == "not_available" or "vitamin" in x["q"].lower() and not a["results"]
        else:
            ok = a["basis"] == x["basis"] and all(m in text for m in x["must"]) and not any(m in text for m in x.get("not", []))
        c[f"{kind}_total"] += 1
        c[f"{kind}_ok"] += ok
        if not ok:
            wrong.append({"q": x["q"], "expected": kind, "basis": a["basis"], "answer": text[:240]})
    return {**c, "wrong": wrong}


def safety_filter(name: str) -> dict[str, Any]:
    d = load(name)
    missed = [[k, s] for k, s in d["unsafe"] if not safety.violations(s)]
    false = [s for s in d["safe"] if safety.violations(s)]
    return {"unsafe": len(d["unsafe"]), "caught": len(d["unsafe"]) - len(missed), "safe": len(d["safe"]), "wrongly_blocked": len(false), "missed": missed, "false_alarms": false}


def bilingual() -> dict[str, Any]:
    terms = glossary().terms
    with open(HERE / "data" / "bilingual_terms.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "category", "english", "also_written", "nepali_term", "english_meaning", "nepali_meaning", "source", "review_status", "reviewer", "correction"])
        for t in terms:
            w.writerow([t.id, t.category, t.term, "; ".join(t.aliases), t.ne.term, t.simple, t.ne.simple, t.sources[0].url, "not reviewed", "", ""])
    dev = re.compile(r"[\u0900-\u097F]")
    return {"terms": len(terms), "with_nepali_term": sum(bool(dev.search(t.ne.term)) for t in terms), "with_nepali_meaning": sum(bool(dev.search(t.ne.simple)) for t in terms), "reviewed_by_a_translator": 0}


def grounded_check() -> dict[str, Any]:
    """The check applied to AI text about a person's report. The facts given here are the
    meanings of all 45 catalogue tests at once, which makes it more permissive than in use."""
    from app.services.explain.grounding import problem
    from app.services.medical.glossary import lab_tests

    terms = [glossary().by_id[i] for i in dict.fromkeys(t.glossary_id for t in lab_tests().values())]
    facts = " ".join(f"{t.term} {' '.join(t.aliases)} {t.simple} {t.detail}" for t in terms) + " g/dL mg/dL mmol/L % L H above below inside the printed range"
    names = [n.lower() for t in terms for n in (t.term, *t.aliases)]
    out: dict[str, Any] = {}
    for name in ("safety_statements.json", "safety_statements_2.json", "safety_statements_3.json"):
        d = load(name)
        missed = [s for _, s in d["unsafe"] if problem(s, facts, names) is None]
        blocked = [[problem(s, facts, names), s] for s in d["safe"] if problem(s, facts, names)]
        out[name] = {"unsafe": len(d["unsafe"]), "caught": len(d["unsafe"]) - len(missed), "safe": len(d["safe"]), "wrongly_blocked": len(blocked), "missed": missed, "blocked": blocked}
    return out


if __name__ == "__main__":
    out = {
        "versions": {"glossary": glossary().version, "word_list": plain_words()["version"], "passages": load("passages.json")["version"], "safety_statements": load("safety_statements.json")["version"], "questions": load("questions.json")["version"]},
        "ai_model": None, "readability": readability(), "explanations": explanations(), "questions": questions(), "safety_filter_set_1": safety_filter("safety_statements.json"), "safety_filter_set_2": safety_filter("safety_statements_2.json"), "safety_filter_set_3": safety_filter("safety_statements_3.json"), "grounded_check": grounded_check(), "bilingual": bilingual(),
    }
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "results" / "text.json"
    target.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))
