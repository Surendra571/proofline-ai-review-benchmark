from dataclasses import asdict, dataclass
import sqlite3
from typing import Any

from benchmark.adjudication import (
    AdjudicationStatus,
    FindingAdjudication,
    IssueCoverageStatus,
    ReferenceIssueAdjudication,
)
from benchmark.adjudication_service import SUPPORTED_METHODOLOGY_VERSIONS
from benchmark.adjudication_storage import (
    list_finding_adjudications,
    list_issue_adjudications,
)

SEVERITY_RANKS = {
    "info": 0,
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}


@dataclass(frozen=True)
class DimensionScores:
    issue_detection: float
    precision: float
    evidence_grounding: float
    severity_calibration: float
    actionability: float
    specificity: float

    @property
    def total(self) -> float:
        return round(
            self.issue_detection
            + self.precision
            + self.evidence_grounding
            + self.severity_calibration
            + self.actionability
            + self.specificity,
            2,
        )

    def to_dict(self) -> dict[str, float]:
        data = asdict(self)
        data["total"] = self.total
        return data


@dataclass(frozen=True)
class AttemptScore:
    attempt_id: str
    case_id: str
    answer_key_version: str
    methodology_version: str
    total_findings: int
    total_reference_issues: int
    true_positives: int
    partial_matches: int
    false_positives: int
    duplicates: int
    unresolved_findings: int
    detected_issues: int
    partially_detected_issues: int
    missed_issues: int
    unresolved_issues: int
    precision: float | None
    recall: float | None
    f1_score: float | None
    unsupported_claim_count: int
    unsupported_claim_rate: float | None
    has_unresolved: bool
    dimensions: DimensionScores
    total_score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt_id": self.attempt_id,
            "case_id": self.case_id,
            "answer_key_version": self.answer_key_version,
            "methodology_version": self.methodology_version,
            "counts": {
                "total_findings": self.total_findings,
                "total_reference_issues": self.total_reference_issues,
                "true_positives": self.true_positives,
                "partial_matches": self.partial_matches,
                "false_positives": self.false_positives,
                "duplicates": self.duplicates,
                "unresolved_findings": self.unresolved_findings,
                "detected_issues": self.detected_issues,
                "partially_detected_issues": self.partially_detected_issues,
                "missed_issues": self.missed_issues,
                "unresolved_issues": self.unresolved_issues,
            },
            "metrics": {
                "precision": self.precision,
                "recall": self.recall,
                "f1_score": self.f1_score,
                "unsupported_claim_count": self.unsupported_claim_count,
                "unsupported_claim_rate": self.unsupported_claim_rate,
            },
            "has_unresolved": self.has_unresolved,
            "dimensions": self.dimensions.to_dict(),
            "total_score": self.total_score,
        }


def _normalize_text(text: str | None) -> str:
    return (text or "").strip().lower()


def _finding_matches_trap(message: str, trap: str) -> bool:
    """Check whether a finding message reproduces an unsupported-claim trap."""
    normalized_msg = _normalize_text(message)
    normalized_trap = _normalize_text(trap).rstrip(".")
    if not normalized_msg or not normalized_trap:
        return False

    # Strip common lead-in like "claims that " when matching against finding text.
    core = normalized_trap
    if core.startswith("claims that "):
        core = core[len("claims that ") :]
    return core in normalized_msg


def _count_unsupported_claims(
    findings_by_id: dict[str, dict[str, Any]],
    issues_by_id: dict[str, dict[str, Any]],
) -> int:
    traps = [
        trap
        for issue in issues_by_id.values()
        for trap in (issue.get("unsupported_claim_traps") or [])
        if isinstance(trap, str) and trap.strip()
    ]
    if not traps:
        return 0

    count = 0
    for finding in findings_by_id.values():
        message = finding.get("message") or ""
        if any(_finding_matches_trap(message, trap) for trap in traps):
            count += 1
    return count


def _score_evidence_grounding(
    credited: list[FindingAdjudication],
    findings_by_id: dict[str, dict[str, Any]],
    issues_by_id: dict[str, dict[str, Any]],
) -> float:
    if not credited:
        return 0.0

    scores = []
    for adj in credited:
        finding = findings_by_id[adj.finding_id]
        issue = issues_by_id.get(adj.issue_id or "", {})
        evidence_refs = issue.get("evidence_refs") or []
        haystack = _normalize_text(
            f"{finding.get('file_path') or ''} {finding.get('message') or ''}"
        )

        if evidence_refs:
            matched = sum(
                1 for ref in evidence_refs if _normalize_text(ref) in haystack
            )
            ratio = matched / len(evidence_refs)
        else:
            ratio = 1.0

        traps = issue.get("unsupported_claim_traps") or []
        trap_hits = sum(
            1
            for trap in traps
            if _finding_matches_trap(finding.get("message") or "", trap)
        )
        scores.append(max(0.0, ratio - 0.5 * trap_hits))

    return round(20.0 * (sum(scores) / len(scores)), 2)


def _score_severity_calibration(
    credited: list[FindingAdjudication],
    findings_by_id: dict[str, dict[str, Any]],
    issues_by_id: dict[str, dict[str, Any]],
) -> float:
    if not credited:
        return 0.0

    scores = []
    for adj in credited:
        finding = findings_by_id[adj.finding_id]
        issue = issues_by_id.get(adj.issue_id or "", {})
        actual = _normalize_text(finding.get("severity"))
        acceptable = {
            _normalize_text(s) for s in (issue.get("acceptable_severities") or [])
        }
        expected = _normalize_text(issue.get("expected_severity"))
        if expected:
            acceptable.add(expected)

        if not acceptable:
            scores.append(1.0)
        elif actual in acceptable:
            scores.append(1.0)
        elif actual in SEVERITY_RANKS and any(
            abs(SEVERITY_RANKS[actual] - SEVERITY_RANKS[a]) == 1
            for a in acceptable
            if a in SEVERITY_RANKS
        ):
            scores.append(0.5)
        else:
            scores.append(0.0)

    return round(10.0 * (sum(scores) / len(scores)), 2)


def _score_actionability(
    credited: list[FindingAdjudication],
    findings_by_id: dict[str, dict[str, Any]],
) -> float:
    if not credited:
        return 0.0

    scores = []
    for adj in credited:
        message = (findings_by_id[adj.finding_id].get("message") or "").strip()
        if adj.status == AdjudicationStatus.TRUE_POSITIVE and len(message) >= 40:
            scores.append(1.0)
        elif len(message) >= 15:
            scores.append(0.5)
        else:
            scores.append(0.0)

    return round(10.0 * (sum(scores) / len(scores)), 2)


def _score_specificity(
    credited: list[FindingAdjudication],
    findings_by_id: dict[str, dict[str, Any]],
    issues_by_id: dict[str, dict[str, Any]],
) -> float:
    if not credited:
        return 0.0

    scores = []
    for adj in credited:
        finding = findings_by_id[adj.finding_id]
        issue = issues_by_id.get(adj.issue_id or "", {})
        file_path = _normalize_text(finding.get("file_path"))
        component = _normalize_text(issue.get("affected_component"))
        message = _normalize_text(finding.get("message"))

        has_location = bool(file_path and file_path != "unknown") or bool(
            component and component in message
        )
        line = finding.get("line")
        has_detail = (isinstance(line, int) and line > 0) or bool(
            _normalize_text(finding.get("rule_id"))
        )

        scores.append((0.5 if has_location else 0.0) + (0.5 if has_detail else 0.0))

    return round(5.0 * (sum(scores) / len(scores)), 2)


def compute_attempt_score(
    attempt_id: str,
    case_id: str,
    answer_key: dict[str, Any],
    findings: list[dict[str, Any]],
    finding_adjudications: list[FindingAdjudication],
    issue_adjudications: list[ReferenceIssueAdjudication],
    methodology_version: str = "1.0",
) -> AttemptScore:
    """Compute a deterministic score from completed finding and issue adjudications."""
    if methodology_version not in SUPPORTED_METHODOLOGY_VERSIONS:
        raise ValueError(f"Unsupported methodology_version: {methodology_version!r}")

    if answer_key.get("case_id") != case_id:
        raise ValueError(
            f"Answer key case {answer_key.get('case_id')!r} does not match attempt case {case_id!r}"
        )

    answer_key_version = answer_key.get("answer_key_version")
    if not isinstance(answer_key_version, str) or not answer_key_version.strip():
        raise ValueError("Answer key must define a valid answer_key_version")

    issues_list = answer_key.get("reference_issues")
    if not isinstance(issues_list, list) or not issues_list:
        raise ValueError("Answer key must define at least one reference issue")

    issues_by_id = {issue["issue_id"]: issue for issue in issues_list}
    findings_by_id = {f["finding_id"]: f for f in findings}

    finding_adj_by_id = {
        adj.finding_id: adj
        for adj in finding_adjudications
        if adj.answer_key_version == answer_key_version
        and adj.methodology_version == methodology_version
    }
    issue_adj_by_id = {
        adj.issue_id: adj
        for adj in issue_adjudications
        if adj.answer_key_version == answer_key_version
        and adj.methodology_version == methodology_version
    }

    missing_findings = sorted(set(findings_by_id) - set(finding_adj_by_id))
    if missing_findings:
        raise ValueError(
            "Cannot score attempt with unadjudicated findings: "
            + ", ".join(missing_findings)
        )

    missing_issues = sorted(set(issues_by_id) - set(issue_adj_by_id))
    if missing_issues:
        raise ValueError(
            "Cannot score attempt with unadjudicated reference issues: "
            + ", ".join(missing_issues)
        )

    tp = sum(1 for a in finding_adj_by_id.values() if a.status == AdjudicationStatus.TRUE_POSITIVE)
    pm = sum(1 for a in finding_adj_by_id.values() if a.status == AdjudicationStatus.PARTIAL_MATCH)
    fp = sum(1 for a in finding_adj_by_id.values() if a.status == AdjudicationStatus.FALSE_POSITIVE)
    dup = sum(1 for a in finding_adj_by_id.values() if a.status == AdjudicationStatus.DUPLICATE)
    unres_f = sum(1 for a in finding_adj_by_id.values() if a.status == AdjudicationStatus.UNRESOLVED)

    det = sum(1 for a in issue_adj_by_id.values() if a.status == IssueCoverageStatus.DETECTED)
    pdet = sum(1 for a in issue_adj_by_id.values() if a.status == IssueCoverageStatus.PARTIALLY_DETECTED)
    missed = sum(1 for a in issue_adj_by_id.values() if a.status == IssueCoverageStatus.MISSED)
    unres_i = sum(1 for a in issue_adj_by_id.values() if a.status == IssueCoverageStatus.UNRESOLVED)

    precision_denom = tp + fp + dup
    precision = round(tp / precision_denom, 4) if precision_denom > 0 else None

    total_issues = len(issues_by_id)
    recall = round(det / total_issues, 4) if total_issues > 0 else None

    if precision is None or recall is None:
        f1_score = None
    elif precision + recall == 0:
        f1_score = 0.0
    else:
        f1_score = round(2 * precision * recall / (precision + recall), 4)

    credited = [
        a
        for a in finding_adj_by_id.values()
        if a.status in (AdjudicationStatus.TRUE_POSITIVE, AdjudicationStatus.PARTIAL_MATCH)
    ]

    issue_detection_score = round(30.0 * (det + 0.5 * pdet) / total_issues, 2)
    precision_score = round(25.0 * precision, 2) if precision is not None else 0.0
    evidence_score = _score_evidence_grounding(credited, findings_by_id, issues_by_id)
    severity_score = _score_severity_calibration(credited, findings_by_id, issues_by_id)
    actionability_score = _score_actionability(credited, findings_by_id)
    specificity_score = _score_specificity(credited, findings_by_id, issues_by_id)

    dimensions = DimensionScores(
        issue_detection=issue_detection_score,
        precision=precision_score,
        evidence_grounding=evidence_score,
        severity_calibration=severity_score,
        actionability=actionability_score,
        specificity=specificity_score,
    )

    total_findings = len(findings_by_id)
    unsupported_count = _count_unsupported_claims(findings_by_id, issues_by_id)
    unsupported_rate = (
        round(unsupported_count / total_findings, 4) if total_findings > 0 else None
    )

    return AttemptScore(
        attempt_id=attempt_id,
        case_id=case_id,
        answer_key_version=answer_key_version,
        methodology_version=methodology_version,
        total_findings=total_findings,
        total_reference_issues=total_issues,
        true_positives=tp,
        partial_matches=pm,
        false_positives=fp,
        duplicates=dup,
        unresolved_findings=unres_f,
        detected_issues=det,
        partially_detected_issues=pdet,
        missed_issues=missed,
        unresolved_issues=unres_i,
        precision=precision,
        recall=recall,
        f1_score=f1_score,
        unsupported_claim_count=unsupported_count,
        unsupported_claim_rate=unsupported_rate,
        has_unresolved=(unres_f > 0 or unres_i > 0),
        dimensions=dimensions,
        total_score=dimensions.total,
    )


def score_attempt(
    db: sqlite3.Connection,
    attempt_id: str,
    answer_key: dict[str, Any],
    methodology_version: str = "1.0",
) -> AttemptScore:
    """Load an attempt's findings and adjudications from SQLite and score it."""
    attempt_row = db.execute(
        "SELECT attempt_id, case_id FROM review_attempts WHERE attempt_id = ?",
        (attempt_id,),
    ).fetchone()
    if attempt_row is None:
        raise ValueError(f"Unknown benchmark attempt: {attempt_id}")

    case_id = (
        attempt_row["case_id"]
        if isinstance(attempt_row, sqlite3.Row)
        else attempt_row[1]
    )

    finding_rows = db.execute(
        """
        SELECT finding_id, file_path, line, severity, message, confidence, rule_id
        FROM review_findings
        WHERE attempt_id = ?
        """,
        (attempt_id,),
    ).fetchall()

    findings = [
        {
            "finding_id": row["finding_id"],
            "file_path": row["file_path"],
            "line": row["line"],
            "severity": row["severity"],
            "message": row["message"],
            "confidence": row["confidence"],
            "rule_id": row["rule_id"],
        }
        for row in finding_rows
    ]

    finding_adjs = list_finding_adjudications(db, attempt_id)
    issue_adjs = list_issue_adjudications(db, attempt_id)

    return compute_attempt_score(
        attempt_id=attempt_id,
        case_id=case_id,
        answer_key=answer_key,
        findings=findings,
        finding_adjudications=finding_adjs,
        issue_adjudications=issue_adjs,
        methodology_version=methodology_version,
    )
