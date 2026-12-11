"""Optional local OCR engines. Nothing is sent to external services."""
from __future__ import annotations

import shutil

import numpy as np

_WHITELIST = {
    "function": "ABCDEFGHIJKLMNOPQRSTUVWXYZ-",
    "loop": "0123456789ABCDEFGH",
    "whole": "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-",
}


class RapidOcrEngine:
    name = "rapidocr"

    def __init__(self) -> None:
        from rapidocr_onnxruntime import RapidOCR

        self._ocr = RapidOCR()

    def read(self, image: np.ndarray, kind: str) -> str:
        res, _ = self._ocr(np.stack([image] * 3, -1))
        return " ".join(t for _, t, _ in (res or []))


class TesseractEngine:
    name = "tesseract"

    def read(self, image: np.ndarray, kind: str) -> str:
        import pytesseract
        from PIL import Image

        cfg = f"--psm 7 -c tessedit_char_whitelist={_WHITELIST[kind]}"
        return pytesseract.image_to_string(Image.fromarray(image), config=cfg).strip()

    def read_digit(self, image: np.ndarray, erode: int = 0) -> str | None:
        import cv2
        import pytesseract
        from PIL import Image

        if erode:
            image = cv2.erode(image, np.ones((erode, erode), np.uint8))
        image = np.pad(image, 40, constant_values=255)
        t = pytesseract.image_to_string(Image.fromarray(image), config="--psm 10 -c tessedit_char_whitelist=0123456789").strip()
        return t if len(t) == 1 else None


def available_engines() -> list:
    engines: list = []
    try:
        engines.append(RapidOcrEngine())
    except ImportError:
        pass
    if shutil.which("tesseract"):
        try:
            import pytesseract  # noqa: F401

            engines.append(TesseractEngine())
        except ImportError:
            pass
    return engines
