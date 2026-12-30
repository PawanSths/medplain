"""Established English readability formulas plus simple descriptive counts.

Formulas and limits are documented in research/EVALUATION_METHODOLOGY.md. Scores
estimate how hard text is to read. They do not measure understanding or accuracy.
"""
from __future__ import annotations

import math
import re
from typing import Any

from .jargon import find_jargon
from .segment import detect_language, sentences, words

LONG_SENTENCE = 20
_SYL_EXCEPTIONS = {"people": 2, "every": 2, "different": 3, "area": 3, "idea": 3, "being": 2, "diet": 2, "science": 2, "diabetes": 4, "disease": 2, "diseases": 3, "medicine": 3, "create": 2, "protein": 2, "proteins": 2, "fluid": 2, "fluids": 2}


def syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 1
    if w in _SYL_EXCEPTIONS:
        return _SYL_EXCEPTIONS[w]
    count = len(re.findall(r"[aeiouy]+", w))
    if w.endswith("e") and not re.search(r"[^aeiouy]le$", w) and count > 1 and not re.search(r"[aeiouy]e$", w):
        count -= 1
    if re.search(r"[^aeiouytd]ed$", w) and count > 1:
        count -= 1
    if re.search(r"[^aeiouyscxzg]es$", w) and not re.search(r"(ches|shes)$", w) and count > 1:
        count -= 1
    count += len(re.findall(r"i[ao](?!u)", re.sub(r"[tcsgx]i[ao]", "", w)))  # hy-gi-e-ne style splits: "bacteria", "cardiac"
    return max(1, count)


def is_complex(word: str) -> bool:
    """Gunning's rule: 3+ syllables, not counting common endings."""
    n = syllables(word)
    if n < 3 or "-" in word:
        return False
    base = re.sub(r"(es|ed|ing)$", "", word.lower())
    return not (base != word.lower() and len(base) > 2 and syllables(base) < 3)


def analyze(text: str) -> dict[str, Any]:
    lang = detect_language(text)
    sents = sentences(text)
    ws = words(text)
    ns, nw = max(1, len(sents)), max(1, len(ws))
    lengths = [len(words(s)) for s in sents]
    out: dict[str, Any] = {
        "language": lang,
        "word_count": len(ws),
        "sentence_count": len(sents),
        "avg_sentence_length": round(len(ws) / ns, 1),
        "long_sentences": [s for s, n in zip(sents, lengths, strict=True) if n > LONG_SENTENCE][:20],
        "long_sentence_count": sum(n > LONG_SENTENCE for n in lengths),
        "scores": [],
        "notes": [],
        "complex_word_count": None,
        "complex_word_percent": None,
        "medical_terms": [],
        "jargon_count": None,
        "jargon_percent": None,
    }
    if lang != "en":
        out["notes"].append("no_validated_metric")
        return out

    complex_words = [w for w in ws if is_complex(w)]
    poly = sum(syllables(w) >= 3 for w in ws)
    syl = sum(syllables(w) for w in ws)
    hits = find_jargon(text)
    jargon_words = sum(h["count"] * len(words(h["text"])) for h in hits)
    out.update(
        complex_word_count=len(complex_words),
        complex_word_percent=round(100 * len(complex_words) / nw, 1),
        medical_terms=hits,
        jargon_count=sum(h["count"] for h in hits),
        jargon_percent=round(100 * jargon_words / nw, 1),
    )
    if not ws:
        return out
    asl, asw = nw / ns, syl / nw
    out["scores"] = [
        {"id": "flesch_reading_ease", "value": round(206.835 - 1.015 * asl - 84.6 * asw, 1), "higher_is_easier": True},
        {"id": "flesch_kincaid_grade", "value": round(0.39 * asl + 11.8 * asw - 15.59, 1), "higher_is_easier": False},
        {"id": "gunning_fog", "value": round(0.4 * (asl + 100 * len(complex_words) / nw), 1), "higher_is_easier": False},
        {
            "id": "smog",
            "value": round(1.0430 * math.sqrt(poly * 30 / ns) + 3.1291, 1) if len(sents) >= 30 else None,
            "higher_is_easier": False,
        },
    ]
    if len(ws) < 100:
        out["notes"].append("short_text")
    if len(sents) < 30:
        out["notes"].append("smog_needs_30_sentences")
    return out


def compare(original: str, simplified: str) -> dict[str, Any]:
    a, b = analyze(original), analyze(simplified)
    keys = ("avg_sentence_length", "jargon_percent", "complex_word_percent")
    comparable = a["language"] == b["language"] == "en"
    change = {k: (round(b[k] - a[k], 1) if comparable and a[k] is not None and b[k] is not None else None) for k in keys}
    return {"original": a, "simplified": b, "change": change, "comparable": comparable}
