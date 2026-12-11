"""Read instrument bubbles from a P&ID and compare with a reference index.

Usage:
    python -m tools.score_bubbles DRAWING.pdf INDEX.xlsx PID_NO [--out result.json]

The reference must be labelled honestly: if it has not been reviewed by an
engineer, the score is AGREEMENT WITH AN UNVERIFIED DRAFT, not accuracy.
Keep drawings and client indexes in data/ (git-ignored).
"""
import argparse
import json
import sys
from dataclasses import asdict

import openpyxl

from backend.app.agents.pid_intelligence.bubbles import DETECTOR_VERSION, extract_bubbles
from backend.app.engineering.tag_parser import parse_tag


def load_reference(path: str, pid_no: str, header_row: int = 5) -> list[str]:
    ws = openpyxl.load_workbook(path, data_only=True, read_only=True)["Instrument Index"]
    rows = ws.iter_rows(min_row=header_row, values_only=True)
    hdr = list(next(rows))
    ti, pi = hdr.index("Tag"), hdr.index("P&ID No")
    return [str(r[ti]).strip() for r in rows if r[ti] and str(r[pi]).strip() == pid_no]


def key(tag: str) -> str | None:
    t = parse_tag(tag)
    return t.normalized if t.valid_syntax else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("reference")
    ap.add_argument("pid_no")
    ap.add_argument("--out")
    ap.add_argument("--reference-status", default="UNVERIFIED DRAFT")
    ap.add_argument("--review-below", type=float, default=0.6,
                    help="readings with confidence below this go to review (DRAFT threshold, OD-07)")
    a = ap.parse_args()

    readings = extract_bubbles(a.pdf, progress=lambda i, n: print(f"\r{i}/{n}", end="", file=sys.stderr))
    print(file=sys.stderr)
    ref = load_reference(a.reference, a.pid_no)
    ref_keys = {key(t): t for t in ref if key(t)}
    found = [r for r in readings if r.tag]
    found_keys = [key(r.tag) for r in found]

    matched = sorted({k for k in found_keys if k in ref_keys})
    extra = sorted({k for k in found_keys if k not in ref_keys})
    dup_reads = sorted({k for k in found_keys if found_keys.count(k) > 1})
    ref_missing = sorted(set(ref_keys) - set(found_keys))

    print(f"Detector {DETECTOR_VERSION} | reference status: {a.reference_status}")
    print(f"Bubbles detected: {len(readings)} | tags assembled: {len(found)} | unreadable: {len(readings) - len(found)}")
    print(f"Reference rows for {a.pid_no}: {len(ref)}")
    print(f"Agreeing tags: {len(matched)}")
    hi = [r for r in found if r.confidence >= a.review_below]
    lo = [r for r in found if r.confidence < a.review_below]
    hi_ok = sum(1 for r in hi if key(r.tag) in ref_keys)
    lo_ok = sum(1 for r in lo if key(r.tag) in ref_keys)
    print(f"Confidence >= {a.review_below}: {len(hi)} reads, {hi_ok} agree with reference")
    print(f"Confidence <  {a.review_below} (sent to review): {len(lo)} reads, {lo_ok} agree with reference")
    for r in found:
        if key(r.tag) not in ref_keys or r.confidence < a.review_below:
            print(f"  {r.tag:14} conf={r.confidence:.2f} {'agrees' if key(r.tag) in ref_keys else 'NOT IN REFERENCE'}")
    print(f"Read but not in reference ({len(extra)}): {extra}")
    print(f"Same tag read from more than one bubble: {dup_reads}")
    print(f"In reference, not read from a bubble ({len(ref_missing)}): {ref_missing}")
    print("Unreadable bubbles:")
    for r in readings:
        if not r.tag:
            print(f"  page {r.bubble.page} bbox {tuple(round(v) for v in r.bubble.bbox)}: "
                  f"{r.findings} raw={[(x['function_raw'], x['loop_raw']) for x in r.raw_readings]}")
    if a.out:
        json.dump({"detector": DETECTOR_VERSION, "reference_status": a.reference_status,
                   "readings": [asdict(r) for r in readings]}, open(a.out, "w"), indent=1, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
