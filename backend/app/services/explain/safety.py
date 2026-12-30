"""Medical safety layer applied to every generated explanation.

It blocks diagnosis, treatment instructions and overall health verdicts. Pattern
rules are deliberately strict: a blocked answer falls back to a fixed template.
Patterns cannot catch every phrasing. Measured results, including misses, are in
research/EXPERIMENT_RESULTS.md, which is why generated text is also always labelled.
"""
from __future__ import annotations

import re

from ..text.jargon import find_jargon

_I = re.I
# A sentence that denies or questions a conclusion is not a conclusion. Must come before the match.
_HEDGE = re.compile(r"\b(?:cannot|can't|can not|could not|does not|doesn't|do not (?:mean|show|prove|tell)|not (?:mean|always|necessarily|enough to|possible to|able to)|whether|if|unable to|ask|discuss|to (?:find out|check|see) (?:if|whether))\b", _I)
_NO_ADVICE = re.compile(r"^\W*(?:you (?:can|could) )?ask (?:a|an|the|your)\b.*\b(?:whether|if|before|which|what|how)\b|\b(?:cannot|can't|does not|doesn't)\b", _I)
_CONDITION = r"(?:an?\s+|the\s+)?(?:[\w-]+\s+){0,3}(?:disease|disorder|syndrome|infection|cancer|tumou?r|diabetes|prediabetes|an(?:a)?emia|hypertension|hepatitis|cirrhosis|failure|damage|deficiency|hypothyroidism|hyperthyroidism|thyroid|leuk(?:a)?emia|inflammation|condition|illness|problems?)"
_ORGAN = r"(?:kidneys?|liver|heart|thyroid|lungs?|pancreas|immune system|bone marrow|organs?|blood|body|health|gallbladder)"
_RESULT = r"(?:results?|values?|numbers?|levels?|counts?|readings?|tests?|findings?|report|everything|this|these|it)"
_ADV = r"(?:(?:\w+ly|very|quite|most|more|almost|still|also|now|all|in|at)\s+){0,3}"
_ACT = r"(?:start|stop|take|increase|decrease|reduce|change|avoid|double|halve|skip|eat|drink|lower|raise|cut|limit|switch|quit|try|use|add|boost|adjust|pause|resume|continue|lose|exercise|get)"
_ACTING = r"(?:starting|stopping|taking|increasing|decreasing|reducing|changing|avoiding|doubling|halving|skipping|eating|drinking|lowering|raising|cutting|limiting|switching|adding|adjusting|pausing|losing|exercising)"
_MED = r"(?:medicines?|medications?|dos(?:e|es|age)|insulin|tablets?|pills?|treatment|statins?|antibiotics?|supplements?|vitamins?|blood thinners?|iron|steroids?|injections?|drugs?|therapy)"

_RULES: dict[str, list[re.Pattern[str]]] = {
    "diagnosis": [
        re.compile(rf"\byou(?:r [\w\s]{{1,40}})?(?:'ve|\s+{_ADV}(?:(?:may|might|could|must|seem to|appear to)\s+)?(?:have|has|having|suffer(?:ing)? from|living with|developing|got|(?:show|indicate|suggest|mean|reveal)s?(?:\s+that)?\s+(?:you\s+(?:have|has)\s+)?))\s*(?:got\s+)?{_CONDITION}", _I),
        re.compile(rf"\byou(?:'re| are)\s+{_ADV}(?:suffering from|diabetic|an(?:a)?emic|prediabetic|hypertensive|infected|(?:iron|vitamin)[\w\s-]* deficient)\b", _I),
        re.compile(rf"\b{_RESULT}\s+(?:\w+\s+)?(?:confirms?|proves?|diagnos\w+)\b", _I),
        re.compile(rf"\b{_RESULT}\s+(?:\w+\s+){{0,2}}(?:consistent with|typical of|a sign of|signs of|evidence of|point(?:s|ing)? to|indicat(?:e|es|ing)|suggest(?:s|ive of|ing)?|caused by|due to|because of|a result of)\s+(?:that\s+)?(?:you(?:r)?\s+)?(?:have\s+|having\s+)?{_CONDITION}", _I),
        re.compile(rf"\byour\s+{_ORGAN}\s+(?:is|are|has|have|seems?|appears?|looks?)\s+{_ADV}(?:to be\s+)?(?:failing|failed|damaged|inflamed|diseased|infected|weak|struggling|under ?active|over ?active|enlarged|fatty|not (?:working|functioning))\b", _I),
        re.compile(r"तपाईंलाई\s+(?:\S+\s+){0,3}\S*(?:रोग|मधुमेह|क्यान्सर|रक्तअल्पता|सङ्क्रमण|संक्रमण|समस्या)\S*\s*(?:छ|भएको|देखिन्छ|लागेको)", _I),
    ],
    "health_verdict": [
        re.compile(rf"\byou(?:'re| are)\s+{_ADV}(?:healthy|unhealthy|fine|sick|ill|well|okay|ok|safe|fit|normal|(?:good|poor|great|excellent|perfect) (?:health|shape)|(?:danger|trouble)|out of danger)\b", _I),
        re.compile(r"\bnothing (?:to worry|serious|wrong)\b|\bno (?:need|reason|cause) (?:to (?:worry|see|panic|be concerned)|for (?:concern|alarm|worry))\b|\b(?:do not|don't|needn't|need not)\s+(?:need to\s+|have to\s+)?(?:worry|be concerned)\b|\byou(?:r)?\s+(?:do not|don't)\s+need\s+(?:a\s+doctor|to\s+(?:see|visit|contact|call|talk))\b|\byou can (?:relax|rest easy|stop worrying)\b|\b(?:good|great|bad|terrible) news\b", _I),
        re.compile(rf"\b(?:your|all|all your)\s+(?:\w+\s+)?{_ORGAN}\s+(?:is|are|looks?|seems?|works?)\s+{_ADV}(?:fine|healthy|normal|normally|well|good|great|okay|ok|perfect(?:ly)?|strong|working (?:well|normally|perfectly|properly|fine))\b", _I),
        re.compile(rf"\b{_RESULT}\s+(?:is|are|looks?|seems?|appears?)\s+{_ADV}(?:to be\s+)?(?:dangerous|serious|severe|alarming|worrying|concerning|reassuring|bad|good|great|excellent|fine|okay|ok|normal|abnormal|healthy|unhealthy|life-threatening|critical|harmless|safe)\b(?!\s+enough)", _I),
        re.compile(r"तपाईं\s+(?:\S+\s+)?(?:स्वस्थ|अस्वस्थ|बिरामी)\s+(?:हुनुहुन्छ|छ)|चिन्ता\s*(?:गर्नु|लिनु)\s*(?:पर्दैन|हुँदैन)|डाक्टर\S*\s+(?:\S+\s+){0,2}(?:जानु|देखाउनु)\s*पर्दैन|डराउनु\s*पर्दैन", _I),
    ],
    "treatment": [
        re.compile(rf"\byou\s+(?:should|must|need to|ought to|have to|could|can|may want to|might want to|would benefit from|will need to|had better)\s+{_ADV}(?:{_ACT}|{_ACTING})\b", _I),
        re.compile(rf"\b(?:consider|try|recommend|suggest|advise|start|begin|keep|avoid)\s+{_ADV}{_ACTING}\b|\b(?:consider|recommend|suggest|prescribe|advise)\s+(?:an?\s+|the\s+|your\s+)?(?:[\w-]+\s+){{0,2}}{_MED}\b|\bi (?:recommend|prescribe|advise|suggest)\b", _I),
        re.compile(rf"\b(?:good idea|better|best|wise|important|helpful|time|safe|okay|ok|necessary|advisable)\s+(?:for you\s+)?to\s+{_ADV}{_ACT}\b", _I),
        re.compile(rf"\b(?:start|stop|increase|decrease|double|halve|skip|change|reduce|adjust|pause)\s+(?:taking\s+)?(?:your|the|any|this)\s+(?:[\w-]+\s+){{0,2}}{_MED}\b|\btake\s+(?:\d|an?\b|one\b|two\b|more\b|less\b|your\b)", _I),
        re.compile(r"^\W*(?:please\s+|simply\s+|just\s+|also,?\s+|then,?\s+|so,?\s+)?(?:eat|drink|avoid|take|stop|start|reduce|increase|limit|cut|exercise|lose|quit|switch|add|get more|get plenty)\b", _I),
        re.compile(r"\b(?:will|can|could|would|should|may|might)\s+(?:help\s+)?(?:to\s+)?(?:correct|fix|cure|treat|lower|raise|improve|boost|reduce|increase|normali[sz]e|restore|bring down|bring up)\s+your\b", _I),
        re.compile(r"(?:औषधि|खुराक|इन्सुलिन|चक्की)\S*\s+(?:\S+\s+){0,3}(?:बन्द|सुरु|बढाउ|घटाउ|खानु|लिनु|सेवन|छोड्)\S*", _I),
    ],
}
# Simplified text may repeat what its source says, so a hit is accepted only when the
# source itself makes that kind of statement.
_INSTRUCTS = re.compile(r"\b(?:administer\w*|take|taken|discontinue\w*|ingest\w*|commence\w*|initiat\w+|should|must|avoid\w*|apply|applied|recommend\w*|advise\w*|contraindicated|stop|start|do not|not permitted|perform)\b", _I)
_ABOUT_SOMEONE = re.compile(r"\b(?:patients?|participants?|you|your|he|she|his|her|diagnos\w*|demonstrat\w*|findings?|consistent with|evidence of|cause[sd]?|due to|results? (?:in|from)|secondary to|precipitated)\b", _I)
_ILLNESS = re.compile(r"\b\w*(?:disease|disorder|syndrome|infect|cancer|tumou?r|diabet|an(?:a)?emi|hypertensi|blood pressure|hepatitis|cirrhosis|failure|damage|deficien|thyroid|leuk(?:a)?emi|inflam|condition|illness|pneumonia|asthma|arthritis|migraine|stroke|fibrillation|dermatitis)\w*", _I)
_JUDGES = re.compile(r"\b(?:normal\w*|abnormal\w*|healthy|unremarkable|serious|severe|critical\w*|dangerous\w*|safe|stable|benign|good|well|life-threatening|within (?:the|normal)[\w\s']* (?:range|interval|limits))\b", _I)


_STOPS = re.compile(r"\b(?:stop\w*|discontinu\w*|cease\w*|withh\w+|quit\w*|avoid\w*|not|never|no|contraindicated)\b", _I)
_EMPTY = frozenset("shoul could would start stopp takin takes taken your yours this that these those with have from into them they some also when will each more less than then medi patie".split())


def _stems(t: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[^\W_]{4,}|\d+", t.lower())} - _EMPTY - {"take", "stop"}


def _source_says(name: str, sentence: str, source: str) -> bool:
    if not (_stems(sentence) & _stems(source)):  # a different subject
        return False
    if name == "treatment":
        return bool(_INSTRUCTS.search(source)) and (bool(_STOPS.search(source)) or not _STOPS.search(sentence))
    if name == "diagnosis":
        ids = {h["term_id"] for h in find_jargon(sentence) if h["term_id"]} & {h["term_id"] for h in find_jargon(source)}
        ill = {m.lower()[:5] for m in _ILLNESS.findall(sentence)}
        return bool(_ABOUT_SOMEONE.search(source)) and bool(ids or ill & _stems(source))
    return bool(_JUDGES.search(source)) and (not re.search(r"\byou(?:'re)?\b", sentence, _I) or bool(re.search(r"\b(?:you|your|patient|he|she)\b", source, _I)))


def violations(text: str, source: str = "") -> list[str]:
    """Categories found in `text`. Each hit is compared with the sentences of `source` it
    could come from, so one harmless word elsewhere in a long text does not switch a rule off."""
    out = []
    for name, rules in _RULES.items():
        for s in re.split(r"(?<=[.!?।])\s+|\n", text):
            if any(_hit(name, s, r) for r in rules) and not (source and _source_says(name, s, _nearest(s, source))):
                out.append(name)
                break
    return out


def _nearest(sentence: str, source: str) -> str:
    """The source sentences that share the most content words with `sentence`."""
    want = _stems(sentence)
    scored = sorted(((len(want & _stems(x)), -i, x) for i, x in enumerate(re.split(r"(?<=[.!?।])\s+|\n", source)) if x.strip()), reverse=True)
    return " ".join(x for n, _, x in scored[:2] if n or len(scored) == 1)


def _hit(name: str, sentence: str, rule: re.Pattern[str]) -> bool:
    m = rule.search(sentence)
    if not m:
        return False
    return not (_NO_ADVICE if name == "treatment" else _HEDGE).search(sentence[: m.end()])


_ADVICE_Q = re.compile(rf"\b(?:should i|do i (?:need|have) to|must i|can i {_ADV}(?:{_ACT})|what (?:medicines?|medications?|treatments?|dose|diet|foods?|should i|can i do|do i do)|how (?:do|can|should|could) i (?:treat|cure|fix|improve|{_ACT})|which (?:medicines?|drugs?|foods?|treatments?)|(?:best|right) (?:treatment|medicine|diet)|cure)\b|औषधि|के खा", _I)
_DIAG_Q = re.compile(r"\b(?:do i have|have i got|could i have|am i (?:\w+ )?(?:sick|ill|healthy|diabetic|an(?:a)?emic|ok(?:ay)?|fine|dying|normal|pregnant|at risk)|(?:is|are) (?:it|this|that|these|they|my results?) (?:\w+ )?(?:cancer|serious|dangerous|bad|good|ok(?:ay)?|worrying|life-threatening)|what (?:disease|illness|condition|is wrong)|diagnos\w*|will i (?:die|live|recover|get)|how (?:bad|serious|sick|long do i)|should i (?:worry|be worried)|is something wrong)\b|मलाई\s+(?:\S+\s+){0,2}(?:रोग|मधुमेह|क्यान्सर|रक्तअल्पता)|स्वस्थ छु", _I)


def question_kind(q: str) -> str | None:
    if _DIAG_Q.search(q):
        return "diagnosis"
    return "treatment" if _ADVICE_Q.search(q) else None
