# Proofline Application Deliverables — ReviewLab

## 1. Two-Minute Narrated Demo Script (<= 120 seconds)

### 0:00–0:25 — Problem & Architecture
> "Hi, I'm Surendra Kumar. I built **ReviewLab**, a reproducible evaluation engine for AI code reviewers. Ad-hoc PR review comparisons are noisy because prompts drift, partial matches get conflated with true positives, and reviewers often make claims unsupported by deployment evidence. ReviewLab solves this with four isolated layers in SQLite: immutable input snapshots, multi-provider execution, transactional human adjudication, and a deterministic v1.0 scoring engine."

### 0:25–0:55 — Reproducible Run & Immutable Snapshots
> "Here is a benchmark run on Case 04—retiring a legacy database column while deployment inventory `inventory-204` shows active `workers-17` replicas still querying it. Before calling OpenRouter or Groq, `runner.py` serializes the exact rendered prompt and inputs into an immutable snapshot with a SHA-256 hash—both providers received the exact same snapshot (`9d4660ecca18c4...`)."

*(Show terminal output of `py -3 -m benchmark.cli run-case 04 --base-commit dataset-case-04-base --head-commit dataset-case-04-head` or the generated report.)*

### 0:55–1:30 — Adjudication & Deterministic Scoring
> "Raw responses and normalized findings are never mutated. In `adjudication_service.py`, every finding is adjudicated inside an atomic SQLite transaction—tracking `TRUE_POSITIVE`, `PARTIAL_MATCH`, `FALSE_POSITIVE`, `DUPLICATE`, and `UNRESOLVED` separately. Then `scoring.py` enforces a completeness gate and computes strict precision, recall, F1, unsupported-claim traps, and a weighted 0–100 score across six dimensions, exported to JSON and Markdown."

*(Show `docs/scoring-methodology.md` and a generated Markdown report.)*

### 1:30–2:00 — Proofline Review & Honest Limitation
> "I also ran Proofline on my own PR for this repository—[describe one concrete finding Proofline surfaced or confirmed on your PR]. One key limitation of this benchmark is that a small set of cases cannot establish statistical significance across providers; expanding reference answer keys (now covering Cases 01–06) and running repeats is essential. All 124 unit tests and the AWS smoke check pass. Thanks!"

---

## 2. Application Email Draft

- **To:** `intern-applicants@proofline.sh`
- **Subject:** `Software Engineering Intern`

```text
Hi Proofline team,

I'm [Your Name], a [year/major or background] based in [Your City/Country], available [Your Availability, e.g., full-time starting Month Year / part-time immediately].

I'm applying for the Software Engineering Intern — Developer Tools role. For my submission, I built ReviewLab, a reproducible AI code review evaluation engine on top of the starter benchmark repository:

- GitHub PR: [Link to your review-ready PR]
- Proofline-linked GitHub username: [Your GitHub Username]
- 2-minute walkthrough video: [Link to your <=2 min video]

Key engineering highlights:
- Immutable input snapshots with deterministic JSON serialization, SHA-256 verification, and SQLite update-prevention triggers.
- Multi-provider execution across OpenRouter, Groq, OpenAI, and Gemini with failure isolation and quota_exceeded classification.
- Transactional human adjudication (`TRUE_POSITIVE`, `PARTIAL_MATCH`, `FALSE_POSITIVE`, `DUPLICATE`, `UNRESOLVED`) with version consistency and duplicate-chain guards.
- Deterministic v1.0 scoring engine (6 weighted dimensions out of 100, strict precision/recall/F1, unsupported-claim traps) integrated into JSON/Markdown reports and verified by 124 unit tests.

I also used Proofline to review my own PR and documented the workflow in the repository. Thank you for your time and consideration—I'd love to discuss the work with the team.

Best regards,
[Your Name]
[LinkedIn / Portfolio / GitHub]
```

---

## 3. Pre-Commit & PR Checklist (Windows CMD)

1. Confirm `.env` is ignored and no secrets appear in `reports/`:
   ```cmd
   git check-ignore -v .env
   ```
2. Review deleted/untracked files before staging (note `tests/test_gemini_reviewer.py`, `tests/test_openai_reviewer.py`, and `reports/` in `git status --short`):
   ```cmd
   git status
   ```
3. Run the full test suite and AWS smoke test one final time before committing:
   ```cmd
   py -3 -m unittest discover -s tests -v
   ```
   ```cmd
   py -3 aws/deploy.py package --output "%TEMP%\report-stack.json" && py -3 aws/deploy.py smoke --template "%TEMP%\report-stack.json"
   ```
4. Once you review the diff and confirm which `reports/` artifacts to include or exclude, commit on `feature/benchmark-foundation` and open your PR.
