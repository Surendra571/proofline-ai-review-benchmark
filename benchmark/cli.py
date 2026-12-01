import argparse
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from benchmark.case_loader import CaseLoadError, load_case, load_cases
from benchmark.models import BenchmarkRun
from benchmark.runner import run_case
from benchmark.reporting import build_run_report
from benchmark.report_export import export_json, export_markdown
from benchmark.storage import (
    connect,
    create_run,
    initialize_schema,
)
from dotenv import load_dotenv

from providers.openai_compatible import first_env
from providers.openai_reviewer import OpenAIReviewer
from providers.gemini_reviewer import GeminiReviewer
from providers.openrouter_reviewer import OpenRouterReviewer
from providers.groq_reviewer import GroqReviewer


PROVIDER_FACTORIES = {
    "openai": (OpenAIReviewer, ("OPENAI_API_KEY",), ("OPENAI_MODEL",)),
    "gemini": (GeminiReviewer, ("GEMINI_API_KEY",), ("GEMINI_MODEL",)),
    "openrouter": (
        OpenRouterReviewer,
        ("OPENROUTER_API_KEY", "openrouter.ai_API_KEY"),
        ("OPENROUTER_MODEL", "OPENRouter_MODEL"),
    ),
    "groq": (GroqReviewer, ("GROQ_API_KEY",), ("GROQ_MODEL",)),
}


def build_reviewers(selected: list[str] | None = None) -> list:
    """Instantiate either the requested providers or all configured providers."""
    load_dotenv()

    if selected:
        reviewers = []
        for provider_name in selected:
            entry = PROVIDER_FACTORIES.get(provider_name.lower())
            if entry is None:
                supported = ", ".join(PROVIDER_FACTORIES)
                raise ValueError(
                    f"Unknown provider '{provider_name}'. Supported: {supported}"
                )
            factory, _, _ = entry
            reviewers.append(factory())
        return reviewers

    reviewers = []
    for factory, key_vars, model_vars in PROVIDER_FACTORIES.values():
        if first_env(*key_vars) and first_env(*model_vars):
            reviewers.append(factory())

    if not reviewers:
        raise ValueError(
            "No reviewers configured. Set API keys and models in .env or pass --providers."
        )

    return reviewers


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reviewlab",
        description="Reproducible AI code review benchmark",
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    list_parser = subparsers.add_parser(
        "list-cases",
        help="List available benchmark cases",
    )
    list_parser.add_argument(
        "--cases-dir",
        type=Path,
        default=Path("cases"),
    )

    show_parser = subparsers.add_parser(
        "show-case",
        help="Inspect one benchmark case",
    )
    show_parser.add_argument("case_id")
    show_parser.add_argument(
        "--cases-dir",
        type=Path,
        default=Path("cases"),
    )

    run_parser = subparsers.add_parser(
        "run-case",
        help="Run a case against configured AI reviewers",
    )
    run_parser.add_argument("case_id")
    run_parser.add_argument(
        "--cases-dir",
        type=Path,
        default=Path("cases"),
    )
    run_parser.add_argument(
        "--db",
        type=Path,
        default=Path("reports.sqlite"),
    )
    run_parser.add_argument(
        "--base-commit",
        required=True,
        help="Base commit identifier for the reviewed change",
    )
    run_parser.add_argument(
        "--head-commit",
        required=True,
        help="Head commit identifier for the reviewed change",
    )
    run_parser.add_argument(
        "--context-label",
        default="code-only",
    )
    run_parser.add_argument(
        "--repeat",
        type=int,
        default=1,
    )
    run_parser.add_argument(
        "--providers",
        nargs="+",
        help="Optional provider names to run (e.g. openrouter groq openai gemini)",
    )

    report_parser = subparsers.add_parser(
        "report",
        help="Generate JSON and Markdown reports for a benchmark run",
    )
    report_parser.add_argument(
        "run_id",
        help="Existing benchmark run ID",
    )
    report_parser.add_argument(
        "--db",
        type=Path,
        default=Path("reports.sqlite"),
    )
    report_parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("reports"),
    )
    report_parser.add_argument(
        "--answer-keys-dir",
        type=Path,
        default=Path("benchmark/answer_keys"),
    )
    report_parser.add_argument(
        "--methodology-version",
        default="1.0",
    )

    return parser


def execute_case(args: argparse.Namespace) -> int:
    if args.repeat < 1:
        raise ValueError("--repeat must be at least 1")

    case = load_case(args.cases_dir / args.case_id)

    review_input = case.to_review_input(
        base_commit=args.base_commit,
        head_commit=args.head_commit,
        context_label=args.context_label,
    )

    # Construct reviewers before creating the run.
    reviewers = build_reviewers(getattr(args, "providers", None))

    run_id = str(uuid.uuid4())

    db = connect(str(args.db))

    try:
        initialize_schema(db)

        benchmark_run = BenchmarkRun(
            run_id=run_id,
            name=f"case-{case.case_id}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
            created_at=utc_now(),
            notes=f"Providers: {', '.join(r.name for r in reviewers)}",
        )
        create_run(db, benchmark_run)

        print(f"\nBenchmark run: {run_id}")
        print(f"Case: {case.case_id} - {case.title}")
        print(f"Providers: {', '.join(r.name for r in reviewers)}")
        print(f"Database: {args.db}")
        print("\nRunning reviews...\n")

        all_results = []

        for repeat_number in range(1, args.repeat + 1):
            print(f"Repeat {repeat_number}/{args.repeat}")

            results = run_case(
                db=db,
                run_id=run_id,
                review_input=review_input,
                reviewers=reviewers,
                repeat_number=repeat_number,
            )
            all_results.extend(results)

            for result in results:
                status = result["status"].upper()
                print(f"  {result['provider']}: {status}")

                if result.get("error"):
                    print(f"    Error: {result['error']}")

        completed = sum(result["status"] == "completed" for result in all_results)
        failed = sum(result["status"] == "failed" for result in all_results)

        print("\nBenchmark summary")
        print("-----------------")
        print(f"Run ID: {run_id}")
        print(f"Total attempts: {len(all_results)}")
        print(f"Completed: {completed}")
        print(f"Failed: {failed}")
        print(f"Database: {args.db}")

        return 0 if failed == 0 else 1

    finally:
        db.close()


def execute_report(args: argparse.Namespace) -> int:
    # Prevent path traversal when using the run ID as a filename.
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.run_id):
        raise ValueError(
            "Invalid run ID. Use only letters, numbers, hyphens, and underscores."
        )

    db = connect(str(args.db))

    try:
        initialize_schema(db)

        report = build_run_report(
            db,
            args.run_id,
            answer_keys_dir=getattr(args, "answer_keys_dir", None),
            methodology_version=getattr(args, "methodology_version", "1.0"),
        )

        args.output_dir.mkdir(parents=True, exist_ok=True)

        json_path = args.output_dir / f"{args.run_id}.json"
        markdown_path = args.output_dir / f"{args.run_id}.md"

        export_json(report, json_path)
        export_markdown(report, markdown_path)

        print("\nBenchmark report generated")
        print("--------------------------")
        print(f"Run ID: {report['run_id']}")
        print(f"Providers: {', '.join(report['providers'])}")
        print(f"Total attempts: {report['total_attempts']}")
        print(f"Completed attempts: {report['completed_attempts']}")
        print(f"Failed attempts: {report['failed_attempts']}")
        print(f"\nJSON report: {json_path}")
        print(f"Markdown report: {markdown_path}")

        return 0

    finally:
        db.close()


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.command == "list-cases":
            cases = load_cases(args.cases_dir)

            print(f"\nFound {len(cases)} benchmark cases:\n")

            for case in cases:
                evidence_status = "available" if case.evidence else "not supplied"
                print(f"{case.case_id}: {case.title} [evidence: {evidence_status}]")

        elif args.command == "show-case":
            case = load_case(args.cases_dir / args.case_id)

            print(f"\nCase {case.case_id}: {case.title}\n")
            print("DESCRIPTION")
            print(case.body)

            print("\nPATCH")
            print(case.patch)

            if case.evidence:
                print("\nDEPLOYMENT EVIDENCE")
                print(case.evidence)
            else:
                print("\nNo deployment evidence supplied.")

        elif args.command == "run-case":
            return execute_case(args)

        elif args.command == "report":
            return execute_report(args)

        return 0

    except (
        CaseLoadError,
        OSError,
        ValueError,
        sqlite3.Error,
        KeyError,
    ) as exc:
        print(f"Error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
