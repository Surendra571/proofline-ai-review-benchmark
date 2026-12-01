# ReviewLab — Reproducible AI Code Review Evaluation Engine

ReviewLab is a reproducible benchmark and evaluation harness for comparing AI-powered pull-request reviewers on identical code changes, deployment evidence, prompts, and model settings.

It is built to distinguish whether a reviewer catches a real defect, invents a false positive, makes claims unsupported by deployment evidence, or misses a failure mechanism altogether—while preserving full auditability from raw provider responses to deterministic scores.

## Why ReviewLab Exists

Evaluating AI code reviewers by reading ad-hoc PR comments is noisy and hard to reproduce:
- Prompts, context, and model parameters drift across runs.
- Reviewers often make plausible-sounding claims that exceed the supplied evidence.
- Partial matches, duplicate findings, and unresolved cases are frequently conflated with true positives.

ReviewLab solves this by:
1. Capturing an **immutable JSON input snapshot** (including the exact rendered prompt) and its **SHA-256 hash** before any provider API call.
2. Isolating each provider attempt in **SQLite** so individual failures or `quota_exceeded` stops do not abort a run.
3. Separating **raw provider responses**, **normalized findings**, **human adjudications**, and **deterministic scoring**.
4. Versioning both the **scoring methodology** (`1.0`) and **reference answer keys** (`1.0`).

## Architecture & Benchmark Lifecycle

```text
Case (title, body, patch, optional evidence)
   │
   ▼
build_review_prompt() ──► Immutable Input Snapshot + SHA-256 (SQLite)
   │
   ▼
Provider Reviewers (OpenRouter, Groq, OpenAI, Gemini)
   │
   ├──► Raw Provider Response (preserved verbatim)
   └──► Normalized Findings (review_findings)
          │
          ▼
Human Adjudication (adjudication_service.py)
   ├── FindingAdjudication (TRUE_POSITIVE | PARTIAL_MATCH | FALSE_POSITIVE | DUPLICATE | UNRESOLVED)
   └── ReferenceIssueAdjudication (DETECTED | PARTIALLY_DETECTED | MISSED | UNRESOLVED)
          │
          ▼
Deterministic Scoring Engine (scoring.py, v1.0)
          │
          ▼
JSON & Markdown Reports (reporting.py + report_export.py)
```

### Repository Structure

- `benchmark/models.py` — Core data models (`BenchmarkRun`, `ReviewAttempt`, `ReviewFinding`, `ReviewInput`).
- `benchmark/case_loader.py` — Loads benchmark cases from `cases/`.
- `benchmark/snapshots.py` — Deterministic JSON serialization and SHA-256 snapshot verification.
- `benchmark/storage.py` — SQLite persistence and SQLite trigger enforcing snapshot immutability.
- `benchmark/runner.py` — Multi-provider execution, snapshot capture, and failure/quota classification.
- `benchmark/comparison.py` — Cross-provider finding normalization and comparison.
- `benchmark/answer_key_loader.py` — Schema validation for reference answer keys in `benchmark/answer_keys/`.
- `benchmark/adjudication.py`, `adjudication_storage.py`, `adjudication_service.py` — Transactional human adjudication with version consistency and duplicate-chain guards.
- `benchmark/scoring.py` — Deterministic v1.0 scoring engine (0–100 across 6 weighted dimensions).
- `benchmark/reporting.py`, `benchmark/report_export.py` — Snapshot-verified JSON and Markdown report generation.
- `benchmark/cli.py` — Command-line interface (`reviewlab`).
- `providers/` — `OpenRouterReviewer`, `GroqReviewer`, `OpenAIReviewer`, `GeminiReviewer`, and shared `OpenAICompatibleReviewer`.
- `docs/scoring-methodology.md` — Versioned scoring specification and exact formulas.
- `docs/adjudication-guide.md` — Human adjudication workflow and rules.

## Provider Setup

1. Copy `.env.example` to `.env` (`.env` is gitignored and must remain local):

```cmd
copy .env.example .env
```

2. Configure one or more providers in `.env`:

- **OpenRouter:** `OPENROUTER_API_KEY` and `OPENROUTER_MODEL` (for example `openai/gpt-4o-mini`)
- **Groq:** `GROQ_API_KEY` and `GROQ_MODEL` (for example `openai/gpt-oss-120b`)
- **OpenAI:** `OPENAI_API_KEY` and `OPENAI_MODEL`
- **Gemini:** `GEMINI_API_KEY` and `GEMINI_MODEL`
- **Optional timeout:** `REVIEWLAB_REQUEST_TIMEOUT` (seconds, default `60`)

Verify your environment without printing secrets:

```cmd
py -3 -c "from dotenv import load_dotenv; import os; load_dotenv(override=True); print('OPENROUTER_API_KEY:', 'configured' if os.getenv('OPENROUTER_API_KEY') else 'missing'); print('OPENROUTER_MODEL:', os.getenv('OPENROUTER_MODEL') or 'missing'); print('GROQ_API_KEY:', 'configured' if os.getenv('GROQ_API_KEY') else 'missing'); print('GROQ_MODEL:', os.getenv('GROQ_MODEL') or 'missing')"
```

## CLI Usage (Windows CMD)

List available benchmark cases:

```cmd
py -3 -m benchmark.cli list-cases
```

Inspect a case:

```cmd
py -3 -m benchmark.cli show-case 04
```

Run a case against all configured providers (or specify `--providers`):

```cmd
py -3 -m benchmark.cli run-case 04 --base-commit dataset-case-04-base --head-commit dataset-case-04-head
```

```cmd
py -3 -m benchmark.cli run-case 04 --base-commit dataset-case-04-base --head-commit dataset-case-04-head --providers openrouter groq
```

Generate JSON and Markdown reports for a run ID:

```cmd
py -3 -m benchmark.cli report <RUN_ID>
```

Run the full unit test suite:

```cmd
py -3 -m unittest discover -s tests -v
```

## Benchmark Cases & Reference Answer Keys

Starter cases live in `cases/01` through `cases/08` (see [cases/README.md](cases/README.md)). Cases `04`, `05`, and `06` include deployment evidence snapshots alongside code patches.

Reference answer keys in `benchmark/answer_keys/` cover six defect-bearing cases:
- `case-01.json` — Single-column `scheduled_at` cursor skipping rows with equal timestamps
- `case-02.json` — Replacing `csv.writer` with manual comma joining
- `case-03.json` — Batch loop dropping trailing deliveries when count is not a multiple of 20
- `case-04.json` — Dropping `deliveries.legacy_format` while `elm workers-17` still queries it
- `case-05.json` — Increasing `EXPORT_BATCH_SIZE` to 50 above `cedar` receiver limit of 40
- `case-06.json` — Routing to `report-dispatch` while `elm` only subscribes to `reports`

Answer keys explicitly set `reviewer_prompt_access: false` and are never passed into reviewer prompts.

## Scoring Summary (Methodology v1.0)

| Dimension | Weight |
|---|---:|
| Issue detection | 30 |
| Precision | 25 |
| Evidence grounding | 20 |
| Severity calibration | 10 |
| Actionability | 10 |
| Specificity | 5 |
| **Total** | **100** |

See [docs/scoring-methodology.md](docs/scoring-methodology.md) for the exact deterministic formulas, strict precision/recall/F1 definitions, unsupported-claim trap handling, and unresolved-decision rules.

## Limitations

- Single-case or small-batch runs do not establish statistically significant differences between providers.
- Scores require completed human adjudications; ReviewLab refuses to invent scores for unadjudicated attempts.
- Provider outputs can vary across runs even at `temperature=0`, so repeat runs (`--repeat`) should be used when measuring stability.
