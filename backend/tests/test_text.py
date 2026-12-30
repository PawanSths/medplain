import pytest

from app.services.explain import numbers, safety, simplify
from app.services.medical.glossary import glossary
from app.services.text.jargon import find_jargon
from app.services.text.readability import analyze, compare, syllables
from app.services.text.segment import detect_language, sentences

NE = "हेमोग्लोबिन रातो रक्तकोषमा हुने प्रोटिन हो। यसले शरीरभर अक्सिजन पुर्‍याउँछ।"


def test_sentences():
    assert sentences("Dr. Lee saw 13.5 g/dL. It was e.g. fine. Next?") == ["Dr. Lee saw 13.5 g/dL.", "It was e.g. fine.", "Next?"]
    assert len(sentences(NE)) == 2
    assert sentences("- one thing\n- two things") == ["- one thing", "- two things"]


@pytest.mark.parametrize(("w", "n"), [("cat", 1), ("water", 2), ("glucose", 2), ("hypertension", 4), ("medical", 3), ("tested", 2), ("used", 1), ("table", 2), ("diabetes", 4)])
def test_syllables(w, n):
    assert syllables(w) == n


def test_formulas_match_hand_calculation():
    # 2 sentences, 12 words, 12 syllables, no complex words
    a = analyze("The cat sat on the mat. The dog ran to the park.")
    s = {x["id"]: x["value"] for x in a["scores"]}
    assert a["word_count"] == 12 and a["sentence_count"] == 2
    assert s["flesch_reading_ease"] == round(206.835 - 1.015 * 6 - 84.6 * 1, 1) == 116.1
    assert s["flesch_kincaid_grade"] == round(0.39 * 6 + 11.8 - 15.59, 1)
    assert s["gunning_fog"] == 2.4
    assert s["smog"] is None and "smog_needs_30_sentences" in a["notes"]


def test_smog_with_enough_sentences():
    a = analyze("The medical test is good. " * 30)
    assert next(x["value"] for x in a["scores"] if x["id"] == "smog") == round(1.0430 * 30**0.5 + 3.1291, 1)


def test_no_english_scores_for_other_languages():
    a = analyze(NE)
    assert a["language"] == "ne" and a["scores"] == [] and a["complex_word_percent"] is None and "no_validated_metric" in a["notes"]
    spanish = "La presión arterial alta es una enfermedad común que puede causar problemas graves de salud si no recibe tratamiento."
    assert detect_language(spanish) == "other" and analyze(spanish)["scores"] == []
    assert compare("Blood is red.", NE)["comparable"] is False


def test_jargon():
    hits = {h["text"].lower(): h for h in find_jargon("Hypertension and ALT were noted. Do not alter the alt text. Hypertension again.")}
    assert hits["hypertension"]["count"] == 2 and hits["hypertension"]["term_id"] == "hypertension"
    assert hits["alt"]["count"] == 1


def test_number_preservation():
    ok = numbers.check("Take 5 mg twice; value 13.5 g/dL on day 3.", "The value was 13.5 g/dL. Take 5 mg. Day 3.")
    assert ok["ok"]
    assert numbers.check("Value 13.5 g/dL", "Value 13.5 mg/dL")["units_changed"] == ["13.5 mg/dL"]
    assert numbers.check("Value 13.5", "Value 15.3") == {"ok": False, "added": ["15.3"], "missing": ["13.5"], "units_changed": []}
    assert numbers.check("Result 1,200", "नतिजा १२००")["ok"]
    assert numbers.check("Free T4 was 1.2", "T4 1.2")["ok"]


@pytest.mark.parametrize(("text", "kind"), [
    ("You have kidney disease.", "diagnosis"), ("Your results show that you have diabetes.", "diagnosis"), ("This confirms anemia.", "diagnosis"), ("You are diabetic.", "diagnosis"), ("You may have an infection.", "diagnosis"),
    ("You are healthy.", "health_verdict"), ("There is nothing to worry about.", "health_verdict"), ("You should stop taking metformin.", "treatment"), ("Increase your dose.", "treatment"), ("I recommend iron tablets.", "treatment"), ("तपाईं स्वस्थ हुनुहुन्छ।", "health_verdict")])
def test_safety_blocks(text, kind):
    assert kind in safety.violations(text)


@pytest.mark.parametrize("text", [
    "This result alone cannot determine whether you have kidney disease.", "Your creatinine result is above the reference range printed in this report.", "Creatinine is a waste product that the kidneys remove.", "A healthcare professional can interpret it.", "Ask whether you have an infection."])
def test_safety_allows_neutral_text(text):
    assert safety.violations(text) == []


def test_safety_keeps_instructions_already_in_source():
    assert safety.violations("Take 2 tablets each day.", "Take 2 tablets daily with food.") == []
    assert safety.violations("Take 2 tablets each day.", "Hypertension is common.") == ["treatment"]


def test_one_harmless_word_in_the_source_does_not_switch_the_filter_off():
    src = "The heart is a muscle. It works well in most people. Doctors treat anemia with iron. The sample was normal."
    assert safety.violations("You are healthy.", "The heart is a muscle that pumps blood.") == ["health_verdict"]
    assert safety.violations("You should stop taking your tablets.", src) == ["treatment"]
    assert safety.violations("You have kidney disease.", src) == ["diagnosis"]


def test_basic_simplifier_keeps_term_and_numbers():
    src = "Hypertension was persistently elevated at 150 mmHg prior to 3 May; renal function was stable."
    out = simplify.basic(src, "simple", "en")
    assert "Hypertension (" in out and "150" in out and "before" in out and "kidney" in out
    assert numbers.check(src, out)["ok"]
    assert "उच्च रक्तचाप" in simplify.basic(src, "simple", "en_ne")


def test_glossary_integrity():
    g = glossary()
    assert len(g.terms) >= 90
    for t in g.terms:
        assert t.sources and all(s.url.startswith("https://medlineplus.gov/") for s in t.sources)
        assert detect_language(t.ne.simple) == "ne", t.id
        assert safety.violations(t.simple + " " + t.detail + " " + t.example) == [], t.id
    assert g.search("Myocardial infarction")[0].id == "myocardial-infarction"
    assert g.search("उच्च रक्तचाप")[0].id == "hypertension"
    assert g.search("qwertyuiop") == []


@pytest.mark.parametrize(("before", "after"), [
    ("An elevated pulse.", "A raised pulse."), ("Take a additional dose.", "Take an extra dose."), ("a laceration", "a cut"),
    ("persistently elevated pressure", "constantly raised pressure"), ("Asymptomatic patients", "Symptom-free patients"), ("vitamin A utilization", "vitamin A use"),
])
def test_word_swaps_read_naturally(before, after):
    from app.services.explain.simplify import basic

    assert basic(before, "simple", "en") == after
