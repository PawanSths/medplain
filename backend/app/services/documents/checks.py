"""Reasons an extracted row should be looked at by the user."""
from __future__ import annotations

import difflib
from functools import lru_cache

from ..medical.glossary import lab_index, lab_tests, norm
from .values import normalize_flag, normalize_unit, parse_number, parse_range, position

LOW_CONFIDENCE = 0.90
# These concern the number itself, so the user must check the row before confirming.
MUST_CHECK = {"value_not_read", "low_confidence", "unclear_number", "possible_decimal_error", "flag_conflict", "layout_unclear", "approximate_name", "unclear_range"}


@lru_cache
def _compact() -> dict[str, str]:
    return {k.replace(" ", ""): v for k, v in lab_index().items() if len(k) > 2}


def match_test(name: str) -> tuple[str | None, bool]:
    """Return (test id, exact?). Only near-identical spellings are matched approximately."""
    key = norm(name)
    idx = lab_index()
    if key in idx:
        return idx[key], True
    compact = key.replace(" ", "")
    if compact in _compact():
        return _compact()[compact], True
    if len(compact) >= 7:
        close = difflib.get_close_matches(compact, _compact().keys(), n=2, cutoff=0.88)
        ids = {_compact()[c] for c in close}
        if len(ids) == 1:
            return ids.pop(), False
    return None, False


def reasons(*, test_id: str | None, exact_name: bool, value: str, unit: str, range_text: str, flag: str,
            confidence: float | None, layout_ok: bool = True, unsupported_sample: bool = False) -> list[str]:
    out: list[str] = []
    if confidence is not None and confidence < LOW_CONFIDENCE:
        out.append("low_confidence")
    if unsupported_sample:
        out.append("unsupported_sample")
    elif test_id is None:
        out.append("unknown_test")
    elif not exact_name:
        out.append("approximate_name")
    if not layout_ok:
        out.append("layout_unclear")
    n = parse_number(value)
    if not value.strip():
        out.append("value_not_read")
    elif n is None:
        out.append("unclear_number" if any(c.isdigit() for c in value) else "non_numeric")
    canon = normalize_unit(unit)
    if not unit.strip():
        out.append("missing_unit")
    elif canon is None:
        out.append("unknown_unit")
    elif test_id and canon not in lab_tests()[test_id].units:
        out.append("unexpected_unit")
    r = parse_range(range_text)
    if r.kind == "missing":
        out.append("missing_range")
    elif r.kind == "multiple":
        out.append("multiple_ranges")
    elif r.kind == "unclear":
        out.append("unclear_range")
    elif n is not None:
        hi, lo = r.high, r.low
        if (hi and n.value >= 8 * hi and r.kind == "between") or (lo and n.value <= lo / 8 and n.value > 0):
            out.append("possible_decimal_error")
        pos, _ = position(value, range_text)
        f = normalize_flag(flag)
        if f in ("H", "HH") and pos in ("within", "below") or f in ("L", "LL") and pos in ("within", "above") or f == "N" and pos in ("below", "above"):
            out.append("flag_conflict")
    return out
