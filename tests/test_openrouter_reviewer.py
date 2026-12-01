import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from benchmark.models import ReviewInput, Severity
from providers.openrouter_reviewer import OpenRouterReviewer


class OpenRouterReviewerTests(unittest.TestCase):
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
            id="or_test_123",
            model="test-openrouter-model",
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=json.dumps(self.payload))
                )
            ],
        )

        self.client = Mock()
        self.client.chat.completions.create.return_value = self.response

        self.reviewer = OpenRouterReviewer(
            model="test-openrouter-model",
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

        self.assertEqual(self.reviewer.name, "openrouter")
        self.assertEqual(result.model, "test-openrouter-model")
        self.assertEqual(len(result.findings), 1)
        self.assertEqual(result.findings[0].severity, Severity.HIGH)
        self.assertEqual(result.findings[0].line, 1)

    def test_same_review_input_is_sent_to_api(self):
        self.reviewer.review(self.review_input)

        self.client.chat.completions.create.assert_called_once()
        call_kwargs = self.client.chat.completions.create.call_args.kwargs

        self.assertEqual(call_kwargs["model"], "test-openrouter-model")
        content = call_kwargs["messages"][0]["content"]
        self.assertIn(self.review_input.patch, content)
        self.assertIn(self.review_input.evidence, content)

    def test_empty_response_is_rejected(self):
        self.client.chat.completions.create.return_value.choices[0].message.content = ""

        with self.assertRaises(ValueError):
            self.reviewer.review(self.review_input)

    def test_reads_legacy_openrouter_env_keys(self):
        with (
            patch("providers.openai_compatible.load_dotenv"),
            patch.dict(
                os.environ,
                {
                    "openrouter.ai_API_KEY": "sk-or-test",
                    "OPENRouter_MODEL": "openai_router",
                },
                clear=True,
            ),
            patch("providers.openai_compatible.OpenAI") as mock_openai,
        ):
            reviewer = OpenRouterReviewer()

        self.assertEqual(reviewer.model, "openai_router")
        mock_openai.assert_called_once_with(
            api_key="sk-or-test",
            base_url="https://openrouter.ai/api/v1",
            timeout=60.0,
        )

    def test_rejects_non_positive_timeout(self):
        with self.assertRaises(ValueError):
            OpenRouterReviewer(
                model="test-openrouter-model",
                client=self.client,
                timeout=0,
            )


if __name__ == "__main__":
    unittest.main()
