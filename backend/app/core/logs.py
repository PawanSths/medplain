"""Metadata-only logging.

Exception messages can contain document text (for example a parser quoting a bad
line), so only the exception type and code locations are ever written.
"""
from __future__ import annotations

import logging
import traceback

log = logging.getLogger("medplain")


def setup(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.handlers = [handler]
    log.setLevel(level)
    log.propagate = False
    # These libraries can log request bodies, URLs with search terms, or prompts.
    for name in ("httpx", "httpx2", "httpcore", "httpcore2", "anthropic", "openai", "uvicorn.access", "pdfminer", "PIL", "RapidOCR"):
        logging.getLogger(name).setLevel(logging.CRITICAL)


def log_exception(event: str, exc: BaseException, **meta: object) -> None:
    frames = [f"{f.filename.replace(chr(92), '/').rsplit('/', 1)[-1]}:{f.lineno}" for f in traceback.extract_tb(exc.__traceback__)[-4:]]
    extra = " ".join(f"{k}={v}" for k, v in meta.items())
    log.error("%s type=%s at=%s %s", event, type(exc).__name__, ">".join(frames), extra)
