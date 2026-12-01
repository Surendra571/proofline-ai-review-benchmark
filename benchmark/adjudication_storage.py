import sqlite3

from benchmark.adjudication import (
    AdjudicationStatus,
    FindingAdjudication,
    IssueCoverageStatus,
    ReferenceIssueAdjudication,
)


SCHEMA = """
CREATE TABLE IF NOT EXISTS finding_adjudications (
    adjudication_id TEXT PRIMARY KEY,
    attempt_id TEXT NOT NULL,
    finding_id TEXT NOT NULL,
    issue_id TEXT,
    status TEXT NOT NULL CHECK (
        status IN (
            'TRUE_POSITIVE',
            'PARTIAL_MATCH',
            'FALSE_POSITIVE',
            'DUPLICATE',
            'UNRESOLVED'
        )
    ),
    rationale TEXT NOT NULL,
    adjudicator TEXT NOT NULL,
    adjudicated_at TEXT NOT NULL,
    answer_key_version TEXT NOT NULL,
    methodology_version TEXT NOT NULL,
    duplicate_of_finding_id TEXT,
    UNIQUE (
        attempt_id,
        finding_id,
        answer_key_version,
        methodology_version
    ),
    FOREIGN KEY (attempt_id)
        REFERENCES review_attempts(attempt_id)
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS issue_adjudications (
    adjudication_id TEXT PRIMARY KEY,
    attempt_id TEXT NOT NULL,
    issue_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN (
            'DETECTED',
            'PARTIALLY_DETECTED',
            'MISSED',
            'UNRESOLVED'
        )
    ),
    rationale TEXT NOT NULL,
    adjudicator TEXT NOT NULL,
    adjudicated_at TEXT NOT NULL,
    answer_key_version TEXT NOT NULL,
    methodology_version TEXT NOT NULL,
    UNIQUE (
        attempt_id,
        issue_id,
        answer_key_version,
        methodology_version
    ),
    FOREIGN KEY (attempt_id)
        REFERENCES review_attempts(attempt_id)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_finding_adjudications_attempt
ON finding_adjudications(attempt_id);

CREATE INDEX IF NOT EXISTS idx_issue_adjudications_attempt
ON issue_adjudications(attempt_id);
"""


def initialize_adjudication_schema(db: sqlite3.Connection) -> None:
    """Create adjudication tables without modifying benchmark data."""
    db.executescript(SCHEMA)
    db.commit()


def _require_attempt(db: sqlite3.Connection, attempt_id: str) -> None:
    row = db.execute(
        "SELECT attempt_id FROM review_attempts WHERE attempt_id = ?",
        (attempt_id,),
    ).fetchone()

    if row is None:
        raise ValueError(f"Unknown benchmark attempt: {attempt_id}")


def create_finding_adjudication(
    db: sqlite3.Connection,
    adjudication: FindingAdjudication,
    commit: bool = True,
) -> None:
    """Persist a decision for one original reviewer finding."""
    _require_attempt(db, adjudication.attempt_id)

    db.execute(
        """
        INSERT INTO finding_adjudications (
            adjudication_id,
            attempt_id,
            finding_id,
            issue_id,
            status,
            rationale,
            adjudicator,
            adjudicated_at,
            answer_key_version,
            methodology_version,
            duplicate_of_finding_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            adjudication.adjudication_id,
            adjudication.attempt_id,
            adjudication.finding_id,
            adjudication.issue_id,
            adjudication.status.value,
            adjudication.rationale,
            adjudication.adjudicator,
            adjudication.adjudicated_at,
            adjudication.answer_key_version,
            adjudication.methodology_version,
            adjudication.duplicate_of_finding_id,
        ),
    )
    if commit:
        db.commit()


def create_issue_adjudication(
    db: sqlite3.Connection,
    adjudication: ReferenceIssueAdjudication,
    commit: bool = True,
) -> None:
    """Persist coverage for one expected reference issue."""
    _require_attempt(db, adjudication.attempt_id)

    db.execute(
        """
        INSERT INTO issue_adjudications (
            adjudication_id,
            attempt_id,
            issue_id,
            status,
            rationale,
            adjudicator,
            adjudicated_at,
            answer_key_version,
            methodology_version
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            adjudication.adjudication_id,
            adjudication.attempt_id,
            adjudication.issue_id,
            adjudication.status.value,
            adjudication.rationale,
            adjudication.adjudicator,
            adjudication.adjudicated_at,
            adjudication.answer_key_version,
            adjudication.methodology_version,
        ),
    )
    if commit:
        db.commit()


def get_finding_adjudication(
    db: sqlite3.Connection,
    adjudication_id: str,
) -> FindingAdjudication | None:
    row = db.execute(
        """
        SELECT *
        FROM finding_adjudications
        WHERE adjudication_id = ?
        """,
        (adjudication_id,),
    ).fetchone()

    if row is None:
        return None

    return FindingAdjudication(
        adjudication_id=row["adjudication_id"],
        attempt_id=row["attempt_id"],
        finding_id=row["finding_id"],
        issue_id=row["issue_id"],
        status=AdjudicationStatus(row["status"]),
        rationale=row["rationale"],
        adjudicator=row["adjudicator"],
        adjudicated_at=row["adjudicated_at"],
        answer_key_version=row["answer_key_version"],
        methodology_version=row["methodology_version"],
        duplicate_of_finding_id=row["duplicate_of_finding_id"],
    )


def get_issue_adjudication(
    db: sqlite3.Connection,
    adjudication_id: str,
) -> ReferenceIssueAdjudication | None:
    row = db.execute(
        """
        SELECT *
        FROM issue_adjudications
        WHERE adjudication_id = ?
        """,
        (adjudication_id,),
    ).fetchone()

    if row is None:
        return None

    return ReferenceIssueAdjudication(
        adjudication_id=row["adjudication_id"],
        attempt_id=row["attempt_id"],
        issue_id=row["issue_id"],
        status=IssueCoverageStatus(row["status"]),
        rationale=row["rationale"],
        adjudicator=row["adjudicator"],
        adjudicated_at=row["adjudicated_at"],
        answer_key_version=row["answer_key_version"],
        methodology_version=row["methodology_version"],
    )


def list_finding_adjudications(
    db: sqlite3.Connection,
    attempt_id: str,
) -> list[FindingAdjudication]:
    rows = db.execute(
        """
        SELECT adjudication_id
        FROM finding_adjudications
        WHERE attempt_id = ?
        ORDER BY adjudicated_at, adjudication_id
        """,
        (attempt_id,),
    ).fetchall()

    return [
        result
        for row in rows
        if (
            result := get_finding_adjudication(
                db,
                row["adjudication_id"],
            )
        )
        is not None
    ]


def list_issue_adjudications(
    db: sqlite3.Connection,
    attempt_id: str,
) -> list[ReferenceIssueAdjudication]:
    rows = db.execute(
        """
        SELECT adjudication_id
        FROM issue_adjudications
        WHERE attempt_id = ?
        ORDER BY adjudicated_at, adjudication_id
        """,
        (attempt_id,),
    ).fetchall()

    return [
        result
        for row in rows
        if (
            result := get_issue_adjudication(
                db,
                row["adjudication_id"],
            )
        )
        is not None
    ]
