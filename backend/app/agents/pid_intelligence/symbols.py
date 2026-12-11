"""Agent 2: ISA 5.1 symbol detection on vector P&IDs.

Detectors follow ISA-5.1-2009 symbol definitions (reference file
isa51_symbols.json). They work on vector geometry, so they apply to CAD
exports, not to scanned drawings.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import pymupdf

from backend.app.reference.registry import drawing_profile

SYMBOLS_VERSION = "symbols-0.1"


@dataclass
class SymbolHit:
    symbol: str
    page: int
    bbox: tuple[float, float, float, float]
    anchor: tuple[float, float]           # body centre (valve) or circle centre (meter)
    orientation: str = ""                 # process-line direction through the symbol
    tag_region: tuple[float, float, float, float] | None = None
    parts: dict = field(default_factory=dict)


def _in_area(x: float, y: float, page: pymupdf.Page, profile: str) -> bool:
    a = drawing_profile(profile)["drawing_area"]
    r = page.rect
    return r.width * a[0] <= x <= r.width * a[2] and r.height * a[1] <= y <= r.height * a[3]


def _bowties(drawings) -> list[tuple[float, float, float, float]]:
    out = []
    for d in drawings:
        for it in d["items"]:
            if it[0] != "qu":
                continue
            q = it[1]
            pts = (q.ul, q.ur, q.lr, q.ll)
            xs = sorted({round(p.x) for p in pts})
            ys = sorted({round(p.y) for p in pts})
            if not q.is_convex and len(xs) == 2 and len(ys) == 2:
                w, h = xs[1] - xs[0], ys[1] - ys[0]
                if 4 <= max(w, h) <= 16 and min(w, h) >= 2:
                    out.append(((xs[0] + xs[1]) / 2, (ys[0] + ys[1]) / 2, w, h))
    return out


def _domes(drawings) -> list[pymupdf.Rect]:
    out = []
    for d in drawings:
        r = d["rect"]
        k = "".join(i[0] for i in d["items"])
        if k == "cc" and 4 <= max(r.width, r.height) <= 12 and min(r.width, r.height) <= 0.7 * max(r.width, r.height):
            out.append(r)
    return out


def find_control_valves(page: pymupdf.Page, profile: str = "pilot_a1") -> list[SymbolHit]:
    drawings = page.get_drawings()
    hits = []
    for bx, by, w, h in _bowties(drawings):
        if not _in_area(bx, by, page, profile):
            continue
        horizontal = w >= h
        for dm in _domes(drawings):
            dcx, dcy = (dm.x0 + dm.x1) / 2, (dm.y0 + dm.y1) / 2
            ok = (abs(dcx - bx) < 1.2 and 5 < by - dcy < 45) if horizontal else (abs(dcy - by) < 1.2 and 5 < abs(dcx - bx) < 45)
            if ok:
                box = pymupdf.Rect(bx - w / 2, min(by - h / 2, dm.y0), bx + w / 2, by + h / 2) | dm
                # tag text is written beside/below the body
                tag = (bx - 40, by - 2, bx + 40, by + 22) if horizontal else (bx - 45, by - 30, bx + 45, by + 30)
                hits.append(SymbolHit("CONTROL_VALVE_DIAPHRAGM", page.number + 1, tuple(box), (bx, by),
                                      "horizontal" if horizontal else "vertical", tag,
                                      {"body": (bx, by, w, h), "actuator": tuple(dm)}))
                break
    return hits


def find_variable_area_meters(page: pymupdf.Page, profile: str = "pilot_a1",
                              min_d: float = 7.0, max_d: float = 11.5) -> list[SymbolHit]:
    drawings = page.get_drawings()
    lines = [(it[1].x, it[1].y, it[2].x, it[2].y) for d in drawings for it in d["items"] if it[0] == "l"]
    hits = []
    for d in drawings:
        r = d["rect"]
        if "".join(i[0] for i in d["items"]) != "cccc" or not (min_d <= r.width <= max_d) or abs(r.width - r.height) > 0.8:
            continue
        cx, cy, rad = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, r.width / 2
        if not _in_area(cx, cy, page, profile):
            continue
        apexes = []
        for l in lines:
            ends = ((l[0], l[1]), (l[2], l[3]))
            if not 2 < math.hypot(l[2] - l[0], l[3] - l[1]) < 12:
                continue
            if any(abs(math.hypot(x - cx, y - cy) - rad) < 0.8 for x, y in ends):
                far = max(ends, key=lambda q: math.hypot(q[0] - cx, q[1] - cy))
                if math.hypot(far[0] - cx, far[1] - cy) > rad * 1.3:
                    apexes.append(far)
        apex = next((a for i, a in enumerate(apexes) for b in apexes[i + 1:]
                     if math.hypot(a[0] - b[0], a[1] - b[1]) < 0.8), None)
        if apex:
            vertical = abs(apex[1] - cy) > abs(apex[0] - cx)
            hits.append(SymbolHit("VARIABLE_AREA_METER_WITH_VALVE", page.number + 1, tuple(r), (cx, cy),
                                  "vertical" if vertical else "horizontal", tuple(r), {"apex": apex}))
    return hits


def read_symbol_tag(page: pymupdf.Page, hit: SymbolHit, rapid) -> tuple[str | None, float, list[str]]:
    """Read the tag written beside a valve symbol: vote across resolutions.

    Only text that parses under the tag grammar counts. Returns (tag, confidence, raw texts).
    """
    import numpy as np
    from collections import Counter

    from backend.app.engineering.tag_parser import parse_tag

    clip = pymupdf.Rect(hit.tag_region) & page.rect
    raws, votes = [], []
    for dpi in (300, 400, 600):
        pix = page.get_pixmap(dpi=dpi, clip=clip, colorspace=pymupdf.csGRAY)
        img = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w)
        res, _ = rapid(np.stack([img] * 3, -1))
        texts = [t for _, t, _ in res or []]
        raws.append(" | ".join(texts))
        tags = [parse_tag(t) for t in texts]
        tags = [t.normalized for t in tags if t.valid_syntax and t.code_status and not t.untagged]
        votes.append(tags[0] if len(tags) == 1 else None)
    good = [v for v in votes if v]
    if not good:
        return None, 0.0, raws
    tag, n = Counter(good).most_common(1)[0]
    return tag, round(n / len(votes), 3), raws


def symbol_pipe_ends(hit: SymbolHit) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """Pipe connection points and outward directions of an in-line symbol."""
    if hit.symbol == "CONTROL_VALVE_DIAPHRAGM":
        bx, by, w, h = hit.parts["body"]
        if hit.orientation == "horizontal":
            return [(bx - w / 2, by), (bx + w / 2, by)], [(-1, 0), (1, 0)]
        return [(bx, by - h / 2), (bx, by + h / 2)], [(0, -1), (0, 1)]
    cx, cy = hit.anchor
    ax, ay = hit.parts["apex"]
    rad = (hit.bbox[2] - hit.bbox[0]) / 2
    d = math.hypot(ax - cx, ay - cy) or 1.0
    u = ((ax - cx) / d, (ay - cy) / d)
    return [(ax, ay), (cx - u[0] * rad, cy - u[1] * rad)], [u, (-u[0], -u[1])]
