from contextlib import contextmanager
import sqlite3
from typing import Any, Iterator

from benchmark.adjudication import (
    AdjudicationStatus,
    FindingAdjudication,
    IssueCoverageStatus,
    ReferenceIssueAdjudication,
)
from benchmark.adjudication_storage import (
    create_finding_adjudication,
    create_issue_adjudication,
)

SUPPORTED_METHODOLOGY_VERSIONS = frozenset({"1.0"})


@contextmanager
def _adjudication_transaction(db: sqlite3.Connection) -> Iterator[None]:
    """Run validation and persistence atomically without partial commits."""
    owns_transaction = not db.in_transaction
    if owns_transaction:
        db.execute("BEGIN IMMEDIATE")
    try:
        yield
    except Exception:
        if owns_transaction and db.in_transaction:
            db.rollback()
        raise
    else:
        if owns_transaction and db.in_transaction:
            db.commit()


def _get_attempt_case_id(
    db: sqlite3.Connection,
    attempt_id: str,
) -> str:
    row = db.execute(
        """
        SELECT case_id
        FROM review_attempts
        WHERE attempt_id = ?
        """,
        (attempt_id,),
    ).fetchone()

    if row is None:
        raise ValueError(f"Unknown benchmark attempt: {attempt_id}")

    return row["case_id"] if isinstance(row, sqlite3.Row) else row[0]


def _get_answer_key_issues(answer_key: dict[str, Any]) -> dict[str, dict]:
    issues = answer_key.get("reference_issues")

    if not isinstance(issues, list):
        raise ValueError("Answer key reference_issues must be a list")

    result = {}

    for issue in issues:
        if not isinstance(issue, dict):
            raise ValueError("Every reference issue must be an object")

        issue_id = issue.get("issue_id")
        if not isinstance(issue_id, str) or not issue_id.strip():
            raise ValueError("Every reference issue needs a valid issue_id")

        if issue_id in result:
            raise ValueError(f"Duplicate reference issue ID: {issue_id}")

        result[issue_id] = issue

    return result


def _validate_versions(
    answer_key_version: str,
    methodology_version: str,
    answer_key: dict[str, Any],
) -> None:
    expected_key_version = answer_key.get("answer_key_version")
    if not isinstance(expected_key_version, str) or not expected_key_version.strip():
        raise ValueError("Answer key must define a valid answer_key_version")

    if answer_key_version != expected_key_version:
        raise ValueError(
            f"Adjudication answer_key_version {answer_key_version!r} does not match "
            f"answer key version {expected_key_version!r}"
        )

    if methodology_version not in SUPPORTED_METHODOLOGY_VERSIONS:
        raise ValueError(
            f"Unsupported methodology_version {methodology_version!r}. "
            f"Supported: {', '.join(sorted(SUPPORTED_METHODOLOGY_VERSIONS))}"
        )


def _validate_attempt_case(
    db: sqlite3.Connection,
    attempt_id: str,
    answer_key: dict[str, Any],
) -> None:
    attempt_case_id = _get_attempt_case_id(db, attempt_id)
    answer_case_id = answer_key.get("case_id")

    if attempt_case_id != answer_case_id:
        raise ValueError(
            f"Answer key case {answer_case_id!r} does not match "
            f"attempt case {attempt_case_id!r}"
        )


def _validate_finding_belongs_to_attempt(
    db: sqlite3.Connection,
    attempt_id: str,
    finding_id: str,
) -> None:
    row = db.execute(
        """
        SELECT finding_id
        FROM review_findings
        WHERE attempt_id = ? AND finding_id = ?
        """,
        (attempt_id, finding_id),
    ).fetchone()

    if row is None:
        raise ValueError(
            f"Finding {finding_id!r} does not belong to attempt {attempt_id!r}"
        )


def validate_finding_adjudication(
    db: sqlite3.Connection,
    adjudication: FindingAdjudication,
    answer_key: dict[str, Any],
) -> None:
    """Validate finding identity, versions, case, issue, and duplicate references."""
    _validate_versions(
        adjudication.answer_key_version,
        adjudication.methodology_version,
        answer_key,
    )
    _validate_attempt_case(db, adjudication.attempt_id, answer_key)

    _validate_finding_belongs_to_attempt(
        db,
        adjudication.attempt_id,
        adjudication.finding_id,
    )

    issues = _get_answer_key_issues(answer_key)

    if adjudication.issue_id is not None:
        if adjudication.issue_id not in issues:
            raise ValueError(f"Unknown reference issue: {adjudication.issue_id}")

    if adjudication.status == AdjudicationStatus.DUPLICATE:
        original_id = adjudication.duplicate_of_finding_id

        if original_id == adjudication.finding_id:
            raise ValueError("A finding cannot be a duplicate of itself")

        _validate_finding_belongs_to_attempt(
            db,
            adjudication.attempt_id,
            original_id,
        )

        original = db.execute(
            """
            SELECT issue_id, status, duplicate_of_finding_id
            FROM finding_adjudications
            WHERE attempt_id = ?
              AND finding_id = ?
              AND answer_key_version = ?
              AND methodology_version = ?
            """,
            (
                adjudication.attempt_id,
                original_id,
                adjudication.answer_key_version,
                adjudication.methodology_version,
            ),
        ).fetchone()

        if original is None:
            raise ValueError("The original finding must be adjudicated first")

        original_status = original["status"]

        if original_status not in (
            AdjudicationStatus.TRUE_POSITIVE.value,
            AdjudicationStatus.PARTIAL_MATCH.value,
        ) or original["duplicate_of_finding_id"] is not None:
            raise ValueError(
                "A duplicate must refer to a non-duplicate finding credited against an issue"
            )

        if original["issue_id"] != adjudication.issue_id:
            raise ValueError(
                "A duplicate must reference the same reference issue "
                "as the original finding"
            )


def adjudicate_finding(
    db: sqlite3.Connection,
    adjudication: FindingAdjudication,
    answer_key: dict[str, Any],
) -> None:
    """Validate and persist a finding-level adjudication atomically."""
    with _adjudication_transaction(db):
        validate_finding_adjudication(db, adjudication, answer_key)
        create_finding_adjudication(db, adjudication, commit=False)


def validate_issue_adjudication(
    db: sqlite3.Connection,
    adjudication: ReferenceIssueAdjudication,
    answer_key: dict[str, Any],
) -> None:
    """Validate reference issue coverage against completed finding decisions."""
    _validate_versions(
        adjudication.answer_key_version,
        adjudication.methodology_version,
        answer_key,
    )
    _validate_attempt_case(db, adjudication.attempt_id, answer_key)

    issues = _get_answer_key_issues(answer_key)

    if adjudication.issue_id not in issues:
        raise ValueError(f"Unknown reference issue: {adjudication.issue_id}")

    # Coverage should only be decided after every stored finding
    # has a finding-level decision for this evaluation version.
    finding_rows = db.execute(
        """
        SELECT finding_id
        FROM review_findings
        WHERE attempt_id = ?
        """,
        (adjudication.attempt_id,),
    ).fetchall()

    adjudicated_rows = db.execute(
        """
        SELECT finding_id
        FROM finding_adjudications
        WHERE attempt_id = ?
          AND answer_key_version = ?
          AND methodology_version = ?
        """,
        (
            adjudication.attempt_id,
            adjudication.answer_key_version,
            adjudication.methodology_version,
        ),
    ).fetchall()

    expected_finding_ids = {
        row["finding_id"] if isinstance(row, sqlite3.Row) else row[0]
        for row in finding_rows
    }
    adjudicated_finding_ids = {
        row["finding_id"] if isinstance(row, sqlite3.Row) else row[0]
        for row in adjudicated_rows
    }

    missing_decisions = expected_finding_ids - adjudicated_finding_ids

    if missing_decisions:
        raise ValueError(
            "Every finding must be adjudicated before issue coverage: "
            + ", ".join(sorted(missing_decisions))
        )

    decisions = db.execute(
        """
        SELECT status
        FROM finding_adjudications
        WHERE attempt_id = ?
          AND issue_id = ?
          AND answer_key_version = ?
          AND methodology_version = ?
        """,
        (
            adjudication.attempt_id,
            adjudication.issue_id,
            adjudication.answer_key_version,
            adjudication.methodology_version,
        ),
    ).fetchall()

    statuses = {
        row["status"] if isinstance(row, sqlite3.Row) else row[0] for row in decisions
    }

    has_true_positive = AdjudicationStatus.TRUE_POSITIVE.value in statuses
    has_partial_match = AdjudicationStatus.PARTIAL_MATCH.value in statuses

    if adjudication.status == IssueCoverageStatus.DETECTED:
        if not has_true_positive:
            raise ValueError("DETECTED requires at least one TRUE_POSITIVE finding")

    elif adjudication.status == IssueCoverageStatus.PARTIALLY_DETECTED:
        if has_true_positive or not has_partial_match:
            raise ValueError(
                "PARTIALLY_DETECTED requires a PARTIAL_MATCH "
                "and no TRUE_POSITIVE finding"
            )

    elif adjudication.status == IssueCoverageStatus.MISSED:
        if has_true_positive or has_partial_match:
            raise ValueError(
                "MISSED cannot be used when a finding has been "
                "credited against this issue"
            )


def adjudicate_issue(
    db: sqlite3.Connection,
    adjudication: ReferenceIssueAdjudication,
    answer_key: dict[str, Any],
) -> None:
    """Validate and persist reference issue coverage atomically."""
    with _adjudication_transaction(db):
        validate_issue_adjudication(db, adjudication, answer_key)
        create_issue_adjudication(db, adjudication, commit=False)
