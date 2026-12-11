"""Agent 2: instrument bubble detection and reading on vector P&ID PDFs.

1. Find bubbles from the vector geometry (closed all-curve paths with a
   square bounding box in a configured size range).
2. Read the function line (top half) and loop line (bottom half) with several
   OCR engine/setting combinations.
3. Vote per line, accepting only readings that fit the draft tag grammar.

Raw readings are kept as evidence. A reading is never upgraded to a fact:
low agreement is reported as low confidence for review.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Protocol

import numpy as np
import pymupdf

from backend.app.engineering.tag_parser import LOOP_DIGITS, parse_tag
from backend.app.reference.registry import code_status, project_prefixes

DETECTOR_VERSION = "bubbles-0.1"

# OCR normalisation (DRAFT, needs approval): on the function line, a single
# character read before "-" is replaced by the project prefix letter when the
# project has exactly one single-letter prefix. Observed misreads: 6, 5, 3, b, O.
PREFIX_CONFUSABLE = set("0O3568bBGDP?")


@dataclass
class Bubble:
    page: int
    bbox: tuple[float, float, float, float]
    in_square: bool = False
    has_midline: bool = False

    @property
    def rect(self) -> pymupdf.Rect:
        return pymupdf.Rect(self.bbox)


@dataclass
class BubbleReading:
    bubble: Bubble
    function_line: str | None
    loop_line: str | None
    tag: str | None
    confidence: float
    raw_readings: list[dict] = field(default_factory=list)
    normalisations: list[str] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)


class OcrEngine(Protocol):
    name: str

    def read(self, image: np.ndarray, kind: str) -> str: ...


def _close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def find_bubbles(page: pymupdf.Page, min_d: float = 12.0, max_d: float = 20.0) -> list[Bubble]:
    drawings = page.get_drawings()
    bubbles: list[Bubble] = []
    for d in drawings:
        kinds = [i[0] for i in d["items"]]
        r = d["rect"]
        if len(kinds) >= 4 and set(kinds) == {"c"} and min_d <= r.width <= max_d and _close(r.width, r.height, 0.1 * r.width):
            bubbles.append(Bubble(page=page.number + 1, bbox=tuple(r)))
    # de-duplicate concentric circles drawn twice
    unique: list[Bubble] = []
    for b in bubbles:
        if not any(_close(b.rect.x0, u.rect.x0, 1) and _close(b.rect.y0, u.rect.y0, 1) for u in unique):
            unique.append(b)
    for b in unique:
        r = b.rect
        for d in drawings:
            q = d["rect"]
            kinds = {i[0] for i in d["items"]}
            if kinds <= {"l", "re"}:
                if _close(q.width, r.width, 0.15 * r.width) and _close(q.height, r.height, 0.15 * r.height) and q.intersects(r):
                    b.in_square = True
                if q.height < 0.5 and _close(q.y0, (r.y0 + r.y1) / 2, 1.0) and q.x0 <= r.x0 + 1 and q.x1 >= r.x1 - 1:
                    b.has_midline = True
    return unique


def _render(page: pymupdf.Page, clip: pymupdf.Rect, dpi: int, erode: int) -> np.ndarray:
    pix = page.get_pixmap(dpi=dpi, clip=clip, colorspace=pymupdf.csGRAY)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w).copy()
    if erode:
        import cv2

        img = cv2.erode(img, np.ones((erode, erode), np.uint8))
    return np.pad(img, 30, constant_values=255)


def _halves(r: pymupdf.Rect) -> tuple[pymupdf.Rect, pymupdf.Rect]:
    inset = r.width * 0.14
    mid = (r.y0 + r.y1) / 2
    top = pymupdf.Rect(r.x0 + inset, r.y0 + inset * 0.6, r.x1 - inset, mid + 0.3)
    bottom = pymupdf.Rect(r.x0 + inset, mid - 0.3, r.x1 - inset, r.y1 - inset * 0.6)
    return top, bottom


def normalise_function_line(text: str) -> tuple[str | None, list[str]]:
    notes: list[str] = []
    t = re.sub(r"[^A-Z0-9?\-]", "", text.upper().replace(" ", ""))
    single = [p for p in project_prefixes() if len(p) == 2 and p.endswith("-")]
    if len(single) == 1 and len(t) >= 3 and t[1] == "-" and t[0] != single[0][0] and t[0] in PREFIX_CONFUSABLE:
        notes.append(f"prefix char '{t[0]}' read as '{single[0][0]}'")
        t = single[0][0] + t[1:]
    if t.startswith("-"):
        # The dash of a prefix is visible but its letter was not read. Only
        # restore it when the project has exactly one single-letter prefix.
        if len(single) != 1:
            return None, notes
        notes.append(f"prefix letter missing before '-', restored as '{single[0][0]}'")
        t = single[0][0] + t
    m = re.fullmatch(r"(?:(?P<prefix>[A-Z]-))?(?P<code>[A-Z]{1,5})", t)
    if not m:
        return None, notes
    if m["prefix"] and m["prefix"] not in project_prefixes():
        return None, notes
    if code_status(m["code"]) is None:
        return None, notes
    return t, notes


def normalise_loop_line(text: str) -> str | None:
    t = re.sub(r"[^A-Z0-9]", "", text.upper())
    lo, hi = LOOP_DIGITS
    return t if re.fullmatch(rf"\d{{{lo},{hi}}}[A-Z]?", t) else None


def _vote(values: list[str | None]) -> tuple[str | None, float]:
    good = [v for v in values if v]
    if not good:
        return None, 0.0
    value, n = Counter(good).most_common(1)[0]
    return value, n / len(values)


Setting = tuple[OcrEngine, int, int, set[str]]  # engine, dpi, erode, lines: {"function","loop","whole"}


def read_bubble(page: pymupdf.Page, bubble: Bubble, settings: list[Setting]) -> BubbleReading:
    top, bottom = _halves(bubble.rect)
    raw, fn_values, loop_values, notes = [], [], [], []
    inner = pymupdf.Rect(top.x0, top.y0, bottom.x1, bottom.y1)
    for engine, dpi, erode, lines in settings:
        entry = {"engine": engine.name, "dpi": dpi, "erode": erode, "function_raw": None, "loop_raw": None}
        if "whole" in lines:
            parts = [p for p in engine.read(_render(page, inner, dpi, erode), "whole").split(" ") if p]
            entry["whole_raw"] = parts
            if len(parts) == 2:
                fn, n = normalise_function_line(parts[0])
                notes += n
                fn_values.append(fn)
                loop_values.append(normalise_loop_line(parts[1]))
        if "function" in lines:
            entry["function_raw"] = engine.read(_render(page, top, dpi, erode), "function")
            fn, n = normalise_function_line(entry["function_raw"])
            notes += n
            fn_values.append(fn)
        if "loop" in lines:
            entry["loop_raw"] = engine.read(_render(page, bottom, dpi, erode), "loop")
            loop_values.append(normalise_loop_line(entry["loop_raw"]))
        raw.append(entry)
    fn, fn_share = _vote(fn_values)
    loop, loop_share = _vote(loop_values)
    tag = f"{fn} {loop}" if fn and loop else None
    findings = []
    if tag and not parse_tag(tag).valid_syntax:
        findings.append("assembled tag does not parse")
        tag = None
    if not fn:
        findings.append("function line unreadable")
    if not loop:
        findings.append("loop line unreadable")
    return BubbleReading(
        bubble=bubble, function_line=fn, loop_line=loop, tag=tag,
        confidence=round(min(fn_share, loop_share), 3), raw_readings=raw,
        normalisations=sorted(set(notes)), findings=findings,
    )


def default_settings() -> list[Setting]:
    """Engine/setting combinations that worked best on the pilot drawing."""
    from backend.app.agents.pid_intelligence.ocr_engines import available_engines

    F, L, W = "function", "loop", "whole"
    plan = {
        "rapidocr": [(300, 0, {F, L}), (300, 2, {F, L}), (300, 0, {W})],
        "tesseract": [(600, 5, {F}), (400, 3, {F}), (300, 0, {L})],
    }
    return [(e, dpi, k, lines) for e in available_engines() for dpi, k, lines in plan.get(e.name, [])]


def extract_bubbles(pdf_path: str, settings: list[Setting] | None = None,
                    progress: Callable[[int, int], None] | None = None) -> list[BubbleReading]:
    settings = settings if settings is not None else default_settings()
    if not settings:
        raise RuntimeError("no OCR engine available: install requirements-ocr.txt and tesseract-ocr")
    out: list[BubbleReading] = []
    with pymupdf.open(pdf_path) as doc:
        for page in doc:
            bubbles = find_bubbles(page)
            for i, b in enumerate(bubbles):
                out.append(read_bubble(page, b, settings))
                if progress:
                    progress(i + 1, len(bubbles))
    return out
