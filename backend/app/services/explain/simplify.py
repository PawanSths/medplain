"""Basic, rule-based simplification used when no AI model is set up.

It swaps known words and adds short meanings for known medical terms. It does not
rewrite sentences and is labelled as basic everywhere it appears.
"""
from __future__ import annotations

import re

from ..medical.glossary import glossary
from ..text.jargon import find_jargon, plain_words


def basic(text: str, level: str, lang: str) -> str:
    out = text
    if level != "detailed":
        table: dict[str, str] = plain_words()["replacements"]
        keys = sorted(table, key=len, reverse=True)
        pat = re.compile(r"(?<![\w-])(?:(an?)(\s+))?(?<![\w-])(" + "|".join(map(re.escape, keys)) + r")(?![\w-])", re.I)

        def swap(m: re.Match[str]) -> str:
            article, gap, old = m.groups()
            new = table[old.lower()]
            new = new[0].upper() + new[1:] if old[0].isupper() else new
            if not article:
                return new
            fixed = "an" if new[0].lower() in "aeiou" and not new.lower().startswith(("use", "one")) else "a"
            return (fixed.capitalize() if article[0].isupper() else fixed) + gap + new

        out = pat.sub(swap, out)
    if level == "very_simple":
        out = re.sub(r";\s+([a-z])", lambda m: ". " + m.group(1).upper(), out)
    for hit in find_jargon(out):
        if not hit["term_id"]:
            continue
        term = glossary().by_id[hit["term_id"]]
        meaning = term.simple.split(". ")[0].rstrip(".")
        meaning = meaning[0].lower() + meaning[1:]
        if lang in ("ne", "en_ne"):
            meaning = f"{term.ne.term}: {term.ne.simple.rstrip('।')}" if lang == "ne" else f"{term.ne.term}: {meaning}"
        # Explain each term once, right after its first use, keeping the original word.
        out = re.sub(r"(?<![\w-])" + re.escape(hit["text"]) + r"(?!\w)(?!\s*\()", lambda m, x=meaning: f"{m.group(0)} ({x})", out, count=1)  # type: ignore[misc]
    return out
