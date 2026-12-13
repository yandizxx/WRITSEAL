# WRITSEAL v8.6 — Zero-Context Structural Evaluator (`ai_fixed/evaluator.py`) Spec

## 1. Objective
Code-ify the empirically calibrated Card 09 zero-context review protocol into `ai_fixed/evaluator.py` and `sepia-lint evaluate`:
1. **Offline Default (`--dry-run`, 0 API / 0 Dependencies)**: Combine deterministic `sepia-lint` hits, lifestyle brand advisory, optional `novel-memory` JSON issues, and optional `--style` track guidance into a stateless copy/pipe-ready review bundle.
2. **Optional BYOK Live Evaluation (`--provider openai|anthropic|gemini`, stdlib `urllib`)**: Execute a single-turn zero-context review returning structured JSON (`PASS` or `REVISE`, max 5 findings).
3. **Deterministic Anti-Hallucination Anchor Gate (`verify_findings_against_text`)**: Every LLM finding's `quote` MUST exist verbatim (whitespace-normalized) in the manuscript; any ungrounded finding is moved to `hallucinated_dropped` and never reaches the author. If all findings are dropped, `verdict` collapses to `PASS`.

## 2. Three-Tier Boundaries
- **Always**: Zero external dependencies (stdlib only); keep every function `CC <= 28`; preserve all 42 existing tests; `--dry-run` always exits `0`.
- **Never**: Send prior conversation history into the evaluator call; accept unverified LLM quotes as valid findings.

## 3. Verifiable Success Criteria
- [ ] `sepia-lint evaluate --dry-run --json` returns `mode="dry_run"`, `deterministic_preflight`, and `review_prompt` containing the 5 calibrated structural rules.
- [ ] Mock HTTP live test proves grounded quotes survive in `verified_findings` while fabricated quotes are moved to `hallucinated_dropped`.
- [ ] Mock HTTP transition-chapter `PASS` returns exit code `0` under `--strict`; `REVISE` with verified findings returns exit code `1` under `--strict`.
- [ ] Full clean-unzip `/tmp` test suite passes with 0 failures (`-B -W error`).
