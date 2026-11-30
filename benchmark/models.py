from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class AttemptStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    QUOTA_EXCEEDED = "quota_exceeded"
    SKIPPED = "skipped"


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class BenchmarkRun:
    run_id: str
    name: str
    created_at: str
    protocol_version: str = "1.0"
    notes: str = ""

    def __post_init__(self):
        if not self.run_id.strip():
            raise ValueError("run_id cannot be empty")
        if not self.name.strip():
            raise ValueError("run name cannot be empty")


@dataclass
class ReviewFinding:
    file_path: str
    message: str
    severity: Severity = Severity.UNKNOWN
    line: int | None = None
    confidence: float | None = None
    rule_id: str | None = None

    def __post_init__(self):
        if not self.file_path.strip():
            raise ValueError("file_path cannot be empty")
        if not self.message.strip():
            raise ValueError("finding message cannot be empty")
        if self.line is not None and self.line < 1:
            raise ValueError("line must be a positive integer")
        if self.confidence is not None:
            if not 0.0 <= self.confidence <= 1.0:
                raise ValueError("confidence must be between 0 and 1")


@dataclass
class ReviewAttempt:
    attempt_id: str
    run_id: str
    provider: str
    case_id: str
    base_commit: str
    head_commit: str
    context_label: str
    repeat_number: int = 1
    status: AttemptStatus = AttemptStatus.PENDING
    started_at: str | None = None
    completed_at: str | None = None
    model: str | None = None
    settings: dict[str, Any] = field(default_factory=dict)
    raw_review: dict[str, Any] | None = None
    error_message: str | None = None
    findings: list[ReviewFinding] = field(default_factory=list)

    def __post_init__(self):
        required = {
            "attempt_id": self.attempt_id,
            "run_id": self.run_id,
            "provider": self.provider,
            "case_id": self.case_id,
            "base_commit": self.base_commit,
            "head_commit": self.head_commit,
            "context_label": self.context_label,
        }

        for field_name, value in required.items():
            if not value.strip():
                raise ValueError(f"{field_name} cannot be empty")

        if self.repeat_number < 1:
            raise ValueError("repeat_number must be positive")


@dataclass(frozen=True)
class ReviewInput:
    case_id: str
    title: str
    body: str
    patch: str
    base_commit: str
    head_commit: str
    context_label: str
    evidence: str | None = None


@dataclass
class ReviewerOutput:
    raw_review: dict[str, Any]
    findings: list[ReviewFinding]
    model: str | None = None
