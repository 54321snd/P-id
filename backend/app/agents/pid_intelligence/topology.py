"""Agent 2: trace drawn connections from instrument bubbles to process lines.

Only a continuous drawn connection counts (spec Rev 2 s.6: visual proximity
alone is not proof of connectivity). The stem is followed segment to segment
(endpoints within a small tolerance) until it meets a long segment, taken as
the process line. Line labels are matched only when they sit alongside, and
parallel to, segments of that line. Traversal does not pass through other
bubbles, so an instrument linked only to another instrument gets no line.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass

import pymupdf

from backend.app.agents.pid_intelligence.bubbles import Bubble

TOPOLOGY_VERSION = "topology-0.1"
Seg = tuple[float, float, float, float]


def _length(s: Seg) -> float:
    return math.hypot(s[2] - s[0], s[3] - s[1])


def _point_seg_dist(px: float, py: float, s: Seg) -> float:
    x1, y1, x2, y2 = s
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - x1 - t * dx, py - y1 - t * dy)


@dataclass
class TextBox:
    text: str
    confidence: float
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def horizontal(self) -> bool:
        return (self.x1 - self.x0) >= (self.y1 - self.y0)


class SegmentIndex:
    def __init__(self, page: pymupdf.Page, cell: float = 20.0):
        self.cell = cell
        self.segs: list[Seg] = []
        for d in page.get_drawings():
            for it in d["items"]:
                if it[0] == "l":
                    self.segs.append((it[1].x, it[1].y, it[2].x, it[2].y))
                elif it[0] == "re":
                    r = it[1]
                    self.segs += [(r.x0, r.y0, r.x1, r.y0), (r.x1, r.y0, r.x1, r.y1),
                                  (r.x1, r.y1, r.x0, r.y1), (r.x0, r.y1, r.x0, r.y0)]
                elif it[0] == "qu":  # reducers, valve bodies: their edges carry the pipe through
                    q = it[1]
                    pts = (q.ul, q.ur, q.lr, q.ll)
                    self.segs += [(a.x, a.y, b.x, b.y) for a, b in zip(pts, pts[1:] + pts[:1])]
        self.grid: dict[tuple[int, int], list[int]] = defaultdict(list)
        for i, s in enumerate(self.segs):
            for gx in range(int(min(s[0], s[2]) // cell), int(max(s[0], s[2]) // cell) + 1):
                for gy in range(int(min(s[1], s[3]) // cell), int(max(s[1], s[3]) // cell) + 1):
                    self.grid[(gx, gy)].append(i)

    def near(self, x: float, y: float, tol: float) -> set[int]:
        c = self.cell
        out = set()
        for gx in range(int((x - tol) // c), int((x + tol) // c) + 1):
            for gy in range(int((y - tol) // c), int((y + tol) // c) + 1):
                for i in self.grid.get((gx, gy), ()):
                    if _point_seg_dist(x, y, self.segs[i]) <= tol:
                        out.add(i)
        return out


@dataclass
class Connection:
    line_numbers: list[str]
    label_texts: list[str]
    process_segments: list[Seg]
    hops: int
    per_end: list[list[str]] | None = None


def _inside_any(x: float, y: float, bubbles: list[Bubble]) -> bool:
    return any(b.rect.x0 - 0.5 <= x <= b.rect.x1 + 0.5 and b.rect.y0 - 0.5 <= y <= b.rect.y1 + 0.5 for b in bubbles)


def labels_alongside(seg: Seg, labels: list[TextBox], gap: float = 9.0) -> list[TextBox]:
    horiz = abs(seg[2] - seg[0]) >= abs(seg[3] - seg[1])
    out = []
    for lb in labels:
        if lb.horizontal != horiz:
            continue
        cx, cy = (lb.x0 + lb.x1) / 2, (lb.y0 + lb.y1) / 2
        if horiz:
            y = min(seg[1], seg[3])
            if min(seg[0], seg[2]) - 5 <= cx <= max(seg[0], seg[2]) + 5 and (0 <= y - lb.y1 <= gap or 0 <= lb.y0 - y <= gap):
                out.append(lb)
        else:
            x = min(seg[0], seg[2])
            if min(seg[1], seg[3]) - 5 <= cy <= max(seg[1], seg[3]) + 5 and (0 <= x - lb.x1 <= gap or 0 <= lb.x0 - x <= gap):
                out.append(lb)
    return out


def _unit(s: Seg, frm: tuple[float, float]) -> tuple[float, float]:
    """Unit vector along s pointing away from point frm."""
    a, b = (s[0], s[1]), (s[2], s[3])
    near_end, far_end = (a, b) if math.hypot(a[0] - frm[0], a[1] - frm[1]) <= math.hypot(b[0] - frm[0], b[1] - frm[1]) else (b, a)
    L = _length(s) or 1.0
    return (far_end[0] - near_end[0]) / L, (far_end[1] - near_end[1]) / L


MAX_BRIDGE = 8.0  # pt: largest in-line fitting gap bridged, only straight ahead along the pipe


def _walk_to_process_lines(index: SegmentIndex, starts: list[tuple[float, float, int | None]],
                           blocked: list[pymupdf.Rect], long_len: float, max_hops: int, join_tol: float,
                           start_dirs: list[tuple[float, float] | None] | None = None) -> tuple[list[int], int]:
    """Follow drawn segments from each start point until a long (process) segment is met.

    Where a segment ends with no continuation (an in-line fitting drawn with
    curves or fills), the walk may jump a gap of at most MAX_BRIDGE straight
    ahead to a collinear segment. It never jumps sideways.
    """
    segs = index.segs
    hits, hops_used = [], 0
    start_dirs = start_dirs or [None] * len(starts)
    for (x0, y0, first), d0 in zip(starts, start_dirs):
        seen = {first} if first is not None else set()
        if first is not None:
            d0 = _unit(segs[first], (x0, y0)) if d0 is None else d0
        frontier, hops, hit = [(x0, y0, d0)], 0, None
        while frontier and hops < max_hops and hit is None:
            x, y, d = frontier.pop(0)
            hops += 1
            found = False
            for j in index.near(x, y, join_tol):
                if j in seen:
                    continue
                seen.add(j)
                sj = segs[j]
                if d is not None and _length(sj) > 0.5:
                    u = _unit(sj, (x, y))
                    if u[0] * d[0] + u[1] * d[1] > 0.98:
                        found = True  # the pipe continues straight ahead
                if _length(sj) >= long_len:
                    hit = j
                    break
                nxt = max(((sj[0], sj[1]), (sj[2], sj[3])), key=lambda q: math.hypot(q[0] - x, q[1] - y))
                if not any(b.x0 - 0.5 <= nxt[0] <= b.x1 + 0.5 and b.y0 - 0.5 <= nxt[1] <= b.y1 + 0.5 for b in blocked):
                    frontier.append((nxt[0], nxt[1], _unit(sj, (x, y))))
            if not found and d is not None and hit is None:
                for g in (1.5, 3.0, 4.5, 6.0, MAX_BRIDGE):
                    px, py = x + d[0] * g, y + d[1] * g
                    cand = [j for j in index.near(px, py, 0.8) if j not in seen
                            and abs(abs(_unit(segs[j], (px, py))[0] * d[0] + _unit(segs[j], (px, py))[1] * d[1]) - 1) < 0.02]
                    if cand:
                        j = cand[0]
                        seen.add(j)
                        sj = segs[j]
                        if _length(sj) >= long_len:
                            hit = j
                        else:
                            nxt = max(((sj[0], sj[1]), (sj[2], sj[3])), key=lambda q: math.hypot(q[0] - x, q[1] - y))
                            frontier.append((nxt[0], nxt[1], d))
                        break
        if hit is not None:
            hits.append(hit)
            hops_used = max(hops_used, hops)
    return hits, hops_used


def _collect_labels(index: SegmentIndex, hits: list[int], labels: list[TextBox], join_tol: float,
                    max_segments: int = 12) -> Connection:
    """Labels on the process line reached, searched outward from the point reached.

    For each hit, the nearest labelled segment wins: labels further along the
    run are only used when the nearer segments carry none.
    """
    segs = index.segs
    numbers, texts, run = set(), [], []
    for h in hits:
        level, seen = [h], {h}
        found = False
        while level and len(seen) <= max_segments and not found:
            nxt_level = []
            for k in level:
                s = segs[k]
                run.append(s)
                for lb in labels_alongside(s, labels):
                    m = re.match(r"^(L\d{4}[A-Z]?)", re.sub(r"\s", "", lb.text.upper()))
                    if m:
                        numbers.add(m[1])
                        texts.append(lb.text)
                        found = True
                for ex, ey in ((s[0], s[1]), (s[2], s[3])):
                    for j in index.near(ex, ey, join_tol):
                        if j not in seen and _length(segs[j]) >= 20:
                            seen.add(j)
                            nxt_level.append(j)
            level = nxt_level
    return Connection(sorted(numbers), texts, run, 0)


def trace_connection(index: SegmentIndex, bubble: Bubble, bubbles: list[Bubble], labels: list[TextBox],
                     long_len: float = 40.0, max_hops: int = 40, join_tol: float = 0.8) -> Connection:
    """From a bubble's stem(s) to the process line; does not pass through other bubbles."""
    r = bubble.rect
    cx, cy, rad = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, r.width / 2
    segs = index.segs
    starts = []
    for i in index.near(cx, cy, rad + 1.5):
        s = segs[i]
        ends = ((s[0], s[1]), (s[2], s[3]))
        if _length(s) > 1 and any(abs(math.hypot(x - cx, y - cy) - rad) < 1.2 for x, y in ends):
            out = max(ends, key=lambda q: math.hypot(q[0] - cx, q[1] - cy))
            starts.append((out[0], out[1], i))
    hits, hops = _walk_to_process_lines(index, starts, [b.rect for b in bubbles], long_len, max_hops, join_tol)
    conn = _collect_labels(index, hits, labels, join_tol)
    conn.hops = hops
    return conn


def trace_inline_symbol(index: SegmentIndex, ends: list[tuple[float, float]], blocked: list[pymupdf.Rect],
                        labels: list[TextBox], long_len: float = 40.0, max_hops: int = 400,
                        join_tol: float = 0.8, directions: list[tuple[float, float]] | None = None) -> Connection:
    """From each pipe end of an in-line symbol (valve body, meter) to the process line.

    An in-line symbol sits in one line, so both ends must reach the same line
    number. One labelled end only, or ends that disagree, give no line here;
    the per-end results are kept in Connection.per_end for evidence.
    """
    directions = directions or [None] * len(ends)
    per_end = []
    for (x, y), d in zip(ends, directions):
        hits, _ = _walk_to_process_lines(index, [(x, y, None)], blocked, long_len, max_hops, join_tol, [d])
        per_end.append(_collect_labels(index, hits, labels, join_tol).line_numbers)
    sets = [set(n) for n in per_end]
    agreed = sets[0].intersection(*sets[1:]) if sets else set()
    conn = Connection(sorted(agreed) if all(sets) and len(agreed) >= 1 else [], [], [], 0)
    conn.per_end = per_end
    return conn
