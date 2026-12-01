import unittest

from benchmark.models import (
    BenchmarkRun,
    ReviewAttempt,
    ReviewFinding,
    AttemptStatus,
    Severity,
)
from benchmark.storage import (
    connect,
    initialize_schema,
    create_run,
    create_attempt,
    start_attempt,
    complete_attempt,
)
from benchmark.reporting import build_run_report


class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        initialize_schema(self.db)

        self.run_id = "test-run"

        create_run(
            self.db,
            BenchmarkRun(
                run_id=self.run_id,
                name="Reporting test",
                created_at="2026-11-30T00:00:00+00:00",
            ),
        )

    def tearDown(self):
        self.db.close()

    def add_attempt(
        self,
        provider,
        status=AttemptStatus.COMPLETED,
        repeat_number=1,
        settings=None,
        raw_review=None,
        context_label="code-only",
    ):
        attempt_id = f"attempt-{provider}-{repeat_number}"

        attempt = ReviewAttempt(
            attempt_id=attempt_id,
            run_id=self.run_id,
            provider=provider,
            case_id="04",
            base_commit="base-test",
            head_commit="head-test",
            context_label=context_label,
            repeat_number=repeat_number,
            settings=settings or {"temperature": 0},
        )

        create_attempt(self.db, attempt)

        start_attempt(
            self.db,
            attempt_id,
            "2026-11-30T00:01:00+00:00",
        )

        findings = []

        if status == AttemptStatus.COMPLETED:
            findings = [
                ReviewFinding(
                    file_path="src/delivery.py",
                    message="Missing validation for legacy delivery format",
                    severity=Severity.HIGH,
                    line=25,
                )
            ]

        complete_attempt(
            db=self.db,
            attempt_id=attempt_id,
            status=status,
            raw_review=raw_review or {"findings": []},
            findings=findings,
            completed_at="2026-11-30T00:02:00+00:00",
            model="test-model",
            error_message=(
                "Simulated attempt error" if status == AttemptStatus.FAILED else None
            ),
        )

        return attempt_id

    def test_builds_report_for_two_providers(self):
        self.add_attempt("openai")
        self.add_attempt("gemini")

        report = build_run_report(self.db, self.run_id)

        self.assertEqual(report["total_attempts"], 2)
        self.assertEqual(report["completed_attempts"], 2)
        self.assertEqual(report["failed_attempts"], 0)
        self.assertEqual(len(report["case_reports"]), 1)

        comparison = report["case_reports"][0]["comparison"]

        self.assertEqual(comparison["summary"]["shared_count"], 1)

    def test_unknown_run_is_rejected(self):
        with self.assertRaises(ValueError):
            build_run_report(self.db, "missing-run")

    def test_preserves_raw_review_and_settings(self):
        raw_review = {
            "findings": [
                {
                    "file": "src/delivery.py",
                    "severity": "high",
                    "message": "Unsafe migration",
                }
            ],
            "provider_response_id": "response-123",
        }

        settings = {
            "temperature": 0,
            "max_tokens": 2000,
        }

        self.add_attempt(
            "openai",
            settings=settings,
            raw_review=raw_review,
        )
        self.add_attempt(
            "gemini",
            settings=settings,
            raw_review=raw_review,
        )

        report = build_run_report(self.db, self.run_id)

        attempts = report["case_reports"][0]["attempts"]

        for attempt in attempts:
            self.assertEqual(attempt["raw_review"], raw_review)
            self.assertEqual(attempt["settings"], settings)

    def test_preserves_reproducibility_metadata(self):
        self.add_attempt(
            "openai",
            repeat_number=2,
            context_label="deployment-evidence",
        )
        self.add_attempt(
            "gemini",
            repeat_number=2,
            context_label="deployment-evidence",
        )

        report = build_run_report(self.db, self.run_id)

        attempts = report["case_reports"][0]["attempts"]

        for attempt in attempts:
            self.assertEqual(attempt["base_commit"], "base-test")
            self.assertEqual(attempt["head_commit"], "head-test")
            self.assertEqual(
                attempt["context_label"],
                "deployment-evidence",
            )
            self.assertEqual(attempt["repeat_number"], 2)

    def test_counts_all_terminal_statuses(self):
        self.add_attempt("provider-completed")
        self.add_attempt(
            "provider-failed",
            status=AttemptStatus.FAILED,
        )
        self.add_attempt(
            "provider-quota",
            status=AttemptStatus.QUOTA_EXCEEDED,
        )
        self.add_attempt(
            "provider-skipped",
            status=AttemptStatus.SKIPPED,
        )

        report = build_run_report(self.db, self.run_id)

        self.assertEqual(report["total_attempts"], 4)
        self.assertEqual(report["completed_attempts"], 1)
        self.assertEqual(report["failed_attempts"], 1)

        self.assertEqual(
            report["status_counts"],
            {
                "completed": 1,
                "failed": 1,
                "quota_exceeded": 1,
                "skipped": 1,
            },
        )


if __name__ == "__main__":
    unittest.main()
