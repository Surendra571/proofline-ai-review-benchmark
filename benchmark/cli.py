import argparse
from pathlib import Path

from benchmark.case_loader import CaseLoadError, load_case, load_cases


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

    return parser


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

        return 0

    except (CaseLoadError, OSError) as exc:
        print(f"Error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
