import json
import tempfile
import unittest
from pathlib import Path

from benchmark.report_export import export_json, export_markdown


class ReportExportTests(unittest.TestCase):
    def setUp(self):
        self.raw_review = {
            "provider": "groq",
            "response_id": "response-test-123",
            "model": "openai/gpt-oss-120b",
            "response_text": '{"findings": []}',
        }

        self.attempt = {
            "attempt_id": "attempt-test-123",
            "provider": "groq",
            "status": "completed",
            "model": "openai/gpt-oss-120b",
            "error_message": None,
            "started_at": "2026-11-30T00:01:00+00:00",
            "completed_at": "2026-11-30T00:02:00+00:00",
            "case_id": "04",
            "base_commit": "dataset-case-04-base",
            "head_commit": "dataset-case-04-head",
            "context_label": "code-only",
            "repeat_number": 1,
            "settings": {
                "temperature": 0,
                "max_tokens": 2000,
            },
            "raw_review": self.raw_review,
            "findings": [
                {
                    "finding_id": "finding-test-123",
                    "file_path": "migrations/002_retire_format.sql",
                    "line": 1,
                    "severity": "high",
                    "message": "Active workers still query the legacy column.",
                    "confidence": 0.95,
                    "rule_id": "migration-compatibility",
                }
            ],
        }

        self.report = {
            "report_version": "1.1",
            "run_id": "test-run",
            "generated_at": "2026-11-30T00:00:00+00:00",
            "providers": ["groq", "openrouter"],
            "total_attempts": 1,
            "completed_attempts": 1,
            "failed_attempts": 0,
            "status_counts": {
                "completed": 1,
            },
            "case_reports": [
                {
                    "case_id": "04",
                    "attempts": [self.attempt],
                    "comparison": {
                        "summary": {
                            "shared_count": 0,
                            "unique_counts": {
                                "groq": 1,
                                "openrouter": 0,
                            },
                        },
                        "severity_counts": {
                            "groq": {"high": 1},
                            "openrouter": {},
                        },
                    },
                }
            ],
        }

    def test_exports_valid_json(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "reports" / "report.json"

            export_json(self.report, path)

            loaded = json.loads(path.read_text(encoding="utf-8"))

            self.assertEqual(loaded["run_id"], "test-run")
            self.assertEqual(
                loaded["case_reports"][0]["attempts"][0]["raw_review"],
                self.raw_review,
            )

    def test_exports_markdown(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "reports" / "report.md"

            export_markdown(self.report, path)

            content = path.read_text(encoding="utf-8")

            self.assertIn("# ReviewLab Benchmark Report", content)
            self.assertIn("Shared findings", content)
            self.assertIn("Methodology", content)

    def test_markdown_preserves_original_provider_response(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.md"

            export_markdown(self.report, path)

            content = path.read_text(encoding="utf-8")

            self.assertIn("Original reviewer response", content)
            self.assertIn("response-test-123", content)
            self.assertIn("Active workers still query the legacy column", content)

    def test_markdown_preserves_reproducibility_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.md"

            export_markdown(self.report, path)

            content = path.read_text(encoding="utf-8")

            self.assertIn("dataset-case-04-base", content)
            self.assertIn("dataset-case-04-head", content)
            self.assertIn("code-only", content)
            self.assertIn("Repeat number", content)

    def test_markdown_preserves_reviewer_settings(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.md"

            export_markdown(self.report, path)

            content = path.read_text(encoding="utf-8")

            self.assertIn("Reviewer settings", content)
            self.assertIn('"temperature": 0', content)
            self.assertIn('"max_tokens": 2000', content)

    def test_markdown_preserves_finding_traceability(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.md"

            export_markdown(self.report, path)

            content = path.read_text(encoding="utf-8")

            self.assertIn("finding-test-123", content)
            self.assertIn("migrations/002_retire_format.sql", content)
            self.assertIn("migration-compatibility", content)
            self.assertIn("0.95", content)


if __name__ == "__main__":
    unittest.main()
