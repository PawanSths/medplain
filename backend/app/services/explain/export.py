"""Download formats for a simplified report. All content is escaped."""
from __future__ import annotations

import html
import io
from pathlib import Path
from typing import Any

from ...core.errors import AppError

H = {
    "en": {"title": "Your simplified report", "file": "Report file", "lab": "Laboratory", "collected": "Sample collected", "results": "Your results", "value": "Result", "range": "Range printed in the report", "flag": "Laboratory flag", "measures": "What it measures", "terms": "Words explained", "gaps": "What this report does not tell us", "questions": "Questions to discuss with a healthcare professional", "sources": "Sources", "none": "Not printed", "made": "Made by MedPlain on", "ne_note": "", "ai": "Written by an AI model and checked automatically. It can still contain mistakes.", "page": "page"},
    "ne": {"title": "तपाईंको सरल रिपोर्ट", "file": "रिपोर्ट फाइल", "lab": "प्रयोगशाला", "collected": "नमुना लिएको मिति", "results": "तपाईंका नतिजा", "value": "नतिजा", "range": "रिपोर्टमा छापिएको दायरा", "flag": "प्रयोगशालाको चिन्ह", "measures": "यसले के मापन गर्छ", "terms": "शब्दको अर्थ", "gaps": "यो रिपोर्टले के बताउँदैन", "questions": "स्वास्थ्यकर्मीसँग सोध्न सकिने प्रश्न", "sources": "स्रोत", "none": "छापिएको छैन", "made": "MedPlain द्वारा तयार", "ne_note": "यो नेपाली पाठ चिकित्सकीय रूपमा प्रमाणित गरिएको होइन।", "ai": "AI ले लेखेको र स्वचालित रूपमा जाँचिएको। यसमा अझै गल्ती हुन सक्छ।", "page": "पृष्ठ"},
}
CSS = """body{font-family:'Segoe UI','Nirmala UI',Arial,sans-serif;color:#1c2b33;line-height:1.5;max-width:46rem;margin:2rem auto;padding:0 1rem}
h1{color:#0f4c5c;font-size:1.7rem}h2{color:#0f4c5c;font-size:1.2rem;margin-top:1.6rem}h3{font-size:1.05rem;margin-bottom:.2rem}.r{border-top:1px solid #c9d6da;padding-top:.4rem}.n{color:#51646d;font-size:.9rem}.box{border:1px solid #c9d6da;padding:.6rem}"""


def to_html(body: dict[str, Any], info: dict[str, str | None], pdf: bool = False) -> str:
    lang = "ne" if body["language"] == "ne" else "en"
    h = H[lang]

    def e(s: Any) -> str:
        return html.escape(str(s or ""))

    p = [f"<h1>{h['title']}</h1>", f"<p class='n'>{h['made']} {e(info['date'])}</p>", f"<p>{h['file']}: {e(info['filename'])}<br/>{h['lab']}: {e(info['laboratory'] or '-')}<br/>{h['collected']}: {e(info['collected'] or '-')}</p>"]
    p.append(f"<p class='box'><b>{e(body['disclaimer'])}</b></p>")
    if h["ne_note"]:
        p.append(f"<p class='n'>{h['ne_note']}</p>")
    p += [f"<p>{e(s)}</p>" for s in body["summary"]]
    if body.get("ai_summary"):
        p.append(f"<p>{e(body['ai_summary'])}</p><p class='n'>{h['ai']} ({e(body['generator'])})</p>")
    p.append(f"<h2>{h['results']}</h2>")
    for r in body["results"]:
        page = f" ({h['page']} {r['page']})" if r["page"] else ""
        p.append(f"<div class='r'><h3>{e(r['name'])}</h3><p>{h['value']}: <b>{e(r['value'])} {e(r['unit'])}</b>{page}<br/>{h['range']}: {e(r['range'] or h['none'])}" + (f"<br/>{h['flag']}: {e(r['flag'])}" if r["flag"] else "") + "</p>")
        p.append(f"<p>{e(r['position_text'])}</p>")
        if r["measures"]:
            p.append(f"<p>{h['measures']}: {e(r['measures'])}</p>")
        if r.get("ai_text"):
            p.append(f"<p>{e(r['ai_text'])}</p>")
        p.append(f"<p class='n'>{e(' '.join(r['limitations']))}</p></div>")
    for key, items in (("terms", [f"{x['label']}: {x['simple']}" for x in body["terms"]]), ("gaps", body["gaps"]), ("questions", body["questions"])):
        p.append(f"<h2>{h[key]}</h2><ul>" + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>")
    p.append(f"<h2>{h['sources']}</h2><ul>" + "".join(f"<li>{e(s['title'])}. {e(s['name'])}. {e(s['url'])}</li>" for s in body["sources"]) + "</ul>")
    inner = "".join(p)
    if pdf:
        return inner
    return f"<!doctype html><html lang='{lang}'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>{h['title']}</title><style>{CSS}</style></head><body>{inner}</body></html>"


def to_pdf(body: dict[str, Any], info: dict[str, str | None]) -> bytes:
    import pymupdf

    needs_nepali = body["language"] != "en"
    css = "body{font-family:sans-serif;font-size:10pt;color:#1c2b33;line-height:1.35}h1{font-size:18pt;color:#0f4c5c}h2{font-size:13pt;color:#0f4c5c;margin-top:12pt}h3{font-size:11pt;margin-bottom:0}.n{color:#51646d;font-size:8.5pt}"
    archive = None
    if needs_nepali:
        font = next((f for f in (Path(r"C:\Windows\Fonts\Nirmala.ttc"), Path(r"C:\Windows\Fonts\Nirmala.ttf"), Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf")) if f.exists()), None)
        if font is None:
            raise AppError("no_nepali_font", "This computer has no Nepali font for PDF files. Please download the web page version instead.", 409)
        archive = pymupdf.Archive(str(font.parent))
        css = f"@font-face{{font-family:dev;src:url({font.name});}}" + css.replace("font-family:sans-serif", "font-family:dev")
    story = pymupdf.Story(html=to_html(body, info, pdf=True), user_css=css, archive=archive)
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    page = pymupdf.paper_rect("a4")
    more = 1
    while more:
        dev = writer.begin_page(page)
        more, _ = story.place(page + (48, 48, -48, -48))
        story.draw(dev)
        writer.end_page()
    writer.close()
    return buf.getvalue()
