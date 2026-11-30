import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from benchmark.models import ReviewInput, Severity
from providers.gemini_reviewer import GeminiReviewer


class GeminiReviewerTests(unittest.TestCase):
    def setUp(self):
        self.review_input = ReviewInput(
            case_id="04",
            title="Retire the legacy delivery column",
            body="Remove the legacy report format column.",
            patch="ALTER TABLE deliveries DROP COLUMN legacy_format;",
            base_commit="base123",
            head_commit="head456",
            context_label="with-deployment-evidence",
            evidence="Worker revision workers-17 reads legacy_format.",
        )

        self.payload = {
            "summary": "Potential deployment compatibility issue.",
            "findings": [
                {
                    "file_path": "migrations/002_retire_format.sql",
                    "message": (
                        "An active worker still reads legacy_format. "
                        "The migration may break its polling query."
                    ),
                    "severity": "high",
                    "line": 1,
                    "confidence": 0.97,
                    "rule_id": "deployment-compatibility",
                }
            ],
        }

        self.response = SimpleNamespace(
            text=json.dumps(self.payload),
            model_version="test-gemini-model",
        )

        self.client = Mock()
        self.client.models.generate_content.return_value = self.response

        self.reviewer = GeminiReviewer(
            model="test-gemini-model",
            client=self.client,
        )

    def test_successful_review_returns_normalized_findings(self):
        result = self.reviewer.review(self.review_input)

        self.assertEqual(self.reviewer.name, "gemini")
        self.assertEqual(result.model, "test-gemini-model")
        self.assertEqual(len(result.findings), 1)

        finding = result.findings[0]

        self.assertEqual(
            finding.file_path,
            "migrations/002_retire_format.sql",
        )
        self.assertEqual(finding.severity, Severity.HIGH)
        self.assertEqual(finding.line, 1)

    def test_original_response_is_preserved(self):
        result = self.reviewer.review(self.review_input)

        self.assertEqual(
            result.raw_review["response_text"],
            self.response.text,
        )
        self.assertEqual(
            result.raw_review["provider"],
            "gemini",
        )

    def test_same_review_input_is_sent_to_api(self):
        self.reviewer.review(self.review_input)

        self.client.models.generate_content.assert_called_once()

        call_args = self.client.models.generate_content.call_args

        self.assertEqual(
            call_args.kwargs["model"],
            "test-gemini-model",
        )
        self.assertIn(
            self.review_input.patch,
            call_args.kwargs["contents"],
        )
        self.assertIn(
            self.review_input.evidence,
            call_args.kwargs["contents"],
        )

        config = call_args.kwargs["config"]
        self.assertEqual(
            config["response_mime_type"],
            "application/json",
        )
        self.assertEqual(config["temperature"], 0)

    def test_empty_response_is_rejected(self):
        self.client.models.generate_content.return_value.text = ""

        with self.assertRaises(ValueError):
            self.reviewer.review(self.review_input)


if __name__ == "__main__":
    unittest.main()
