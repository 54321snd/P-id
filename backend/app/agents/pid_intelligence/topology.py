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
            if min(seg[0], seg[2]) - 5 <= cx <= max(seg[0], seg[2]) + 5 and 0 <= min(seg[1], seg[3]) - lb.y1 <= gap:
                out.append(lb)
        elif min(seg[1], seg[3]) - 5 <= cy <= max(seg[1], seg[3]) + 5 and 0 <= min(seg[0], seg[2]) - lb.x1 <= gap:
            out.append(lb)
    return out


def trace_connection(index: SegmentIndex, bubble: Bubble, bubbles: list[Bubble], labels: list[TextBox],
                     long_len: float = 40.0, max_hops: int = 40, join_tol: float = 0.8) -> Connection:
    r = bubble.rect
    cx, cy, rad = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, r.width / 2
    segs = index.segs
    starts = [i for i in index.near(cx, cy, rad + 1.5)
              if _length(segs[i]) > 1 and any(abs(math.hypot(x - cx, y - cy) - rad) < 1.2
                                              for x, y in ((segs[i][0], segs[i][1]), (segs[i][2], segs[i][3])))]
    hits, hops_used = [], 0
    for st in starts:
        s = segs[st]
        out = max(((s[0], s[1]), (s[2], s[3])), key=lambda q: math.hypot(q[0] - cx, q[1] - cy))
        seen, frontier, hops, hit = {st}, [out], 0, None
        while frontier and hops < max_hops and hit is None:
            x, y = frontier.pop(0)
            hops += 1
            for j in index.near(x, y, join_tol):
                if j in seen:
                    continue
                seen.add(j)
                sj = segs[j]
                if _length(sj) >= long_len:
                    hit = j
                    break
                nxt = max(((sj[0], sj[1]), (sj[2], sj[3])), key=lambda q: math.hypot(q[0] - x, q[1] - y))
                if not _inside_any(*nxt, bubbles):
                    frontier.append(nxt)
        if hit is not None:
            hits.append(hit)
            hops_used = max(hops_used, hops)
    numbers, texts, run = set(), [], []
    for h in hits:
        queue, seen = [h], {h}
        while queue and len(seen) < 12:
            k = queue.pop()
            s = segs[k]
            run.append(s)
            for lb in labels_alongside(s, labels):
                m = re.match(r"^(L\d{4}[A-Z]?)", re.sub(r"\s", "", lb.text.upper()))
                if m:
                    numbers.add(m[1])
                    texts.append(lb.text)
            for ex, ey in ((s[0], s[1]), (s[2], s[3])):
                for j in index.near(ex, ey, join_tol):
                    if j not in seen and _length(segs[j]) >= 20:
                        seen.add(j)
                        queue.append(j)
    return Connection(sorted(numbers), texts, run, hops_used)
