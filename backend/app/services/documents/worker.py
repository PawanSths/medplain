"""Isolated document reader, run as `python -m app.services.documents.worker`.

stdin: one JSON options line, then the file bytes. stdout: JSON. stderr: STAGE lines.
Untrusted files are only ever parsed here. The parent kills this process on timeout.
"""
from __future__ import annotations

import base64
import io
import json
import sys
import warnings
from typing import Any


class Reject(Exception):
    pass


def stage(name: str) -> None:
    sys.stderr.write(f"STAGE:{name}\n")
    sys.stderr.flush()


def _view(img: Any) -> str:
    view = img.convert("RGB")
    view.thumbnail((1300, 1800))
    buf = io.BytesIO()
    view.save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode()


def process(data: bytes, opts: dict[str, Any]) -> dict[str, Any]:
    from PIL import Image, ImageOps

    from . import ocr
    from .parse import Word, metadata, parse_page

    Image.MAX_IMAGE_PIXELS = opts["max_pixels"]
    warnings.simplefilter("error", Image.DecompressionBombWarning)
    engine: ocr.OcrEngine | None = None
    warn: list[str] = []
    pages: list[dict[str, Any]] = []

    def run_ocr(img: Any) -> tuple[list[Word], tuple[int, int], str]:
        nonlocal engine
        if engine is None:
            stage("reading_image")
            engine = ocr.load(opts["ocr"], opts["tesseract_cmd"])
            if engine is None:
                raise Reject("ocr_unavailable")
        prepared = ocr.preprocess(img)
        return engine.read(prepared), prepared.size, f"ocr:{engine.name}"

    def add(number: int, words: list[Word], size: tuple[float, float], method: str, image: Any) -> None:
        parsed = parse_page(words, size[0], size[1], number, method)
        confs = [w.conf for w in words if w.conf is not None]
        pages.append({"number": number, "method": method, "mean_confidence": round(sum(confs) / len(confs), 3) if confs else None,
                      "width": image.width, "height": image.height, "text": parsed.text, "sections": parsed.sections,
                      "results": [{k: v for k, v in r.items() if not k.startswith("_")} for r in parsed.results], "image": _view(image)})

    if opts["kind"] == "pdf":
        import pymupdf

        pymupdf.TOOLS.mupdf_display_errors(False)
        try:
            doc = pymupdf.open(stream=data, filetype="pdf")
        except Exception:
            raise Reject("corrupt_file") from None
        if doc.needs_pass:
            raise Reject("password_protected")
        if doc.page_count == 0:
            raise Reject("corrupt_file")
        if doc.page_count > opts["max_pages"]:
            raise Reject("too_many_pages")
        stage("reading_text")
        for i in range(doc.page_count):
            page = doc[i]
            page.remove_rotation()
            rect = page.rect
            if rect.width * rect.height > 5000 * 5000 or min(rect.width, rect.height) < 20:
                raise Reject("page_too_large")
            words = [Word(w[4], w[0], w[1], w[2], w[3]) for w in page.get_text("words")]
            covered = sum(abs(pymupdf.Rect(im["bbox"]) & rect) for im in page.get_image_info()) / abs(rect)
            letters = sum(len(w.text) for w in words)

            def render(dpi: int, page: Any = page, area: float = rect.width * rect.height) -> Any:
                # A page can claim any size, so large ones are drawn at a lower resolution.
                dpi = max(20, min(dpi, int(72 * (min(opts["max_pixels"], 16_000_000) / area) ** 0.5)))
                pix = page.get_pixmap(dpi=dpi, alpha=False, annots=False)
                return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

            if letters >= 40 and not (covered > 0.6 and letters < 250):
                add(i + 1, words, (rect.width, rect.height), "pdf_text", render(110))
            else:
                img = render(200)
                ocr_words, size, method = run_ocr(img)
                add(i + 1, ocr_words, size, method, img)
        if not any(p["results"] for p in pages) and all(p["method"] == "pdf_text" for p in pages):
            _tables(data, pages, warn)
    else:
        try:
            probe = Image.open(io.BytesIO(data), formats=["JPEG", "PNG"])
            if probe.width * probe.height > opts["max_pixels"]:
                raise Reject("image_too_large")
            if min(probe.size) < 60:
                raise Reject("image_too_small")
            img = ImageOps.exif_transpose(probe).convert("RGB")
        except Reject:
            raise
        except (Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise Reject("image_too_large") from None
        except Exception:
            raise Reject("corrupt_file") from None
        words, size, method = run_ocr(img)
        add(1, words, size, method, img)

    stage("finding_results")
    if not any(p["text"].strip() for p in pages):
        warn.append("no_text")
    elif not any(p["results"] for p in pages):
        warn.append("no_results")
    if any(p["mean_confidence"] is not None and p["mean_confidence"] < 0.8 for p in pages):
        warn.append("poor_scan")
    return {"pages": pages, "metadata": metadata([p["text"] for p in pages]), "warnings": warn}


def _tables(data: bytes, pages: list[dict[str, Any]], warn: list[str]) -> None:
    """Second attempt for ruled tables whose text order defeats row clustering."""
    import pdfplumber

    from .parse import Word, parse_page

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for p, out in zip(pdf.pages, pages, strict=False):
            words: list[Word] = []
            for table in p.find_tables():
                for row, cells in zip(table.rows, table.extract(), strict=False):
                    for box, text in zip(row.cells, cells, strict=False):
                        if box and text:
                            toks = text.split()
                            step = (box[2] - box[0]) / (len(toks) + 1)
                            for j, tok in enumerate(toks):
                                x = box[0] + j * step * 0.8
                                words.append(Word(tok, x, row.bbox[1] + 2, x + step * 0.78, row.bbox[3] - 2))
            if words:
                parsed = parse_page(words, float(p.width), float(p.height), out["number"], "pdf_table")
                out["results"] = [{k: v for k, v in r.items() if not k.startswith("_")} for r in parsed.results]
                if out["results"]:
                    warn.append("table_fallback")


def limit_memory(mb: int) -> None:
    """Ask the operating system to stop this process if a file makes it use too much memory."""
    if sys.platform != "win32":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (mb * 2**20 * 2, mb * 2**20 * 2))  # address space, so roomier
        return
    import ctypes
    from ctypes import wintypes as w

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("flags", w.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", w.DWORD), ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("process", ctypes.c_size_t), ("job", ctypes.c_size_t), ("peak_p", ctypes.c_size_t), ("peak_j", ctypes.c_size_t)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = k.GetCurrentProcess.restype = w.HANDLE
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    info = Extended()
    info.basic.flags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    info.process = mb * 2**20
    job = k.CreateJobObjectW(None, None)
    if not (job and k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) and k.AssignProcessToJobObject(job, k.GetCurrentProcess())):
        sys.stderr.write("NOLIMIT\n")


def main() -> None:
    raw = sys.stdin.buffer.read()
    head, _, data = raw.partition(b"\n")
    try:
        opts = json.loads(head)
        limit_memory(opts["memory_mb"])
        result: dict[str, Any] = process(data, opts)
    except Reject as e:
        result = {"error": str(e)}
    except MemoryError:
        result = {"error": "too_complex"}
    except Exception as e:  # report the type only; messages can quote the document
        result = {"error": "processing_failed", "type": type(e).__name__, "line": e.__traceback__.tb_lineno if e.__traceback__ else 0}
        if opts_debug():
            raise
    sys.stdout.buffer.write(json.dumps(result).encode())


def opts_debug() -> bool:
    import os

    return os.environ.get("MEDPLAIN_WORKER_DEBUG") == "1"


if __name__ == "__main__":
    main()
