"""Contacts the real services. Run with: pytest -m live"""
import pytest

pytestmark = pytest.mark.live


def test_medlineplus(client):
    r = client.get("/api/topics", params={"q": "hypertension"}).json()
    top = r["results"][0]
    assert top["title"] == "High Blood Pressure"
    t = client.get(f"/api/topics/{top['id']}", params={"title": top["title"]}).json()
    assert len(t["blocks"]) > 10 and "<" not in t["blocks"][0]["text"]
    assert client.get("/api/topics", params={"q": "qqzzxxyy"}).json()["results"] == []


def test_connect(client):
    assert any("hemoglobin" in i["url"] for i in client.get("/api/lab-tests/hemoglobin/education").json()["items"])


def test_openfda(client):
    r = client.get("/api/medicines", params={"q": "metformin"}).json()["results"]
    assert r and r[0]["sections"] and r[0]["source"]["url"].startswith("https://dailymed.nlm.nih.gov/")


def test_article(client):
    a = client.post("/api/articles/import", json={"url": "https://medlineplus.gov/asthma.html"}).json()
    assert a["title"] == "Asthma" and "airways" in a["text"]
    b = client.post("/api/articles/import", json={"url": "https://medlineplus.gov/lab-tests/creatinine-test/"}).json()
    assert "waste product" in b["text"]
