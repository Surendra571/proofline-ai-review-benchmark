import unittest

from benchmark.models import (
    AttemptStatus,
    BenchmarkRun,
    ReviewAttempt,
    ReviewFinding,
    Severity,
)
from benchmark.storage import (
    complete_attempt,
    connect,
    create_attempt,
    create_run,
    get_attempt,
    get_findings,
    initialize_schema,
)


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        initialize_schema(self.db)

        self.run = BenchmarkRun(
            run_id="run-001",
            name="Initial two-reviewer experiment",
            created_at="2026-11-30T10:00:00+00:00",
        )

        create_run(self.db, self.run)

        self.attempt = ReviewAttempt(
            attempt_id="attempt-001",
            run_id="run-001",
            provider="reviewer-a",
            case_id="01",
            base_commit="abc123",
            head_commit="def456",
            context_label="code-only",
        )

        create_attempt(self.db, self.attempt)

    def tearDown(self):
        self.db.close()

    def test_attempt_is_persisted(self):
        result = get_attempt(self.db, "attempt-001")

        self.assertIsNotNone(result)
        self.assertEqual(result["provider"], "reviewer-a")
        self.assertEqual(result["case_id"], "01")
        self.assertEqual(result["status"], "pending")

    def test_original_review_and_findings_are_saved(self):
        finding = ReviewFinding(
            file_path="reports.py",
            line=42,
            severity=Severity.HIGH,
            message="Possible duplicate delivery.",
            confidence=0.95,
        )

        complete_attempt(
            db=self.db,
            attempt_id="attempt-001",
            status=AttemptStatus.COMPLETED,
            raw_review={"comments": ["Original AI comment"]},
            findings=[finding],
            completed_at="2026-11-30T10:05:00+00:00",
            model="test-model",
        )

        result = get_attempt(self.db, "attempt-001")
        findings = get_findings(self.db, "attempt-001")

        self.assertEqual(result["status"], "completed")
        self.assertEqual(
            result["raw_review"]["comments"][0],
            "Original AI comment",
        )
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["severity"], "high")

    def test_duplicate_attempt_is_rejected(self):
        duplicate = ReviewAttempt(
            attempt_id="attempt-002",
            run_id="run-001",
            provider="reviewer-a",
            case_id="01",
            base_commit="abc123",
            head_commit="def456",
            context_label="code-only",
        )

        with self.assertRaises(Exception):
            create_attempt(self.db, duplicate)

    def test_terminal_attempt_cannot_be_completed_twice(self):
        complete_attempt(
            db=self.db,
            attempt_id="attempt-001",
            status=AttemptStatus.COMPLETED,
            raw_review={"comments": []},
            findings=[],
            completed_at="2026-11-30T10:05:00+00:00",
        )

        with self.assertRaises(ValueError):
            complete_attempt(
                db=self.db,
                attempt_id="attempt-001",
                status=AttemptStatus.COMPLETED,
                raw_review={"comments": []},
                findings=[],
                completed_at="2026-11-30T10:06:00+00:00",
            )


if __name__ == "__main__":
    unittest.main()
