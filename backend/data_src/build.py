"""Convert the reviewable, pipe-separated sources into packaged JSON.

Run: python data_src/build.py   (from the backend folder)
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE.parent / "app" / "data"
BASE = "https://medlineplus.gov/"


def rows(name: str, columns: int) -> list[list[str]]:
    out = []
    for line in (HERE / name).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != columns:
            raise SystemExit(f"{name}: expected {columns} columns, got {len(parts)}: {parts[0]}")
        out.append(parts)
    return out


def split(value: str) -> list[str]:
    return [v.strip() for v in value.split(";") if v.strip()]


def main() -> None:
    terms = []
    for r in rows("glossary.txt", 13):
        sources = []
        for item in split(r[10]):
            path, title = item.split("=", 1)
            sources.append({"name": "MedlinePlus, National Library of Medicine", "title": title, "url": BASE + path})
        terms.append(
            {
                "id": r[0], "term": r[1], "aliases": split(r[2]), "category": r[3], "simple": r[4], "detail": r[5],
                "refers_to": r[6], "why_used": r[7], "example": r[8], "related": split(r[9]), "sources": sources,
                "ne": {"term": r[11], "simple": r[12]},
            }
        )
    ids = [t["id"] for t in terms]
    assert len(ids) == len(set(ids)), "duplicate glossary ids"
    for t in terms:
        for rel in t["related"]:
            assert rel in ids, f"{t['id']}: unknown related id {rel}"
    tests = []
    for r in rows("lab_tests.txt", 7):
        assert r[5] in ids, f"{r[0]}: unknown glossary id {r[5]}"
        tests.append(
            {"id": r[0], "name": r[1], "aliases": split(r[2]), "panel": r[3], "loinc": r[4] or None,
             "glossary_id": r[5], "units": split(r[6])}
        )
    for name, data in (("glossary.json", {"version": "2026.12.1", "reviewed": "2026-12-25", "terms": terms}),
                       ("lab_tests.json", {"version": "2026.12.1", "tests": tests})):
        (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(terms), "terms,", len(tests), "tests")


if __name__ == "__main__":
    main()
