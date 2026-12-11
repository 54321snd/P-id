import pytest

from backend.app.workflow.states import InvalidTransition, JobState as S, check_transition


def test_main_path_is_allowed():
    path = [S.RECEIVED, S.SECURITY_CHECK, S.REGISTERED, S.EXTRACTION_QUEUED, S.EXTRACTION_RUNNING,
            S.EXTRACTION_COMPLETE, S.MAPPING_QUEUED, S.MAPPING_RUNNING, S.MAPPING_COMPLETE,
            S.QA_QUEUED, S.QA_RUNNING, S.AWAITING_APPROVAL, S.READY_TO_EXPORT, S.EXPORTING, S.COMPLETED]
    for a, b in zip(path, path[1:]):
        check_transition(a, b)


def test_skipping_qa_is_rejected():
    with pytest.raises(InvalidTransition):
        check_transition(S.MAPPING_COMPLETE, S.READY_TO_EXPORT)


def test_rework_loop():
    check_transition(S.QA_RUNNING, S.REWORK_QUEUED)
    check_transition(S.REWORK_QUEUED, S.EXTRACTION_QUEUED)
    check_transition(S.REWORK_QUEUED, S.MAPPING_QUEUED)


def test_block_requires_reason():
    with pytest.raises(InvalidTransition):
        check_transition(S.EXTRACTION_RUNNING, S.BLOCKED)
    check_transition(S.EXTRACTION_RUNNING, S.BLOCKED, reason="OCR engine unavailable")


def test_terminal_states_are_final():
    for target in S:
        with pytest.raises(InvalidTransition):
            check_transition(S.COMPLETED, target, reason="x")
