"""Regression tests for the findings of the independent security review."""
import json
import os
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from app.core.redaction import redact
from app.services.ai import providers

from .conftest import upload


@pytest.mark.parametrize("path", ["/%5C%5C127.0.0.1%5CC$%5CWindows%5Cwin.ini", "/%2F%2F127.0.0.1/C$/x", "/C:%5CWindows%5Cwin.ini", "/..%2F..%2Fbackend%2Fapp%2Fmain.py", "/%5C%5C?%5CC:%5CWindows"])
def test_page_addresses_never_reach_the_file_system(client, monkeypatch, path):
    touched: list[str] = []
    real = os.stat
    monkeypatch.setattr(os, "stat", lambda p, *a, **k: (touched.append(str(p)), real(p, *a, **k))[1])
    r = client.get(path)
    assert "[fonts]" not in r.text and "FastAPI" not in r.text
    assert not [t for t in touched if "win.ini" in t.lower() or "127.0.0.1" in t]


def test_other_websites_cannot_start_lookups(client):
    for site in ("cross-site", "same-site"):
        assert client.get("/api/topics?q=hiv", headers={"sec-fetch-site": site}).status_code == 403
    assert client.get("/api/health", headers={"sec-fetch-site": "same-origin"}).status_code == 200
    assert client.get("/openapi.json").headers["content-type"].startswith("text/html") or client.get("/openapi.json").status_code == 503


def test_local_model_traffic_ignores_redirects_and_proxies(monkeypatch):
    got: list[str] = []

    class Hop(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            got.append(self.path)
            self.rfile.read(int(self.headers["content-length"]))
            self.send_response(307)
            self.send_header("location", f"http://127.0.0.1:{self.server.server_address[1]}/elsewhere")
            self.send_header("content-length", "0")
            self.end_headers()

        def log_message(self, *a: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Hop)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with socket.socket() as trap:  # a "proxy" that must never be contacted
        trap.bind(("127.0.0.1", 0))
        trap.listen()
        trap.settimeout(0.2)
        monkeypatch.setenv("HTTP_PROXY", f"http://127.0.0.1:{trap.getsockname()[1]}")
        monkeypatch.setenv("ALL_PROXY", f"http://127.0.0.1:{trap.getsockname()[1]}")
        p = providers.OpenAIProvider("k", "m", f"http://127.0.0.1:{server.server_address[1]}/v1")
        with pytest.raises(Exception):  # noqa: B017
            p.complete("s", "u", {"type": "object"})
        with pytest.raises(TimeoutError):
            trap.accept()
    server.shutdown()
    assert got and not any("elsewhere" in x for x in got)


def test_locked_file_keeps_the_report_listed_until_it_is_really_gone(client, dataset, data_dir, monkeypatch):
    out, _ = dataset
    d = upload(client, "a.pdf", (out / "glucose_digital_l1.pdf").read_bytes())
    real = Path.unlink
    monkeypatch.setattr(Path, "unlink", lambda self, **k: (_ for _ in ()).throw(PermissionError()) if self.name == "original.bin" else real(self, **k))
    r = client.delete(f"/api/reports/{d['id']}")
    assert r.status_code == 503 and r.json()["error"]["code"] == "delete_failed"
    assert client.delete("/api/data").status_code == 503
    assert [x["id"] for x in client.get("/api/reports").json()] == [d["id"]]
    monkeypatch.undo()
    assert client.delete("/api/data").status_code == 204
    assert not list((data_dir / "files").iterdir())


@pytest.mark.parametrize(("text", "secret"), [
    ("Patient: Ram Sharma", "Ram"), ("DOB 12/03/1980", "1980"), ("MRN 123456", "123456"), ("नाम: राम शर्मा", "राम"), ("Name:\nSita Example\nHypertension", "Sita"), ("Born on 3 May 1980", "1980")])
def test_more_identifiers_are_removed(text, secret):
    clean, n = redact(text)
    assert secret not in clean and n >= 1


@pytest.mark.parametrize("text", ["The patient has hypertension: a chronic condition.", "Take 2 tablets.", "Blood pressure 120/80", "The MRN is a number used by hospitals."])
def test_medical_text_is_left_alone(text):
    assert redact(text) == (text, 0)


def test_huge_page_is_drawn_small(client):
    import pymupdf

    doc = pymupdf.open()
    doc.new_page(width=4900, height=4900)
    d = upload(client, "big.pdf", doc.tobytes())
    assert d["status"] in ("needs_review", "failed")
    if d["pages"]:
        assert d["pages"][0]["width"] * d["pages"][0]["height"] <= 16_500_000


def test_reader_process_has_a_memory_limit():
    code = "from app.services.documents.worker import limit_memory\nlimit_memory(300)\ntry:\n    x = bytearray(900 * 2**20)\n    print('unlimited')\nexcept MemoryError:\n    print('limited')"
    r = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[1], capture_output=True, text=True, timeout=60)
    assert r.stdout.strip() == "limited", r.stderr


def test_model_notes_are_checked_too(client, monkeypatch):
    from app.services.ai import service
    from app.services.ai.service import simplify

    class P:
        name, model, is_local, endpoint = "x", "m", True, "local"

        def complete(self, *_: object) -> str:
            return json.dumps({"simplified": "Diabetes affects blood sugar.", "terms": [{"term": "sugar", "meaning": "You have cancer."}], "uncertain": ["You should stop taking your insulin.", "The word 'glycemic' was hard to explain."], "language": "en", "safety_class": "informational"})

    from app.core.db import session_factory
    with session_factory()() as db:
        out = simplify(db, P(), "Patients with diabetes should take care of their blood sugar.", "detailed", "en")
    assert out["uncertain"] == ["The word 'glycemic' was hard to explain."] and out["terms"] == []
    assert service.rejected() is not service.rejected()


def test_result_without_a_value_can_never_be_confirmed(client, seeded):
    from app.core import models as m
    from app.core.db import session_factory
    with session_factory()() as db:
        doc = db.get(m.Document, seeded)
        doc.status, r = "needs_review", doc.results[0]
        r.value, r.status, r.review_reasons = "", "unreviewed", '["value_not_read"]'
        rid = r.id
        db.commit()
    url = f"/api/reports/{seeded}"
    assert client.patch(f"{url}/results/{rid}", json={"status": "confirmed"}).json()["error"]["code"] == "value_missing"
    assert client.patch(f"{url}/results/{rid}", json={"unit": "g/L"}).json()["status"] == "unreviewed"
    assert client.post(f"{url}/confirm").json()["error"]["code"] == "needs_check"
    assert client.patch(f"{url}/results/{rid}", json={"value": "10.2"}).json()["status"] == "corrected"
    assert client.post(f"{url}/confirm").status_code == 200


def test_locked_file_does_not_stop_startup(client, seeded, monkeypatch):
    from app.core.db import session_factory
    from app.core.errors import AppError
    from app.services.documents import store
    client.patch("/api/settings", json={"retention_days": 1})
    with session_factory()() as db:
        db.execute(store.text("UPDATE documents SET created_at = '2020-01-01T00:00:00+00:00'"))
        db.commit()
        monkeypatch.setattr(store, "remove_folder", lambda _: (_ for _ in ()).throw(AppError("delete_failed", "", 503)))
        store.startup_cleanup(db)
    assert len(client.get("/api/reports").json()) == 1


def test_ocr_usage_reporting_is_off_in_the_app_and_the_reader():
    import os
    import subprocess
    import sys

    from app.core.config import BACKEND_DIR
    env = {**os.environ, "ORT_DISABLE_TELEMETRY": "0"}
    code = "import app.services.documents.worker, os; print(os.environ['ORT_DISABLE_TELEMETRY'])"
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND_DIR, env=env, capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "1" and os.environ["ORT_DISABLE_TELEMETRY"] == "1"


def test_document_key_survives_moving_the_data_folder(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from app.core import crypto
    kept: dict = {}
    ring = SimpleNamespace(get_password=lambda s, n: kept.get(n), set_password=lambda s, n, v: kept.update({n: v}))
    monkeypatch.setattr(crypto, "_keyring", lambda: ring)

    def state(folder):
        monkeypatch.setattr(crypto, "get_settings", lambda: SimpleNamespace(key_source="keyring", encryption_key="", data_dir=folder))
        return crypto.key_state.__wrapped__()

    first = state(tmp_path / "a")
    (tmp_path / "a").rename(tmp_path / "b")
    assert first.source == "keyring" and state(tmp_path / "b").key == first.key
    assert state(tmp_path / "c").key != first.key


def test_malformed_key_stops_the_start(monkeypatch):
    from types import SimpleNamespace

    from app.core import crypto
    monkeypatch.setattr(crypto, "get_settings", lambda: SimpleNamespace(key_source="env", encryption_key="short"))
    with pytest.raises(RuntimeError):
        crypto.key_state.__wrapped__()
