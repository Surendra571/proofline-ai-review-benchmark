import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from benchmark.models import ReviewInput, Severity
from providers.openai_reviewer import OpenAIReviewer


class OpenAIReviewerTests(unittest.TestCase):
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
                    "confidence": 0.98,
                    "rule_id": "deployment-compatibility",
                }
            ],
        }

        self.response = SimpleNamespace(
            id="resp_test_123",
            model="test-model",
            output_text=json.dumps(self.payload),
        )

        self.client = Mock()
        self.client.responses.create.return_value = self.response

        self.reviewer = OpenAIReviewer(
            model="test-model",
            client=self.client,
        )

    def test_successful_review_returns_normalized_findings(self):
        result = self.reviewer.review(self.review_input)

        self.assertEqual(self.reviewer.name, "openai")
        self.assertEqual(result.model, "test-model")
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
            result.raw_review["response_id"],
            "resp_test_123",
        )
        self.assertEqual(
            result.raw_review["response_text"],
            self.response.output_text,
        )

    def test_same_review_input_is_sent_to_api(self):
        self.reviewer.review(self.review_input)

        self.client.responses.create.assert_called_once()

        call_args = self.client.responses.create.call_args

        self.assertEqual(call_args.kwargs["model"], "test-model")
        self.assertIn(
            self.review_input.patch,
            call_args.kwargs["input"],
        )
        self.assertIn(
            self.review_input.evidence,
            call_args.kwargs["input"],
        )

    def test_empty_response_is_rejected(self):
        self.client.responses.create.return_value.output_text = ""

        with self.assertRaises(ValueError):
            self.reviewer.review(self.review_input)


if __name__ == "__main__":
    unittest.main()
