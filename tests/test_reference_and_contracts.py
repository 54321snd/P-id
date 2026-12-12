from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.app.contracts.models import Issue, IssueCategory, Severity, TaskEnvelope, TaskType
from backend.app.reference.registry import column_headers, function_codes, mapping_register


def test_register_has_86_ordered_unique_fields():
    reg = mapping_register()
    assert len(reg["fields"]) == 86
    assert [f["order"] for f in reg["fields"]] == list(range(1, 87))
    assert len({f["field_id"] for f in reg["fields"]}) == 86
    assert column_headers()[:3] == ["Sr No", "Tag No", "Area/Unit"]
    assert column_headers()[-1] == "Rev Date"


def test_register_invents_no_mapping_attributes():
    for f in mapping_register()["fields"]:
        if f["status"].startswith(("APPROVED", "PARTIAL")):  # user-approved columns
            continue
        for attr in ("data_type", "mandatory", "source_types", "precedence", "allowed_values_ref"):
            assert f[attr] == "TBD", (f["header"], attr)
    assert mapping_register()["template"]["approved"] is False


def test_project_prefix_and_untagged_convention():
    p = function_codes()["project_prefixes"]
    assert p["prefixes"] == ["D-"] and p["untagged_prefix"] == "UT-"


def test_task_envelope_requires_idempotency_key():
    base = dict(correlation_id=uuid4(), job_id=uuid4(), source_revision_id=uuid4(), requested_by="agent-1",
                task_type=TaskType.EXTRACT, payload_ref="artifact://x", configuration_versions={"rules": "0.1"})
    assert TaskEnvelope(idempotency_key="k1", **base).schema_version == "1.0"
    with pytest.raises(ValidationError):
        TaskEnvelope(idempotency_key="", **base)


def test_issue_defaults():
    i = Issue(severity=Severity.MAJOR, category=IssueCategory.EXTRACTION, rule_id="R-1", description="x")
    assert i.status.value == "OPEN" and i.recommended_action.value == "REVIEW"


def test_d_prefix_is_project_specific_not_isa():
    from backend.app.reference.registry import code_status, prefix_meaning

    assert prefix_meaning("D-") == "Distillation section code (user/project-specific)"
    assert code_status("D") is None  # the prefix is never treated as a function code


def test_proposed_rules_cover_the_61_open_columns_and_change_nothing():
    import json
    from pathlib import Path
    ref = Path("backend/app/reference")
    reg = {f["field_id"]: f for f in json.loads((ref / "mapping_register_86.json").read_text())["fields"]}
    doc = json.loads((ref / "proposed_rules_61.json").read_text())
    ids = [r["field_id"] for r in doc["rules"]]
    assert len(ids) == 61 == len(set(ids))
    for r in doc["rules"]:
        assert r["status"].startswith("PROPOSED")
        assert r["method"] in doc["methods"]
        assert reg[r["field_id"]]["status"] == "TBD"  # proposals never mark the register approved


def test_proposed_pid_rules_cover_the_13_other_open_columns():
    import json
    from pathlib import Path
    ref = Path("backend/app/reference")
    reg = {f["field_id"]: f for f in json.loads((ref / "mapping_register_86.json").read_text())["fields"]}
    a = {r["field_id"] for r in json.loads((ref / "proposed_rules_61.json").read_text())["rules"]}
    b = [r["field_id"] for r in json.loads((ref / "proposed_rules_pid_13.json").read_text())["rules"]]
    assert len(b) == 13 == len(set(b)) and not a & set(b)
    assert a | set(b) == {k for k, f in reg.items() if f["status"] == "TBD"}  # all 74 open columns covered
