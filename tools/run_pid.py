"""Thin end-to-end run on one P&ID: extract -> map -> check -> DRAFT export.

Usage: python -m tools.run_pid DRAWING.pdf OUT.xlsx

This is a sequential script standing in for Agent 1. Keep inputs and outputs
in data/ (git-ignored).
"""
import argparse
import hashlib
import sys

import pymupdf

from backend.app.agents.pid_intelligence.bubbles import DETECTOR_VERSION, extract_bubbles, find_bubbles
from backend.app.agents.pid_intelligence.ocr_engines import RapidOcrEngine, TesseractEngine
from backend.app.agents.pid_intelligence.sheet_text import read_line_labels, read_title_block
from backend.app.agents.pid_intelligence.topology import TOPOLOGY_VERSION, SegmentIndex, trace_connection
from backend.app.engineering.line_label import decode_line_label
from backend.app.engineering.mapper import Candidate, SheetFacts, map_candidate
from backend.app.export.excel import export_index
from backend.app.quality.checks import run_checks


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("out")
    a = ap.parse_args()
    log = lambda m: print(m, file=sys.stderr)

    rapid = RapidOcrEngine()._ocr
    tess = TesseractEngine()
    sha = hashlib.sha256(open(a.pdf, "rb").read()).hexdigest()
    doc = pymupdf.open(a.pdf)
    if len(doc) != 1:
        log("only single-sheet PDFs are handled in this slice")
        return 2
    page = doc[0]

    log("reading title block")
    tb = read_title_block(page, rapid, tess)
    sheet = SheetFacts(tb.drawing_no.value, tb.drawing_no.status, tb.revision.value, tb.revision.status,
                       tb.drawing_no.evidence + tb.revision.evidence)
    log("reading line labels")
    labels = read_line_labels(page, rapid)
    decoded: dict[str, list] = {}
    for lb in labels:
        d = decode_line_label(lb.text)
        if d.line_no:
            decoded.setdefault(d.line_no, []).append(d)
    log("reading bubbles")
    readings = extract_bubbles(a.pdf)
    bubbles = find_bubbles(page)
    index = SegmentIndex(page)

    candidates, unreadable = [], []
    for i, r in enumerate(readings, 1):
        bid = f"B{i:02d}"
        if not r.tag:
            unreadable.append({"bubble_id": bid, "bbox": tuple(round(v, 1) for v in r.bubble.bbox), "findings": r.findings})
            continue
        conn = trace_connection(index, r.bubble, bubbles, labels)
        candidates.append(Candidate(bid, r.tag, r.confidence, r.bubble.bbox, conn.line_numbers,
                                    {n: decoded.get(n, []) for n in conn.line_numbers}))
    records = [map_candidate(c, sheet) for c in candidates]
    issues = run_checks(records, unreadable)
    digest = export_index(a.out, records, issues, {
        "source_file_sha256": sha, "drawing_no": sheet.drawing_no, "revision": sheet.revision,
        "detector": DETECTOR_VERSION, "topology": TOPOLOGY_VERSION,
        "line_labels_read": len(labels), "bubbles": len(readings), "unreadable_bubbles": len(unreadable)})
    log(f"title: {sheet.drawing_no} rev {sheet.revision} ({tb.revision.status})")
    log(f"records: {len(records)}  unreadable bubbles: {len(unreadable)}  issues: {len(issues)}")
    log(f"export sha256: {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
