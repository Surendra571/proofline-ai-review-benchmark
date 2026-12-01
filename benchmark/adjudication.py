from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class AdjudicationStatus(str, Enum):
    TRUE_POSITIVE = "TRUE_POSITIVE"
    PARTIAL_MATCH = "PARTIAL_MATCH"
    FALSE_POSITIVE = "FALSE_POSITIVE"
    DUPLICATE = "DUPLICATE"
    UNRESOLVED = "UNRESOLVED"


class IssueCoverageStatus(str, Enum):
    DETECTED = "DETECTED"
    PARTIALLY_DETECTED = "PARTIALLY_DETECTED"
    MISSED = "MISSED"
    UNRESOLVED = "UNRESOLVED"


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def _validate_timestamp(value: str) -> None:
    _require_text("adjudicated_at", value)

    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("adjudicated_at must be a valid ISO 8601 timestamp") from exc

    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("adjudicated_at must include a timezone")


@dataclass(frozen=True)
class FindingAdjudication:
    """Human evaluation of one original reviewer finding."""

    adjudication_id: str
    attempt_id: str
    finding_id: str
    issue_id: str | None
    status: AdjudicationStatus
    rationale: str
    adjudicator: str
    adjudicated_at: str
    answer_key_version: str
    methodology_version: str
    duplicate_of_finding_id: str | None = None

    def __post_init__(self) -> None:
        required_fields = (
            "adjudication_id",
            "attempt_id",
            "finding_id",
            "rationale",
            "adjudicator",
            "answer_key_version",
            "methodology_version",
        )

        for field_name in required_fields:
            _require_text(field_name, getattr(self, field_name))

        _validate_timestamp(self.adjudicated_at)

        if not isinstance(self.status, AdjudicationStatus):
            raise ValueError("status must be an AdjudicationStatus")

        if self.issue_id is not None:
            _require_text("issue_id", self.issue_id)

        if self.duplicate_of_finding_id is not None:
            _require_text(
                "duplicate_of_finding_id",
                self.duplicate_of_finding_id,
            )

        if (
            self.status
            in (
                AdjudicationStatus.TRUE_POSITIVE,
                AdjudicationStatus.PARTIAL_MATCH,
            )
            and self.issue_id is None
        ):
            raise ValueError(f"{self.status.value} requires a reference issue_id")

        if self.status == AdjudicationStatus.FALSE_POSITIVE:
            if self.issue_id is not None:
                raise ValueError("FALSE_POSITIVE must not reference a valid issue_id")

        if self.status == AdjudicationStatus.DUPLICATE:
            if self.issue_id is None:
                raise ValueError("DUPLICATE requires a reference issue_id")

            if self.duplicate_of_finding_id is None:
                raise ValueError("DUPLICATE requires duplicate_of_finding_id")

            if self.duplicate_of_finding_id == self.finding_id:
                raise ValueError("A finding cannot be a duplicate of itself")

        elif self.duplicate_of_finding_id is not None:
            raise ValueError("duplicate_of_finding_id is only valid for DUPLICATE")


@dataclass(frozen=True)
class ReferenceIssueAdjudication:
    """Coverage decision for one expected issue in the answer key."""

    adjudication_id: str
    attempt_id: str
    issue_id: str
    status: IssueCoverageStatus
    rationale: str
    adjudicator: str
    adjudicated_at: str
    answer_key_version: str
    methodology_version: str

    def __post_init__(self) -> None:
        required_fields = (
            "adjudication_id",
            "attempt_id",
            "issue_id",
            "rationale",
            "adjudicator",
            "answer_key_version",
            "methodology_version",
        )

        for field_name in required_fields:
            _require_text(field_name, getattr(self, field_name))

        _validate_timestamp(self.adjudicated_at)

        if not isinstance(self.status, IssueCoverageStatus):
            raise ValueError("status must be an IssueCoverageStatus")
