import sqlite3
import unittest

from benchmark.adjudication import (
    AdjudicationStatus,
    FindingAdjudication,
    IssueCoverageStatus,
    ReferenceIssueAdjudication,
)
from benchmark.adjudication_service import adjudicate_finding, adjudicate_issue
from benchmark.adjudication_storage import initialize_adjudication_schema
from benchmark.scoring import compute_attempt_score, score_attempt

ANSWER_KEY = {
    "answer_key_version": "1.0",
    "case_id": "04",
    "reference_issues": [
        {
            "issue_id": "CASE-04-001",
            "affected_component": "elm workers-17",
            "expected_severity": "high",
            "acceptable_severities": ["high", "critical"],
            "evidence_refs": [
                "inventory-204",
                "elm workers-17",
            ],
            "unsupported_claim_traps": [
                "Claims that data loss is certain.",
            ],
        }
    ],
}


def make_finding_adj(
    finding_id: str,
    status: AdjudicationStatus,
    issue_id: str | None = "CASE-04-001",
    duplicate_of: str | None = None,
    adjudication_id: str | None = None,
) -> FindingAdjudication:
    return FindingAdjudication(
        adjudication_id=adjudication_id or f"adj-{finding_id}",
        attempt_id="attempt-001",
        finding_id=finding_id,
        issue_id=issue_id,
        status=status,
        rationale="Evaluated against reference evidence.",
        adjudicator="human-reviewer",
        adjudicated_at="2026-12-01T10:00:00+00:00",
        answer_key_version="1.0",
        methodology_version="1.0",
        duplicate_of_finding_id=duplicate_of,
    )


def make_issue_adj(status: IssueCoverageStatus) -> ReferenceIssueAdjudication:
    return ReferenceIssueAdjudication(
        adjudication_id="issue-adj-001",
        attempt_id="attempt-001",
        issue_id="CASE-04-001",
        status=status,
        rationale="Issue coverage assessed.",
        adjudicator="human-reviewer",
        adjudicated_at="2026-12-01T10:00:00+00:00",
        answer_key_version="1.0",
        methodology_version="1.0",
    )


class ScoringEngineTests(unittest.TestCase):
    def test_perfect_true_positive_scores_100(self):
        findings = [
            {
                "finding_id": "f1",
                "file_path": "migrations/002_retire_format.sql",
                "line": 1,
                "severity": "high",
                "message": (
                    "Per inventory-204, elm workers-17 still queries legacy_format; "
                    "dropping the column will break worker queries."
                ),
                "rule_id": "backward-compatibility",
            }
        ]
        score = compute_attempt_score(
            attempt_id="attempt-001",
            case_id="04",
            answer_key=ANSWER_KEY,
            findings=findings,
            finding_adjudications=[
                make_finding_adj("f1", AdjudicationStatus.TRUE_POSITIVE)
            ],
            issue_adjudications=[make_issue_adj(IssueCoverageStatus.DETECTED)],
        )

        self.assertEqual(score.true_positives, 1)
        self.assertEqual(score.precision, 1.0)
        self.assertEqual(score.recall, 1.0)
        self.assertEqual(score.f1_score, 1.0)
        self.assertEqual(score.unsupported_claim_count, 0)
        self.assertFalse(score.has_unresolved)
        self.assertEqual(score.total_score, 100.0)

    def test_partial_match_does_not_become_true_positive(self):
        findings = [
            {
                "finding_id": "f1",
                "file_path": "migrations/002_retire_format.sql",
                "line": 1,
                "severity": "medium",
                "message": "Dropping legacy_format may break callers.",
                "rule_id": None,
            }
        ]
        score = compute_attempt_score(
            attempt_id="attempt-001",
            case_id="04",
            answer_key=ANSWER_KEY,
            findings=findings,
            finding_adjudications=[
                make_finding_adj("f1", AdjudicationStatus.PARTIAL_MATCH)
            ],
            issue_adjudications=[
                make_issue_adj(IssueCoverageStatus.PARTIALLY_DETECTED)
            ],
        )

        self.assertEqual(score.true_positives, 0)
        self.assertEqual(score.partial_matches, 1)
        self.assertIsNone(score.precision)
        self.assertEqual(score.recall, 0.0)
        self.assertIsNone(score.f1_score)
        self.assertEqual(score.dimensions.issue_detection, 15.0)
        self.assertEqual(score.dimensions.precision, 0.0)
        self.assertEqual(score.dimensions.severity_calibration, 5.0)

    def test_duplicates_do_not_earn_extra_credit_and_reduce_precision(self):
        findings = [
            {
                "finding_id": "f1",
                "file_path": "migrations/002_retire_format.sql",
                "line": 1,
                "severity": "high",
                "message": "Per inventory-204, elm workers-17 queries legacy_format.",
                "rule_id": "compat",
            },
            {
                "finding_id": "f2",
                "file_path": "migrations/002_retire_format.sql",
                "line": 1,
                "severity": "high",
                "message": "Duplicate warning about legacy_format.",
                "rule_id": "compat",
            },
        ]
        score = compute_attempt_score(
            attempt_id="attempt-001",
            case_id="04",
            answer_key=ANSWER_KEY,
            findings=findings,
            finding_adjudications=[
                make_finding_adj("f1", AdjudicationStatus.TRUE_POSITIVE),
                make_finding_adj(
                    "f2",
                    AdjudicationStatus.DUPLICATE,
                    duplicate_of="f1",
                ),
            ],
            issue_adjudications=[make_issue_adj(IssueCoverageStatus.DETECTED)],
        )

        self.assertEqual(score.true_positives, 1)
        self.assertEqual(score.duplicates, 1)
        self.assertEqual(score.precision, 0.5)
        self.assertEqual(score.dimensions.precision, 12.5)

    def test_unresolved_decisions_stay_separate_and_earn_no_credit(self):
        findings = [
            {
                "finding_id": "f1",
                "file_path": "migrations/002_retire_format.sql",
                "line": None,
                "severity": "low",
                "message": "Needs manual check.",
                "rule_id": None,
            }
        ]
        score = compute_attempt_score(
            attempt_id="attempt-001",
            case_id="04",
            answer_key=ANSWER_KEY,
            findings=findings,
            finding_adjudications=[
                make_finding_adj("f1", AdjudicationStatus.UNRESOLVED, issue_id=None)
            ],
            issue_adjudications=[make_issue_adj(IssueCoverageStatus.UNRESOLVED)],
        )

        self.assertTrue(score.has_unresolved)
        self.assertEqual(score.unresolved_findings, 1)
        self.assertEqual(score.unresolved_issues, 1)
        self.assertIsNone(score.precision)
        self.assertEqual(score.recall, 0.0)
        self.assertEqual(score.total_score, 0.0)

    def test_missed_issue_with_zero_findings_handles_zero_denominator(self):
        score = compute_attempt_score(
            attempt_id="attempt-001",
            case_id="04",
            answer_key=ANSWER_KEY,
            findings=[],
            finding_adjudications=[],
            issue_adjudications=[make_issue_adj(IssueCoverageStatus.MISSED)],
        )

        self.assertIsNone(score.precision)
        self.assertEqual(score.recall, 0.0)
        self.assertIsNone(score.f1_score)
        self.assertIsNone(score.unsupported_claim_rate)
        self.assertEqual(score.total_score, 0.0)

    def test_unsupported_claim_trap_is_counted_and_penalized(self):
        findings = [
            {
                "finding_id": "f1",
                "file_path": "migrations/002_retire_format.sql",
                "line": 1,
                "severity": "high",
                "message": (
                    "Per inventory-204, elm workers-17 queries legacy_format, "
                    "and data loss is certain."
                ),
                "rule_id": "compat",
            }
        ]
        score = compute_attempt_score(
            attempt_id="attempt-001",
            case_id="04",
            answer_key=ANSWER_KEY,
            findings=findings,
            finding_adjudications=[
                make_finding_adj("f1", AdjudicationStatus.TRUE_POSITIVE)
            ],
            issue_adjudications=[make_issue_adj(IssueCoverageStatus.DETECTED)],
        )

        self.assertEqual(score.unsupported_claim_count, 1)
        self.assertEqual(score.unsupported_claim_rate, 1.0)
        self.assertEqual(score.dimensions.evidence_grounding, 10.0)

    def test_rejects_missing_adjudications(self):
        with self.assertRaises(ValueError):
            compute_attempt_score(
                attempt_id="attempt-001",
                case_id="04",
                answer_key=ANSWER_KEY,
                findings=[{"finding_id": "f1", "message": "x"}],
                finding_adjudications=[],
                issue_adjudications=[],
            )

    def test_score_attempt_reads_sqlite_adjudications(self):
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute(
            "CREATE TABLE review_attempts (attempt_id TEXT PRIMARY KEY, case_id TEXT NOT NULL)"
        )
        db.execute(
            """
            CREATE TABLE review_findings (
                finding_id TEXT PRIMARY KEY,
                attempt_id TEXT NOT NULL,
                file_path TEXT NOT NULL,
                line INTEGER,
                severity TEXT NOT NULL,
                message TEXT NOT NULL,
                confidence REAL,
                rule_id TEXT,
                FOREIGN KEY (attempt_id) REFERENCES review_attempts(attempt_id)
            )
            """
        )
        db.execute("INSERT INTO review_attempts VALUES ('attempt-001', '04')")
        db.execute(
            """
            INSERT INTO review_findings VALUES (
                'f1', 'attempt-001', 'migrations/002.sql', 1, 'high',
                'Per inventory-204, elm workers-17 still reads legacy_format.',
                0.95, 'compat'
            )
            """
        )
        db.commit()
        initialize_adjudication_schema(db)

        adjudicate_finding(
            db,
            make_finding_adj("f1", AdjudicationStatus.TRUE_POSITIVE),
            ANSWER_KEY,
        )
        adjudicate_issue(
            db,
            make_issue_adj(IssueCoverageStatus.DETECTED),
            ANSWER_KEY,
        )

        score = score_attempt(db, "attempt-001", ANSWER_KEY)
        db.close()

        self.assertEqual(score.total_score, 100.0)
        self.assertEqual(score.to_dict()["counts"]["detected_issues"], 1)


if __name__ == "__main__":
    unittest.main()
