from typing import Protocol

from benchmark.models import ReviewInput, ReviewerOutput


class Reviewer(Protocol):
    """Common interface implemented by every AI code reviewer."""

    @property
    def name(self) -> str:
        """Return a stable provider identifier."""
        ...

    def review(self, review_input: ReviewInput) -> ReviewerOutput:
        """Review one code change and return normalized findings."""
        ...
