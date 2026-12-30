"""Medication label text from openFDA. Shown as official labeling, never as advice."""
from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.errors import AppError
from .http import get_cached, remember_source

SECTIONS = {
    "indications_and_usage": "What the label says it is used for",
    "purpose": "Purpose",
    "boxed_warning": "Boxed warning (the strongest warning on a label)",
    "warnings": "Warnings", "warnings_and_cautions": "Warnings and precautions",
    "contraindications": "When the label says it should not be used",
    "adverse_reactions": "Side effects listed on the label",
}


def search(db: Session, name: str) -> dict[str, Any]:
    q = re.sub(r"[^A-Za-z0-9 -]", "", name).strip()
    if len(q) < 3:
        raise AppError("empty_query", "Please type at least three letters of a medicine name.")
    s = get_settings()
    query = f'(openfda.generic_name:"{q}" OR openfda.brand_name:"{q}")'
    params = {"search": query, "limit": "5"}
    f = get_cached(db, s.openfda_url, params | ({"api_key": s.openfda_api_key} if s.openfda_api_key else {}), cache_params=params)
    try:
        items = json.loads(f.text).get("results", []) if f.text else []
    except ValueError:
        raise AppError("source_error", "The medication source gave an unreadable answer.", 502) from None
    out = []
    for it in items:
        o = it.get("openfda", {})
        setid = it.get("set_id", "")
        if not re.fullmatch(r"[0-9a-fA-F-]{36}", setid):
            continue
        url = f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={setid}"
        title = ", ".join(o.get("brand_name", [])[:2]) or ", ".join(o.get("generic_name", [])[:1])
        date = it.get("effective_time", "")
        remember_source(db, "openFDA drug labeling, U.S. Food and Drug Administration", title, url, f.retrieved_at)
        out.append({
            "title": title, "generic_name": ", ".join(o.get("generic_name", [])[:2]), "manufacturer": ", ".join(o.get("manufacturer_name", [])[:1]),
            "sections": [{"id": k, "label": label, "text": re.sub(r"\s+", " ", " ".join(it[k]))[:2500], "shortened": len(" ".join(it[k])) > 2500} for k, label in SECTIONS.items() if it.get(k)],
            "source": {"name": "openFDA drug labeling, U.S. Food and Drug Administration", "title": title, "url": url, "retrieved_at": f.retrieved_at, "stale": f.stale, "section": "Drug label",
                       "last_updated": f"{date[:4]}-{date[4:6]}-{date[6:8]}" if re.fullmatch(r"\d{8}", date) else None},
        })
    return {"query": name, "results": out}
