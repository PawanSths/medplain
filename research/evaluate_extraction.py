"""Measure extraction against ground truth by running the real isolated worker.

Two documents are read at a time; results do not depend on the order or on timing.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.documents.checks import MUST_CHECK  # noqa: E402
from app.services.documents.runner import run_worker  # noqa: E402
from app.services.documents.values import normalize_flag, normalize_unit, parse_range  # noqa: E402


def same_range(a: str, b: str) -> bool:
    x, y = parse_range(a), parse_range(b)
    return x == y and (x.kind != "unclear" or a == b)


def score(doc: dict[str, Any], out: dict[str, Any]) -> dict[str, Any]:
    c: Counter[str] = Counter()
    errors: list[str] = []
    got = [r for p in out.get("pages", []) for r in p["results"]]
    used: set[int] = set()
    for t in doc["results"]:
        if not t["value"]:  # printed without a value: nothing should be extracted
            c["blank_rows"] += 1
            c["blank_rows_invented"] += any(t["test_id"] and r["test_id"] == t["test_id"] for r in got)
            continue
        printed = t.get("printed", {}).get("value", t["value"])
        c["expected"] += 1
        i = next((i for i, r in enumerate(got) if i not in used and (r["test_id"] == t["test_id"] if t["test_id"] else r["name"] == t["name"])), None)
        if i is None:
            c["missing_rows"] += 1
            errors.append(f"missing row: {t['name']}")
            continue
        used.add(i)
        r = got[i]
        c["name_ok"] += 1
        if not r["value"]:  # the row is shown, but the reader is asked for the value
            c["value_left_open"] += 1
        checks = {
            "value_ok": r["value"] == printed,
            "unit_ok": normalize_unit(r["unit"]) == normalize_unit(t["unit"]),
            "range_ok": same_range(r["range"], t["range"]),
            "flag_ok": (normalize_flag(r["flag"]) or "").replace("N", "") == t["flag"],
        }
        for k, ok in checks.items():
            c[k] += ok
        must = bool(set(r["reasons"]) & MUST_CHECK)
        if "planted" in t:
            c["planted"] += 1
            c["planted_caught"] += must
        elif r["value"] and not checks["value_ok"]:
            c["wrong_value"] += 1
            c["wrong_value_caught"] += must
            errors.append(f"value {t['name']}: printed {printed!r}, read {r['value']!r}, review requested: {must}")
        for k in ("unit_ok", "range_ok", "flag_ok"):
            if not checks[k]:
                errors.append(f"{k[:-3]} {t['name']}: read {r[{'unit_ok': 'unit', 'range_ok': 'range', 'flag_ok': 'flag'}[k]]!r}")
        c["asked_to_check"] += must
    c["extra_rows"] = len(got) - len(used)
    errors += [f"extra row: {r['name']!r} = {r['value']!r}" for i, r in enumerate(got) if i not in used]
    if out.get("error"):
        errors.insert(0, f"document not read: {out['error']}")
        c["documents_failed"] += 1
    meta = out.get("metadata", {})
    c["dates"] = 1
    c["dates_ok"] = int((meta.get("collected") or {}).get("iso") == doc["collected_iso"])
    return {"file": doc["file"], "medium": doc["medium"], "special": doc["special"], "counts": dict(c), "errors": errors}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=ROOT / "research" / "dataset")
    ap.add_argument("--out", type=Path, default=ROOT / "research" / "results" / "extraction.json")
    ap.add_argument("--only", choices=["digital", "ocr"], default=None)
    a = ap.parse_args()
    truth = json.loads((a.dataset / "ground_truth.json").read_text(encoding="utf-8"))
    docs = [d for d in truth["documents"] if a.only is None or (d["medium"] == "digital_pdf") == (a.only == "digital")]
    began = time.perf_counter()

    def one(d: dict[str, Any]) -> dict[str, Any]:
        data = (a.dataset / d["file"]).read_bytes()
        return score(d, run_worker(data, "pdf" if d["file"].endswith("pdf") else "image"))

    with ThreadPoolExecutor(2) as pool:
        scored = list(pool.map(one, docs))
    groups: dict[str, Counter[str]] = defaultdict(Counter)
    for s in scored:
        name = "poor_scan (reported separately)" if s["special"] == "poor_scan" else s["medium"]
        groups[name].update(s["counts"])
    summary = {}
    for name, c in groups.items():
        n = max(1, c["expected"])
        summary[name] = {
            "expected_rows": c["expected"],
            **{f"{k}_accuracy": round(c[f"{k}_ok"] / n, 4) for k in ("name", "value", "unit", "range", "flag")},
            **{k: c[k] for k in ("documents_failed", "missing_rows", "value_left_open", "extra_rows", "wrong_value", "wrong_value_caught", "planted", "planted_caught", "asked_to_check", "blank_rows", "blank_rows_invented", "dates", "dates_ok")},
        }
    result = {"dataset_version": truth["dataset_version"], "seed": truth["seed"], "documents": len(docs), "seconds": round(time.perf_counter() - began, 1), "summary": summary, "documents_detail": scored}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1))
    for s in scored:
        if s["errors"]:
            print(s["file"], ascii(s["errors"][:8]))
    print("seconds", result["seconds"])


if __name__ == "__main__":
    main()
