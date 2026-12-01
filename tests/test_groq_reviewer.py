import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from benchmark.cli import build_reviewers
from benchmark.models import ReviewInput, Severity
from providers.groq_reviewer import GroqReviewer


class GroqReviewerTests(unittest.TestCase):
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
                    "confidence": 0.96,
                    "rule_id": "deployment-compatibility",
                }
            ],
        }

        self.response = SimpleNamespace(
            id="groq_test_123",
            model="test-groq-model",
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=json.dumps(self.payload))
                )
            ],
        )

        self.client = Mock()
        self.client.chat.completions.create.return_value = self.response

        self.reviewer = GroqReviewer(
            model="test-groq-model",
            client=self.client,
        )

    def test_request_settings_are_sent_to_api_and_exclude_credentials(self):
        settings = self.reviewer.settings

        self.reviewer.review(self.review_input)

        call_kwargs = self.client.chat.completions.create.call_args.kwargs

        self.assertEqual(call_kwargs["temperature"], settings["temperature"])
        self.assertEqual(
            call_kwargs["response_format"],
            settings["response_format"],
        )
        self.assertNotIn("api_key", settings)
        self.assertNotIn("api_key", call_kwargs)

    def test_successful_review_returns_normalized_findings(self):
        result = self.reviewer.review(self.review_input)

        self.assertEqual(self.reviewer.name, "groq")
        self.assertEqual(result.model, "test-groq-model")
        self.assertEqual(len(result.findings), 1)
        self.assertEqual(result.findings[0].severity, Severity.HIGH)

    def test_empty_response_is_rejected(self):
        self.client.chat.completions.create.return_value.choices[0].message.content = ""

        with self.assertRaises(ValueError):
            self.reviewer.review(self.review_input)

    def test_cli_build_reviewers_selects_configured_openrouter_and_groq(self):
        with (
            patch("benchmark.cli.load_dotenv"),
            patch("providers.openai_compatible.load_dotenv"),
            patch.dict(
                os.environ,
                {
                    "openrouter.ai_API_KEY": "sk-or-test",
                    "OPENRouter_MODEL": "openai_router",
                    "GROQ_API_KEY": "gsk_test",
                    "GROQ_MODEL": "gemini_model",
                },
                clear=True,
            ),
            patch("providers.openai_compatible.OpenAI"),
        ):
            reviewers = build_reviewers()

        self.assertEqual([r.name for r in reviewers], ["openrouter", "groq"])


if __name__ == "__main__":
    unittest.main()
