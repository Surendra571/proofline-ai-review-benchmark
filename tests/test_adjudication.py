import unittest

from benchmark.adjudication import (
    AdjudicationStatus,
    FindingAdjudication,
    IssueCoverageStatus,
    ReferenceIssueAdjudication,
)


class FindingAdjudicationTests(unittest.TestCase):
    def make_adjudication(self, **overrides):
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

    def test_accepts_true_positive(self):
        result = self.make_adjudication()
        self.assertEqual(result.status, AdjudicationStatus.TRUE_POSITIVE)

    def test_accepts_partial_match(self):
        result = self.make_adjudication(status=AdjudicationStatus.PARTIAL_MATCH)
        self.assertEqual(result.issue_id, "CASE-04-001")

    def test_false_positive_does_not_reference_issue(self):
        result = self.make_adjudication(
            issue_id=None,
            status=AdjudicationStatus.FALSE_POSITIVE,
        )
        self.assertIsNone(result.issue_id)

    def test_true_positive_requires_issue_id(self):
        with self.assertRaises(ValueError):
            self.make_adjudication(issue_id=None)

    def test_partial_match_requires_issue_id(self):
        with self.assertRaises(ValueError):
            self.make_adjudication(
                issue_id=None,
                status=AdjudicationStatus.PARTIAL_MATCH,
            )

    def test_false_positive_rejects_issue_id(self):
        with self.assertRaises(ValueError):
            self.make_adjudication(status=AdjudicationStatus.FALSE_POSITIVE)

    def test_duplicate_requires_original_finding(self):
        with self.assertRaises(ValueError):
            self.make_adjudication(status=AdjudicationStatus.DUPLICATE)

    def test_duplicate_cannot_reference_itself(self):
        with self.assertRaises(ValueError):
            self.make_adjudication(
                status=AdjudicationStatus.DUPLICATE,
                duplicate_of_finding_id="finding-001",
            )

    def test_duplicate_accepts_original_finding(self):
        result = self.make_adjudication(
            status=AdjudicationStatus.DUPLICATE,
            duplicate_of_finding_id="finding-000",
        )
        self.assertEqual(
            result.duplicate_of_finding_id,
            "finding-000",
        )

    def test_rejects_timezone_naive_timestamp(self):
        with self.assertRaises(ValueError):
            self.make_adjudication(adjudicated_at="2026-11-30T10:00:00")

    def test_rejects_empty_rationale(self):
        with self.assertRaises(ValueError):
            self.make_adjudication(rationale=" ")


class ReferenceIssueAdjudicationTests(unittest.TestCase):
    def make_adjudication(self, **overrides):
        values = {
            "adjudication_id": "issue-adj-001",
            "attempt_id": "attempt-001",
            "issue_id": "CASE-04-001",
            "status": IssueCoverageStatus.DETECTED,
            "rationale": "The reviewer identified the expected issue.",
            "adjudicator": "human-reviewer",
            "adjudicated_at": "2026-11-30T10:00:00+00:00",
            "answer_key_version": "1.0",
            "methodology_version": "1.0",
        }
        values.update(overrides)
        return ReferenceIssueAdjudication(**values)

    def test_accepts_detected_issue(self):
        result = self.make_adjudication()
        self.assertEqual(result.status, IssueCoverageStatus.DETECTED)

    def test_accepts_partially_detected_issue(self):
        result = self.make_adjudication(status=IssueCoverageStatus.PARTIALLY_DETECTED)
        self.assertEqual(
            result.status,
            IssueCoverageStatus.PARTIALLY_DETECTED,
        )

    def test_accepts_missed_issue(self):
        result = self.make_adjudication(
            status=IssueCoverageStatus.MISSED,
            rationale="No finding identified the active worker query.",
        )
        self.assertEqual(result.status, IssueCoverageStatus.MISSED)

    def test_rejects_empty_issue_id(self):
        with self.assertRaises(ValueError):
            self.make_adjudication(issue_id="")

    def test_rejects_invalid_status(self):
        with self.assertRaises(ValueError):
            self.make_adjudication(status="DETECTED")


if __name__ == "__main__":
    unittest.main()
