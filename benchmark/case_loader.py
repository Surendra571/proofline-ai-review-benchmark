from dataclasses import dataclass
from pathlib import Path

from benchmark.models import ReviewInput


class CaseLoadError(Exception):
    """Raised when a benchmark case is missing or invalid."""


@dataclass(frozen=True)
class BenchmarkCase:
    case_id: str
    title: str
    body: str
    patch: str
    evidence: str | None = None

    def to_review_input(
        self,
        base_commit: str,
        head_commit: str,
        context_label: str = "code-only",
    ) -> ReviewInput:
        return ReviewInput(
            case_id=self.case_id,
            title=self.title,
            body=self.body,
            patch=self.patch,
            base_commit=base_commit,
            head_commit=head_commit,
            context_label=context_label,
            evidence=self.evidence,
        )


def _read_required(path: Path) -> str:
    if not path.is_file():
        raise CaseLoadError(f"Required file is missing: {path}")

    content = path.read_text(encoding="utf-8")

    if not content.strip():
        raise CaseLoadError(f"Required file is empty: {path}")

    return content.strip()


def load_case(case_dir: Path) -> BenchmarkCase:
    if not case_dir.is_dir():
        raise CaseLoadError(f"Case directory does not exist: {case_dir}")

    case_id = case_dir.name

    if not case_id.isdigit():
        raise CaseLoadError(f"Case directory must have a numeric name: {case_id}")

    title = _read_required(case_dir / "title.txt")
    body = _read_required(case_dir / "body.md")
    patch = _read_required(case_dir / "change.patch")

    evidence_path = case_dir / "evidence.md"
    evidence = None

    if evidence_path.exists():
        evidence = _read_required(evidence_path)

    return BenchmarkCase(
        case_id=case_id,
        title=title,
        body=body,
        patch=patch,
        evidence=evidence,
    )


def load_cases(cases_dir: Path) -> list[BenchmarkCase]:
    if not cases_dir.is_dir():
        raise CaseLoadError(f"Cases directory does not exist: {cases_dir}")

    case_dirs = sorted(
        (path for path in cases_dir.iterdir() if path.is_dir() and path.name.isdigit()),
        key=lambda path: int(path.name),
    )

    if not case_dirs:
        raise CaseLoadError(f"No numbered cases found in: {cases_dir}")

    return [load_case(case_dir) for case_dir in case_dirs]
