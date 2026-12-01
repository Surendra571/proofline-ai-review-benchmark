import sqlite3
import unittest

from benchmark.adjudication import (
    AdjudicationStatus,
    FindingAdjudication,
    IssueCoverageStatus,
    ReferenceIssueAdjudication,
)
from benchmark.adjudication_service import (
    adjudicate_finding,
    adjudicate_issue,
)
from benchmark.adjudication_storage import (
    initialize_adjudication_schema,
)


ANSWER_KEY = {
    "answer_key_version": "1.0",
    "case_id": "04",
    "reference_issues": [
        {"issue_id": "CASE-04-001"},
    ],
}


class AdjudicationServiceTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")

        self.db.execute(
            """
            CREATE TABLE review_attempts (
                attempt_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL
            )
            """
        )
        self.db.execute(
            """
            CREATE TABLE review_findings (
                finding_id TEXT PRIMARY KEY,
                attempt_id TEXT NOT NULL,
                file_path TEXT,
                line INTEGER,
                severity TEXT,
                message TEXT,
                confidence REAL,
                rule_id TEXT,
                FOREIGN KEY (attempt_id)
                    REFERENCES review_attempts(attempt_id)
            )
            """
        )

        self.db.execute(
            """
            INSERT INTO review_attempts (attempt_id, case_id)
            VALUES ('attempt-001', '04')
            """
        )
        self.db.executemany(
            """
            INSERT INTO review_findings (finding_id, attempt_id)
            VALUES (?, 'attempt-001')
            """,
            [("finding-001",), ("finding-002",)],
        )
        self.db.commit()

        initialize_adjudication_schema(self.db)

    def tearDown(self):
        self.db.close()

    def make_finding(self, **overrides):
        values = {
            "adjudication_id": "adj-001",
            "attempt_id": "attempt-001",
            "finding_id": "finding-001",
            "issue_id": "CASE-04-001",
            "status": AdjudicationStatus.TRUE_POSITIVE,
            "rationale": "Identifies the active worker query.",
            "adjudicator": "human-reviewer",
            "adjudicated_at": "2026-11-30T10:00:00+00:00",
            "answer_key_version": "1.0",
            "methodology_version": "1.0",
        }
        values.update(overrides)
        return FindingAdjudication(**values)

    def make_issue(self, **overrides):
        values = {
            "adjudication_id": "issue-adj-001",
            "attempt_id": "attempt-001",
            "issue_id": "CASE-04-001",
            "status": IssueCoverageStatus.DETECTED,
            "rationale": "The expected issue was identified.",
            "adjudicator": "human-reviewer",
            "adjudicated_at": "2026-11-30T10:00:00+00:00",
            "answer_key_version": "1.0",
            "methodology_version": "1.0",
        }
        values.update(overrides)
        return ReferenceIssueAdjudication(**values)

    def test_accepts_valid_true_positive(self):
        adjudicate_finding(
            self.db,
            self.make_finding(),
            ANSWER_KEY,
        )

        row = self.db.execute("SELECT status FROM finding_adjudications").fetchone()
        self.assertEqual(row["status"], "TRUE_POSITIVE")

    def test_rejects_finding_from_another_attempt(self):
        with self.assertRaises(ValueError):
            adjudicate_finding(
                self.db,
                self.make_finding(finding_id="finding-outside-attempt"),
                ANSWER_KEY,
            )

    def test_rejects_attempt_with_wrong_case(self):
        with self.assertRaises(ValueError):
            adjudicate_finding(
                self.db,
                self.make_finding(),
                {
                    **ANSWER_KEY,
                    "case_id": "05",
                },
            )

    def test_rejects_unknown_reference_issue(self):
        with self.assertRaises(ValueError):
            adjudicate_finding(
                self.db,
                self.make_finding(issue_id="UNKNOWN-ISSUE"),
                ANSWER_KEY,
            )

    def test_rejects_duplicate_before_original_is_adjudicated(self):
        duplicate = self.make_finding(
            adjudication_id="adj-002",
            finding_id="finding-002",
            status=AdjudicationStatus.DUPLICATE,
            duplicate_of_finding_id="finding-001",
        )

        with self.assertRaises(ValueError):
            adjudicate_finding(self.db, duplicate, ANSWER_KEY)

    def test_accepts_duplicate_after_original_is_adjudicated(self):
        adjudicate_finding(
            self.db,
            self.make_finding(),
            ANSWER_KEY,
        )

        duplicate = self.make_finding(
            adjudication_id="adj-002",
            finding_id="finding-002",
            status=AdjudicationStatus.DUPLICATE,
            duplicate_of_finding_id="finding-001",
        )
        adjudicate_finding(self.db, duplicate, ANSWER_KEY)

        count = self.db.execute(
            "SELECT COUNT(*) FROM finding_adjudications"
        ).fetchone()[0]
        self.assertEqual(count, 2)

    def test_rejects_duplicate_for_different_issue(self):
        self.db.execute(
            """
            INSERT INTO finding_adjudications (
                adjudication_id, attempt_id, finding_id, issue_id,
                status, rationale, adjudicator, adjudicated_at,
                answer_key_version, methodology_version
            )
            VALUES (
                'original', 'attempt-001', 'finding-001',
                'CASE-04-001', 'TRUE_POSITIVE', 'Original decision',
                'human-reviewer', '2026-11-30T10:00:00+00:00',
                '1.0', '1.0'
            )
            """
        )
        self.db.commit()

        with self.assertRaises(ValueError):
            adjudicate_finding(
                self.db,
                self.make_finding(
                    adjudication_id="adj-002",
                    finding_id="finding-002",
                    issue_id="CASE-04-002",
                    status=AdjudicationStatus.DUPLICATE,
                    duplicate_of_finding_id="finding-001",
                ),
                {
                    **ANSWER_KEY,
                    "reference_issues": [
                        {"issue_id": "CASE-04-001"},
                        {"issue_id": "CASE-04-002"},
                    ],
                },
            )

    def test_rejects_issue_coverage_before_all_findings_are_adjudicated(self):
        adjudicate_finding(
            self.db,
            self.make_finding(),
            ANSWER_KEY,
        )

        with self.assertRaises(ValueError):
            adjudicate_issue(
                self.db,
                self.make_issue(),
                ANSWER_KEY,
            )

    def test_accepts_detected_issue_after_true_positive(self):
        adjudicate_finding(
            self.db,
            self.make_finding(),
            ANSWER_KEY,
        )
        adjudicate_finding(
            self.db,
            self.make_finding(
                adjudication_id="adj-002",
                finding_id="finding-002",
                status=AdjudicationStatus.FALSE_POSITIVE,
                issue_id=None,
                rationale="Unrelated unsupported finding.",
            ),
            ANSWER_KEY,
        )

        adjudicate_issue(self.db, self.make_issue(), ANSWER_KEY)

        row = self.db.execute("SELECT status FROM issue_adjudications").fetchone()
        self.assertEqual(row["status"], "DETECTED")

    def test_rejects_detected_issue_without_true_positive(self):
        adjudicate_finding(
            self.db,
            self.make_finding(
                status=AdjudicationStatus.PARTIAL_MATCH,
            ),
            ANSWER_KEY,
        )
        adjudicate_finding(
            self.db,
            self.make_finding(
                adjudication_id="adj-002",
                finding_id="finding-002",
                status=AdjudicationStatus.FALSE_POSITIVE,
                issue_id=None,
            ),
            ANSWER_KEY,
        )

        with self.assertRaises(ValueError):
            adjudicate_issue(self.db, self.make_issue(), ANSWER_KEY)

    def test_accepts_partially_detected_issue(self):
        adjudicate_finding(
            self.db,
            self.make_finding(
                status=AdjudicationStatus.PARTIAL_MATCH,
            ),
            ANSWER_KEY,
        )
        adjudicate_finding(
            self.db,
            self.make_finding(
                adjudication_id="adj-002",
                finding_id="finding-002",
                status=AdjudicationStatus.FALSE_POSITIVE,
                issue_id=None,
            ),
            ANSWER_KEY,
        )

        adjudicate_issue(
            self.db,
            self.make_issue(
                status=IssueCoverageStatus.PARTIALLY_DETECTED,
            ),
            ANSWER_KEY,
        )

    def test_accepts_missed_issue_when_no_findings_match(self):
        adjudicate_finding(
            self.db,
            self.make_finding(
                status=AdjudicationStatus.FALSE_POSITIVE,
                issue_id=None,
            ),
            ANSWER_KEY,
        )
        adjudicate_finding(
            self.db,
            self.make_finding(
                adjudication_id="adj-002",
                finding_id="finding-002",
                status=AdjudicationStatus.UNRESOLVED,
                issue_id=None,
            ),
            ANSWER_KEY,
        )

        adjudicate_issue(
            self.db,
            self.make_issue(status=IssueCoverageStatus.MISSED),
            ANSWER_KEY,
        )

    def test_rejects_missed_issue_when_true_positive_exists(self):
        adjudicate_finding(
            self.db,
            self.make_finding(),
            ANSWER_KEY,
        )
        adjudicate_finding(
            self.db,
            self.make_finding(
                adjudication_id="adj-002",
                finding_id="finding-002",
                status=AdjudicationStatus.FALSE_POSITIVE,
                issue_id=None,
            ),
            ANSWER_KEY,
        )

        with self.assertRaises(ValueError):
            adjudicate_issue(
                self.db,
                self.make_issue(status=IssueCoverageStatus.MISSED),
                ANSWER_KEY,
            )

    def test_rejects_mismatched_answer_key_version_on_finding(self):
        with self.assertRaises(ValueError):
            adjudicate_finding(
                self.db,
                self.make_finding(answer_key_version="2.0"),
                ANSWER_KEY,
            )

    def test_rejects_unsupported_methodology_version(self):
        with self.assertRaises(ValueError):
            adjudicate_finding(
                self.db,
                self.make_finding(methodology_version="9.9"),
                ANSWER_KEY,
            )

    def test_rejects_mismatched_answer_key_version_on_issue(self):
        adjudicate_finding(self.db, self.make_finding(), ANSWER_KEY)
        adjudicate_finding(
            self.db,
            self.make_finding(
                adjudication_id="adj-002",
                finding_id="finding-002",
                status=AdjudicationStatus.FALSE_POSITIVE,
                issue_id=None,
            ),
            ANSWER_KEY,
        )

        with self.assertRaises(ValueError):
            adjudicate_issue(
                self.db,
                self.make_issue(answer_key_version="2.0"),
                ANSWER_KEY,
            )

    def test_rejects_duplicate_pointing_to_another_duplicate(self):
        self.db.execute(
            """
            INSERT INTO review_findings (finding_id, attempt_id)
            VALUES ('finding-003', 'attempt-001')
            """
        )
        self.db.commit()

        adjudicate_finding(self.db, self.make_finding(), ANSWER_KEY)
        adjudicate_finding(
            self.db,
            self.make_finding(
                adjudication_id="adj-002",
                finding_id="finding-002",
                status=AdjudicationStatus.DUPLICATE,
                duplicate_of_finding_id="finding-001",
            ),
            ANSWER_KEY,
        )

        with self.assertRaises(ValueError):
            adjudicate_finding(
                self.db,
                self.make_finding(
                    adjudication_id="adj-003",
                    finding_id="finding-003",
                    status=AdjudicationStatus.DUPLICATE,
                    duplicate_of_finding_id="finding-002",
                ),
                ANSWER_KEY,
            )

    def test_unresolved_findings_do_not_grant_detected_credit_but_allow_unresolved_issue(self):
        adjudicate_finding(
            self.db,
            self.make_finding(
                status=AdjudicationStatus.UNRESOLVED,
                issue_id=None,
            ),
            ANSWER_KEY,
        )
        adjudicate_finding(
            self.db,
            self.make_finding(
                adjudication_id="adj-002",
                finding_id="finding-002",
                status=AdjudicationStatus.UNRESOLVED,
                issue_id=None,
            ),
            ANSWER_KEY,
        )

        with self.assertRaises(ValueError):
            adjudicate_issue(
                self.db,
                self.make_issue(status=IssueCoverageStatus.DETECTED),
                ANSWER_KEY,
            )

        adjudicate_issue(
            self.db,
            self.make_issue(status=IssueCoverageStatus.UNRESOLVED),
            ANSWER_KEY,
        )

        row = self.db.execute("SELECT status FROM issue_adjudications").fetchone()
        self.assertEqual(row["status"], "UNRESOLVED")


if __name__ == "__main__":
    unittest.main()
