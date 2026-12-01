from pathlib import Path
import tempfile
import unittest

from benchmark.adjudication import (
    AdjudicationStatus,
    FindingAdjudication,
    IssueCoverageStatus,
    ReferenceIssueAdjudication,
)
from benchmark.adjudication_service import adjudicate_finding, adjudicate_issue
from benchmark.adjudication_storage import initialize_adjudication_schema
from benchmark.answer_key_loader import load_answer_key
from benchmark.models import (
    AttemptStatus,
    BenchmarkRun,
    ReviewAttempt,
    ReviewFinding,
    Severity,
)
from benchmark.report_export import export_json, export_markdown
from benchmark.reporting import build_run_report
from benchmark.storage import (
    complete_attempt,
    connect,
    create_attempt,
    create_run,
    initialize_schema,
    start_attempt,
)


class ScoringReportIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        initialize_schema(self.db)
        initialize_adjudication_schema(self.db)

        create_run(
            self.db,
            BenchmarkRun(
                run_id="run-score-1",
                name="case-04-eval",
                created_at="2026-12-01T10:00:00+00:00",
            ),
        )
        create_attempt(
            self.db,
            ReviewAttempt(
                attempt_id="att-1",
                run_id="run-score-1",
                provider="openrouter",
                case_id="04",
                base_commit="base",
                head_commit="head",
                context_label="with-deployment-evidence",
                repeat_number=1,
            ),
        )
        start_attempt(self.db, "att-1", "2026-12-01T10:00:01+00:00")
        complete_attempt(
            self.db,
            attempt_id="att-1",
            status=AttemptStatus.COMPLETED,
            raw_review={"ok": True},
            findings=[
                ReviewFinding(
                    file_path="migrations/002_retire_format.sql",
                    message=(
                        "Per inventory-204, elm workers-17 still runs "
                        "SELECT id, legacy_format FROM deliveries WHERE delivered_at IS NULL."
                    ),
                    severity=Severity.HIGH,
                    line=1,
                    confidence=0.95,
                    rule_id="backward-compatibility",
                )
            ],
            completed_at="2026-12-01T10:00:02+00:00",
            model="openai/gpt-4o-mini",
        )

    def tearDown(self):
        self.db.close()

    def test_report_includes_pending_status_before_adjudication(self):
        report = build_run_report(
            self.db,
            "run-score-1",
            answer_keys_dir=Path("benchmark/answer_keys"),
        )
        attempt = report["case_reports"][0]["attempts"][0]
        self.assertEqual(attempt["evaluation_status"], "pending_adjudication")
        self.assertIsNone(attempt["evaluation"])

    def test_report_and_exports_include_score_and_adjudications(self):
        finding_id = self.db.execute(
            "SELECT finding_id FROM review_findings WHERE attempt_id = 'att-1'"
        ).fetchone()["finding_id"]

        answer_key = load_answer_key("benchmark/answer_keys/case-04.json", "04")
        adjudicate_finding(
            self.db,
            FindingAdjudication(
                adjudication_id="adj-1",
                attempt_id="att-1",
                finding_id=finding_id,
                issue_id="CASE-04-001",
                status=AdjudicationStatus.TRUE_POSITIVE,
                rationale="Matches active worker query in inventory-204.",
                adjudicator="human-reviewer",
                adjudicated_at="2026-12-01T10:01:00+00:00",
                answer_key_version="1.0",
                methodology_version="1.0",
            ),
            answer_key,
        )
        adjudicate_issue(
            self.db,
            ReferenceIssueAdjudication(
                adjudication_id="iadj-1",
                attempt_id="att-1",
                issue_id="CASE-04-001",
                status=IssueCoverageStatus.DETECTED,
                rationale="Detected with evidence.",
                adjudicator="human-reviewer",
                adjudicated_at="2026-12-01T10:01:30+00:00",
                answer_key_version="1.0",
                methodology_version="1.0",
            ),
            answer_key,
        )

        report = build_run_report(
            self.db,
            "run-score-1",
            answer_keys_dir=Path("benchmark/answer_keys"),
        )
        attempt = report["case_reports"][0]["attempts"][0]
        self.assertEqual(attempt["evaluation_status"], "scored")
        self.assertEqual(attempt["evaluation"]["total_score"], 100.0)
        self.assertEqual(len(attempt["finding_adjudications"]), 1)
        self.assertEqual(len(attempt["issue_adjudications"]), 1)

        with tempfile.TemporaryDirectory() as tmp:
            json_path = export_json(report, Path(tmp) / "report.json")
            md_path = export_markdown(report, Path(tmp) / "report.md")
            self.assertIn('"total_score": 100.0', json_path.read_text(encoding="utf-8"))
            md_text = md_path.read_text(encoding="utf-8")
            self.assertIn("Evaluation & Score", md_text)
            self.assertIn("100.0 / 100", md_text)
            self.assertIn("TRUE_POSITIVE", md_text)


if __name__ == "__main__":
    unittest.main()
