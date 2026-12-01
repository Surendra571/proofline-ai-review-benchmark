import unittest

from benchmark.models import (
    AttemptStatus,
    BenchmarkRun,
    ReviewInput,
    ReviewerOutput,
)
from benchmark.runner import run_case
from benchmark.snapshots import (
    serialize_snapshot,
    verify_snapshot,
)
from benchmark.storage import (
    connect,
    create_run,
    get_attempt,
    initialize_schema,
    list_attempts,
)


class FakeReviewer:
    def __init__(
        self,
        provider_name="fake-provider",
        model="fake-model",
        settings=None,
    ):
        self.provider_name = provider_name
        self.model = model
        self.settings = settings or {"temperature": 0}
        self.received_inputs = []

    def review(self, review_input):
        self.received_inputs.append(review_input)

        return ReviewerOutput(
            raw_review={
                "summary": "No critical issues found.",
                "findings": [],
            },
            findings=[],
            model=self.model,
        )


class FailingReviewer(FakeReviewer):
    def review(self, review_input):
        self.received_inputs.append(review_input)
        raise RuntimeError("Simulated provider failure")


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        initialize_schema(self.db)

        self.run = BenchmarkRun(
            run_id="test-run",
            name="Runner test",
            created_at="2026-11-30T08:00:00+00:00",
        )
        create_run(self.db, self.run)

        self.review_input = ReviewInput(
            case_id="04",
            title="Retire the legacy delivery column",
            body=("Remove the legacy report format column from the deliveries table."),
            patch=("ALTER TABLE deliveries DROP COLUMN legacy_format;"),
            base_commit="base-v1",
            head_commit="head-v1",
            context_label="deployment-evidence-inventory-204",
            evidence=("Worker workers-17 still queries legacy_format."),
        )

        self.reviewer = FakeReviewer()

        self.second_reviewer = FakeReviewer(
            provider_name="second-provider",
            model="second-model",
        )

    def tearDown(self):
        self.db.close()

    def test_empty_reviewer_list_is_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "At least one reviewer",
        ):
            run_case(
                self.db,
                self.run.run_id,
                self.review_input,
                [],
            )

    def test_duplicate_reviewer_names_are_rejected(self):
        duplicate = FakeReviewer(
            provider_name=self.reviewer.provider_name,
        )

        with self.assertRaisesRegex(
            ValueError,
            "Reviewer names must be unique",
        ):
            run_case(
                self.db,
                self.run.run_id,
                self.review_input,
                [self.reviewer, duplicate],
            )

    def test_invalid_repeat_number_is_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "Repeat number must be at least 1",
        ):
            run_case(
                self.db,
                self.run.run_id,
                self.review_input,
                [self.reviewer],
                repeat_number=0,
            )

    def test_successful_review_is_persisted(self):
        results = run_case(
            self.db,
            self.run.run_id,
            self.review_input,
            [self.reviewer],
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0]["status"],
            AttemptStatus.COMPLETED.value,
        )

        attempt = get_attempt(
            self.db,
            results[0]["attempt_id"],
        )

        self.assertEqual(
            attempt["status"],
            AttemptStatus.COMPLETED.value,
        )
        self.assertEqual(attempt["provider"], "fake-provider")
        self.assertEqual(attempt["model"], "fake-model")
        self.assertEqual(
            attempt["settings"],
            {"temperature": 0},
        )
        self.assertIsNotNone(attempt["raw_review"])

    def test_same_input_is_passed_to_all_reviewers(self):
        run_case(
            self.db,
            self.run.run_id,
            self.review_input,
            [self.reviewer, self.second_reviewer],
        )

        self.assertEqual(
            self.reviewer.received_inputs[0],
            self.review_input,
        )
        self.assertEqual(
            self.second_reviewer.received_inputs[0],
            self.review_input,
        )

    def test_provider_failure_does_not_stop_next_reviewer(self):
        failing_reviewer = FailingReviewer(
            provider_name="failing-provider",
        )

        results = run_case(
            self.db,
            self.run.run_id,
            self.review_input,
            [failing_reviewer, self.second_reviewer],
        )

        self.assertEqual(len(results), 2)

        self.assertEqual(
            results[0]["status"],
            AttemptStatus.FAILED.value,
        )
        self.assertEqual(
            results[1]["status"],
            AttemptStatus.COMPLETED.value,
        )

        failed_attempt = get_attempt(
            self.db,
            results[0]["attempt_id"],
        )

        self.assertEqual(
            failed_attempt["status"],
            AttemptStatus.FAILED.value,
        )
        self.assertIn(
            "Simulated provider failure",
            failed_attempt["error_message"],
        )

    def test_runner_persists_input_snapshot(self):
        results = run_case(
            self.db,
            self.run.run_id,
            self.review_input,
            [self.reviewer],
        )

        attempt = get_attempt(
            self.db,
            results[0]["attempt_id"],
        )

        snapshot = attempt["input_snapshot"]

        self.assertIsNotNone(snapshot)
        self.assertEqual(
            snapshot["case_id"],
            self.review_input.case_id,
        )
        self.assertEqual(
            snapshot["title"],
            self.review_input.title,
        )
        self.assertEqual(
            snapshot["patch"],
            self.review_input.patch,
        )
        self.assertEqual(
            snapshot["evidence"],
            self.review_input.evidence,
        )

        snapshot_json = serialize_snapshot(snapshot)

        self.assertTrue(
            verify_snapshot(
                snapshot_json,
                attempt["input_snapshot_sha256"],
            )
        )

    def test_all_provider_attempts_share_same_snapshot(self):
        results = run_case(
            self.db,
            self.run.run_id,
            self.review_input,
            [self.reviewer, self.second_reviewer],
        )

        self.assertEqual(len(results), 2)

        first_attempt = get_attempt(
            self.db,
            results[0]["attempt_id"],
        )
        second_attempt = get_attempt(
            self.db,
            results[1]["attempt_id"],
        )

        self.assertEqual(
            first_attempt["input_snapshot"],
            second_attempt["input_snapshot"],
        )

        self.assertEqual(
            first_attempt["input_snapshot_sha256"],
            second_attempt["input_snapshot_sha256"],
        )

    def test_failed_provider_attempt_also_keeps_snapshot(self):
        failing_reviewer = FailingReviewer(
            provider_name="failing-provider",
        )

        results = run_case(
            self.db,
            self.run.run_id,
            self.review_input,
            [failing_reviewer],
        )

        attempt = get_attempt(
            self.db,
            results[0]["attempt_id"],
        )

        self.assertEqual(
            attempt["status"],
            AttemptStatus.FAILED.value,
        )
        self.assertIsNotNone(attempt["input_snapshot"])
        self.assertIsNotNone(
            attempt["input_snapshot_sha256"],
        )

        self.assertTrue(
            verify_snapshot(
                serialize_snapshot(attempt["input_snapshot"]),
                attempt["input_snapshot_sha256"],
            )
        )

    def test_snapshot_prompt_matches_prompt_builder(self):
        from providers.common import build_review_prompt

        results = run_case(
            self.db,
            self.run.run_id,
            self.review_input,
            [self.reviewer],
        )

        attempt = get_attempt(
            self.db,
            results[0]["attempt_id"],
        )

        self.assertEqual(
            attempt["input_snapshot"]["rendered_prompt"],
            build_review_prompt(self.review_input),
        )

    def test_all_attempts_have_snapshot_hashes(self):
        run_case(
            self.db,
            self.run.run_id,
            self.review_input,
            [self.reviewer, self.second_reviewer],
        )

        attempts = list_attempts(
            self.db,
            self.run.run_id,
        )

        self.assertEqual(len(attempts), 2)

        for attempt in attempts:
            self.assertIsNotNone(attempt["input_snapshot_json"])
            self.assertIsNotNone(attempt["input_snapshot_sha256"])

    def test_quota_error_is_recorded_as_quota_exceeded(self):
        class QuotaError(Exception):
            status_code = 429

        class QuotaFailingReviewer(FakeReviewer):
            def review(self, review_input):
                self.received_inputs.append(review_input)
                raise QuotaError("Rate limit exceeded")

        quota_reviewer = QuotaFailingReviewer(provider_name="quota-provider")

        results = run_case(
            self.db,
            self.run.run_id,
            self.review_input,
            [quota_reviewer],
        )

        self.assertEqual(results[0]["status"], AttemptStatus.QUOTA_EXCEEDED.value)
        attempt = get_attempt(self.db, results[0]["attempt_id"])
        self.assertEqual(attempt["status"], AttemptStatus.QUOTA_EXCEEDED.value)


if __name__ == "__main__":
    unittest.main()
