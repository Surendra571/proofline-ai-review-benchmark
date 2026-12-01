import hashlib
import json
from typing import Any

from benchmark.models import ReviewInput
from providers.common import build_review_prompt


SNAPSHOT_VERSION = "1.0"


def build_input_snapshot(review_input: ReviewInput) -> dict[str, Any]:
    """Capture the complete input and exact rendered prompt."""

    return {
        "snapshot_version": SNAPSHOT_VERSION,
        "case_id": review_input.case_id,
        "title": review_input.title,
        "body": review_input.body,
        "patch": review_input.patch,
        "evidence": review_input.evidence,
        "base_commit": review_input.base_commit,
        "head_commit": review_input.head_commit,
        "context_label": review_input.context_label,
        "rendered_prompt": build_review_prompt(review_input),
    }


def serialize_snapshot(snapshot: dict[str, Any]) -> str:
    """Serialize a snapshot deterministically."""

    return json.dumps(
        snapshot,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def calculate_snapshot_hash(snapshot_json: str) -> str:
    """Calculate the SHA-256 hash of serialized snapshot data."""

    return hashlib.sha256(snapshot_json.encode("utf-8")).hexdigest()


def verify_snapshot(
    snapshot_json: str,
    expected_hash: str,
) -> bool:
    """Verify that a stored snapshot matches its original hash."""

    actual_hash = calculate_snapshot_hash(snapshot_json)

    return actual_hash == expected_hash
