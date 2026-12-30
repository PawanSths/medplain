"""Sentence and word segmentation tuned for medical prose."""
from __future__ import annotations

import re

_ABBR = {"dr", "mr", "mrs", "ms", "prof", "e.g", "i.e", "etc", "vs", "approx", "no", "fig", "st", "dept", "inc", "ref", "min", "max", "avg", "resp", "ca", "al"}
_END = re.compile(r"[.!?]+[\"')\]]*(?=\s|$)|[।॥]+")
WORD = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")


def sentences(text: str) -> list[str]:
    out: list[str] = []
    for block in re.split(r"\n\s*\n|\n(?=\s*(?:[-*•]|\d+[.)])\s)", text):
        block = re.sub(r"\s+", " ", block).strip()
        if not block:
            continue
        start = 0
        for m in _END.finditer(block):
            before = block[start : m.start()]
            last = before.split()[-1].lower().lstrip("(\"'") if before.split() else ""
            rest = block[m.end() :].lstrip()
            if m.group(0).startswith("."):
                if last in _ABBR and rest:
                    continue
                if re.fullmatch(r"[a-z]", last) and rest:  # initials such as "J. Smith"
                    continue
                if rest and rest[0].islower():
                    continue
            piece = block[start : m.end()].strip()
            if piece:
                out.append(piece)
            start = m.end()
        tail = block[start:].strip()
        if tail:
            out.append(tail)
    return [s for s in out if WORD.search(s) or re.search(r"\d", s)]


def words(text: str) -> list[str]:
    return WORD.findall(text)


def detect_language(text: str) -> str:
    """Return 'en', 'ne' (Devanagari script) or 'other'. A light heuristic, not a classifier."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "other"
    dev = sum("\u0900" <= c <= "\u097f" for c in letters) / len(letters)
    if dev > 0.3:
        return "ne"
    if sum(c.isascii() for c in letters) / len(letters) < 0.85:
        return "other"
    ws = [w.lower() for w in words(text)]
    if len(ws) < 12:
        return "en"
    common = {"the", "of", "and", "to", "in", "is", "a", "that", "for", "with", "are", "or", "was", "be", "by", "it", "this", "as", "on", "your", "you", "not", "can", "may", "from", "an", "have", "has"}
    return "en" if sum(w in common for w in ws) / len(ws) >= 0.12 else "other"
