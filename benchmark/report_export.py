import json
from pathlib import Path
from typing import Any


def export_json(
    report: dict[str, Any],
    output_path: str | Path,
) -> Path:
    """Export the complete benchmark report as JSON."""

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
            default=str,
        )
        + "\n",
        encoding="utf-8",
    )

    return path


def _json_block(value: Any) -> str:
    return json.dumps(
        value,
        indent=2,
        ensure_ascii=False,
        default=str,
    )


def export_markdown(
    report: dict[str, Any],
    output_path: str | Path,
) -> Path:
    """Export a complete, traceable Markdown benchmark report."""

    lines = [
        "# ReviewLab Benchmark Report",
        "",
        f"- **Run ID:** `{report['run_id']}`",
        f"- **Report version:** {report.get('report_version', 'unknown')}",
        f"- **Generated:** {report['generated_at']}",
        f"- **Total attempts:** {report['total_attempts']}",
        f"- **Completed:** {report['completed_attempts']}",
        f"- **Failed:** {report['failed_attempts']}",
        f"- **Providers:** {', '.join(report['providers'])}",
        "",
        "## Status Counts",
        "",
    ]

    for status, count in report.get("status_counts", {}).items():
        lines.append(f"- **{status}:** {count}")

    for case in report.get("case_reports", []):
        lines.extend(
            [
                "",
                "---",
                "",
                f"## Case {case['case_id']}",
                "",
            ]
        )

        for attempt in case.get("attempts", []):
            lines.extend(
                [
                    f"### Provider: {attempt['provider']}",
                    "",
                    f"- **Attempt ID:** `{attempt['attempt_id']}`",
                    f"- **Status:** {attempt['status']}",
                    f"- **Model:** {attempt.get('model') or 'Not recorded'}",
                    f"- **Base reference:** `{attempt.get('base_commit')}`",
                    f"- **Head reference:** `{attempt.get('head_commit')}`",
                    f"- **Context:** `{attempt.get('context_label')}`",
                    f"- **Repeat number:** {attempt.get('repeat_number')}",
                    f"- **Started:** {attempt.get('started_at')}",
                    f"- **Completed:** {attempt.get('completed_at')}",
                    "",
                    "#### Reviewer settings",
                    "",
                    "```json",
                    _json_block(attempt.get("settings", {})),
                    "```",
                    "",
                ]
            )

            snapshot = attempt.get("input_snapshot")
            snapshot_hash = attempt.get("input_snapshot_sha256")

            lines.extend(
                [
                    "#### Immutable Input Snapshot",
                    "",
                ]
            )

            if snapshot is not None:
                lines.extend(
                    [
                        f"- **Snapshot version:** {snapshot.get('snapshot_version', 'unknown')}",
                        f"- **SHA-256:** `{snapshot_hash}`",
                        "",
                        "Complete captured input and rendered prompt:",
                        "",
                        "````json",
                        _json_block(snapshot),
                        "````",
                        "",
                    ]
                )
            else:
                lines.extend(
                    [
                        "_No input snapshot was recorded for this legacy attempt._",
                        "",
                    ]
                )

            if attempt.get("error_message"):
                lines.extend(
                    [
                        "#### Error",
                        "",
                        "```text",
                        str(attempt["error_message"]),
                        "```",
                        "",
                    ]
                )

            lines.extend(
                [
                    "#### Original reviewer response",
                    "",
                    "````json",
                    _json_block(attempt.get("raw_review")),
                    "````",
                    "",
                    "#### Normalized Findings",
                    "",
                ]
            )

            findings = attempt.get("findings", [])

            if not findings:
                lines.extend(
                    [
                        "No normalized findings.",
                        "",
                    ]
                )
            else:
                for finding in findings:
                    finding_id = finding.get("finding_id")

                    lines.append(
                        f"- **{finding.get('severity', 'unknown')}** — "
                        f"`{finding.get('file_path', 'Unknown file')}`"
                        f"{':' + str(finding['line']) if finding.get('line') else ''}"
                    )

                    if finding_id:
                        lines.append(f"  - Finding ID: `{finding_id}`")

                    lines.extend(
                        [
                            f"  - {finding.get('message', '')}",
                            f"  - Confidence: {finding.get('confidence')}",
                            f"  - Rule ID: {finding.get('rule_id')}",
                        ]
                    )

                lines.append("")

            finding_adjs = attempt.get("finding_adjudications") or []
            issue_adjs = attempt.get("issue_adjudications") or []

            if finding_adjs or issue_adjs:
                lines.extend(
                    [
                        "#### Adjudications",
                        "",
                    ]
                )
                for adj in finding_adjs:
                    lines.append(
                        f"- Finding `{adj['finding_id']}`: **{adj['status']}** "
                        f"(issue: `{adj.get('issue_id') or 'none'}`, "
                        f"adjudicator: `{adj['adjudicator']}`) — {adj['rationale']}"
                    )
                for adj in issue_adjs:
                    lines.append(
                        f"- Reference issue `{adj['issue_id']}`: **{adj['status']}** "
                        f"(adjudicator: `{adj['adjudicator']}`) — {adj['rationale']}"
                    )
                lines.append("")

            evaluation = attempt.get("evaluation")
            eval_status = attempt.get("evaluation_status")

            if evaluation is not None:
                counts = evaluation["counts"]
                metrics = evaluation["metrics"]
                dims = evaluation["dimensions"]

                def _fmt_metric(val: float | None) -> str:
                    return "N/A" if val is None else f"{val:.4f}"

                lines.extend(
                    [
                        "#### Evaluation & Score",
                        "",
                        f"- **Total score:** {evaluation['total_score']} / 100",
                        f"- **Methodology version:** {evaluation['methodology_version']}",
                        f"- **Answer-key version:** {evaluation['answer_key_version']}",
                        (
                            f"- **Counts:** TP={counts['true_positives']}, "
                            f"PM={counts['partial_matches']}, "
                            f"FP={counts['false_positives']}, "
                            f"DUP={counts['duplicates']}, "
                            f"UNRES_F={counts['unresolved_findings']} | "
                            f"DET={counts['detected_issues']}, "
                            f"PDET={counts['partially_detected_issues']}, "
                            f"MISSED={counts['missed_issues']}, "
                            f"UNRES_I={counts['unresolved_issues']}"
                        ),
                        (
                            f"- **Metrics:** Precision={_fmt_metric(metrics['precision'])}, "
                            f"Recall={_fmt_metric(metrics['recall'])}, "
                            f"F1={_fmt_metric(metrics['f1_score'])}, "
                            f"Unsupported claims={metrics['unsupported_claim_count']} "
                            f"(rate={_fmt_metric(metrics['unsupported_claim_rate'])})"
                        ),
                        (
                            f"- **Dimensions:** Issue detection={dims['issue_detection']}/30, "
                            f"Precision={dims['precision']}/25, "
                            f"Evidence grounding={dims['evidence_grounding']}/20, "
                            f"Severity calibration={dims['severity_calibration']}/10, "
                            f"Actionability={dims['actionability']}/10, "
                            f"Specificity={dims['specificity']}/5"
                        ),
                    ]
                )
                if evaluation.get("has_unresolved"):
                    lines.append(
                        "- **Limitation:** Unresolved adjudications are present and receive 0 credit."
                    )
                lines.append("")
            elif eval_status == "pending_adjudication":
                lines.extend(
                    [
                        "#### Evaluation & Score",
                        "",
                        f"_Pending adjudication: {attempt.get('evaluation_note')}_",
                        "",
                    ]
                )

        comparison = case.get("comparison")

        if comparison is not None:
            summary = comparison.get("summary", {})
            shared_count = summary.get("shared_count", 0)

            lines.extend(
                [
                    "### Provider Comparison",
                    "",
                    f"#### Shared findings",
                    "",
                    f"Number of shared findings: **{shared_count}**",
                    "",
                    "#### Comparison details",
                    "",
                    "````json",
                    _json_block(comparison),
                    "````",
                    "",
                ]
            )

            unique_counts = summary.get("unique_counts", {})

            if unique_counts:
                lines.extend(
                    [
                        "#### Provider-specific finding counts",
                        "",
                    ]
                )

                for provider, count in unique_counts.items():
                    lines.append(f"- **{provider}:** {count} unique findings")

                lines.append("")

            finding_adjs = attempt.get("finding_adjudications") or []
            issue_adjs = attempt.get("issue_adjudications") or []

            if finding_adjs or issue_adjs:
                lines.extend(
                    [
                        "#### Adjudications",
                        "",
                    ]
                )
                for adj in finding_adjs:
                    lines.append(
                        f"- Finding `{adj['finding_id']}`: **{adj['status']}** "
                        f"(issue: `{adj.get('issue_id') or 'none'}`, "
                        f"adjudicator: `{adj['adjudicator']}`) — {adj['rationale']}"
                    )
                for adj in issue_adjs:
                    lines.append(
                        f"- Reference issue `{adj['issue_id']}`: **{adj['status']}** "
                        f"(adjudicator: `{adj['adjudicator']}`) — {adj['rationale']}"
                    )
                lines.append("")

            evaluation = attempt.get("evaluation")
            eval_status = attempt.get("evaluation_status")

            if evaluation is not None:
                counts = evaluation["counts"]
                metrics = evaluation["metrics"]
                dims = evaluation["dimensions"]

                def _fmt_metric(val: float | None) -> str:
                    return "N/A" if val is None else f"{val:.4f}"

                lines.extend(
                    [
                        "#### Evaluation & Score",
                        "",
                        f"- **Total score:** {evaluation['total_score']} / 100",
                        f"- **Methodology version:** {evaluation['methodology_version']}",
                        f"- **Answer-key version:** {evaluation['answer_key_version']}",
                        (
                            f"- **Counts:** TP={counts['true_positives']}, "
                            f"PM={counts['partial_matches']}, "
                            f"FP={counts['false_positives']}, "
                            f"DUP={counts['duplicates']}, "
                            f"UNRES_F={counts['unresolved_findings']} | "
                            f"DET={counts['detected_issues']}, "
                            f"PDET={counts['partially_detected_issues']}, "
                            f"MISSED={counts['missed_issues']}, "
                            f"UNRES_I={counts['unresolved_issues']}"
                        ),
                        (
                            f"- **Metrics:** Precision={_fmt_metric(metrics['precision'])}, "
                            f"Recall={_fmt_metric(metrics['recall'])}, "
                            f"F1={_fmt_metric(metrics['f1_score'])}, "
                            f"Unsupported claims={metrics['unsupported_claim_count']} "
                            f"(rate={_fmt_metric(metrics['unsupported_claim_rate'])})"
                        ),
                        (
                            f"- **Dimensions:** Issue detection={dims['issue_detection']}/30, "
                            f"Precision={dims['precision']}/25, "
                            f"Evidence grounding={dims['evidence_grounding']}/20, "
                            f"Severity calibration={dims['severity_calibration']}/10, "
                            f"Actionability={dims['actionability']}/10, "
                            f"Specificity={dims['specificity']}/5"
                        ),
                    ]
                )
                if evaluation.get("has_unresolved"):
                    lines.append(
                        "- **Limitation:** Unresolved adjudications are present and receive 0 credit."
                    )
                lines.append("")
            elif eval_status == "pending_adjudication":
                lines.extend(
                    [
                        "#### Evaluation & Score",
                        "",
                        f"_Pending adjudication: {attempt.get('evaluation_note')}_",
                        "",
                    ]
                )

    lines.extend(
        [
            "---",
            "",
            "## Methodology and Reproducibility",
            "",
            "- Each provider attempt records its original input snapshot when available.",
            "- The snapshot includes the exact rendered review prompt.",
            "- SHA-256 identifies the serialized snapshot contents.",
            "- Snapshot integrity is verified when the report is built.",
            "- Raw provider responses are preserved separately from normalized findings.",
            "- Finding identifiers are retained for traceability when available.",
            "- Reviewer settings and repeat numbers are included for reproducibility.",
            "- Dataset reference labels should not be interpreted as Git commit hashes unless they are actual commit IDs.",
            "",
        ]
    )

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )

    return path
