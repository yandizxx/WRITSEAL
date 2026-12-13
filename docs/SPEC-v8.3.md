# WRITSEAL (AI-fixed) v8.3 — Verifiable Delta Spec

## 1. Objective
Upgrade WRITSEAL from v8.2.6 to v8.3 based on empirical calibration against 4 long-form chapters (~25k chars) of anonymized long-form calibration corpus and zero-context blind review (`@elephant-goldfish-review`):
1. **Dual-Track Style Guidance (`subtraction` vs `structural`)**: Add `style_track` metadata to all 20 authors and optional `--style <author|subtraction|structural>` to `sepia-lint scan` and `sepia-lint polish`.
2. **Zero-Dependency Lifestyle Brand-Density Advisory**: Detect consumer/lifestyle brand stacking (calibrated thresholds: `>= 2` distinct lifestyle brands within any 600-char scene window, OR `>= 3` repetitions of the same lifestyle brand in one chapter; work/plot props excluded) as an advisory-only signal.
3. **Empirically Calibrated Card 09 & `story-fresh-editor`**: Patch the 4 blind spots exposed by blind review (mid-paragraph narrator praise, cross-scene brand & character-sheet parameter repetition, intra-chapter & real-world age/commonsense continuity, and multi-hit grouping).

## 2. Tech Stack & Verification Commands
- **Runtime**: Python `>= 3.10`, zero external dependencies (stdlib only).
- **Test Suite**: `python3 -B -W error -m unittest discover -v -s ai_fixed -p "test_*.py"`
- **Regression Check**: `python3 -B -m ai_fixed.sepia_lint scan --file <4 calibration chapters> --strict --style structural --json`

## 3. Interfaces & Data Contracts
- `config/authors_config.json` (byte-synced to `ai_fixed/data/authors_config.json`):
  - Every entry in `author_prompt_tier` has `"style_track": "subtraction" | "structural"`.
  - Top-level `"style_tracks"` maps `"subtraction"` and `"structural"` to `{label, focus, checklist}`.
- `config/lint_config.json` (byte-synced to `ai_fixed/data/lint_config.json`):
  - Optional top-level `"advisory_rules": {"lifestyle_brands": {"scene_window_chars": 600, "scene_unique_threshold": 2, "chapter_repeat_threshold": 3, "patterns": [...]}}`.
- `sepia-lint scan [--style <author|subtraction|structural>]`:
  - Preserves existing `hits`, `hit_count`, `failed_files`, and exit code semantics verbatim.
  - Adds `"advisory"` block per file (and `"style_guidance"` when `--style` is supplied) in `--json` and text output.
- `sepia-lint polish [--style <author|subtraction|structural>]`:
  - Includes `"style_guidance"` and `"advisory"` in plan output and injects track-specific checklist into `copyable_prompt`.

## 4. Three-Tier Boundaries
- **Always**:
  - Preserve 100% of the 22-rule core gate and 0/95 human false-positive baseline.
  - Keep `config/*.json` byte-identical to `ai_fixed/data/*.json`.
  - Keep `advisory` signals strictly non-blocking (`--strict` exit code remains `0` when `hit_count == 0`, regardless of advisory warnings).
- **Ask First**:
  - Adding any new external dependency or modifying the 22 core regex rules.
- **Never**:
  - Let lifestyle brand advisories trigger `--strict` failure (`exit 1`) or alter `/100` reference scores.
  - Use platform-specific app names (e.g., Doubao/DS) in mobile card packs.

## 5. Verifiable Success Criteria
- [ ] All 20 authors in `authors_config.json` have valid `style_track` (`subtraction` or `structural`).
- [ ] `sepia-lint scan --strict` returns exit code `0` on a 0-hit text containing 4 lifestyle brands, while emitting `advisory.brand_density.triggered == true`.
- [ ] `sepia-lint scan --style 海明威` resolves to `subtraction`; `--style 简·奥斯汀` resolves to `structural`; invalid `--style` exits with code `2`.
- [ ] Empirical regression on anonymized long-form calibration corpus 4 calibration chapters: `hit_count == 0` & `--strict` exit `0` on all 4; brand advisory triggers on Ch06/12/14 and stays silent on Ch07.
- [ ] Full `unittest` suite passes `0` failures in clean-unzipped `/tmp` environment.

## 6. Out of Scope (Deferred to v8.4–v9.0)
- LLM-based semantic Evaluator or RAG Memory Engine (v8.4+).
- Web/API Adapter or paid cloud orchestration (v9.0).
