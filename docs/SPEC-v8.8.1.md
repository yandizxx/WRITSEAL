# WRITSEAL v8.8.1 — Evaluator Security, Quote Gate & Strict Schema Spec

## 1. Objective
Harden `ai_fixed/evaluator.py` against SSRF redirect bypass, Gemini path injection, silent `REVISE -> PASS` verdict flips, and loose schema/quote validation:
1. **Transport Security**:
   - Disable HTTP redirects (`_NoRedirectHandler`) so a 301/302/307/308 response from an allowed HTTPS/loopback endpoint cannot redirect to internal metadata or plaintext external HTTP.
   - Enforce strict model name validation (`^[A-Za-z0-9._:/-]{1,128}$`, forbidding `..`, `?`, `#`) before interpolating `model` into provider URLs.
2. **Strict Schema Validation**:
   - `verdict` MUST be in `{"PASS", "REVISE"}` (case-insensitive); invalid verdicts raise `ValueError` (CLI exit `2`).
   - `is_transition_chapter` MUST be a native JSON `bool` (string `"false"` raises `ValueError`, CLI exit `2`).
   - `findings` MUST be a JSON `list`.
   - `category` MUST match the closed canonical enum (`protagonist_cost`, `antagonist_flat`, `intrusive_narration`, `brand_or_motif_stacking`, `continuity_ledger_conflict`) or its deterministic Chinese alias table; unknown categories are dropped with `drop_reason: "invalid_category"`.
3. **Quote Length Gate & `EVAL_INCONCLUSIVE`**:
   - Raw quote length MUST satisfy `8 <= len(quote) <= 80` (with short-line exact-sentence fallback for `4 <= len(quote) < 8`), and normalized quote MUST appear verbatim in normalized source text.
   - When `raw_verdict == "REVISE"` and `verified_findings == []`, emit `verdict: "EVAL_INCONCLUSIVE"` (NEVER silently flip to `"PASS"`); under `--strict`, `EVAL_INCONCLUSIVE` exits `1`.
   - Track `truncated_count` whenever valid findings exceed `max_findings`.

## 2. Three-Tier Boundaries
- **Always**: Zero external dependencies; every function `<= 120` lines and `CC <= 28`; preserve all 49 prior tests.
- **Never**: Follow HTTP redirects in BYOK calls; never silently convert `REVISE` with 0 verified findings into `PASS`.

## 3. Verifiable Success Criteria
- [x] HTTP 302 redirect from local mock server to `http://169.254.169.254/...` is rejected with exit `2`.
- [x] `--model "../evil?key=x"` is rejected with exit `2`.
- [x] `"is_transition_chapter": "false"` and `"verdict": "FAIL"` are rejected with exit `2`.
- [x] 3-char quote `"他合上"` is dropped with `quote_length_out_of_range`; 4-char exact short line `"你骗我。"` passes fallback; unknown category is dropped with `invalid_category`.
- [x] `REVISE` with all hallucinated quotes returns `verdict: "EVAL_INCONCLUSIVE"` and exits `1` under `--strict`.
- [x] Clean-unzip `/tmp` full `unittest` suite passes `51/51 OK` (`-B -W error`).
