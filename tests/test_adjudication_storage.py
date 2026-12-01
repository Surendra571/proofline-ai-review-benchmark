import sqlite3
import unittest

from benchmark.adjudication import (
    AdjudicationStatus,
    FindingAdjudication,
    IssueCoverageStatus,
    ReferenceIssueAdjudication,
)
from benchmark.adjudication_storage import (
    create_finding_adjudication,
    create_issue_adjudication,
    get_finding_adjudication,
    get_issue_adjudication,
    initialize_adjudication_schema,
    list_finding_adjudications,
    list_issue_adjudications,
)


class AdjudicationStorageTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row

        self.db.execute(
            """
            CREATE TABLE review_attempts (
                attempt_id TEXT PRIMARY KEY
            )
            """
        )
        self.db.execute(
            "INSERT INTO review_attempts (attempt_id) VALUES (?)",
            ("attempt-001",),
        )
        self.db.commit()

        initialize_adjudication_schema(self.db)

    def tearDown(self):
        self.db.close()

    def make_finding_adjudication(self, **overrides):
        values = {
            "adjudication_id": "adj-001",
            "attempt_id": "attempt-001",
            "finding_id": "finding-001",
            "issue_id": "CASE-04-001",
            "status": AdjudicationStatus.TRUE_POSITIVE,
            "rationale": "Identifies the active workers querying the dropped column.",
            "adjudicator": "human-reviewer",
            "adjudicated_at": "2026-11-30T10:00:00+00:00",
            "answer_key_version": "1.0",
            "methodology_version": "1.0",
        }
        values.update(overrides)
        return FindingAdjudication(**values)

    def make_issue_adjudication(self, **overrides):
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

    def test_finding_adjudication_round_trip(self):
        original = self.make_finding_adjudication()
        create_finding_adjudication(self.db, original)

        actual = get_finding_adjudication(self.db, "adj-001")
        self.assertEqual(actual, original)

    def test_issue_adjudication_round_trip(self):
        original = self.make_issue_adjudication()
        create_issue_adjudication(self.db, original)

        actual = get_issue_adjudication(self.db, "issue-adj-001")
        self.assertEqual(actual, original)

    def test_unknown_finding_adjudication_returns_none(self):
        self.assertIsNone(get_finding_adjudication(self.db, "missing"))

    def test_unknown_issue_adjudication_returns_none(self):
        self.assertIsNone(get_issue_adjudication(self.db, "missing"))

    def test_unknown_attempt_is_rejected_for_finding(self):
        adjudication = self.make_finding_adjudication(
            adjudication_id="adj-unknown",
            attempt_id="missing-attempt",
        )
        with self.assertRaises(ValueError):
            create_finding_adjudication(self.db, adjudication)

    def test_unknown_attempt_is_rejected_for_issue(self):
        adjudication = self.make_issue_adjudication(
            adjudication_id="issue-unknown",
            attempt_id="missing-attempt",
        )
        with self.assertRaises(ValueError):
            create_issue_adjudication(self.db, adjudication)

    def test_duplicate_finding_decision_is_rejected(self):
        adjudication = self.make_finding_adjudication()
        create_finding_adjudication(self.db, adjudication)

        duplicate = self.make_finding_adjudication(adjudication_id="adj-002")
        with self.assertRaises(sqlite3.IntegrityError):
            create_finding_adjudication(self.db, duplicate)

    def test_duplicate_issue_decision_is_rejected(self):
        adjudication = self.make_issue_adjudication()
        create_issue_adjudication(self.db, adjudication)

        duplicate = self.make_issue_adjudication(adjudication_id="issue-adj-002")
        with self.assertRaises(sqlite3.IntegrityError):
            create_issue_adjudication(self.db, duplicate)

    def test_different_methodology_version_can_be_recorded(self):
        first = self.make_finding_adjudication()
        second = self.make_finding_adjudication(
            adjudication_id="adj-002",
            methodology_version="1.1",
        )

        create_finding_adjudication(self.db, first)
        create_finding_adjudication(self.db, second)

        results = list_finding_adjudications(
            self.db,
            "attempt-001",
        )
        self.assertEqual(len(results), 2)

    def test_lists_adjudications_for_attempt(self):
        create_finding_adjudication(
            self.db,
            self.make_finding_adjudication(),
        )
        create_issue_adjudication(
            self.db,
            self.make_issue_adjudication(),
        )

        findings = list_finding_adjudications(
            self.db,
            "attempt-001",
        )
        issues = list_issue_adjudications(
            self.db,
            "attempt-001",
        )

        self.assertEqual(len(findings), 1)
        self.assertEqual(len(issues), 1)

    def test_separate_tables_preserve_both_decision_types(self):
        create_finding_adjudication(
            self.db,
            self.make_finding_adjudication(),
        )
        create_issue_adjudication(
            self.db,
            self.make_issue_adjudication(status=IssueCoverageStatus.PARTIALLY_DETECTED),
        )

        finding = get_finding_adjudication(self.db, "adj-001")
        issue = get_issue_adjudication(self.db, "issue-adj-001")

        self.assertEqual(finding.status, AdjudicationStatus.TRUE_POSITIVE)
        self.assertEqual(
            issue.status,
            IssueCoverageStatus.PARTIALLY_DETECTED,
        )


if __name__ == "__main__":
    unittest.main()
