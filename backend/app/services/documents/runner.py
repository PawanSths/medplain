"""Start the isolated worker, relay its progress and enforce the time limit."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from typing import Any

from ...core.config import BACKEND_DIR, get_settings
from ...core.logs import log

STAGES = {"reading_text", "reading_image", "finding_results"}
# At most two at once: OCR models use several hundred MB of memory.
_SLOT = threading.BoundedSemaphore(2)


def run_worker(data: bytes, kind: str, on_stage: Callable[[str], None] | None = None, timeout: float | None = None) -> dict[str, Any]:
    s = get_settings()
    opts = {"kind": kind, "max_pages": s.max_pages, "max_pixels": s.max_image_pixels, "memory_mb": s.worker_memory_mb, "ocr": s.ocr_engine, "tesseract_cmd": s.tesseract_cmd}
    # The worker never needs credentials, so they are not passed on to it.
    env = {k: v for k, v in os.environ.items() if not any(w in k.upper() for w in ("API_KEY", "TOKEN", "SECRET", "ENCRYPTION_KEY", "PASSWORD"))}
    env.update(PYTHONIOENCODING="utf-8", OMP_NUM_THREADS="2")
    flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS if sys.platform == "win32" else 0
    with _SLOT:
        proc = subprocess.Popen([sys.executable, "-m", "app.services.documents.worker"], cwd=BACKEND_DIR, env=env,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
        assert proc.stdin and proc.stdout and proc.stderr
        timed_out = threading.Event()

        def kill() -> None:
            timed_out.set()
            proc.kill()

        timer = threading.Timer(timeout or s.processing_timeout_s, kill)
        timer.start()

        def progress() -> None:
            assert proc.stderr
            for line in proc.stderr:
                name = line.decode("ascii", "ignore").strip().removeprefix("STAGE:")
                if name == "NOLIMIT":
                    log.warning("reader_without_memory_limit")
                if name in STAGES and on_stage:  # anything else is discarded, never logged
                    on_stage(name)

        reader = threading.Thread(target=progress, daemon=True)
        reader.start()
        try:
            try:
                proc.stdin.write(json.dumps(opts).encode() + b"\n" + data)
                proc.stdin.close()
            except OSError:
                pass
            out = proc.stdout.read()
            proc.wait()
            reader.join(2)
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
    if timed_out.is_set():
        return {"error": "timeout"}
    try:
        result: dict[str, Any] = json.loads(out)
        return result
    except ValueError:
        return {"error": "processing_failed"}
