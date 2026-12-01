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


class OpenAIReviewer:
    """AI code reviewer backed by the OpenAI Responses API."""

    def __init__(
        self,
        model: str | None = None,
        client: Any | None = None,
    ):
        load_dotenv()

        self.model = model or os.getenv("OPENAI_MODEL")

        if not self.model:
            raise ValueError("OPENAI_MODEL is not configured")

        api_key = os.getenv("OPENAI_API_KEY")

        if client is None:
            if not api_key:
                raise ValueError("OPENAI_API_KEY is not configured")
            client = OpenAI(api_key=api_key)

        self.client = client

    @property
    def name(self) -> str:
        return "openai"

    def review(self, review_input: ReviewInput) -> ReviewerOutput:
        prompt = build_review_prompt(review_input)

        response = self.client.responses.create(
            model=self.model,
            input=prompt,
            text={
                "format": {
                    "type": "json_schema",
                    "name": "code_review",
                    "strict": True,
                    "schema": REVIEW_SCHEMA,
                }
            },
        )

        response_text = response.output_text

        if not response_text:
            raise ValueError("OpenAI returned an empty response or refused the request")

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
