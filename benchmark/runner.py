import sqlite3
import uuid
from datetime import datetime, timezone

from benchmark.models import (
    AttemptStatus,
    ReviewAttempt,
    ReviewInput,
)
from benchmark.protocols import Reviewer
from benchmark.snapshots import (
    build_input_snapshot,
    calculate_snapshot_hash,
    serialize_snapshot,
)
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
    """Run reviewers against the same immutable input snapshot."""

    if not reviewers:
        raise ValueError("At least one reviewer is required")

    if repeat_number < 1:
        raise ValueError("Repeat number must be at least 1")

    provider_names = [reviewer.provider_name for reviewer in reviewers]

    if len(provider_names) != len(set(provider_names)):
        raise ValueError("Reviewer names must be unique")

    # Build the input snapshot exactly once before provider execution.
    snapshot = build_input_snapshot(review_input)
    snapshot_json = serialize_snapshot(snapshot)
    snapshot_hash = calculate_snapshot_hash(snapshot_json)

    results = []

    for reviewer in reviewers:
        attempt_id = str(uuid.uuid4())
        provider = reviewer.provider_name

        model = getattr(reviewer, "model", None)
        settings = getattr(reviewer, "settings", {})

        attempt = ReviewAttempt(
            attempt_id=attempt_id,
            run_id=run_id,
            provider=provider,
            case_id=review_input.case_id,
            base_commit=review_input.base_commit,
            head_commit=review_input.head_commit,
            context_label=review_input.context_label,
            repeat_number=repeat_number,
            model=model,
            settings=settings,
        )

        # Persist the snapshot before contacting the provider.
        create_attempt(
            db,
            attempt,
            input_snapshot_json=snapshot_json,
            input_snapshot_sha256=snapshot_hash,
        )

        start_attempt(
            db,
            attempt_id,
            utc_now(),
        )

        try:
            output = reviewer.review(review_input)

            completed_at = utc_now()

            complete_attempt(
                db,
                attempt_id,
                AttemptStatus.COMPLETED,
                output.raw_review,
                output.findings,
                completed_at,
                model=output.model or model,
            )

            results.append(
                {
                    "attempt_id": attempt_id,
                    "provider": provider,
                    "case_id": review_input.case_id,
                    "status": AttemptStatus.COMPLETED.value,
                    "model": output.model or model,
                    "error": None,
                }
            )

        except Exception as exc:
            error_message = str(exc)
            failure_status = _classify_failure_status(exc)

            complete_attempt(
                db,
                attempt_id,
                failure_status,
                {
                    "error_type": type(exc).__name__,
                    "error": error_message,
                },
                [],
                utc_now(),
                error_message=error_message,
                model=model,
            )

            results.append(
                {
                    "attempt_id": attempt_id,
                    "provider": provider,
                    "case_id": review_input.case_id,
                    "status": failure_status.value,
                    "model": model,
                    "error": error_message,
                }
            )

    return results


def _classify_failure_status(exc: Exception) -> AttemptStatus:
    """Distinguish quota/rate-limit stops from general execution failures."""
    status_code = getattr(exc, "status_code", None)
    error_type = type(exc).__name__.lower()
    message = str(exc).lower()

    if (
        status_code == 429
        or "ratelimit" in error_type
        or "resourceexhausted" in error_type
        or "rate limit" in message
        or "quota" in message
        or "insufficient_quota" in message
    ):
        return AttemptStatus.QUOTA_EXCEEDED

    return AttemptStatus.FAILED
