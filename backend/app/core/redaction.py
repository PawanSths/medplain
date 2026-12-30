"""Removal of personal identifiers before anything is sent to an AI provider.

Pattern-based redaction reduces risk; it cannot guarantee that every identifier
is found. Reports are therefore also sent as a minimal list of verified results,
never as the page text.
"""
from __future__ import annotations

import re

_LABEL = r"(?:patient(?:'s)?\s*(?:name|id|no)|name\s+of\s+patient|full\s+name|name|surname|date\s+of\s+birth|d\.?o\.?b\.?|birth\s*date|age\s*/\s*(?:sex|gender)|age|sex|gender|mrn|medical\s+record\s*(?:no|number)?|uhid|hospital\s*(?:no|number|id)|registration\s*(?:no|number)?|reg\.?\s*no|lab\s*(?:no|id)|sample\s*(?:no|id)|accession\s*(?:no|number)?|citizenship\s*(?:no|number)?|passport\s*(?:no|number)?|nhs\s*(?:no|number)|ssn|insurance\s*(?:no|id)|policy\s*(?:no|number)|address|phone|mobile|tel(?:ephone)?|contact|email|referr(?:ed|ing)\s*(?:by|doctor|physician)|ref\.?\s*(?:by|dr)|doctor|consultant)"
_NE = r"(?:बिरामीको\s*नाम|नाम|ठेगाना|जन्म\s*मिति|उमेर|लिङ्ग|फोन|मोबाइल|सम्पर्क|नागरिकता\s*(?:नं|नम्बर)?|दर्ता\s*(?:नं|नम्बर)?)"
_ID = r"(?:mrn|uhid|ssn|nhs\s*(?:no|number)|d\.?o\.?b\.?|date\s+of\s+birth|born(?:\s+on)?)"
_RULES: list[tuple[re.Pattern[str], str]] = [
    # A label alone on its line: the detail is on the next line.
    (re.compile(rf"(?im)^[ \t]*(?:{_LABEL}|patient|{_NE})[ \t]*[:：][ \t]*\n+[^\n]+"), "[personal detail removed]"),
    (re.compile(rf"(?im)(?<!\w){_NE}\s*[:：\-।][ \t]*[^\n|;।]+"), "[personal detail removed]"),
    (re.compile(r"(?im)\bpatient\s*[:：][ \t]*[^\n|;.]+"), "[personal detail removed]"),
    (re.compile(rf"(?i)\b{_ID}\b\.?\s*(?:is|was|:|#)?\s*(?=[\w/-]*\d)[\w]+(?:[/ .,-]+(?:\w*\d\w*|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*))*"), "[personal detail removed]"),
    (re.compile(rf"(?im)\b{_LABEL}\b\.?\s*(?::|#|=|\s-\s)[ \t]*[^\n|;]*?(?=\s{{2,}}|[\n|;]|\b{_LABEL}\b\s*:|$)"), "[personal detail removed]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email removed]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[number removed]"),
    (re.compile(r"(?<![\d.])\+?\d{1,3}?[\s-]?\(?\d{2,4}\)?[\s-]\d{3,4}[\s-]?\d{3,4}(?!\d|\.\d)"), "[phone removed]"),
    (re.compile(r"(?<![\d.,/])\d{8,}(?![\d/]|[.,]\d)"), "[number removed]"),
    (re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Dr|Prof)\.?\s+[A-Z][\w'-]+(?:\s+[A-Z][\w'-]+){0,2}"), "[name removed]"),
]


def redact(text: str) -> tuple[str, int]:
    total = 0
    for pattern, replacement in _RULES:
        text, n = pattern.subn(replacement, text)
        total += n
    return text, total
