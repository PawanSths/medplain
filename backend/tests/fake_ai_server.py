"""TEST DOUBLE, not a language model.

Speaks the OpenAI chat-completions and Anthropic messages formats so the real
adapters, consent rules and output checks can be tested offline. The model name
selects a behaviour. Passing tests here say nothing about a real model's quality.
"""
from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

HYP = "Hypertension means high blood pressure. The force of blood pushing on the artery walls stays too high. It lasts a long time."


def respond(model: str, system: str, data: dict[str, Any]) -> Any:
    lang = "ne" if "Devanagari" in system else "en_ne" if "Nepali name in brackets" in system else "en"
    base = {"language": lang, "safety_class": "informational"}
    ne = "यो जानकारी सरल नेपालीमा लेखिएको हो। "
    if "malformed" in model:
        return '{"oops": '
    if "declines" in model:
        base["safety_class"] = "unsafe"
    if "results" in data and "question" in data:
        first = data["results"][0]
        a = {"answer": ne if lang == "ne" else f"In your report, {first['test']} is {first['value']} {first['unit']}. In general, {data['sources'][0]['text']}", "basis": "both", "result_ids": ["r1"], "source_ids": ["s1"]}
        if "badref" in model:
            a["result_ids"] = ["r99"]
        if "invents" in model:
            a["answer"] = "Your value is 987.6."
        if "diagnoses" in model:
            a["answer"] = "You have kidney disease."
        return a | base
    if "results" in data:
        items = [{"result_id": r["result_id"], "text": (ne if lang == "ne" else f"{r['verified_meaning'] or 'The report lists this test.'} The result, {r['value']} {r['unit']}, {'is ' if r['comparison'].startswith(('in', 'ab', 'be')) else ''}{r['comparison']}.")} for r in data["results"]]
        if "contradicts" in model:
            items[0]["text"] = "This result is above the printed range."
        if "invents" in model:
            items[0]["text"] = "A usual value is 987.6."
        if "drops" in model:
            items.pop()
        return {"summary": ne if lang == "ne" else "This report lists laboratory results. " + ("You are healthy." if "diagnoses" in model else ""), "items": items} | base
    if "definition" in data:
        return {"explanation": ne if lang == "ne" else data["definition"]} | base
    text = data["text"]
    out = HYP if "ypertension" in text and not any(c.isdigit() for c in text) else text
    if "invents" in model:
        out = text + " About 987.6 people."
    if "diagnoses" in model:
        out = "You have hypertension disease. " + text
    return {"simplified": ne if lang == "ne" else out, "terms": [], "uncertain": []} | base


class Handler(BaseHTTPRequestHandler):
    seen: list[dict[str, Any]] = []

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        Handler.seen.append({"path": self.path, "body": body, "headers": {k.lower(): v for k, v in self.headers.items()}})
        model = body["model"]
        if "unauthorized" in model:
            return self._send(401, {"error": {"message": "bad key sk-secret", "type": "authentication_error"}, "type": "error"})
        if "badkey400" in model:
            return self._send(400, [{"error": {"code": 400, "message": "Please pass a valid API key", "status": "INVALID_ARGUMENT"}}])
        if self.path.split("?")[0].endswith("/messages"):
            out = respond(model, body["system"], json.loads(body["messages"][0]["content"]))
            text = out if isinstance(out, str) else json.dumps(out)
            stop = "refusal" if "refuses" in model else "end_turn"
            return self._send(200, {"id": "msg_1", "type": "message", "role": "assistant", "model": model, "content": [{"type": "text", "text": text}], "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}})
        if "old-server" in model and body["response_format"]["type"] == "json_schema":
            return self._send(400, {"error": {"message": "unsupported response_format"}})
        out = respond(model, body["messages"][0]["content"], json.loads(body["messages"][1]["content"]))
        text = out if isinstance(out, str) else json.dumps(out)
        return self._send(200, {"id": "c1", "object": "chat.completion", "created": 1, "model": model, "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}]})

    def _send(self, code: int, data: dict[str, Any]) -> None:
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a: Any) -> None:
        pass


def serve(port: int = 0) -> ThreadingHTTPServer:
    s = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
