"""Replaceable local OCR engines. No engine sends anything over the network
(ONNX Runtime usage reporting is turned off in app/__init__.py)."""
from __future__ import annotations

import importlib.util
import math
import os
import re
import shutil
import statistics
from pathlib import Path
from typing import Any, Protocol

from .parse import Word


class OcrEngine(Protocol):
    name: str

    def read(self, image: Any) -> list[Word]: ...


def find_tesseract(cmd: str = "") -> str | None:
    if cmd:
        return cmd if Path(cmd).exists() or shutil.which(cmd) else None
    found = shutil.which("tesseract")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        p = Path(base) / "Tesseract-OCR" / "tesseract.exe"
        if p.exists():
            return str(p)
    return None


def choose(preference: str, tesseract_cmd: str = "") -> str | None:
    """Name of the engine that will be used, or None. Does not load any model."""
    tess = find_tesseract(tesseract_cmd) is not None and importlib.util.find_spec("pytesseract") is not None
    rapid = importlib.util.find_spec("rapidocr_onnxruntime") is not None
    if preference == "none":
        return None
    if preference == "tesseract":
        return "tesseract" if tess else None
    if preference == "rapidocr":
        return "rapidocr" if rapid else None
    return "rapidocr" if rapid else "tesseract" if tess else None


_WIDE = {c: c - 0xFEE0 for c in range(0xFF01, 0xFF5F)} | {0x3000: 0x20}  # full-width punctuation, letters and digits
_SPLITS = (
    (re.compile(r"(?<![A-Za-z])([uµm])l(?=U/)"), r"\1I"),  # "ulU/mL" is a misread "uIU/mL"
    (re.compile(r"(?<!\d\d):(?=\S)"), ": "),
    (re.compile(r"(?<=[^\s(])\((?=\S)"), " ("),
    (re.compile(r"\)(?=[\w:<>])"), ") "),
    (re.compile(r"(?<=\d)(?=(?:[mgpnuµ]?g|gm|mmol|[uµ]mol|pmol|nmol|mEq|[um]?IU|U|fL|cells|mL|ml|sec)(?:/|\b))"), " "),
    (re.compile(r"(?<=\d)(?=[x×]\s?10)"), " "),
    (re.compile(r"(?<=/uL|/dL|/mL|./L)(?=[HL]\b|\()"), " "),
)


def loosen(text: str) -> str:
    """Put back spaces that line-based recognition tends to drop: 'HDL:45mg/dL(Ref'."""
    text = text.translate(_WIDE)
    for pat, rep in _SPLITS:
        text = pat.sub(rep, text)
    return text


class RapidOcr:
    """PaddleOCR detection/recognition models on CPU through ONNX Runtime."""

    name = "rapidocr"

    def __init__(self) -> None:
        from rapidocr_onnxruntime import RapidOCR

        self._engine = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1, rec_batch_num=1)

    def _second_reading(self, img: Any, box: Any) -> str:
        """Read one cell again on its own, enlarged. Used only to look for disagreement."""
        import cv2

        xs, ys = [p[0] for p in box], [p[1] for p in box]
        pad = 5
        crop = img[max(0, int(min(ys)) - pad) : int(max(ys)) + pad, max(0, int(min(xs)) - pad) : int(max(xs)) + pad]
        if crop.size == 0:
            return ""
        crop = cv2.resize(crop, None, fx=1.7, fy=1.7, interpolation=cv2.INTER_CUBIC)
        res, _ = self._engine(crop, use_det=False, use_cls=False, use_rec=True)
        return str(res[0][0]) if res else ""

    def read(self, image: Any) -> list[Word]:
        import numpy as np

        img = np.ascontiguousarray(np.asarray(image.convert("RGB"))[:, :, ::-1])
        # The 180-degree classifier is off: it turned short numbers such as 99 into 66.
        result, _ = self._engine(img, use_cls=False)
        lines = []
        for box, text, conf in result or []:
            if not text.strip():
                continue
            conf = float(conf)
            if len(text) <= 16 and re.search(r"\d", text):
                again = self._second_reading(img, box)
                if re.sub(r"[\s]", "", again) != re.sub(r"[\s]", "", text):
                    conf = min(conf, 0.5)
            lines.append((box, loosen(text), conf))
        slopes = [(b[1][1] - b[0][1]) / (b[1][0] - b[0][0]) for b, _, _ in lines if b[1][0] - b[0][0] > 60]
        slope = statistics.median(slopes) if slopes else 0.0
        out: list[Word] = []
        for box, text, conf in lines:
            xs, ys = [p[0] for p in box], [p[1] for p in box]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            cx, cy = sum(xs) / 4, sum(ys) / 4
            row_y = (cy - slope * cx) / math.sqrt(1 + slope * slope)
            # The engine returns whole lines; share the width out by character count.
            total, pos = max(1, len(text)), 0
            for tok in text.split():
                i = text.index(tok, pos)
                pos = i + len(tok)
                out.append(Word(tok, x0 + (x1 - x0) * i / total, y0, x0 + (x1 - x0) * pos / total, y1, conf, row_y))
        return out


class Tesseract:
    name = "tesseract"

    def __init__(self, cmd: str) -> None:
        import pytesseract

        self._t = pytesseract
        pytesseract.pytesseract.tesseract_cmd = cmd

    def read(self, image: Any) -> list[Word]:
        d = self._t.image_to_data(image, config="--psm 6", output_type=self._t.Output.DICT, timeout=90)
        return [
            Word(d["text"][i], d["left"][i], d["top"][i], d["left"][i] + d["width"][i], d["top"][i] + d["height"][i], float(d["conf"][i]) / 100)
            for i in range(len(d["text"]))
            if d["text"][i].strip() and float(d["conf"][i]) >= 0
        ]


def load(preference: str, tesseract_cmd: str = "") -> OcrEngine | None:
    name = choose(preference, tesseract_cmd)
    if name == "rapidocr":
        return RapidOcr()
    if name == "tesseract":
        return Tesseract(find_tesseract(tesseract_cmd) or "tesseract")
    return None


def preprocess(image: Any) -> Any:
    from PIL import Image, ImageOps

    img = ImageOps.autocontrast(image.convert("L"), cutoff=1)
    if img.width < 1100:
        f = 1100 / img.width
        img = img.resize((1100, round(img.height * f)), Image.Resampling.LANCZOS)
    if max(img.size) > 3200:
        img.thumbnail((3200, 3200), Image.Resampling.LANCZOS)
    return img
