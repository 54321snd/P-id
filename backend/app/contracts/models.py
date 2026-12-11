"""Shared message contracts (spec Rev 2, sections 7, 11, 14 and appendices A-C)."""
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.0"


def _now() -> datetime:
    return datetime.now(timezone.utc)


class FieldDisposition(str, Enum):
    POPULATED = "POPULATED"
    UNKNOWN = "UNKNOWN"
    CONFLICT = "CONFLICT"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    BLANK_BY_RULE = "BLANK_BY_RULE"
    BLOCKED = "BLOCKED"


class TaskType(str, Enum):
    EXTRACT = "EXTRACT"
    MAP = "MAP"
    VALIDATE = "VALIDATE"
    EXPORT = "EXPORT"


class TaskStatus(str, Enum):
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    PARTIAL = "PARTIAL"


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    MAJOR = "MAJOR"
    MINOR = "MINOR"
    INFO = "INFO"


class IssueCategory(str, Enum):
    SOURCE = "SOURCE"
    EXTRACTION = "EXTRACTION"
    MAPPING = "MAPPING"
    ENGINEERING = "ENGINEERING"
    DATABASE = "DATABASE"
    SECURITY = "SECURITY"
    EXPORT = "EXPORT"


class RecommendedAction(str, Enum):
    REEXTRACT = "REEXTRACT"
    REMAP = "REMAP"
    REVIEW = "REVIEW"
    CONFIGURE = "CONFIGURE"
    NONE = "NONE"


class IssueStatus(str, Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    WAIVED = "WAIVED"


class QADisposition(str, Enum):
    PASS = "PASS"
    PASS_WITH_NONBLOCKING_ISSUES = "PASS_WITH_NONBLOCKING_ISSUES"
    REWORK = "REWORK"
    BLOCKED = "BLOCKED"
    FAIL = "FAIL"


class TaskEnvelope(BaseModel):
    schema_version: str = SCHEMA_VERSION
    message_id: UUID = Field(default_factory=uuid4)
    correlation_id: UUID
    causation_id: UUID | None = None
    job_id: UUID
    task_id: UUID = Field(default_factory=uuid4)
    source_revision_id: UUID
    requested_by: str
    issued_at_utc: datetime = Field(default_factory=_now)
    idempotency_key: str = Field(min_length=1)
    task_type: TaskType
    payload_ref: str
    configuration_versions: dict[str, str]
    timeout_seconds: int = Field(gt=0, default=900)


class ResponseEnvelope(BaseModel):
    schema_version: str = SCHEMA_VERSION
    message_id: UUID = Field(default_factory=uuid4)
    correlation_id: UUID
    task_id: UUID
    status: TaskStatus
    started_at_utc: datetime
    completed_at_utc: datetime
    output_ref: str | None = None
    metrics: dict[str, float] = {}
    warnings: list[str] = []
    errors: list[str] = []
    retryable: bool = False
    checksum: str | None = None


class Issue(BaseModel):
    issue_id: UUID = Field(default_factory=uuid4)
    job_id: UUID | None = None
    severity: Severity
    category: IssueCategory
    entity_id: str | None = None
    field_id: str | None = None
    rule_id: str
    description: str
    evidence_refs: list[str] = []
    recommended_action: RecommendedAction = RecommendedAction.REVIEW
    owner_role: str | None = None
    status: IssueStatus = IssueStatus.OPEN
    resolution_evidence: str | None = None


class AuditEvent(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    job_id: UUID | None = None
    correlation_id: UUID
    event_time_utc: datetime = Field(default_factory=_now)
    actor_type: str
    actor_id: str
    action: str
    entity_type: str
    entity_id: str
    before_hash: str | None = None
    after_hash: str | None = None
    reason: str | None = None
    configuration_versions: dict[str, Any] = {}
