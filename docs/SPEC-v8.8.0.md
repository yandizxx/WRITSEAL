# WRITSEAL v8.8.0 — Engineering Stabilization & Exit-Code Contract Spec

## 1. Objective
Close the highest-priority foundation reliability defects identified in the Elephant-Goldfish blind review without changing the 22-rule Core gate or adding external dependencies:
1. **Shared Chapter Discovery & Empty-Input Interception (`ai_fixed/chapter_discovery.py`)**:
   - Single `os.scandir`-based discovery function (case-insensitive `.txt`/`.md`, natural numeric sort, bracket-safe `[终稿]` paths).
   - Exclude non-chapter documentation (`README.md`, `CHANGELOG.md`, `LICENSE.md`, `CONTRIBUTING.md`, `SECURITY.md`, `SELECTION.md`, `COMPATIBILITY.md`) and dotfiles (`.hidden.md`).
   - Empty directory, directory with only excluded docs/non-text files, or directory where all discovered chapters have 0 non-whitespace characters MUST raise an error and exit with code `2` across `writseal check`, `novel-memory extract`, and `sepia-lint scan/score`.
2. **Unified `--strict` Core Gate Contract (`ai_fixed/pipeline.py`)**:
   - Default `writseal check --strict` aligns with `sepia-lint score --strict` three-state density gate (`meter["state"] == "review_recommended"` OR `memory.error_count > 0` → exit `1`).
   - Explicit `--strict-zero-hits` enables zero-tolerance mode (`core.total_hits > 0` OR `memory.error_count > 0` → exit `1`).
3. **AST Quality Ratchet & Hygiene (`score_meter.py`, `test_skills_and_ab.py`, `test_packaging_install.py`)**:
   - Remove duplicate dictionary keys and broken indentation in `ai_fixed/score_meter.py`.
   - Upgrade `test_16` to dynamically scan ALL `ai_fixed/*.py` production modules (excluding `test_*.py`) and assert zero duplicate literal dict keys alongside `<= 120` lines, `CC <= 28`, and zero bare `except`.
   - Replace hardcoded version literals in test assertions with SSOT consistency checks against `get_package_version()`.

## 2. Three-Tier Boundaries
- **Always**: Zero external dependencies; all production functions `<= 120` lines and `CC <= 28`; preserve 0/95 human false-positive baseline.
- **Never**: Silently exit `0` on empty/0-char chapter directories; never let `README.md` pollute chapter counts or `--evaluate-dry-run`.

## 3. Out of Scope (Deferred to v8.8.1–v9.0.0)
- Evaluator SSRF redirect guard, `EVAL_INCONCLUSIVE`, and strict Schema enum/quote length gate (`v8.8.1`).
- Immutable `LintConfig` refactor, private-corpus regex extraction, and shared `llm_client.py` (`v8.8.2`).
- Package rename to `writseal` and 29-skill README rewrite (`v8.8.3`).

## 4. Verifiable Success Criteria
- [x] `writseal check --dir <empty_or_readme_only_or_0byte_dir> --strict` exits `2`.
- [x] `novel-memory extract --dir <empty_dir> --out <path>` exits `2`.
- [x] `sepia-lint scan --file "[终稿]chapters"` succeeds via `os.scandir` without glob bracket failure.
- [x] `writseal check --strict` exits `0` on a 300-char chapter with 1 cliché hit (below `short_min_hits=2`), while `--strict --strict-zero-hits` exits `1`.
- [x] Clean-unzip `/tmp` full `unittest` suite passes `49/49 OK` under `-B -W error`.
