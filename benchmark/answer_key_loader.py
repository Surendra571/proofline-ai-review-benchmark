import json
from pathlib import Path
from typing import Any


class AnswerKeyError(ValueError):
    """Raised when a reference answer key is invalid."""


REQUIRED_TOP_LEVEL_FIELDS = {
    "answer_key_version",
    "case_id",
    "case_title",
    "reference_issues",
    "metadata",
}

REQUIRED_ISSUE_FIELDS = {
    "issue_id",
    "title",
    "category",
    "affected_component",
    "expected_severity",
    "acceptable_severities",
    "failure_mechanism",
    "expected_impact",
    "evidence_refs",
    "detection_criteria",
    "unsupported_claim_traps",
}

VALID_SEVERITIES = {
    "critical",
    "high",
    "medium",
    "low",
    "info",
}


def _require_nonempty_string(
    value: Any,
    field: str,
) -> None:
    if not isinstance(value, str) or not value.strip():
        raise AnswerKeyError(f"'{field}' must be a non-empty string.")


def _require_string_list(
    value: Any,
    field: str,
    *,
    allow_empty: bool = False,
) -> None:
    if not isinstance(value, list):
        raise AnswerKeyError(f"'{field}' must be a list.")

    if not allow_empty and not value:
        raise AnswerKeyError(f"'{field}' must not be empty.")

    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise AnswerKeyError(f"'{field}[{index}]' must be a non-empty string.")


def validate_answer_key(
    data: Any,
    expected_case_id: str | None = None,
) -> dict[str, Any]:
    """Validate and return a reference answer key."""

    if not isinstance(data, dict):
        raise AnswerKeyError("Answer key must contain a JSON object.")

    missing = REQUIRED_TOP_LEVEL_FIELDS - data.keys()

    if missing:
        raise AnswerKeyError(f"Missing top-level fields: {', '.join(sorted(missing))}")

    _require_nonempty_string(
        data["answer_key_version"],
        "answer_key_version",
    )
    _require_nonempty_string(
        data["case_id"],
        "case_id",
    )
    _require_nonempty_string(
        data["case_title"],
        "case_title",
    )

    if expected_case_id is not None and data["case_id"] != expected_case_id:
        raise AnswerKeyError(
            f"Expected case '{expected_case_id}', received '{data['case_id']}'."
        )

    issues = data["reference_issues"]

    if not isinstance(issues, list):
        raise AnswerKeyError("'reference_issues' must be a list.")

    if not issues:
        raise AnswerKeyError("'reference_issues' must contain at least one issue.")

    seen_issue_ids: set[str] = set()

    for index, issue in enumerate(issues):
        prefix = f"reference_issues[{index}]"

        if not isinstance(issue, dict):
            raise AnswerKeyError(f"{prefix} must be a JSON object.")

        missing_issue_fields = REQUIRED_ISSUE_FIELDS - issue.keys()

        if missing_issue_fields:
            raise AnswerKeyError(
                f"{prefix} is missing fields: {', '.join(sorted(missing_issue_fields))}"
            )

        for field in REQUIRED_ISSUE_FIELDS:
            value = issue[field]

            if field in {
                "acceptable_severities",
                "evidence_refs",
                "detection_criteria",
                "unsupported_claim_traps",
            }:
                continue

            _require_nonempty_string(
                value,
                f"{prefix}.{field}",
            )

        issue_id = issue["issue_id"]

        if issue_id in seen_issue_ids:
            raise AnswerKeyError(f"Duplicate issue ID: '{issue_id}'.")

        seen_issue_ids.add(issue_id)

        if issue["expected_severity"].lower() not in VALID_SEVERITIES:
            raise AnswerKeyError(f"{prefix}.expected_severity is invalid.")

        acceptable = issue["acceptable_severities"]

        _require_string_list(
            acceptable,
            f"{prefix}.acceptable_severities",
        )

        for severity in acceptable:
            if severity.lower() not in VALID_SEVERITIES:
                raise AnswerKeyError(
                    f"{prefix} contains invalid severity '{severity}'."
                )

        for field in (
            "evidence_refs",
            "detection_criteria",
            "unsupported_claim_traps",
        ):
            _require_string_list(
                issue[field],
                f"{prefix}.{field}",
                allow_empty=(field == "unsupported_claim_traps"),
            )

        for nullable_field in (
            "affected_file",
            "line_range",
        ):
            if nullable_field in issue:
                value = issue[nullable_field]

                if value is not None and not isinstance(
                    value,
                    (str, int, list, dict),
                ):
                    raise AnswerKeyError(
                        f"{prefix}.{nullable_field} has an invalid type."
                    )

    metadata = data["metadata"]

    if not isinstance(metadata, dict):
        raise AnswerKeyError("'metadata' must be a JSON object.")

    if metadata.get("reviewer_prompt_access") is not False:
        raise AnswerKeyError(
            "Reference answer keys must explicitly disable reviewer prompt access."
        )

    if metadata.get("adjudication_required") is not True:
        raise AnswerKeyError("Reference answer keys must require adjudication.")

    return data


def load_answer_key(
    path: str | Path,
    expected_case_id: str | None = None,
) -> dict[str, Any]:
    """Load and validate a JSON reference answer key."""

    answer_key_path = Path(path)

    if not answer_key_path.is_file():
        raise AnswerKeyError(f"Answer key not found: {answer_key_path}")

    try:
        data = json.loads(answer_key_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise AnswerKeyError(f"Invalid answer key JSON: {exc}") from exc
    except OSError as exc:
        raise AnswerKeyError(f"Could not read answer key: {exc}") from exc

    return validate_answer_key(
        data,
        expected_case_id=expected_case_id,
    )
