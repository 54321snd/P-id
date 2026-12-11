from backend.app.contracts.models import FieldDisposition as D
from backend.app.engineering.field_rules import area_unit
from backend.app.engineering.tag_parser import parse_tag
from backend.app.reference.registry import mapping_register, sheet_area


def _a(tag, sheet=None):
    r = area_unit(parse_tag(tag), sheet)
    return r.value, r.disposition, r.rule_ids


def test_prefix_only_when_sheet_unknown():
    assert _a("D-TT 403A") == ("Distillation", D.POPULATED, ["AREA-01"])


def test_sheet_fills_unprefixed_tag():
    assert _a("LIC 401", "JOB-PID-401") == ("Distillation", D.POPULATED, ["AREA-02"])


def test_prefix_and_sheet_agree():
    assert _a("D-LT 401", "PID-401") == ("Distillation", D.POPULATED, ["AREA-02", "AREA-01"])


def test_evaporation_sheet_wins_over_d_prefix_with_note():
    r = area_unit(parse_tag("D-FIC 701"), "JOB-PID-701")
    assert (r.value, r.disposition, r.rule_ids) == ("Integrated Evaporation", D.POPULATED, ["AREA-02"])
    assert r.notes and r.notes[0].startswith("INFO AREA_PREFIX_DIFFERS")
    assert _a("FI 711", "JOB-PID-701")[0] == "Integrated Evaporation"


def test_unassigned_sheet_without_prefix_is_unknown():
    assert _a("PT 604", "JOB-PID-602") == (None, D.UNKNOWN, [])


def test_sheet_assignments():
    assert all(sheet_area(f"J-PID-{n}") == "Distillation" for n in range(400, 408))
    assert sheet_area("J-PID-701") == "Integrated Evaporation"
    assert sheet_area("J-PID-408") is None and sheet_area("J-PID-601") is None


def test_register_records_area_rules_only_for_f003():
    fields = mapping_register()["fields"]
    assert fields[2]["rule_ids"] == ["AREA-01", "AREA-02"]
    approved = {f["header"] for f in fields if f.get("rule_ids")}
    assert approved == {"Tag No", "Area/Unit", "Loop No", "ISA Function", "Instrument Type", "P&ID No", "P&ID Rev",
                        "Line/Equipment No", "Line Size", "Piping Class", "Fluid", "Tag Status"}
