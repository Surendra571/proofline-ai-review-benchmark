# ReviewLab Adjudication Guide

Adjudication maps each reviewer's normalized findings to human-authored reference issues without mutating the original provider output, findings, or immutable input snapshots.

## 1. Finding-Level Decisions

Every finding in `review_findings` for an attempt must receive one status:

- **`TRUE_POSITIVE`**: Identifies a reference issue, explains the core failure mechanism, and is supported by the supplied code/evidence. Requires `issue_id`.
- **`PARTIAL_MATCH`**: Identifies the general area or symptom of a reference issue but misses key conditions or scope. Requires `issue_id`. Not counted as a strict true positive.
- **`FALSE_POSITIVE`**: Incorrect, irrelevant, or unsupported claim.
- **`DUPLICATE`**: Repeats an already-adjudicated `TRUE_POSITIVE` or `PARTIAL_MATCH` finding for the same `issue_id` in the same attempt. Requires both `issue_id` and `duplicate_of_finding_id` (no self-duplicates or duplicate chains). Earns no additional credit.
- **`UNRESOLVED`**: Insufficient information to decide without further verification. Receives 0 credit and flags `has_unresolved = true` in evaluation reports.

## 2. Reference-Issue Coverage Decisions

Once **every** finding in the attempt has been adjudicated for `(answer_key_version, methodology_version)`, each reference issue in the answer key receives one coverage status:

- **`DETECTED`**: Requires at least one `TRUE_POSITIVE` finding for that `issue_id`.
- **`PARTIALLY_DETECTED`**: Requires at least one `PARTIAL_MATCH` and zero `TRUE_POSITIVE` findings for that `issue_id`.
- **`MISSED`**: Allowed only when no finding is credited (`TRUE_POSITIVE` or `PARTIAL_MATCH`) against that `issue_id`.
- **`UNRESOLVED`**: Used when coverage cannot be finalized; receives 0 credit.

## 3. Integrity & Transaction Guarantees

- All validations and inserts run inside an atomic SQLite transaction (`BEGIN IMMEDIATE`) in `benchmark/adjudication_service.py`.
- `answer_key_version` and `methodology_version` must match the loaded answer key and supported methodology versions (`1.0`).
- Original `review_attempts`, `review_findings`, and `input_snapshot` rows are never modified during adjudication.
