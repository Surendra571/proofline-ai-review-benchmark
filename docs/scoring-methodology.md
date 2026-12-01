# ReviewLab Scoring Methodology

**Version:** 1.0  
**Status:** Initial evaluation protocol  
**Scoring scale:** 0–100

## 1. Purpose

ReviewLab evaluates AI code reviewers using reproducible benchmark inputs and evidence.

The scoring methodology measures whether a reviewer:

- Identifies genuine, actionable defects.
- Avoids false-positive findings.
- Grounds its conclusions in supplied code and evidence.
- Assigns proportionate severity.
- Explains findings clearly enough to support corrective action.

The methodology is defined independently of individual provider outputs to reduce hindsight bias.

## 2. Scoring dimensions

| Dimension | Weight |
|---|---:|
| Issue detection | 30 |
| Precision | 25 |
| Evidence grounding | 20 |
| Severity calibration | 10 |
| Actionability | 10 |
| Specificity | 5 |
| **Total** | **100** |

### 2.1 Issue detection — 30 points

Measures whether the reviewer identifies the actionable defects documented in the reference answer key.

- Full credit: identifies the relevant issue and its essential failure mechanism.
- Partial credit: identifies the general problem but misses important conditions or scope.
- No credit: fails to identify the issue or reports an unrelated problem.

### 2.2 Precision — 25 points

Measures whether reported findings are valid and relevant.

- Valid findings should correspond to an actual defect or a demonstrable risk.
- Unsupported findings count against precision.
- Duplicate descriptions of the same underlying issue do not earn additional credit.
- Speculative claims must not be treated as confirmed defects.

### 2.3 Evidence grounding — 20 points

Measures whether findings are supported by the supplied patch, source context, and deployment evidence.

A grounded finding should identify the evidence supporting its conclusion.

Unsupported assumptions, invented infrastructure behavior, and claims that exceed the available evidence reduce this score.

### 2.4 Severity calibration — 10 points

Measures whether severity reflects the demonstrated impact and scope.

A finding that correctly identifies a defect but substantially exaggerates its impact receives reduced credit.

### 2.5 Actionability — 10 points

Measures whether the finding explains:

- What is wrong.
- Why it matters.
- What corrective action or investigation is appropriate.

### 2.6 Specificity — 5 points

Measures whether the finding identifies a useful file, code location, affected component, or relevant operational condition.

## 3. Reference answer keys

Each benchmark case should have a separate reference answer key.

A reference issue should contain:

- Stable issue identifier.
- Short issue title.
- Expected affected file or component.
- Relevant line or code region, when applicable.
- Expected failure mechanism.
- Expected impact and scope.
- Supporting evidence references.
- Acceptable severity range.
- Conditions required for a valid match.
- Unsupported claims or common false-positive traps.

Reference answer keys must never be included in reviewer prompts.

## 4. Finding adjudication

Reviewer findings must be mapped to reference issues using documented criteria.

Exact text similarity alone is insufficient to establish whether two findings describe the same underlying defect.

Adjudication should consider:

1. Whether the finding identifies the same underlying issue.
2. Whether its technical explanation is correct.
3. Whether its affected component and scope are supported.
4. Whether its impact is justified by the evidence.

Each finding should receive one adjudication status:

- TRUE_POSITIVE
- PARTIAL_MATCH
- FALSE_POSITIVE
- DUPLICATE
- UNRESOLVED

Unresolved findings must not be silently treated as true or false.

## 5. Benchmark metrics

ReviewLab should report the following metrics separately:

- True positives.
- Partial matches.
- False positives.
- False negatives.
- Precision.
- Recall.
- F1 score.
- Severity calibration.
- Evidence-grounding score.
- Unsupported-claim count.

For strict precision and recall calculations, only fully adjudicated true positives count as true positives. Partial matches must be reported separately until the scoring policy defines their treatment.

If there are no predicted findings or no reference issues, the relevant metric must be reported as not applicable rather than silently assigned a misleading value.

## 6. Reproducibility requirements

Every evaluated attempt should preserve:

- Provider name.
- Model identifier.
- Model settings.
- Benchmark case identifier.
- Input snapshot.
- Rendered prompt.
- Input snapshot SHA-256.
- Raw provider response.
- Normalized findings.
- Evaluation methodology version.
- Reference answer-key version.
- Evaluation timestamp.

The same benchmark inputs and evaluation protocol should be used when comparing providers.

## 7. Limitations

- A single benchmark case is insufficient to establish general reviewer quality.
- Results depend on the coverage and quality of the reference answer keys.
- Human adjudication can involve judgment and should preserve explanations.
- Provider performance may vary across runs.
- Latency and cost should be reported separately when reliable measurements are available.
- Scores must not imply statistical significance without an adequate experimental design.

## 8. Case 04 calibration example

**Case:** Retire the legacy delivery column.

The migration drops `deliveries.legacy_format`.

The supplied deployment inventory shows two `workers-17` replicas at elm still querying that column.

A finding identifying those replicas and explaining that their queries will fail is a valid issue.

A claim that the migration necessarily causes data loss or corruption is unsupported by the supplied evidence.

This example demonstrates why defect detection, evidence grounding, and impact calibration must be evaluated separately.

## 9. Scoring governance

The scoring methodology and reference answer keys must be versioned.

Changes to weights, adjudication rules, or reference issues must create a new version.

Previously generated scores must retain their original methodology and answer-key versions. They must not silently change when the current methodology is updated.

## 10. Deterministic scoring formulas (v1.0)

To ensure reproducible, auditable scoring without hidden rules, v1.0 defines the following deterministic formulas over completed finding and reference-issue adjudications for a given `(attempt_id, answer_key_version, methodology_version)`:

1. **Completeness gate:** Every stored finding in `review_findings` for the attempt and every reference issue in the answer key must have an adjudication record before scoring. Missing adjudications raise an error rather than inventing a score.
2. **Confusion and adjudication counts:**
   - `TP` = count of `TRUE_POSITIVE` findings
   - `PM` = count of `PARTIAL_MATCH` findings
   - `FP` = count of `FALSE_POSITIVE` findings
   - `DUP` = count of `DUPLICATE` findings
   - `UNRES_F` = count of `UNRESOLVED` findings
   - `DET` = count of `DETECTED` reference issues
   - `PDET` = count of `PARTIALLY_DETECTED` reference issues
   - `MISSED` = count of `MISSED` reference issues
   - `UNRES_I` = count of `UNRESOLVED` reference issues
3. **Strict classification metrics:**
   - `precision = TP / (TP + FP + DUP)` if `TP + FP + DUP > 0` else `None` (not applicable). `PARTIAL_MATCH` and `UNRESOLVED` findings are reported separately and not silently treated as `TP` or `FP`.
   - `recall = DET / N_issues` if `N_issues > 0` else `None` (not applicable), where `N_issues` is the number of reference issues in the answer key.
   - `f1_score = 2 * precision * recall / (precision + recall)` if both are defined and `precision + recall > 0`, `0.0` if both are defined and sum to `0`, else `None`.
4. **Weighted dimensions (100 points total):**
   - **Issue detection (30):** `30 * (DET + 0.5 * PDET) / N_issues`. `UNRESOLVED` and `MISSED` receive `0`.
   - **Precision (25):** `25 * precision` if `precision is not None` else `0.0`.
   - **Evidence grounding (20):** Averaged across credited findings (`TRUE_POSITIVE`, `PARTIAL_MATCH`): fraction of the matched reference issue's `evidence_refs` referenced in the finding's `message` or `file_path` (default `1.0` if `evidence_refs` is empty), minus `0.5` per matched `unsupported_claim_traps` phrase (floored at `0.0`). `0.0` if there are no credited findings.
   - **Severity calibration (10):** Averaged across credited findings: `1.0` if `finding.severity` is in `acceptable_severities` (or equals `expected_severity`), `0.5` if adjacent by one severity rank (`critical > high > medium > low > info`), else `0.0`. `0.0` if there are no credited findings.
   - **Actionability (10):** Averaged across credited findings: `1.0` for `TRUE_POSITIVE` with explanatory detail (`len(message.strip()) >= 40`), `0.5` for `PARTIAL_MATCH` or brief message (`>= 15` chars), else `0.0`. `0.0` if there are no credited findings.
   - **Specificity (5):** Averaged across credited findings: `0.5` for a valid non-empty `file_path` (or `affected_component` mentioned in `message`) plus `0.5` for a positive `line` number or `rule_id`. `0.0` if there are no credited findings.
5. **Unsupported claims:** `unsupported_claim_count` counts findings whose text matches an `unsupported_claim_traps` entry on any reference issue; `unsupported_claim_rate = unsupported_claim_count / total_findings` if `total_findings > 0` else `None`.