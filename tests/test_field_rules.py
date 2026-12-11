from backend.app.contracts.models import FieldDisposition
from backend.app.engineering.field_rules import area_unit
from backend.app.engineering.tag_parser import parse_tag
from backend.app.reference.registry import mapping_register


def test_d_prefix_maps_to_distillation():
    tag = parse_tag("D-TT 403A")
    assert area_unit(tag) == ("Distillation", FieldDisposition.POPULATED, "AREA-01")
    assert tag.index_tag == "TT 403A"


def test_no_prefix_is_unknown_not_inferred():
    assert area_unit(parse_tag("LIC 401")) == (None, FieldDisposition.UNKNOWN, "AREA-01")
    assert area_unit(parse_tag("UT-VG-01"))[1] is FieldDisposition.UNKNOWN


def test_register_records_area_rule_only_for_f003():
    fields = mapping_register()["fields"]
    f3 = fields[2]
    assert f3["header"] == "Area/Unit" and f3["rule_ids"] == ["AREA-01"]
    assert all(f.get("rule_ids") is None for f in fields if f["field_id"] != "F003")
