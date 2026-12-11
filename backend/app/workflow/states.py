"""Job state machine (spec Rev 2, section 9).

The main path follows the spec. Transitions into the additional states are a
software proposal for review; they are not engineering rules.
"""
from enum import Enum


class JobState(str, Enum):
    RECEIVED = "RECEIVED"
    SECURITY_CHECK = "SECURITY_CHECK"
    REGISTERED = "REGISTERED"
    EXTRACTION_QUEUED = "EXTRACTION_QUEUED"
    EXTRACTION_RUNNING = "EXTRACTION_RUNNING"
    EXTRACTION_COMPLETE = "EXTRACTION_COMPLETE"
    MAPPING_QUEUED = "MAPPING_QUEUED"
    MAPPING_RUNNING = "MAPPING_RUNNING"
    MAPPING_COMPLETE = "MAPPING_COMPLETE"
    QA_QUEUED = "QA_QUEUED"
    QA_RUNNING = "QA_RUNNING"
    REWORK_QUEUED = "REWORK_QUEUED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    READY_TO_EXPORT = "READY_TO_EXPORT"
    EXPORTING = "EXPORTING"
    COMPLETED = "COMPLETED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


S = JobState
TERMINAL = {S.COMPLETED, S.PARTIALLY_COMPLETED, S.FAILED, S.CANCELLED}

_MAIN = [
    S.RECEIVED, S.SECURITY_CHECK, S.REGISTERED, S.EXTRACTION_QUEUED, S.EXTRACTION_RUNNING,
    S.EXTRACTION_COMPLETE, S.MAPPING_QUEUED, S.MAPPING_RUNNING, S.MAPPING_COMPLETE,
    S.QA_QUEUED, S.QA_RUNNING,
]

ALLOWED: dict[JobState, set[JobState]] = {s: set() for s in JobState}
for a, b in zip(_MAIN, _MAIN[1:]):
    ALLOWED[a].add(b)
ALLOWED[S.QA_RUNNING] |= {S.REWORK_QUEUED, S.AWAITING_APPROVAL}
ALLOWED[S.REWORK_QUEUED] |= {S.EXTRACTION_QUEUED, S.MAPPING_QUEUED}
ALLOWED[S.AWAITING_APPROVAL] |= {S.READY_TO_EXPORT, S.REWORK_QUEUED}
ALLOWED[S.READY_TO_EXPORT] |= {S.EXPORTING}
ALLOWED[S.EXPORTING] |= {S.COMPLETED, S.PARTIALLY_COMPLETED}
ALLOWED[S.BLOCKED] |= {S.REWORK_QUEUED, S.AWAITING_APPROVAL}
for s in JobState:
    if s not in TERMINAL:
        ALLOWED[s] |= {S.BLOCKED, S.FAILED, S.CANCELLED}
    ALLOWED[s].discard(s)


class InvalidTransition(ValueError):
    pass


def check_transition(current: JobState, target: JobState, reason: str | None = None) -> None:
    if target not in ALLOWED[current]:
        raise InvalidTransition(f"{current.value} -> {target.value} is not allowed")
    if target in {S.BLOCKED, S.FAILED, S.CANCELLED} and not reason:
        raise InvalidTransition(f"a reason is required to move to {target.value}")
