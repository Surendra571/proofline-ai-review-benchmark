import unittest

from benchmark.models import (
    BenchmarkRun,
    ReviewFinding,
    ReviewInput,
    ReviewerOutput,
    Severity,
)
from benchmark.runner import run_case
from benchmark.storage import (
    connect,
    create_run,
    get_attempt,
    get_findings,
    initialize_schema,
)


class FakeReviewer:
    def __init__(self, provider_name):
        self._name = provider_name
        self.received_input = None

    @property
    def name(self):
        return self._name

    def review(self, review_input):
        self.received_input = review_input

        return ReviewerOutput(
            raw_review={
                "provider": self.name,
                "comments": ["Potential issue found"],
            },
            findings=[
                ReviewFinding(
                    file_path="reports.py",
                    line=42,
                    severity=Severity.HIGH,
                    message="Potential duplicate delivery.",
                    confidence=0.95,
                )
            ],
            model="fake-model",
        )


class FailingReviewer:
    @property
    def name(self):
        return "reviewer-failing"

    def review(self, review_input):
        raise TimeoutError("Provider request timed out")


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        initialize_schema(self.db)

        create_run(
            self.db,
            BenchmarkRun(
                run_id="run-002",
                name="Two reviewer comparison",
                created_at="2026-11-30T10:00:00+00:00",
            ),
        )

        self.review_input = ReviewInput(
            case_id="01",
            title="Page report history",
            body="Add pagination to report history.",
            patch="diff --git a/reports.py b/reports.py",
            base_commit="abc123",
            head_commit="def456",
            context_label="code-only",
        )

    def tearDown(self):
        self.db.close()

    def test_two_reviewers_receive_same_input(self):
        reviewer_a = FakeReviewer("reviewer-a")
        reviewer_b = FakeReviewer("reviewer-b")

        results = run_case(
            db=self.db,
            run_id="run-002",
            review_input=self.review_input,
            reviewers=[reviewer_a, reviewer_b],
        )

        self.assertEqual(len(results), 2)
        self.assertEqual(
            reviewer_a.received_input,
            reviewer_b.received_input,
        )
        self.assertTrue(all(item["status"] == "completed" for item in results))

    def test_successful_review_is_persisted(self):
        reviewer = FakeReviewer("reviewer-a")

        results = run_case(
            db=self.db,
            run_id="run-002",
            review_input=self.review_input,
            reviewers=[reviewer],
        )

        attempt = get_attempt(self.db, results[0]["attempt_id"])
        findings = get_findings(self.db, results[0]["attempt_id"])

        self.assertEqual(attempt["status"], "completed")
        self.assertEqual(attempt["model"], "fake-model")
        self.assertEqual(len(findings), 1)

    def test_provider_failure_does_not_stop_next_reviewer(self):
        successful_reviewer = FakeReviewer("reviewer-a")
        failing_reviewer = FailingReviewer()

        results = run_case(
            db=self.db,
            run_id="run-002",
            review_input=self.review_input,
            reviewers=[
                failing_reviewer,
                successful_reviewer,
            ],
        )

        self.assertEqual(results[0]["status"], "failed")
        self.assertEqual(results[1]["status"], "completed")

        failed_attempt = get_attempt(
            self.db,
            results[0]["attempt_id"],
        )

        self.assertEqual(failed_attempt["status"], "failed")
        self.assertIn(
            "timed out",
            failed_attempt["error_message"],
        )

    def test_empty_reviewer_list_is_rejected(self):
        with self.assertRaises(ValueError):
            run_case(
                db=self.db,
                run_id="run-002",
                review_input=self.review_input,
                reviewers=[],
            )

    def test_duplicate_reviewer_names_are_rejected(self):
        with self.assertRaises(ValueError):
            run_case(
                db=self.db,
                run_id="run-002",
                review_input=self.review_input,
                reviewers=[
                    FakeReviewer("same-provider"),
                    FakeReviewer("same-provider"),
                ],
            )


if __name__ == "__main__":
    unittest.main()
