"""Closed-vocabulary check for AI text about a person's own report.

A list of forbidden phrases cannot anticipate every way to state a diagnosis (see
research/EXPERIMENT_RESULTS.md). So the question is reversed: a sentence is accepted
only if every word comes from the verified facts sent to the model or from the small
list below, and if "you" and "your" appear only in approved forms. Everything else is
rejected and the reader sees MedPlain's fixed wording.
"""
from __future__ import annotations

import re

from . import safety

# Deliberately absent: healthy, normal, serious, fine, good, bad, treat, diet, need, should, probably, sign, cause.
_WORDS = frozenset("""
a an the this that these those it its they them their there here one two three four five six seven eight nine ten first second both each every other another some any all most many more less few same such only own
and or but so because if when while whether as than then also too not no nor cannot never without however although
is are was were be been being am do does did has have had can could may might will would
of in on at to from by with for into out about above below inside outside within over under between through around across against per near next after before during up down
what which who how why where
you your we i me my
report result value number range unit test name line list row page laboratory lab letter mark flag measure measurement level amount count percent percentage
print printed reference interval compare comparison compared higher high lower low equal exactly same different difference outside
show say tell give given include contain describe mean meaning explain explanation use used call called find found look read see write written appear state
part kind type group word term information general example way time day once often usually sometimes always alone together
blood sample body people person someone doctor nurse pharmacist healthcare health professional clinician team
ask talk speak discuss share answer question confirm confirmed check checked repeat
available missing known unknown unclear possible small little piece enough sure certain
many thing factor affect change differ vary depend reason
history symptom medical past condition only prove
simple plain short everyday carry help make made take taken keep move left right
""".split())
_YOUR = r"(?:own\s+)?(?:report|results?|values?|numbers?|sample|doctor|nurse|pharmacist|healthcare|health\s+professional|laboratory|lab|question|medical\s+history|history|symptoms)"
_YOU = r"(?:(?:can|could|may|might)\s+(?:want\s+to\s+)?)?(?:also\s+)?(?:ask|asked|talk|speak|discuss|see|find|read|compare|confirmed|checked|share)\b"
_ILL = re.compile(r"\b(?:disease|disorder|syndrome|infection|cancer|tumou?r|diabet\w+|an(?:a)?emi[ac]|hypertension|hepatitis|cirrhosis|failure|failing|damage\w*|deficien\w+|h(?:ypo|yper)\w+|leuk(?:a)?emia|inflam\w+|illness|sick|condition|problem|attack|stroke|bleeding|clot)\b", re.I)
_PERSONAL = re.compile(r"\b(?:you|your|this|these|it|here|results?|values?|report|high|low|levels?|counts?)\b|\d", re.I)
# "The body is not making enough hormone" states a condition without naming it.
_NOT_WORKING = re.compile(r"\bnot\s+(?:\w+\s+){0,2}(?:enough|well|properly)\b|\bnot\s+(?:mak|work|carry|remov|clot|do)\w*\b|\breasons?\s+(?:for|of|why)\s+your\b", re.I)
_ADVICE = re.compile(r"\b(?:food|eat|drink|water|salt|medicines?|less|more)\b.*\b(?:lower|higher|down|up|help\w*|make|talk)\b|\bto\s+(?:lower|raise)\b|\b(?:medicines?|salt)\b", re.I)
_DENIES = re.compile(r"\b(?:cannot|can not|does not|do not|not (?:mean|show|prove|tell)|whether)\b", re.I)
_TOO = re.compile(r"\btoo\s+(?:high|low|much|little|many|few)\b", re.I)
_TOKEN = re.compile(r"[^\W\d_]+(?:['’][a-z]+)?")


def _forms(w: str) -> set[str]:
    out = {w}
    for end, add in (("'s", ""), ("s", ""), ("es", ""), ("ies", "y"), ("ed", ""), ("d", ""), ("ing", ""), ("ing", "e"), ("ly", "")):
        if w.endswith(end) and len(w) - len(end) >= 2:
            out.add(w[: -len(end)] + add)
    return out


def vocabulary(facts: str) -> frozenset[str]:
    return frozenset(f for w in _TOKEN.findall(facts.lower()) for f in _forms(w))


def problem(text: str, facts: str, names: list[str]) -> str | None:
    """Return a reason code, or None when every sentence is acceptable."""
    if safety.violations(text):
        return "safety"
    known = vocabulary(facts) | _WORDS
    own = "|".join([_YOUR, *(re.escape(n) for n in sorted(names, key=len, reverse=True) if n)])
    result_name = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True) if n)
    for s in re.split(r"(?<=[.!?।])\s+|\n", text.replace("’", "'")):
        low = s.lower()
        if any(not (_forms(w) & known) for w in _TOKEN.findall(low)):
            return "unknown_word"
        # "This cannot show whether you have ..." is the one accepted use of "you have".
        low = re.sub(r"\b(cannot|does not) ([\w\s]{0,30}) whether you (?:have|are)\b", r"\1 \2 whether someone has", low)
        if result_name and re.search(rf"\byour\s+(?:own\s+)?(?:{result_name})\s+(?!(?:results?|values?|levels?|tests?|counts?|numbers?|is|was|and|in|at|of|has a|shows?)\b)\w", low):
            return "personal_statement"
        if _NOT_WORKING.search(s) or _ADVICE.search(s):
            return "condition_or_advice"
        if re.search(rf"\byour\b(?!\s+(?:{own})\b)", low, re.I) or re.search(rf"\byou\b(?!\s+{_YOU})", low):
            return "personal_statement"
        ill = _ILL.search(s)
        if ill and _PERSONAL.search(s) and not _DENIES.search(s[: ill.start()]):
            return "condition"
        if _TOO.search(s) and _PERSONAL.search(s):
            return "verdict"
    return None
