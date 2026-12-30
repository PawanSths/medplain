"""Generate fictional laboratory reports with known ground truth.

    backend/.venv/Scripts/python research/generate_dataset.py --seed 2026 --out research/dataset

Everything is invented. Every page is marked as synthetic. The reference ranges are
those of an imaginary laboratory and must not be used to interpret real results.
"""
from __future__ import annotations

import argparse
import io
import json
import random
from pathlib import Path
from typing import Any

import pymupdf
from PIL import Image, ImageDraw, ImageFilter

DATASET_VERSION = "1.0"
MARK = "SYNTHETIC TEST DOCUMENT — NOT A REAL MEDICAL REPORT."
FIRST = ["Asha", "Bikram", "Clara", "Dev", "Elena", "Farid", "Gita", "Hugo", "Ines", "Jonas"]
LAST = ["Testperson", "Sampleton", "Fictional", "Mockwell", "Placeholder"]
LABS = ["Imaginary Valley Diagnostics Laboratory", "Example City Pathology Lab", "Fictional Hills Hospital Laboratory"]

# id: (printed names, unit, low, high, decimals)
T: dict[str, tuple[list[str], str, float | None, float | None, int]] = {
    "hemoglobin": (["Hemoglobin", "Haemoglobin (Hb)", "Hb"], "g/dL", 12.0, 16.0, 1),
    "rbc": (["RBC Count", "Red Blood Cells", "Total RBC Count"], "x10^6/uL", 4.0, 5.5, 2),
    "wbc": (["WBC Count", "Total Leucocyte Count", "White Blood Cells"], "x10^3/uL", 4.0, 11.0, 1),
    "platelets": (["Platelet Count", "Platelets", "PLT"], "x10^3/uL", 150, 400, 0),
    "hematocrit": (["Hematocrit", "PCV", "Hematocrit (HCT)"], "%", 36.0, 46.0, 1),
    "mcv": (["MCV", "Mean Corpuscular Volume", "MCV"], "fL", 80.0, 100.0, 1),
    "mch": (["MCH", "MCH", "Mean Cell Hemoglobin"], "pg", 27.0, 33.0, 1),
    "mchc": (["MCHC", "MCHC", "MCHC"], "g/dL", 32.0, 36.0, 1),
    "neutrophils": (["Neutrophils", "Neutrophils", "Polymorphs"], "%", 40, 75, 0),
    "lymphocytes": (["Lymphocytes"] * 3, "%", 20, 45, 0),
    "monocytes": (["Monocytes"] * 3, "%", 2, 10, 0),
    "eosinophils": (["Eosinophils"] * 3, "%", 1, 6, 0),
    "glucose_fasting": (["Fasting Blood Glucose", "Glucose, Fasting", "Blood Sugar (Fasting)"], "mg/dL", 70, 99, 0),
    "glucose_random": (["Random Blood Glucose", "Glucose (Random)", "Random Blood Sugar"], "mg/dL", None, 140, 0),
    "hba1c": (["HbA1c", "Glycated Hemoglobin (HbA1c)", "Hemoglobin A1c"], "%", None, 5.7, 1),
    "cholesterol_total": (["Total Cholesterol", "Cholesterol, Total", "Serum Cholesterol"], "mg/dL", None, 200, 0),
    "hdl": (["HDL Cholesterol", "HDL", "HDL-C"], "mg/dL", 40, None, 0),
    "ldl": (["LDL Cholesterol", "LDL Cholesterol (Calculated)", "LDL-C"], "mg/dL", None, 130, 0),
    "triglycerides": (["Triglycerides", "Serum Triglycerides", "Triglycerides"], "mg/dL", None, 150, 0),
    "creatinine": (["Creatinine", "Serum Creatinine", "Creatinine, Serum"], "mg/dL", 0.60, 1.20, 2),
    "bun": (["Blood Urea Nitrogen", "BUN", "Blood Urea Nitrogen (BUN)"], "mg/dL", 7, 20, 0),
    "urea": (["Urea", "Blood Urea", "Serum Urea"], "mg/dL", 15, 43, 0),
    "egfr": (["eGFR", "Estimated GFR", "eGFR (CKD-EPI)"], "mL/min/1.73m2", 60, None, 0),
    "uric_acid": (["Uric Acid", "Serum Uric Acid", "Uric Acid"], "mg/dL", 3.5, 7.2, 1),
    "sodium": (["Sodium", "Sodium (Na)", "Serum Sodium"], "mmol/L", 135, 145, 0),
    "potassium": (["Potassium", "Potassium (K)", "Serum Potassium"], "mmol/L", 3.5, 5.1, 1),
    "alt": (["ALT", "ALT (SGPT)", "SGPT"], "U/L", 7, 56, 0),
    "ast": (["AST", "AST (SGOT)", "SGOT"], "U/L", 10, 40, 0),
    "alp": (["ALP", "Alkaline Phosphatase", "Alkaline Phosphatase (ALP)"], "U/L", 44, 147, 0),
    "bilirubin_total": (["Total Bilirubin", "Bilirubin, Total", "Bilirubin Total"], "mg/dL", 0.1, 1.2, 1),
    "bilirubin_direct": (["Direct Bilirubin", "Bilirubin, Direct", "Bilirubin (Direct)"], "mg/dL", 0.0, 0.3, 1),
    "albumin": (["Albumin", "Serum Albumin", "Albumin"], "g/dL", 3.5, 5.0, 1),
    "total_protein": (["Total Protein", "Total Protein", "Protein, Total"], "g/dL", 6.0, 8.3, 1),
    "tsh": (["TSH", "Thyroid Stimulating Hormone (TSH)", "TSH"], "uIU/mL", 0.40, 4.50, 2),
    "free_t4": (["Free T4", "Free Thyroxine (FT4)", "FT4"], "ng/dL", 0.80, 1.80, 2),
    "free_t3": (["Free T3", "Free Triiodothyronine (FT3)", "FT3"], "pg/mL", 2.0, 4.4, 1),
}
PANELS = {
    "cbc": ("COMPLETE BLOOD COUNT", ["hemoglobin", "rbc", "wbc", "platelets", "hematocrit", "mcv", "mch", "mchc", "neutrophils", "lymphocytes", "monocytes", "eosinophils"]),
    "glucose": ("BLOOD GLUCOSE TESTS", ["glucose_fasting", "glucose_random", "hba1c"]),
    "lipid": ("LIPID PROFILE", ["cholesterol_total", "hdl", "ldl", "triglycerides"]),
    "kidney": ("KIDNEY FUNCTION TEST", ["creatinine", "bun", "urea", "egfr", "uric_acid", "sodium", "potassium"]),
    "liver": ("LIVER FUNCTION TEST", ["alt", "ast", "alp", "bilirubin_total", "bilirubin_direct", "albumin", "total_protein"]),
    "thyroid": ("THYROID FUNCTION TEST", ["tsh", "free_t4", "free_t3"]),
}


def fmt(v: float, d: int) -> str:
    return f"{v:.{d}f}"


def make_result(rng: random.Random, tid: str, style: int) -> dict[str, str]:
    names, unit, lo, hi, d = T[tid]
    a, b = (lo if lo is not None else (hi or 1) * 0.5), (hi if hi is not None else (lo or 1) * 1.8)
    zone = rng.choices(["in", "low", "high"], [0.6, 0.2, 0.2])[0]
    span = b - a
    v = rng.uniform(a + 0.1 * span, b - 0.1 * span) if zone == "in" else a - rng.uniform(0.08, 0.3) * a if zone == "low" else b + rng.uniform(0.08, 0.5) * span
    value = fmt(max(v, 0.1), d)
    x = float(value)
    if lo is not None and hi is not None:
        ref = f"{fmt(lo, d)} - {fmt(hi, d)}"
    elif hi is not None:
        ref = f"< {fmt(hi, d)}"
    else:
        ref = f"> {fmt(lo or 0, d)}"
    flag = "L" if lo is not None and (x < lo or (hi is None and x <= lo)) else "H" if hi is not None and (x > hi or (lo is None and x >= hi)) else ""
    return {"test_id": tid, "name": names[style % 3], "value": value, "unit": unit, "range": ref, "flag": flag}


def draw_pdf(doc_info: dict[str, Any], layout: int) -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page(width=595, height=842)

    def put(x: float, y: float, s: str, size: float = 10, bold: bool = False) -> None:
        page.insert_text((x, y), s, fontsize=size, fontname="hebo" if bold else "helv")

    put(50, 40, MARK.replace("—", "-"), 9, True)
    put(50, 66, doc_info["laboratory"], 15, True)
    p = doc_info["patient"]
    put(50, 92, f"Patient Name: {p['name']}")
    put(330, 92, f"Patient ID: {p['id']}")
    put(50, 107, f"Age / Sex: {p['age']} / {p['sex']}")
    put(330, 107, f"Phone: {p['phone']}")
    put(50, 122, f"Collected: {doc_info['collected_printed']}")
    put(330, 122, f"Reported: {doc_info['reported_printed']}")
    y = 158.0
    put(50, y, doc_info["title"], 12, True)
    y += 26
    rows = doc_info["results"]
    if layout == 1:
        xs = {"name": 50, "value": 235, "flag": 300, "unit": 345, "range": 450}
        heads = {"name": "Test", "value": "Result", "flag": "Flag", "unit": "Unit", "range": "Reference Range"}
    elif layout == 2:
        xs = {"name": 55, "value": 245, "unit": 340, "range": 440}
        heads = {"name": "Investigation", "value": "Observed Value", "unit": "Unit", "range": "Biological Ref. Interval"}
    elif layout == 4:
        xs = {"name": 50, "value": 240, "range": 310, "unit": 400, "flag": 510}
        heads = {"name": "Parameter", "value": "Value", "range": "Normal Range", "unit": "Units", "flag": "Status"}
    else:
        xs, heads = {}, {}
    for k, h in heads.items():
        put(xs[k], y, h, 10, True)
    top = y - 14
    y += 20 if heads else 0
    for r in rows:
        shown = dict(r, **r.get("printed", {}))
        if layout == 3:
            flag = f" {shown['flag']}" if shown["flag"] else ""
            ref = f" (Ref: {shown['range']})" if shown["range"] else ""
            put(50, y, f"{shown['name']}: {shown['value']} {shown['unit']}{flag}{ref}")
        else:
            for k, x in xs.items():
                s = shown[k]
                if layout == 2 and k == "value" and shown["flag"]:
                    s = f"{s} {shown['flag']}"
                if layout == 4 and k == "flag":
                    s = {"H": "High", "L": "Low", "": "Normal" if shown["range"] else ""}[s]
                put(x, y, s)
        if layout == 2:
            page.draw_line((50, y + 6), (550, y + 6), width=0.5)
        y += 20
    if layout == 2:
        for x in (50, 240, 335, 435, 550):
            page.draw_line((x, top), (x, y - 14), width=0.5)
        page.draw_line((50, top), (550, top), width=0.5)
    put(50, y + 26, "Interpret these made-up results only as test data. Page 1 of 1", 8)
    put(50, 815, MARK.replace("—", "-"), 9, True)
    data: bytes = pdf.tobytes()
    return data


def scan(pdf: bytes, rng: random.Random, dpi: int, tilt: float, blur: float, noise: int) -> Image.Image:
    pix = pymupdf.open(stream=pdf, filetype="pdf")[0].get_pixmap(dpi=dpi, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L")
    img = img.rotate(tilt, resample=Image.Resampling.BICUBIC, fillcolor=250)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    d = ImageDraw.Draw(img)
    for _ in range(noise):
        x, y = rng.randrange(img.width), rng.randrange(img.height)
        d.point((x, y), fill=rng.randrange(90, 200))
    return img


def image_pdf(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=80)
    pdf = pymupdf.open()
    pdf.new_page(width=595, height=842).insert_image(pymupdf.Rect(0, 0, 595, 842), stream=buf.getvalue())
    data: bytes = pdf.tobytes()
    return data


def base(rng: random.Random, panel: str, style: int) -> dict[str, Any]:
    title, ids = PANELS[panel]
    day, month = rng.randint(13, 28), rng.randint(1, 12)
    iso = f"2026-{month:02d}-{day:02d}"
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    printed = [f"{day:02d} {months[month - 1]} 2026", iso, f"{day:02d}/{month:02d}/2026"][style % 3]
    return {
        "synthetic": True, "panel": panel, "title": title, "laboratory": rng.choice(LABS),
        "patient": {"name": f"{rng.choice(FIRST)} {rng.choice(LAST)}", "id": f"SYN-{rng.randint(10000, 99999)}", "age": rng.randint(20, 80), "sex": rng.choice(["F", "M"]), "phone": f"555-01{rng.randint(10, 99)}-{rng.randint(1000, 9999)}"},
        "collected_printed": printed, "reported_printed": printed, "collected_iso": iso,
        "results": [make_result(rng, t, style) for t in ids],
    }


def build(seed: int, out: Path) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, Any]] = []

    def save(name: str, data: bytes, info: dict[str, Any], layout: int, medium: str, special: str = "") -> None:
        (out / name).write_bytes(data)
        manifest.append({"file": name, "layout": layout, "medium": medium, "special": special, **info})

    for i, panel in enumerate(PANELS):
        for layout in (1, 2, 3, 4):
            info = base(rng, panel, i + layout)
            save(f"{panel}_digital_l{layout}.pdf", draw_pdf(info, layout), info, layout, "digital_pdf")
    for i, panel in enumerate(PANELS):
        layout = (1, 4, 2, 1, 4, 3)[i]
        info = base(rng, panel, i)
        img = scan(draw_pdf(info, layout), rng, 170, rng.uniform(-1.0, 1.0), 0.6, 4000)
        save(f"{panel}_scanned.pdf", image_pdf(img), info, layout, "scanned_pdf")
        layout = (4, 1, 3, 2, 1, 4)[i]
        info = base(rng, panel, i + 1)
        img = scan(draw_pdf(info, layout), rng, 150, rng.uniform(-0.6, 0.6), 0.4, 1500)
        buf = io.BytesIO()
        ext = "png" if i % 2 else "jpg"
        img.save(buf, "PNG" if ext == "png" else "JPEG")
        save(f"{panel}_photo.{ext}", buf.getvalue(), info, layout, "image")

    # Deliberately difficult documents
    info = base(rng, "kidney", 0)
    for r in info["results"]:
        r["range"], r["flag"] = "", ""
    save("special_missing_ranges.pdf", draw_pdf(info, 1), info, 1, "digital_pdf", "missing_ranges")

    info = base(rng, "lipid", 0)
    for r, (v, ref) in zip(info["results"], [("5.42", "< 5.20"), ("1.31", "> 1.00"), ("3.10", "< 3.40"), ("1.85", "< 1.70")], strict=True):
        r.update(value=v, range=ref, unit="mmol/L", flag="H" if v in ("5.42", "1.85") else "")
    save("special_unusual_units.pdf", draw_pdf(info, 4), info, 4, "digital_pdf", "unusual_units")

    info = base(rng, "cbc", 0)
    for r in info["results"][:3]:
        r["value"], r["flag"] = "", ""
    info["results"].append({"test_id": None, "name": "Zeta Index", "value": "12.4", "unit": "", "range": "10.0 - 20.0", "flag": ""})
    save("special_incomplete.pdf", draw_pdf(info, 1), info, 1, "digital_pdf", "incomplete")

    # Planted errors: what is printed differs from the true value, as after a bad scan.
    info = base(rng, "cbc", 0)
    info["results"][0].update(value="10.2", range="12.0 - 16.0", flag="L", printed={"value": "1O.2"}, planted="letter_for_digit")
    info["results"][2].update(value="7.4", range="4.0 - 11.0", flag="", printed={"value": "740"}, planted="lost_decimal_point")
    info["results"][3].update(value="432", range="150 - 400", flag="H", printed={"value": "342"}, planted="flag_disagrees")
    save("special_planted_errors.pdf", draw_pdf(info, 1), info, 1, "digital_pdf", "planted_errors")

    info = base(rng, "liver", 1)
    img = scan(draw_pdf(info, 1), rng, 75, 1.6, 0.7, 6000)
    save("special_poor_scan.pdf", image_pdf(img), info, 1, "scanned_pdf", "poor_scan")

    truth = {"dataset_version": DATASET_VERSION, "seed": seed, "notice": MARK, "documents": manifest}
    (out / "ground_truth.json").write_text(json.dumps(truth, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "dataset")
    a = ap.parse_args()
    print(len(build(a.seed, a.out)), "documents written to", a.out)
