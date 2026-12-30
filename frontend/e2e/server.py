"""Starts a real MedPlain server for browser tests, on throwaway data.

Outside services are replaced by local stand-ins so the journeys are repeatable:
MedlinePlus answers are recorded copies of public-domain topic summaries, and the
"AI model" is the scripted test double in backend/tests. Everything the app sends
out is recorded and can be read at http://127.0.0.1:<stub port>/seen.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PORT, STUB = int(sys.argv[1]), int(sys.argv[2])
TMP = HERE.parent / "test-results-server" / str(PORT)
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend" / "tests"), str(ROOT / "research")]

shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True)
stub = f"http://127.0.0.1:{STUB}"
os.environ.update(
    MEDPLAIN_DATA_DIR=str(TMP / "data"), MEDPLAIN_KEY_SOURCE="env", MEDPLAIN_ENCRYPTION_KEY=base64.urlsafe_b64encode(os.urandom(32)).decode(),
    MEDPLAIN_MEDLINEPLUS_URL=f"{stub}/medlineplus", MEDPLAIN_CONNECT_URL=f"{stub}/connect", MEDPLAIN_OPENFDA_URL=f"{stub}/openfda",
    MEDPLAIN_ANTHROPIC_API_KEY="test-only-not-a-real-key", MEDPLAIN_ANTHROPIC_URL=stub, MEDPLAIN_OPENAI_API_KEY="", MEDPLAIN_GEMINI_API_KEY="", MEDPLAIN_PORT=str(PORT), MEDPLAIN_HOST="127.0.0.1",
)
os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)

import fake_ai_server  # noqa: E402
import generate_dataset  # noqa: E402

XML = (HERE / "fixtures" / "medlineplus-hypertension.xml").read_bytes()
EMPTY = b'<?xml version="1.0"?><nlmSearchResult><list></list></nlmSearchResult>'
CONNECT = (HERE / "fixtures" / "connect-718-7.json").read_bytes()
gets: list[str] = []


class Stub(fake_ai_server.Handler):
    def do_GET(self) -> None:
        u = urlsplit(self.path)
        if u.path == "/seen":
            return self._send(200, {"gets": gets, "posts": [{"path": s["path"], "body": s["body"]} for s in self.seen]})
        gets.append(self.path)
        term = parse_qs(u.query).get("term", [""])[0].lower()
        body = CONNECT if u.path == "/connect" else XML if "hypertension" in term or "blood pressure" in term else EMPTY
        code = 404 if u.path == "/openfda" else 200
        self.send_response(code)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", STUB), Stub).serve_forever, daemon=True).start()
docs = generate_dataset.build(7, TMP / "docs")
(TMP / "docs.json").write_text(json.dumps({d["file"]: d for d in docs}), encoding="utf-8")

# Keep a copy of the server's own output, so the privacy journey can search it.
log = open(TMP / "server.log", "w", encoding="utf-8", buffering=1)  # noqa: SIM115
os.dup2(log.fileno(), 1)
os.dup2(log.fileno(), 2)

import uvicorn  # noqa: E402

uvicorn.run("app.main:app", host="127.0.0.1", port=PORT, access_log=False, server_header=False)
