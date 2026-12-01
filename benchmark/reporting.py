from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any

from benchmark.adjudication_storage import (
    list_finding_adjudications,
    list_issue_adjudications,
)
from benchmark.answer_key_loader import load_answer_key
from benchmark.comparison import compare_findings
from benchmark.scoring import score_attempt
from benchmark.snapshots import (
    calculate_snapshot_hash,
    serialize_snapshot,
)
from benchmark.storage import (
    get_attempt,
    get_findings,
    list_attempts,
)


def utc_now() -> str:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


def _has_adjudication_tables(db: sqlite3.Connection) -> bool:
    rows = db.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name IN ('finding_adjudications', 'issue_adjudications')
        """
    ).fetchall()
    return len(rows) == 2


def _serialize_adjudication(adj: Any) -> dict[str, Any]:
    data = asdict(adj)
    data["status"] = adj.status.value
    return data


def _load_case_answer_key(
    answer_keys_dir: str | Path | None,
    case_id: str,
) -> dict[str, Any] | None:
    if answer_keys_dir is None:
        return None
    key_path = Path(answer_keys_dir) / f"case-{case_id}.json"
    if not key_path.is_file():
        return None
    return load_answer_key(key_path, expected_case_id=case_id)


def build_run_report(
    db: sqlite3.Connection,
    run_id: str,
    answer_keys_dir: str | Path | None = None,
    methodology_version: str = "1.0",
) -> dict:
    """Build a reproducible report with verified input snapshots and optional scores."""

    attempts = list_attempts(db, run_id)

    if not attempts:
        raise ValueError(f"No attempts found for run: {run_id}")

    has_adj_tables = _has_adjudication_tables(db)
    answer_key_cache: dict[str, dict[str, Any] | None] = {}
    case_reports = {}

    for attempt_row in attempts:
        attempt = get_attempt(db, attempt_row["attempt_id"])

        if attempt is None:
            raise ValueError(
                f"Attempt disappeared during report generation: "
                f"{attempt_row['attempt_id']}"
            )

        snapshot = attempt["input_snapshot"]
        snapshot_hash = attempt["input_snapshot_sha256"]

        if snapshot is not None:
            if snapshot_hash is None:
                raise ValueError(
                    f"Snapshot hash missing for attempt {attempt['attempt_id']}"
                )

            actual_hash = calculate_snapshot_hash(serialize_snapshot(snapshot))

            if actual_hash != snapshot_hash:
                raise ValueError(
                    f"Snapshot integrity verification failed for "
                    f"attempt {attempt['attempt_id']}"
                )

        findings = get_findings(db, attempt["attempt_id"])
        case_id = attempt["case_id"]

        if has_adj_tables:
            finding_adjs = [
                _serialize_adjudication(adj)
                for adj in list_finding_adjudications(db, attempt["attempt_id"])
            ]
            issue_adjs = [
                _serialize_adjudication(adj)
                for adj in list_issue_adjudications(db, attempt["attempt_id"])
            ]
        else:
            finding_adjs = []
            issue_adjs = []

        if case_id not in answer_key_cache:
            answer_key_cache[case_id] = _load_case_answer_key(answer_keys_dir, case_id)

        answer_key = answer_key_cache[case_id]
        evaluation = None
        evaluation_status = "no_answer_key"
        evaluation_note = None

        if answer_key is not None:
            if not has_adj_tables:
                evaluation_status = "pending_adjudication"
                evaluation_note = "Adjudication tables are not initialized."
            else:
                try:
                    score = score_attempt(
                        db,
                        attempt["attempt_id"],
                        answer_key,
                        methodology_version=methodology_version,
                    )
                    evaluation = score.to_dict()
                    evaluation_status = "scored"
                except ValueError as exc:
                    evaluation_status = "pending_adjudication"
                    evaluation_note = str(exc)

        if case_id not in case_reports:
            case_reports[case_id] = {
                "case_id": case_id,
                "attempts": [],
            }

        case_reports[case_id]["attempts"].append(
            {
                "attempt_id": attempt["attempt_id"],
                "provider": attempt["provider"],
                "case_id": case_id,
                "base_commit": attempt["base_commit"],
                "head_commit": attempt["head_commit"],
                "context_label": attempt["context_label"],
                "repeat_number": attempt["repeat_number"],
                "status": attempt["status"],
                "model": attempt["model"],
                "settings": attempt["settings"],
                "error_message": attempt["error_message"],
                "started_at": attempt["started_at"],
                "completed_at": attempt["completed_at"],
                "raw_review": attempt["raw_review"],
                "findings": findings,
                "finding_adjudications": finding_adjs,
                "issue_adjudications": issue_adjs,
                "evaluation_status": evaluation_status,
                "evaluation_note": evaluation_note,
                "evaluation": evaluation,
                "input_snapshot": snapshot,
                "input_snapshot_sha256": snapshot_hash,
            }
        )

    all_attempts = [
        attempt for case in case_reports.values() for attempt in case["attempts"]
    ]

    status_counts = {}

    for attempt in all_attempts:
        status = attempt["status"]
        status_counts[status] = status_counts.get(status, 0) + 1

    completed_count = status_counts.get("completed", 0)
    failed_count = status_counts.get("failed", 0)

    providers = sorted({attempt["provider"] for attempt in all_attempts})

    for case in case_reports.values():
        provider_findings = {}

        for attempt in case["attempts"]:
            provider_findings.setdefault(
                attempt["provider"],
                [],
            ).extend(attempt["findings"])

        if len(provider_findings) >= 2:
            case["comparison"] = compare_findings(provider_findings)
        else:
            case["comparison"] = None

    return {
        "report_version": "1.3",
        "run_id": run_id,
        "generated_at": utc_now(),
        "providers": providers,
        "total_attempts": len(all_attempts),
        "completed_attempts": completed_count,
        "failed_attempts": failed_count,
        "status_counts": status_counts,
        "case_reports": list(case_reports.values()),
    }
