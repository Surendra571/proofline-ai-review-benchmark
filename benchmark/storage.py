import json
import sqlite3
import uuid

from benchmark.models import (
    AttemptStatus,
    BenchmarkRun,
    ReviewAttempt,
    ReviewFinding,
)


SCHEMA = """
CREATE TABLE IF NOT EXISTS benchmark_runs (
    run_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    protocol_version TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS review_attempts (
    attempt_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    case_id TEXT NOT NULL,
    base_commit TEXT NOT NULL,
    head_commit TEXT NOT NULL,
    context_label TEXT NOT NULL,
    repeat_number INTEGER NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    model TEXT,
    settings_json TEXT NOT NULL,
    raw_review_json TEXT,
    error_message TEXT,
    input_snapshot_json TEXT,
    input_snapshot_sha256 TEXT,

    FOREIGN KEY (run_id)
        REFERENCES benchmark_runs(run_id),

    UNIQUE (run_id, provider, case_id, repeat_number),

    CHECK (repeat_number >= 1),

    CHECK (status IN (
        'pending',
        'running',
        'completed',
        'failed',
        'quota_exceeded',
        'skipped'
    ))
);

CREATE TABLE IF NOT EXISTS review_findings (
    finding_id TEXT PRIMARY KEY,
    attempt_id TEXT NOT NULL,
    file_path TEXT NOT NULL,
    line INTEGER,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    confidence REAL,
    rule_id TEXT,

    FOREIGN KEY (attempt_id)
        REFERENCES review_attempts(attempt_id)
);
"""


def connect(database_path: str) -> sqlite3.Connection:
    """Open a benchmark database with foreign-key enforcement."""
    db = sqlite3.connect(database_path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize_schema(db: sqlite3.Connection) -> None:
    """Create tables and migrate older databases safely."""
    db.executescript(SCHEMA)

    columns = {
        row["name"]
        for row in db.execute("PRAGMA table_info(review_attempts)").fetchall()
    }

    if "input_snapshot_json" not in columns:
        db.execute("ALTER TABLE review_attempts ADD COLUMN input_snapshot_json TEXT")

    if "input_snapshot_sha256" not in columns:
        db.execute("ALTER TABLE review_attempts ADD COLUMN input_snapshot_sha256 TEXT")

    db.execute(
        """
        CREATE TRIGGER IF NOT EXISTS prevent_attempt_snapshot_update
        BEFORE UPDATE OF input_snapshot_json, input_snapshot_sha256
        ON review_attempts
        WHEN
            OLD.input_snapshot_json IS NOT NEW.input_snapshot_json
            OR OLD.input_snapshot_sha256 IS NOT NEW.input_snapshot_sha256
        BEGIN
            SELECT RAISE(ABORT, 'input snapshot is immutable');
        END;
        """
    )

    db.commit()


def create_run(db: sqlite3.Connection, run: BenchmarkRun) -> None:
    with db:
        db.execute(
            """
            INSERT INTO benchmark_runs (
                run_id, name, created_at, protocol_version, notes
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                run.run_id,
                run.name,
                run.created_at,
                run.protocol_version,
                run.notes,
            ),
        )


def create_attempt(
    db: sqlite3.Connection,
    attempt: ReviewAttempt,
    input_snapshot_json: str | None = None,
    input_snapshot_sha256: str | None = None,
) -> None:
    """Create an attempt and persist its immutable input snapshot."""

    if (input_snapshot_json is None) != (input_snapshot_sha256 is None):
        raise ValueError(
            "Snapshot JSON and SHA-256 hash must either both be supplied or both be None"
        )

    with db:
        db.execute(
            """
            INSERT INTO review_attempts (
                attempt_id,
                run_id,
                provider,
                case_id,
                base_commit,
                head_commit,
                context_label,
                repeat_number,
                status,
                started_at,
                completed_at,
                model,
                settings_json,
                raw_review_json,
                error_message,
                input_snapshot_json,
                input_snapshot_sha256
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                attempt.attempt_id,
                attempt.run_id,
                attempt.provider,
                attempt.case_id,
                attempt.base_commit,
                attempt.head_commit,
                attempt.context_label,
                attempt.repeat_number,
                attempt.status.value,
                attempt.started_at,
                attempt.completed_at,
                attempt.model,
                json.dumps(attempt.settings),
                (
                    json.dumps(attempt.raw_review)
                    if attempt.raw_review is not None
                    else None
                ),
                attempt.error_message,
                input_snapshot_json,
                input_snapshot_sha256,
            ),
        )


def start_attempt(
    db: sqlite3.Connection,
    attempt_id: str,
    started_at: str,
) -> None:
    """Mark a pending review attempt as running."""

    with db:
        cursor = db.execute(
            """
            UPDATE review_attempts
            SET status = 'running',
                started_at = ?
            WHERE attempt_id = ?
              AND status = 'pending'
            """,
            (started_at, attempt_id),
        )

        if cursor.rowcount != 1:
            raise ValueError("Attempt does not exist or is not pending")


def complete_attempt(
    db: sqlite3.Connection,
    attempt_id: str,
    status: AttemptStatus,
    raw_review: dict,
    findings: list[ReviewFinding],
    completed_at: str,
    error_message: str | None = None,
    model: str | None = None,
) -> None:
    """Finish an attempt and save its original and normalized evidence."""

    terminal_statuses = {
        AttemptStatus.COMPLETED,
        AttemptStatus.FAILED,
        AttemptStatus.QUOTA_EXCEEDED,
        AttemptStatus.SKIPPED,
    }

    if status not in terminal_statuses:
        raise ValueError("Attempt must have a terminal status")

    with db:
        cursor = db.execute(
            """
            UPDATE review_attempts
            SET status = ?,
                completed_at = ?,
                raw_review_json = ?,
                error_message = ?,
                model = ?
            WHERE attempt_id = ?
              AND status IN ('pending', 'running')
            """,
            (
                status.value,
                completed_at,
                json.dumps(raw_review),
                error_message,
                model,
                attempt_id,
            ),
        )

        if cursor.rowcount != 1:
            raise ValueError("Attempt does not exist or is already terminal")

        for finding in findings:
            db.execute(
                """
                INSERT INTO review_findings (
                    finding_id,
                    attempt_id,
                    file_path,
                    line,
                    severity,
                    message,
                    confidence,
                    rule_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    attempt_id,
                    finding.file_path,
                    finding.line,
                    finding.severity.value,
                    finding.message,
                    finding.confidence,
                    finding.rule_id,
                ),
            )


def get_attempt(
    db: sqlite3.Connection,
    attempt_id: str,
) -> dict | None:
    row = db.execute(
        """
        SELECT *
        FROM review_attempts
        WHERE attempt_id = ?
        """,
        (attempt_id,),
    ).fetchone()

    if row is None:
        return None

    result = dict(row)
    result["settings"] = json.loads(result.pop("settings_json"))

    raw_review = result.pop("raw_review_json")
    result["raw_review"] = json.loads(raw_review) if raw_review is not None else None

    snapshot_json = result.pop("input_snapshot_json")
    result["input_snapshot"] = (
        json.loads(snapshot_json) if snapshot_json is not None else None
    )

    result["input_snapshot_sha256"] = result.get("input_snapshot_sha256")

    return result


def get_findings(
    db: sqlite3.Connection,
    attempt_id: str,
) -> list[dict]:
    rows = db.execute(
        """
        SELECT *
        FROM review_findings
        WHERE attempt_id = ?
        ORDER BY file_path, line
        """,
        (attempt_id,),
    ).fetchall()

    return [dict(row) for row in rows]


def list_attempts(
    db: sqlite3.Connection,
    run_id: str,
) -> list[dict]:
    rows = db.execute(
        """
        SELECT *
        FROM review_attempts
        WHERE run_id = ?
        ORDER BY provider, case_id, repeat_number
        """,
        (run_id,),
    ).fetchall()

    return [dict(row) for row in rows]
