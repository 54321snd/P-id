from backend.app.engineering.tag_parser import parse_tag, prefix_consistency


def test_prefixed_tag():
    t = parse_tag("D-TT 403A")
    assert t.valid_syntax and t.prefix == "D-" and t.function_code == "TT"
    assert t.loop_number == "403" and t.suffix == "A"
    assert t.normalized == "D-TT 403A" and t.loop_key == "T-403A"
    assert t.code_status == "TEMPLATE" and not t.findings


def test_unprefixed_and_hyphen_forms_normalise_the_same():
    assert parse_tag("FCV-401").normalized == "FCV 401"
    assert parse_tag("fcv 401").normalized == "FCV 401"


def test_untagged_convention():
    t = parse_tag("UT-VG-01")
    assert t.untagged and t.function_code == "VG" and t.sequence == "01"
    assert t.normalized == "UT-VG-01"


def test_project_extension_code_is_flagged_by_status_not_rejected():
    t = parse_tag("D-PG 411A")
    assert t.valid_syntax and t.code_status == "PROJECT_EXTENSION"


def test_unknown_code_is_a_finding_not_a_correction():
    t = parse_tag("D-QQQ 401")
    assert t.valid_syntax and t.code_status is None
    assert t.function_code == "QQQ"
    assert any("UNKNOWN_FUNCTION_CODE" in f for f in t.findings)


def test_unregistered_prefix_does_not_parse():
    assert not parse_tag("X-TT 401").valid_syntax


def test_garbage_is_invalid():
    t = parse_tag("hello")
    assert not t.valid_syntax and t.normalized is None


def test_prefix_inconsistency_within_loop():
    tags = [parse_tag(x) for x in ["D-LT 401", "LIC 401", "D-PT 401", "D-PI 401"]]
    findings = prefix_consistency(tags)
    assert findings == ["INFO PREFIX_MIXED: loop L-401 has tags with and without the optional project prefix"]


def test_tag_without_optional_prefix_is_valid_and_clean():
    t = parse_tag("LIC 401")
    assert t.valid_syntax and t.prefix is None and not t.findings


def test_index_tag_excludes_project_prefix_but_keeps_as_drawn():
    t = parse_tag("D-TT 403A")
    assert t.index_tag == "TT 403A"
    assert t.normalized == "D-TT 403A" and t.prefix == "D-"


def test_index_tag_unchanged_without_prefix_and_for_untagged():
    assert parse_tag("LIC 401").index_tag == "LIC 401"
    assert parse_tag("UT-VG-01").index_tag == "UT-VG-01"
