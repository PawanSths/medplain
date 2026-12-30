import pytest

from app.services.documents.checks import match_test, reasons
from app.services.documents.values import normalize_flag, normalize_unit, parse_date, parse_number, parse_range, position
from app.services.medical.glossary import lab_index, lab_tests


@pytest.mark.parametrize(("text", "value"), [("13.5", 13.5), ("1,50,000", 150000), ("250,000", 250000), ("<0.5", 0.5), (".8", 0.8), ("12*", 12)])
def test_numbers(text, value):
    assert parse_number(text).value == value


@pytest.mark.parametrize("text", ["1O.2", "13,5", "l3.5", "3.8.", "", "Negative", "12-14", "1.2.3", "10,00"])
def test_ambiguous_numbers_are_never_guessed(text):
    assert parse_number(text) is None


@pytest.mark.parametrize(("raw", "want"), [("mg/dl", "mg/dL"), ("gm/dL", "g/dL"), ("x10^3/µL", "10^3/uL"), ("10³/uL", "10^3/uL"), ("K/uL", "10^3/uL"), ("million/cumm", "10^6/uL"), ("lakhs/cumm", "10^5/uL"), ("µmol/L", "umol/L"), ("mL/min/1.73m²", "mL/min/1.73m2"), ("IU/L", "U/L"), ("µIU/mL", "uIU/mL"), ("bananas", None), ("", None)])
def test_units(raw, want):
    assert normalize_unit(raw) == want


def test_every_catalogue_unit_is_recognised():
    for t in lab_tests().values():
        for u in t.units:
            assert normalize_unit(u) == u, (t.id, u)


@pytest.mark.parametrize(("text", "kind", "low", "high"), [
    ("12.0 - 16.0", "between", 12, 16), ("(0.4–4.0)", "between", 0.4, 4), ("1,50,000 - 4,50,000", "between", 150000, 450000), ("< 200", "max", None, 200), ("Up to 40", "max", None, 40),
    ("> 60", "min", 60, None), ("Desirable: < 200", "max", None, 200), ("150 - 400 x10^3/uL", "between", 150, 400), ("> 60 mL/min/1.73m2", "min", 60, None),
    ("M: 13-17 F: 12-15", "multiple", None, None), ("Male: 13 - 17", "multiple", None, None), ("<200 desirable, 200-239 borderline", "multiple", None, None), ("", "missing", None, None), ("N/A", "missing", None, None), ("16 - 12", "unclear", None, None), ("about 12", "unclear", None, None)])
def test_ranges(text, kind, low, high):
    r = parse_range(text)
    assert (r.kind, r.low, r.high) == (kind, low, high)


@pytest.mark.parametrize(("value", "rng", "want"), [
    ("11.9", "12.0 - 16.0", "below"), ("12.0", "12.0 - 16.0", "within"), ("16.0", "12.0 - 16.0", "within"), ("16.1", "12.0 - 16.0", "above"),
    ("200", "< 200", "above"), ("200", "Up to 200", "within"), ("60", "> 60", "below"), ("61", "> 60", "within"),
    ("<0.3", "0.4 - 4.0", "below"), ("<0.5", "0.4 - 4.0", "undetermined"), ("<0.5", "< 1.0", "within"), (">90", "> 60", "within"), (">100", "0 - 50", "above"),
    ("12", "", "undetermined"), ("Negative", "1 - 2", "undetermined"), ("13", "M: 13-17 F: 12-15", "undetermined")])
def test_position(value, rng, want):
    assert position(value, rng)[0] == want


@pytest.mark.parametrize(("text", "iso"), [("14 Feb 2026", "2026-02-14"), ("2026-02-14", "2026-02-14"), ("14/02/2026", "2026-02-14"), ("02/14/2026", "2026-02-14"), ("03/04/2026", None), ("Feb 14, 2026", "2026-02-14"), ("31 Feb 2026", None)])
def test_dates_keep_ambiguity(text, iso):
    assert parse_date(text)[1] == iso


def test_flags():
    assert [normalize_flag(x) for x in ("H", "low", "↑", "Normal", "xyz")] == ["H", "L", "H", "N", None]


def test_test_name_matching():
    assert match_test("Haemoglobin (Hb)") == ("hemoglobin", True)
    assert match_test("SGPT / ALT") == ("alt", True)
    assert match_test("Redbloodcellcount") == ("rbc", True)
    assert match_test("Creatlnine") == ("creatinine", False)
    assert match_test("Urine Creatinine") == (None, False)
    assert match_test("Zeta Index") == (None, False)
    assert len(lab_index()) > 200


def check(**kw):
    base = {"test_id": "hemoglobin", "exact_name": True, "value": "13", "unit": "g/dL", "range_text": "12 - 16", "flag": "", "confidence": None}
    return reasons(**(base | kw))


def test_review_reasons():
    assert check() == []
    assert "low_confidence" in check(confidence=0.6)
    assert "possible_decimal_error" in check(value="135")
    assert "flag_conflict" in check(flag="H")
    assert "flag_conflict" in check(value="11", flag="Normal")
    assert "unclear_number" in check(value="1O.2")
    assert "missing_range" in check(range_text="")
    assert "unexpected_unit" in check(unit="mg/dL")
    assert "unknown_test" in check(test_id=None)


def test_scan_line_without_a_value_is_kept_for_the_reader():
    from app.services.documents.ocr import loosen
    from app.services.documents.parse import Word, parse_page

    def line(y: float, *cells: tuple[float, str]) -> list[Word]:
        return [Word(t, x, y, x + 8 * len(t), y + 12, 0.95) for x, t in cells]

    words = line(10, (10, "Test"), (200, "Result"), (300, "Unit"), (400, "Reference Range")) + line(40, (10, "Eosinophils"), (300, "%"), (400, "1-6")) + line(70, (10, "Monocytes"), (200, "8"), (300, "%"), (400, "2-10"))
    first, second = parse_page(words, 595, 842, 1, "ocr:rapidocr").results
    assert (first["value"], first["unit"], first["range"]) == ("", "%", "1-6") and "value_not_read" in first["reasons"]
    assert second["value"] == "8" and "value_not_read" not in second["reasons"]
    # In a PDF with real text, an empty cell really is empty.
    assert [r["name"] for r in parse_page(words, 595, 842, 1, "pdf_text").results] == ["Monocytes"]
    assert loosen("TSH: 0.36ulU/mL") == "TSH: 0.36 uIU/mL" and loosen("45 mg/dL（Ref:") == "45 mg/dL (Ref:"
