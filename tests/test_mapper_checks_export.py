import openpyxl

from backend.app.contracts.models import FieldDisposition as D
from backend.app.engineering.line_label import decode_line_label
from backend.app.engineering.mapper import Candidate, SheetFacts, map_candidate
from backend.app.export.excel import DRAFT_MARK, export_index
from backend.app.quality.checks import run_checks
from backend.app.reference.registry import column_headers

SHEET = SheetFacts("JOB-PID-401", "READ", "3", "READ", ["title block"])


def cand(bid, tag, conf=1.0, lines=(), labels=None):
    return Candidate(bid, tag, conf, (0, 0, 16, 16), list(lines), labels or {})


def test_mapping_fills_only_approved_columns():
    lab = {"L4003": [decode_line_label("L4003/125/SS4/FWL")]}
    r = map_candidate(cand("B01", "D-TE 401", lines=["L4003"], labels=lab), SHEET)
    f = r.fields
    assert (f["Tag No"].value, f["Area/Unit"].value, f["Loop No"].value, f["ISA Function"].value) == ("TE 401", "Distillation", "T-401", "TE")
    assert f["Instrument Type"].value == "Temperature element"
    assert (f["P&ID No"].value, f["P&ID Rev"].value, f["Tag Status"].value) == ("JOB-PID-401", "3", "New")
    assert (f["Line/Equipment No"].value, f["Line Size"].value, f["Piping Class"].value, f["Fluid"].value) == \
        ("L4003", "125", "SS4", "Fermented wash liquid")
    for h in ("SIL", "Gas Group", "Fail Position", "Op Press Max", "Signal Type"):
        assert f[h].disposition is D.UNKNOWN and f[h].value is None


def test_low_confidence_and_multi_line_become_conflicts():
    r = map_candidate(cand("B02", "D-TE 404", conf=0.5, lines=["L4003", "L4705"]), SHEET)
    assert r.fields["Tag No"].disposition is D.CONFLICT
    assert r.fields["Line/Equipment No"].disposition is D.CONFLICT and r.fields["Line Size"].disposition is D.UNKNOWN


def test_checks_find_duplicates_and_group_conflicts():
    recs = [map_candidate(cand("B01", "D-TI 403A"), SHEET), map_candidate(cand("B02", "D-TI 403A"), SHEET),
            map_candidate(cand("B03", "D-TE 404", conf=0.4), SHEET)]
    issues = run_checks(recs, [{"bubble_id": "B04", "bbox": (1, 2, 3, 4), "findings": ["loop line unreadable"]}])
    rules = [i.rule_id for i in issues]
    assert rules.count("QA-DUP-01") == 1 and rules.count("QA-CONFLICT-01") == 1 and rules.count("QA-READ-01") == 1


def test_export_layout(tmp_path):
    recs = [map_candidate(cand("B01", "D-TT 403A"), SHEET)]
    path = tmp_path / "x.xlsx"
    digest = export_index(str(path), recs, run_checks(recs, []), {"source_file_sha256": "abc"})
    wb = openpyxl.load_workbook(path)
    ws = wb["Instrument Index"]
    assert [c.value for c in ws[1]] == column_headers() and ws.max_column == 86
    assert ws.cell(2, 2).value == "TT 403A"
    assert DRAFT_MARK in ws.oddHeader.center.text
    assert set(wb.sheetnames) >= {"Dispositions", "Lineage", "QA Issues", "Manifest"}
    assert len(digest) == 64
