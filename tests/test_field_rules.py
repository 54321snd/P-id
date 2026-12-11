from unittest.mock import patch

from backend.app.contracts.models import FieldDisposition as D
from backend.app.engineering.field_rules import area_unit
from backend.app.engineering.tag_parser import parse_tag
from backend.app.reference.registry import mapping_register, sheet_area


def test_prefix_only():
    assert area_unit(parse_tag("D-TT 403A")) == ("Distillation", D.POPULATED, ["AREA-01"])


def test_sheet_fills_unprefixed_tag():
    assert area_unit(parse_tag("LIC 401"), "JOB-PID-401") == ("Distillation", D.POPULATED, ["AREA-02"])


def test_prefix_and_sheet_agree():
    assert area_unit(parse_tag("D-LT 401"), "PID-401") == ("Distillation", D.POPULATED, ["AREA-01", "AREA-02"])


def test_unassigned_sheet_without_prefix_is_unknown():
    assert area_unit(parse_tag("PT 604"), "JOB-PID-602") == (None, D.UNKNOWN, [])
    assert area_unit(parse_tag("LIC 401")) == (None, D.UNKNOWN, [])


def test_conflict_is_reported_not_resolved():
    with patch("backend.app.engineering.field_rules.sheet_area", return_value="Fermentation"):
        assert area_unit(parse_tag("D-TT 403"), "X") == (None, D.CONFLICT, ["AREA-01", "AREA-02"])


def test_sheet_range_is_exactly_400_to_407():
    assert all(sheet_area(f"J-PID-{n}") == "Distillation" for n in range(400, 408))
    assert sheet_area("J-PID-408") is None and sheet_area("J-PID-4010") is None


def test_register_records_area_rules_only_for_f003():
    fields = mapping_register()["fields"]
    assert fields[2]["rule_ids"] == ["AREA-01", "AREA-02"]
    assert all(f.get("rule_ids") is None for f in fields if f["field_id"] != "F003")
