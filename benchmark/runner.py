from datetime import datetime, timezone
import uuid
import sqlite3

from benchmark.models import (
    AttemptStatus,
    ReviewAttempt,
    ReviewInput,
)
from benchmark.protocols import Reviewer
from benchmark.storage import (
    complete_attempt,
    create_attempt,
    start_attempt,
)


def utc_now() -> str:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


def run_case(
    db: sqlite3.Connection,
    run_id: str,
    review_input: ReviewInput,
    reviewers: list[Reviewer],
    repeat_number: int = 1,
) -> list[dict]:
    """
    Run the same review case against multiple reviewers.

    Each reviewer receives the same ReviewInput.
    Provider failures are recorded independently.
    """

    if not reviewers:
        raise ValueError("At least one reviewer is required")

    if repeat_number < 1:
        raise ValueError("repeat_number must be positive")

    provider_names = [reviewer.name for reviewer in reviewers]

    if len(provider_names) != len(set(provider_names)):
        raise ValueError("Reviewer names must be unique")

    results = []

    for reviewer in reviewers:
        attempt_id = str(uuid.uuid4())

        attempt = ReviewAttempt(
            attempt_id=attempt_id,
            run_id=run_id,
            provider=reviewer.name,
            case_id=review_input.case_id,
            base_commit=review_input.base_commit,
            head_commit=review_input.head_commit,
            context_label=review_input.context_label,
            repeat_number=repeat_number,
        )

        create_attempt(db, attempt)

        started_at = utc_now()
        start_attempt(db, attempt_id, started_at)

        try:
            output = reviewer.review(review_input)

            complete_attempt(
                db=db,
                attempt_id=attempt_id,
                status=AttemptStatus.COMPLETED,
                raw_review=output.raw_review,
                findings=output.findings,
                completed_at=utc_now(),
                model=output.model,
            )

            results.append(
                {
                    "attempt_id": attempt_id,
                    "provider": reviewer.name,
                    "case_id": review_input.case_id,
                    "status": AttemptStatus.COMPLETED.value,
                }
            )

        except Exception as exc:
            complete_attempt(
                db=db,
                attempt_id=attempt_id,
                status=AttemptStatus.FAILED,
                raw_review={
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                },
                findings=[],
                completed_at=utc_now(),
                error_message=str(exc),
            )

            results.append(
                {
                    "attempt_id": attempt_id,
                    "provider": reviewer.name,
                    "case_id": review_input.case_id,
                    "status": AttemptStatus.FAILED.value,
                    "error": str(exc),
                }
            )

    return results
