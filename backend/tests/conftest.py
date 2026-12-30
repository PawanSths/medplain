from __future__ import annotations

import base64
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Isolated storage and a throwaway key: tests never touch real data or the OS key store.
_TMP = tempfile.mkdtemp(prefix="medplain-test-")
os.environ.update(
    MEDPLAIN_DATA_DIR=_TMP, MEDPLAIN_KEY_SOURCE="env", MEDPLAIN_ENCRYPTION_KEY=base64.urlsafe_b64encode(b"k" * 32).decode(),
    MEDPLAIN_ALLOWED_HOSTS="testserver,localhost", MEDPLAIN_ANTHROPIC_API_KEY="", MEDPLAIN_OPENAI_API_KEY="", MEDPLAIN_GEMINI_API_KEY="",
)
sys.path.insert(0, str(ROOT / "research"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

H = {"x-medplain": "1"}


@pytest.fixture(scope="session")
def data_dir() -> Path:
    return Path(_TMP)


@pytest.fixture(scope="session")
def _client():
    with TestClient(app, headers=H) as c:
        yield c


@pytest.fixture
def client(_client):
    _client.patch("/api/settings", json={"local_only": True, "online_sources": True, "ai_provider": "none", "ai_model": "", "ai_base_url": "", "retention_days": 30, "keep_search_history": False})
    yield _client
    _client.delete("/api/data")


@pytest.fixture(scope="session")
def dataset(tmp_path_factory) -> tuple[Path, dict]:
    import json

    import generate_dataset

    out = tmp_path_factory.mktemp("dataset")
    generate_dataset.build(11, out)
    return out, {d["file"]: d for d in json.loads((out / "ground_truth.json").read_text("utf-8"))["documents"]}


def upload(client, name: str, data: bytes, wait: float = 120) -> dict:
    r = client.post("/api/reports", content=data, headers={"x-file-name": name})
    assert r.status_code == 202, r.text
    i, end = r.json()["id"], time.time() + wait
    while time.time() < end:
        d = client.get(f"/api/reports/{i}").json()
        if d["status"] != "processing":
            return d
        time.sleep(0.15)
    raise AssertionError("processing did not finish")


@pytest.fixture
def seeded(client):
    """A confirmed report stored directly, so these tests do not start the document reader."""
    from app.core import models as m
    from app.core.db import session_factory
    from app.services.documents.checks import match_test

    rows = [("Hemoglobin", "10.2", "g/dL", "12.0 - 16.0", "L"), ("WBC Count", "7.4", "x10^3/uL", "4.0 - 11.0", ""), ("Creatinine", "1.60", "mg/dL", "0.60 - 1.20", "H"),
            ("HDL Cholesterol", "45", "mg/dL", "", ""), ("LDL Cholesterol", "120", "mg/dL", "M: 0-130 F: 0-120", ""), ("Zeta Index", "3.3", "", "1.0 - 5.0", "")]
    with session_factory()() as db:
        doc = m.Document(id=m.uid(), filename="sample.pdf", kind="pdf", size=1, sha256="x", status="confirmed", stage="done", confirmed_at=m.now())
        doc.meta = m.DocumentMetadata(laboratory="Secret Lab Name", report_type="general", collected_date="2026-02-14")
        for i, (n, v, u, rg, f) in enumerate(rows):
            doc.results.append(m.LabResult(position=i, page_number=1, method="pdf_text", raw_row=f"{n} {v}", raw_name=n, raw_value=v, raw_unit=u, raw_flag=f, test_id=match_test(n)[0], name=n, value=v, unit=u, flag=f, status="confirmed", range=m.ReferenceRange(raw=rg, text=rg)))
        db.add(doc)
        db.commit()
        return doc.id
