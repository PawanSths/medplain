import io
import json

import pytest
from PIL import Image

from app.services.documents import runner

from .conftest import upload

pytestmark = pytest.mark.pdf


def rows(d):
    return {r["name"]: r for r in d["results"]}


def test_full_report_journey(client, dataset):
    out, truth = dataset
    d = upload(client, "cbc.pdf", (out / "special_planted_errors.pdf").read_bytes())
    t = truth["special_planted_errors.pdf"]
    assert d["status"] == "needs_review" and d["meta"]["report_type"] == "cbc" and d["meta"]["collected_date"] == t["collected_iso"]
    assert d["meta"]["laboratory"] == t["laboratory"] and len(d["results"]) == 12
    r = rows(d)
    hb, wbc, plt = (r[t["results"][i]["name"]] for i in (0, 2, 3))
    assert "unclear_number" in hb["reasons"] and "possible_decimal_error" in wbc["reasons"] and "flag_conflict" in plt["reasons"]
    assert hb["position"] == "undetermined"
    assert client.post(f"/api/reports/{d['id']}/confirm").status_code == 409
    for row, i in ((hb, 0), (wbc, 2), (plt, 3)):
        fixed = client.patch(f"/api/reports/{d['id']}/results/{row['id']}", json={"value": t["results"][i]["value"]}).json()
        assert fixed["status"] == "corrected" and not fixed["must_check"] and fixed["raw"]["value"] == t["results"][i]["printed"]["value"]
    assert client.post(f"/api/reports/{d['id']}/confirm").json()["status"] == "confirmed"
    body = client.post(f"/api/reports/{d['id']}/explain", json={}).json()
    assert {x["value"] for x in body["results"]} == {x["value"] for x in t["results"]}
    # The stored original is byte-for-byte what was uploaded.
    assert client.get(f"/api/reports/{d['id']}/original").content == (out / "special_planted_errors.pdf").read_bytes()
    img = client.get(f"/api/reports/{d['id']}/pages/1/image").content
    assert Image.open(io.BytesIO(img)).format == "JPEG"
    x0, y0, x1, y1 = hb["bbox"]
    assert 0 < x0 < x1 < 1 and 0 < y0 < y1 < 1


def test_missing_ranges_and_incomplete(client, dataset):
    out, _ = dataset
    d = upload(client, "a.pdf", (out / "special_missing_ranges.pdf").read_bytes())
    assert d["results"] and all(r["range"] == "" and "missing_range" in r["reasons"] and r["position"] == "undetermined" for r in d["results"])
    d = upload(client, "b.pdf", (out / "special_incomplete.pdf").read_bytes())
    assert "Hemoglobin" not in rows(d) and rows(d)["Zeta Index"]["test_id"] is None


def test_files_on_disk_are_encrypted_and_removed(client, dataset, data_dir):
    out, truth = dataset
    data = (out / "thyroid_digital_l1.pdf").read_bytes()
    d = upload(client, "../../evil/Asha report.pdf", data)
    assert d["filename"] == "Asha report.pdf"
    folder = data_dir / "files" / d["id"]
    files = list(folder.iterdir())
    assert len(files) == 2 and all(f.read_bytes().startswith(b"MPE1") for f in files)
    patient = truth["thyroid_digital_l1.pdf"]["patient"]["name"].encode()
    assert all(patient not in f.read_bytes() for f in [*files, data_dir / "medplain.db"])
    client.delete(f"/api/reports/{d['id']}")
    assert not folder.exists()


@pytest.mark.parametrize(("name", "data", "status", "code"), [
    ("a.exe", b"MZ", 415, "unsupported_type"), ("a.pdf", b"MZ\x90", 415, "unsupported_type"), ("a.pdf", b"", 400, "empty_file"), ("a.pdf", b"\x89PNG\r\n\x1a\n123", 415, "type_mismatch"), ("a.html", b"%PDF-1.7", 415, "unsupported_type")])
def test_upload_validation(client, name, data, status, code):
    r = client.post("/api/reports", content=data, headers={"x-file-name": name})
    assert r.status_code == status and r.json()["error"]["code"] == code


def test_oversized_upload(client, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    assert client.post("/api/reports", content=b"%PDF-" + b"0" * 1_100_000, headers={"x-file-name": "a.pdf"}).status_code == 413


def test_damaged_and_locked_and_long_files(client):
    import pymupdf
    assert upload(client, "a.pdf", b"%PDF-1.7 not really")["error_code"] == "corrupt_file"
    assert upload(client, "a.png", b"\x89PNG\r\n\x1a\nbroken")["error_code"] == "corrupt_file"
    doc = pymupdf.open()
    doc.new_page()
    locked = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    assert upload(client, "a.pdf", locked)["error_code"] == "password_protected"
    for _ in range(20):
        doc.new_page()
    assert upload(client, "a.pdf", doc.tobytes())["error_code"] == "too_many_pages"


def test_huge_image_is_refused(client):
    buf = io.BytesIO()
    Image.new("1", (12000, 9000)).save(buf, "PNG")
    assert upload(client, "a.png", buf.getvalue())["error_code"] == "image_too_large"


def test_timeout_stops_the_reader(dataset):
    out, _ = dataset
    assert runner.run_worker((out / "cbc_digital_l1.pdf").read_bytes(), "pdf", timeout=0.05) == {"error": "timeout"}


def test_missing_ocr_engine_is_reported(client, dataset, monkeypatch):
    from app.core.config import get_settings
    out, _ = dataset
    monkeypatch.setattr(get_settings(), "ocr_engine", "none")
    d = upload(client, "a.png", (out / "glucose_photo.png").read_bytes()) if (out / "glucose_photo.png").exists() else upload(client, "a.pdf", (out / "glucose_scanned.pdf").read_bytes())
    assert d["status"] == "failed" and d["error_code"] == "ocr_unavailable" and "OCR" in d["error"]


def test_worker_does_not_receive_secrets(monkeypatch):
    import subprocess
    seen = {}

    class Stop(Exception):
        pass

    def popen(*a, **k):
        seen.update(k["env"])
        raise Stop
    monkeypatch.setenv("MEDPLAIN_ANTHROPIC_API_KEY", "sk-secret")
    monkeypatch.setattr(subprocess, "Popen", popen)
    with pytest.raises(Stop):
        runner.run_worker(b"", "pdf")
    assert "sk-secret" not in json.dumps(seen) and not any("ENCRYPTION_KEY" in k for k in seen)


def test_urine_results_are_not_mapped_to_blood_tests():
    from app.services.documents.parse import Word, parse_page
    lines = [["Test", "Result", "Unit", "Reference Range"], ["URINE ANALYSIS"], ["Glucose", "15", "mg/dL", "0 - 15"], ["LIVER FUNCTION TEST"], ["Albumin", "4.0", "g/dL", "3.5 - 5.0"], ["Page", "1", "of", "2"], ["Hemoglobin", "13", "g/dL", "M: 13-17"], ["", "", "", "F: 12-15"]]
    words = []
    for y, line in enumerate(lines):
        for x, cell in enumerate(line):
            for j, tok in enumerate(cell.split()):
                words.append(Word(tok, 50 + x * 130 + j * 32, 50 + y * 20, 50 + x * 130 + j * 32 + 28, 60 + y * 20))
    out = parse_page(words, 600, 800, 1, "pdf_text").results
    assert [(r["name"], r["test_id"]) for r in out] == [("Glucose", None), ("Albumin", "albumin"), ("Hemoglobin", "hemoglobin")]
    assert "unsupported_sample" in out[0]["reasons"]
    assert "multiple_ranges" in out[2]["reasons"] and "F: 12-15" in out[2]["range"]


def test_lost_range_symbol_and_joined_headers_are_flagged():
    from app.services.documents.parse import Word, parse_page

    def page(lines):
        return parse_page([Word(c, 50 + x * 130, 50 + y * 20, 50 + x * 130 + 7 * len(c), 60 + y * 20, 0.99) for y, ln in enumerate(lines) for x, c in enumerate(ln) if c], 700, 800, 1, "ocr:test").results
    joined = page([["Investigation", "ObservedValue", "Unit", "ReferenceRange"], ["LDL", "55", "mg/dL", "130"]])
    assert joined[0]["range"] == "130" and "unclear_range" in joined[0]["reasons"]
    bare = page([["LDL", "55", "mg/dL", "130"]])
    assert bare[0]["range"] == "130" and "unclear_range" in bare[0]["reasons"]


@pytest.mark.ocr
@pytest.mark.parametrize("name", ["lipid_scanned.pdf", "kidney_photo.png"])
def test_ocr(client, dataset, name):
    out, truth = dataset
    d = upload(client, name, (out / name).read_bytes())
    assert d["status"] == "needs_review" and d["pages"][0]["method"] == "ocr:rapidocr"
    want = {r["test_id"]: r["value"] for r in truth[name]["results"]}
    got = {r["test_id"]: r for r in d["results"]}
    unnamed = [r for r in d["results"] if r["test_id"] is None and r["must_check"]]
    for k, v in want.items():  # every value is right, or the user is asked to check that row
        assert (k in got and (got[k]["value"] == v or got[k]["must_check"])) or unnamed, k
    assert len(d["results"]) == len(want)
    assert all(r["confidence"] is not None for r in d["results"])
