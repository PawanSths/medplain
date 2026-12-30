import json

import httpx
import pytest

from app.core import redaction
from app.services.medical import article, medlineplus
from app.services.medical import http as medical_http

XML = """<?xml version="1.0"?><nlmSearchResult><list><document rank="0" url="https://medlineplus.gov/highbloodpressure.html"><content name="title">&lt;span class="qt0"&gt;High Blood Pressure&lt;/span&gt;</content><content name="altTitle">Hypertension</content><content name="FullSummary">What is it?&lt;p&gt;Force of blood.&lt;script&gt;alert(1)&lt;/script&gt;&lt;/p&gt;&lt;ul&gt;&lt;li&gt;One&lt;/li&gt;&lt;/ul&gt;</content><content name="groupName">Heart</content></document><document rank="1" url="https://evil.example/x.html"><content name="title">Bad</content></document></list></nlmSearchResult>"""


def fake_get(body, status=200, seen=None):
    def get(url, params=None, **kw):
        if seen is not None:
            seen.append((url, dict(params or {}), kw))
        return httpx.Response(status, text=body, request=httpx.Request("GET", url))
    return get


def test_health_and_headers(client):
    r = client.get("/api/health")
    assert r.json()["status"] == "ok"
    assert "default-src 'self'" in r.headers["content-security-policy"] and r.headers["cache-control"] == "no-store"
    s = client.get("/api/status").json()
    assert s["encryption"]["on"] is True and s["ai"]["ready"] is False


def test_other_websites_are_blocked(client):
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/api/reports", headers={"origin": "https://evil.example"}).status_code == 403
    r = client.request("DELETE", "/api/data", headers={"x-medplain": "0"})
    assert r.status_code == 403


def test_unknown_api_path_and_traversal(client):
    assert client.get("/api/nope").status_code == 404
    assert "MEDPLAIN" not in client.get("/..%2f..%2f.env.example").text


def test_validation_errors_do_not_echo_input(client):
    r = client.post("/api/text/analyze", json={"text": "", "secret": "Jane Roe HIV"})
    assert r.status_code == 422 and "Jane" not in r.text


def test_settings(client):
    assert client.patch("/api/settings", json={"language": "ne"}).json()["language"] == "ne"
    assert client.patch("/api/settings", json={"language": "xx"}).status_code == 422
    assert client.patch("/api/settings", json={"bogus": 1}).status_code == 422
    assert client.patch("/api/settings", json={"ai_base_url": "http://198.51.100.4/v1"}).status_code == 400
    client.patch("/api/settings", json={"language": "en"})


def test_topic_search_cache_and_fallback(client, monkeypatch):
    seen = []
    monkeypatch.setattr(medical_http, "http_get", fake_get(XML, seen=seen))
    r = client.get("/api/topics", params={"q": "hypertension"}).json()
    assert [x["title"] for x in r["results"]] == ["High Blood Pressure"]  # the foreign address was dropped
    assert r["results"][0]["source"]["last_updated"] is None
    client.get("/api/topics", params={"q": "hypertension"})
    assert len(seen) == 1  # second answer came from the cache
    t = client.get("/api/topics/highbloodpressure", params={"title": "High Blood Pressure"}).json()
    assert [b["type"] for b in t["blocks"]] == ["heading", "text", "item"] and "alert" not in json.dumps(t)
    assert client.get("/api/topics/history").json() == []  # history is off by default

    from sqlalchemy import text

    from app.core.db import session_factory
    with session_factory()() as db:
        db.execute(text("UPDATE api_cache SET fetched_at='2020-01-01T00:00:00+00:00'"))
        db.commit()

    def down(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(medical_http, "http_get", down)
    assert client.get("/api/topics", params={"q": "hypertension"}).json()["stale"] is True
    assert client.get("/api/topics", params={"q": "asthma"}).status_code == 503
    client.patch("/api/settings", json={"online_sources": False})
    assert client.get("/api/topics", params={"q": "gout"}).json()["error"]["code"] == "online_off"


def test_openfda(client, monkeypatch):
    seen = []
    label = {"results": [{"set_id": "0" * 8 + "-0000-0000-0000-" + "0" * 12, "effective_time": "20250102", "openfda": {"brand_name": ["X"], "generic_name": ["Y"]}, "warnings": ["Be careful."]}, {"set_id": "bad"}]}
    monkeypatch.setattr(medical_http, "http_get", fake_get(json.dumps(label), seen=seen))
    r = client.get("/api/medicines", params={"q": 'met"formin) OR (x'}).json()
    assert len(r["results"]) == 1 and r["results"][0]["source"]["last_updated"] == "2025-01-02"
    assert seen[0][1]["search"].count('"') == 4  # quotes in the search text cannot change the query
    monkeypatch.setattr(medical_http, "http_get", fake_get("", status=404))
    assert client.get("/api/medicines", params={"q": "nosuchdrug"}).json()["results"] == []


def test_dictionary(client):
    r = client.get("/api/dictionary", params={"q": "hyperglycemia"}).json()
    assert r["items"][0]["id"] == "hyperglycemia"
    assert client.get("/api/dictionary", params={"category": "renal"}).json()["items"]
    d = client.get("/api/dictionary/hemoglobin").json()
    assert d["sources"] and d["related"][0]["term"]
    assert client.get("/api/dictionary/nope").status_code == 404
    assert client.get("/api/dictionary", params={"q": "zzzzzz"}).json()["items"] == []


@pytest.mark.parametrize("url", ["http://medlineplus.gov/x", "https://evil.com/", "https://medlineplus.gov@evil.com/", "https://medlineplus.gov:8443/", "file:///etc/passwd", "https://127.0.0.1/", "https://medlineplus.gov.evil.com/", "https://user:pw@medlineplus.gov/", "https://[::1]/", "https://medlineplus.gov:bad/"])
def test_article_import_rejects_unlisted_addresses(client, url):
    r = client.post("/api/articles/import", json={"url": url})
    assert r.status_code == 400 and r.json()["error"]["code"] == "unsupported_url"


def test_article_import_rejects_private_dns_and_licensed_pages(client, monkeypatch):
    import socket
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.0.0.5", 443))])
    assert client.post("/api/articles/import", json={"url": "https://medlineplus.gov/asthma.html"}).json()["error"]["code"] == "unsupported_url"
    assert client.post("/api/articles/import", json={"url": "https://medlineplus.gov/ency/article/000468.htm"}).json()["error"]["code"] == "licensed_content"


def test_article_redirect_is_checked_again(client, monkeypatch):
    import socket
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("8.8.8.8", 443))])
    real = httpx.Client
    monkeypatch.setattr(article.httpx, "Client", lambda **k: real(transport=httpx.MockTransport(lambda r: httpx.Response(302, headers={"location": "https://169.254.169.254/latest"}))))
    assert client.post("/api/articles/import", json={"url": "https://medlineplus.gov/a.html"}).json()["error"]["code"] == "unsupported_url"


def test_html_reduction():
    b = medlineplus.blocks("<h3>Head</h3><p>A &amp; <a href='javascript:x'>B</a></p><table><tr><td>1</td><td>2</td></tr></table>")
    assert b[0] == {"type": "heading", "text": "Head"} and b[1] == {"type": "text", "text": "A & B"}


def test_simplify_basic_and_ai_gate(client):
    src = "Hypertension is a chronic medical condition characterized by persistently elevated arterial blood pressure."
    r = client.post("/api/text/simplify", json={"text": src}).json()
    assert r["generator"] == "basic" and r["original"] == src and r["numbers"]["ok"] and r["sources"]
    assert client.post("/api/text/simplify", json={"text": src, "method": "ai"}).json()["error"]["code"] == "ai_not_set_up"


def test_saved_items(client):
    i = client.post("/api/saved", json={"kind": "text", "title": "T", "body": {"a": 1}}).json()["id"]
    assert client.get(f"/api/saved/{i}").json()["body"] == {"a": 1}
    assert client.delete(f"/api/saved/{i}").status_code == 204
    assert client.get(f"/api/saved/{i}").status_code == 404


# ------------------------------------------------------------ reports (stored directly)
def test_explanation_uses_only_printed_ranges(client, seeded):
    b = client.post(f"/api/reports/{seeded}/explain", json={}).json()
    by = {r["name"]: r for r in b["results"]}
    assert by["Hemoglobin"]["position"] == "below" and by["WBC Count"]["position"] == "within" and by["Creatinine"]["position"] == "above"
    assert by["HDL Cholesterol"]["position"] == "undetermined" and "does not print a reference range" in by["HDL Cholesterol"]["position_text"]
    assert by["LDL Cholesterol"]["position"] == "undetermined" and "more than one range" in by["LDL Cholesterol"]["position_text"]
    assert by["Zeta Index"]["measures"] is None and any("Zeta Index" in g for g in b["gaps"])
    assert by["Creatinine"]["value"] == "1.60" and by["Creatinine"]["sources"][0]["url"].startswith("https://medlineplus.gov/")
    from app.services.explain.safety import violations
    assert violations(json.dumps(b)) == []


@pytest.mark.parametrize("lang", ["ne", "en_ne"])
def test_nepali_keeps_values_and_terms(client, seeded, lang):
    b = client.post(f"/api/reports/{seeded}/explain", json={"language": lang}).json()
    hb = b["results"][0]
    assert (hb["name"], hb["value"], hb["unit"], hb["range"]) == ("Hemoglobin", "10.2", "g/dL", "12.0 - 16.0")
    assert "Hemoglobin — हेमोग्लोबिन" == hb["term"]["label"] and b["translation_notice"]


@pytest.mark.parametrize(("q", "has", "basis"), [
    ("Which values are above the printed reference range?", "Creatinine: 1.60 mg/dL", "report"), ("Which results are low?", "Hemoglobin: 10.2", "report"), ("Which tests are outside the range?", "Creatinine", "report"),
    ("What does hemoglobin mean?", "iron-rich protein", "both"), ("What is the difference between HDL and LDL?", "good", "both"), ("What is my TSH?", "do not include", "general"),
    ("Do I have kidney disease?", "does not diagnose", "not_available"), ("Should I stop my creatinine medicine?", "cannot give advice", "report"), ("Which results are missing a range?", "HDL Cholesterol", "report"), ("What is the capital of France?", "could not find", "not_available")])
def test_questions_without_ai(client, seeded, q, has, basis):
    a = client.post(f"/api/reports/{seeded}/questions", json={"question": q}).json()["answer"]
    assert has in " ".join(a["text"]) and a["basis"] == basis, a
    if a["results"]:
        assert a["results"][0]["page"] == 1


def test_editing_after_confirmation_reopens_report(client, seeded):
    client.post(f"/api/reports/{seeded}/explain", json={})
    rid = client.get(f"/api/reports/{seeded}").json()["results"][0]["id"]
    r = client.patch(f"/api/reports/{seeded}/results/{rid}", json={"value": "10.4"}).json()
    assert r["raw"]["value"] == "10.2" and r["value"] == "10.4" and r["corrections"][0]["old"] == "10.2" and r["status"] == "corrected"
    assert client.get(f"/api/reports/{seeded}/explanation").json()["error"]["code"] == "not_confirmed"
    assert client.post(f"/api/reports/{seeded}/questions", json={"question": "What is hemoglobin?"}).status_code == 409
    assert client.get(f"/api/reports/{seeded}/export").status_code == 409


def test_must_check_rows_block_confirmation(client, seeded):
    rid = client.get(f"/api/reports/{seeded}").json()["results"][1]["id"]
    client.patch(f"/api/reports/{seeded}/results/{rid}", json={"value": "740"})
    client.patch(f"/api/reports/{seeded}/results/{rid}", json={"status": "unreviewed"})
    assert client.post(f"/api/reports/{seeded}/confirm").json()["error"]["code"] == "needs_check"
    client.patch(f"/api/reports/{seeded}/results/{rid}", json={"status": "confirmed"})
    assert client.post(f"/api/reports/{seeded}/confirm").json()["status"] == "confirmed"


def test_manual_and_excluded_results(client, seeded):
    r = client.post(f"/api/reports/{seeded}/results", json={"name": "TSH", "value": "2.1", "unit": "mIU/L", "range": "0.4 - 4.5"}).json()
    assert r["origin"] == "manual" and r["test_id"] == "tsh"
    zeta = client.get(f"/api/reports/{seeded}").json()["results"][5]["id"]
    client.patch(f"/api/reports/{seeded}/results/{zeta}", json={"status": "excluded"})
    client.post(f"/api/reports/{seeded}/confirm")
    b = client.post(f"/api/reports/{seeded}/explain", json={}).json()
    assert [x["name"] for x in b["results"]][-1] == "TSH" and "Zeta Index" not in [x["name"] for x in b["results"]]


@pytest.mark.parametrize("lang", ["en", "ne"])
def test_exports(client, seeded, lang):
    import pymupdf
    client.post(f"/api/reports/{seeded}/explain", json={"language": lang})
    page = client.get(f"/api/reports/{seeded}/export", params={"format": "html"}).text
    assert "1.60 mg/dL" in page and "medlineplus.gov" in page
    pdf = client.get(f"/api/reports/{seeded}/export").content
    text = "".join(p.get_text() for p in pymupdf.open(stream=pdf, filetype="pdf")).replace("\xa0", " ").replace("\u2010", "-")
    assert pdf.startswith(b"%PDF") and "10.2 g/dL" in text and "0.60 - 1.20" in text


def test_export_escapes_document_text(client, seeded):
    rid = client.get(f"/api/reports/{seeded}").json()["results"][5]["id"]
    client.patch(f"/api/reports/{seeded}/results/{rid}", json={"name": "<script>x</script>"})
    client.post(f"/api/reports/{seeded}/confirm")
    client.post(f"/api/reports/{seeded}/explain", json={})
    assert "<script>" not in client.get(f"/api/reports/{seeded}/export", params={"format": "html"}).text


# ------------------------------------------------------------ privacy
def test_values_are_encrypted_in_the_database(client, seeded, data_dir):
    client.post(f"/api/reports/{seeded}/explain", json={})
    raw = (data_dir / "medplain.db").read_bytes()
    for secret in (b"Secret Lab Name", b"Hemoglobin", b"12.0 - 16.0", b"sample.pdf"):
        assert secret not in raw


def test_deletion_leaves_nothing(client, seeded):
    from sqlalchemy import text

    from app.core.db import session_factory
    client.post(f"/api/reports/{seeded}/explain", json={})
    client.post(f"/api/reports/{seeded}/questions", json={"question": "What is hemoglobin?"})
    assert client.delete(f"/api/reports/{seeded}").status_code == 204
    with session_factory()() as db:
        for t in ("documents", "document_metadata", "lab_results", "reference_ranges", "corrections", "explanations", "report_questions", "pages", "sections"):
            assert db.execute(text(f"SELECT count(*) FROM {t}")).scalar() == 0, t
    assert client.get(f"/api/reports/{seeded}").status_code == 404


def test_retention(client, seeded):
    from sqlalchemy import text

    from app.core.db import session_factory
    with session_factory()() as db:
        db.execute(text("UPDATE documents SET created_at='2020-01-01T00:00:00+00:00'"))
        db.commit()
    client.patch("/api/settings", json={"retention_days": 0})
    assert len(client.get("/api/reports").json()) == 1
    client.patch("/api/settings", json={"retention_days": 7})
    assert client.get("/api/reports").json() == []


def test_redaction():
    text = "Patient Name: Asha Testperson  Patient ID: SYN-10001\nAge / Sex: 41 / F  Phone: 555-0123-4567\nPatientName:FaridFictional\nEmail me at a.b@example.org or see Dr. Jane Mock. Hemoglobin 10.2 g/dL, ref 12.0 - 16.0; platelets 250,000"
    out, n = redaction.redact(text)
    for s in ("Asha", "SYN-10001", "41", "555-0123", "Farid", "example.org", "Jane"):
        assert s not in out, (s, out)
    assert "Hemoglobin 10.2 g/dL, ref 12.0 - 16.0" in out and "250,000" in out and n >= 5


def test_logs_hold_no_content(client, seeded, caplog):
    client.get("/api/topics", params={"q": ""})
    client.get("/api/dictionary", params={"q": "zebra-search-word"})
    client.post(f"/api/reports/{seeded}/questions", json={"question": "What is my hemoglobin, says Asha?"})
    err = caplog.text
    assert "route=/api/dictionary" in err
    for s in ("zebra", "Asha", "emoglobin", seeded, "10.2"):
        assert s not in err


def test_unexpected_errors_are_hidden(client, monkeypatch, caplog):
    from app.api import info

    def boom(_):
        raise RuntimeError("Patient Asha 10.2")
    monkeypatch.setattr(info.readability, "analyze", boom)
    r = client.post("/api/text/analyze", json={"text": "hello"})
    assert r.status_code == 500 and "Asha" not in r.text
    err = caplog.text
    assert "type=RuntimeError" in err and "Asha" not in err


def test_joined_table_is_not_shown():
    b = medlineplus.blocks("<p>Before.</p>Blood Pressure CategorySystolicNormalLess than 120andLess than 80Stage 1130 - 139or80 - 89<p>After.</p>How is it diagnosed?")
    assert [x["type"] for x in b] == ["text", "notice", "text", "heading"] and "130" not in str(b)
    b = medlineplus.blocks("GroupHealthy LevelAge 19 or youngerMore than 45mg/dlWomen age 20 or olderMore than 50mg/dlHow can I raise my HDL level?")
    assert b[1:] == [{"type": "heading", "text": "How can I raise my HDL level?"}]


def test_ipv4_is_tried_first_with_a_fallback(monkeypatch):
    calls = []

    class V4:
        def __init__(self, **kw):
            assert kw["local_address"] == "0.0.0.0"

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def close(self):
            pass

        def handle_request(self, request):
            calls.append("v4")
            raise httpx.ConnectError("no IPv4 route")

    monkeypatch.setattr(httpx, "HTTPTransport", V4)
    monkeypatch.setattr(httpx, "get", fake_get("<x/>", seen=calls))
    monkeypatch.setattr(medical_http, "getproxies", dict)
    assert medical_http.http_get("https://example.org/a", {"q": "x"}).status_code == 200
    assert calls[0] == "v4" and calls[1][2]["follow_redirects"] is False
    calls.clear()  # with a system proxy the normal route is used, because the proxy decides how to connect
    monkeypatch.setattr(medical_http, "getproxies", lambda: {"https": "http://proxy"})
    medical_http.http_get("https://example.org/a", {})
    assert len(calls) == 1 and calls[0] != "v4"
