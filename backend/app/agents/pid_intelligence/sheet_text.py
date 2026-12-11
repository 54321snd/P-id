"""Agent 2: title block and line-label reading (local OCR only)."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
import pymupdf

from backend.app.agents.pid_intelligence.topology import SegmentIndex, TextBox
from backend.app.reference.registry import drawing_profile


def _gray(page: pymupdf.Page, clip: pymupdf.Rect, dpi: int) -> np.ndarray:
    pix = page.get_pixmap(dpi=dpi, clip=clip, colorspace=pymupdf.csGRAY)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w).copy()


def _frac_rect(page: pymupdf.Page, f: list[float]) -> pymupdf.Rect:
    r = page.rect
    return pymupdf.Rect(r.width * f[0], r.height * f[1], r.width * f[2], r.height * f[3])


def ocr_boxes(page: pymupdf.Page, clip: pymupdf.Rect, rapid, dpi: int = 300) -> list[TextBox]:
    img = _gray(page, clip, dpi)
    res, _ = rapid(np.stack([img] * 3, -1))
    s = 72 / dpi
    out = []
    for box, text, conf in res or []:
        xs = [clip.x0 + p[0] * s for p in box]
        ys = [clip.y0 + p[1] * s for p in box]
        out.append(TextBox(text, float(conf), min(xs), min(ys), max(xs), max(ys)))
    return out


def read_line_labels(page: pymupdf.Page, rapid, profile: str = "pilot_a1", nx: int = 6, ny: int = 4) -> list[TextBox]:
    area = _frac_rect(page, drawing_profile(profile)["drawing_area"])
    labels: dict[tuple, TextBox] = {}
    for i in range(nx):
        for j in range(ny):
            clip = pymupdf.Rect(area.x0 + area.width * i / nx - 40, area.y0 + area.height * j / ny - 40,
                                area.x0 + area.width * (i + 1) / nx + 40, area.y0 + area.height * (j + 1) / ny + 40) & page.rect
            for tb in ocr_boxes(page, clip, rapid):
                if re.match(r"^L\d{4}", tb.text.replace(" ", "")):
                    k = (round(tb.x0 / 4), round(tb.y0 / 4))  # tiles overlap: de-duplicate
                    if k not in labels or tb.confidence > labels[k].confidence:
                        labels[k] = tb
    return list(labels.values())


@dataclass
class FieldReading:
    value: str | None
    status: str  # READ | CONFLICT | UNREADABLE
    evidence: list[str] = field(default_factory=list)


@dataclass
class TitleBlock:
    drawing_no: FieldReading
    revision: FieldReading


def _revision_cells(page: pymupdf.Page, col: pymupdf.Rect) -> list[pymupdf.Rect]:
    idx = SegmentIndex(page)
    rows = [s for s in idx.segs
            if abs(s[1] - s[3]) < 0.2 and col.y0 - 4 <= s[1] <= col.y1 + 4
            and min(s[0], s[2]) <= col.x0 + col.width / 2 and max(s[0], s[2]) >= col.x1 - 5]
    if not rows:
        return []
    left = max(col.x0, max(min(s[0], s[2]) for s in rows))
    ys = sorted({round(s[1], 1) for s in rows})
    return [pymupdf.Rect(left, a, col.x1, b) for a, b in zip(ys, ys[1:]) if b - a > 4]


def read_title_block(page: pymupdf.Page, rapid, tesseract=None, profile: str = "pilot_a1") -> TitleBlock:
    prof = drawing_profile(profile)
    boxes = ocr_boxes(page, _frac_rect(page, prof["title_block"]), rapid, dpi=200)
    pattern = re.compile(prof["drawing_number_pattern"])
    nums = [m.group(0) for b in boxes for m in [pattern.search(b.text.replace(" ", ""))] if m]
    dwg = (FieldReading(Counter(nums).most_common(1)[0][0], "READ", nums) if len(set(nums)) == 1
           else FieldReading(None, "CONFLICT" if nums else "UNREADABLE", nums))

    # Source 1: REV box next to the drawing number (struck-through history, last digit is current)
    rev_box = [b.text for b in boxes if re.match(r"^REV\.?\S*\d", b.text.replace(" ", ""))]
    box_rev = None
    if rev_box:
        digits = re.findall(r"\d", rev_box[0].split(".", 1)[-1])
        box_rev = digits[-1] if digits else None

    # Source 2: revision table, top filled cell of the REV. NO. column
    col_rev, cell_reads = None, []
    if tesseract is not None:
        for cell in _revision_cells(page, _frac_rect(page, prof["revision_column"])):
            inner = pymupdf.Rect(cell.x0 + 1, cell.y0 + 1, cell.x1 - 1, cell.y1 - 1)
            votes = [x for dpi in (300, 400, 600) for k in (0, 3, 5, 7)
                     if (x := tesseract.read_digit(_gray(page, inner, dpi), erode=k))]
            v, n = Counter(votes).most_common(1)[0] if votes else (None, 0)
            cell_reads.append(v if n >= 4 and n > len(votes) / 2 else None)
        filled = [v for v in cell_reads if v]
        col_rev = filled[0] if filled else None
    ev = [f"rev box: {rev_box[0] if rev_box else None}", f"rev column cells top-down: {cell_reads}"]
    if box_rev and col_rev:
        rev = FieldReading(box_rev, "READ", ev) if box_rev == col_rev else FieldReading(None, "CONFLICT", ev)
    else:
        rev = FieldReading(None, "UNREADABLE", ev)
    return TitleBlock(dwg, rev)
