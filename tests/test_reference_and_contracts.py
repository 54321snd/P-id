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
