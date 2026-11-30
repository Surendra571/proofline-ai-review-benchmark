import os
from typing import Any

from dotenv import load_dotenv
from google import genai

from benchmark.models import ReviewerOutput, ReviewInput
from providers.common import (
    REVIEW_SCHEMA,
    build_review_prompt,
    decode_review_json,
    parse_review_payload,
)


class GeminiReviewer:
    """AI code reviewer backed by the Google Gemini API."""

    def __init__(
        self,
        model: str | None = None,
        client: Any | None = None,
    ):
        load_dotenv()

        self.model = model or os.getenv("GEMINI_MODEL")

        if not self.model:
            raise ValueError("GEMINI_MODEL is not configured")

        api_key = os.getenv("GEMINI_API_KEY")

        if client is None:
            if not api_key:
                raise ValueError("GEMINI_API_KEY is not configured")
            client = genai.Client(api_key=api_key)

        self.client = client

    @property
    def name(self) -> str:
        return "gemini"

    def review(self, review_input: ReviewInput) -> ReviewerOutput:
        prompt = build_review_prompt(review_input)

        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_json_schema": REVIEW_SCHEMA,
                "temperature": 0,
            },
        )

        response_text = response.text

        if not response_text:
            raise ValueError("Gemini returned an empty response or blocked the request")

        payload = decode_review_json(response_text)
        findings = parse_review_payload(payload)

        raw_review = {
            "provider": self.name,
            "model": getattr(response, "model_version", self.model),
            "response_text": response_text,
            "parsed_response": payload,
        }

        return ReviewerOutput(
            raw_review=raw_review,
            findings=findings,
            model=getattr(response, "model_version", self.model),
        )
