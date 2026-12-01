import os
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

from benchmark.models import ReviewerOutput, ReviewInput
from providers.common import (
    REVIEW_SCHEMA,
    build_review_prompt,
    decode_review_json,
    parse_review_payload,
)


def first_env(*names: str) -> str | None:
    """Return the first non-empty environment variable value from names."""
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


class OpenAICompatibleReviewer:
    """Base reviewer for OpenAI-compatible Chat Completions providers."""

    provider_name: str = ""
    display_name: str = ""
    base_url: str = ""
    model_env_vars: tuple[str, ...] = ()
    api_key_env_vars: tuple[str, ...] = ()

    def __init__(
        self,
        model: str | None = None,
        client: Any | None = None,
        timeout: float | None = None,
    ):
        load_dotenv()

        self.model = model or first_env(*self.model_env_vars)

        if not self.model:
            raise ValueError(f"{self.model_env_vars[0]} is not configured")

        if timeout is None:
            raw_timeout = os.getenv("REVIEWLAB_REQUEST_TIMEOUT", "60")
            try:
                timeout = float(raw_timeout)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid REVIEWLAB_REQUEST_TIMEOUT: {raw_timeout!r}"
                ) from exc

        if timeout <= 0:
            raise ValueError("Request timeout must be positive")

        self.timeout = timeout

        if client is None:
            api_key = first_env(*self.api_key_env_vars)
            if not api_key:
                raise ValueError(f"{self.api_key_env_vars[0]} is not configured")
            client = OpenAI(
                api_key=api_key,
                base_url=self.base_url,
                timeout=self.timeout,
            )

        self.client = client

    @property
    def name(self) -> str:
        return self.provider_name

    @property
    def settings(self) -> dict[str, Any]:
        """Return the non-secret generation settings used by this reviewer."""
        return {
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "code_review",
                    "strict": True,
                    "schema": REVIEW_SCHEMA,
                },
            },
        }

    def review(self, review_input: ReviewInput) -> ReviewerOutput:
        prompt = build_review_prompt(review_input)

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            **self.settings,
        )

        choices = getattr(response, "choices", None) or []
        message = choices[0].message if choices else None
        response_text = getattr(message, "content", None)

        if not response_text:
            raise ValueError(
                f"{self.display_name} returned an empty response or refused the request"
            )

        payload = decode_review_json(response_text)
        findings = parse_review_payload(payload)

        raw_review = {
            "provider": self.name,
            "response_id": getattr(response, "id", None),
            "model": getattr(response, "model", self.model),
            "response_text": response_text,
            "parsed_response": payload,
        }

        return ReviewerOutput(
            raw_review=raw_review,
            findings=findings,
            model=getattr(response, "model", self.model),
        )
