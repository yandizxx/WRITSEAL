# WRITSEAL v8.7 — Unified Pipeline (`ai_fixed/pipeline.py`) & Adapters Spec

## 1. Objective
Unify Core (`sepia_lint`), Memory (`novel_memory`), and Evaluator (`evaluator`) into a single deterministic CLI gate (`writseal check`) plus zero-dependency workflow adapters (`adapters/`), shipping as **`v8.7.0`**:
1. **Unified Pipeline (`ai_fixed/pipeline.py`, CLI `writseal check`)**:
   - Command: `writseal check --dir <chapters_dir> [--style <author|subtraction|structural>] [--strict] [--strict-ledgers] [--json] [--evaluate-dry-run]`
   - Executes **Core** (22-rule scan + lifestyle brand advisory on all `.txt`/`.md` chapters via `os.scandir`, safe for bracketed paths) -> **Memory** (cross-chapter entity/ledger/age/motif audit) -> optional **Evaluator** (offline `--dry-run` zero-context bundle).
   - Emits unified `schema_version: "3.0"` JSON report (`version`, `schema_version`, `summary`, `core`, `memory`, optional `style_guidance`, optional `evaluator`).
   - Exit codes: `0` = pass / advisory-only; `1` = `--strict` AND (`core.total_hits > 0` OR `memory.error_count > 0`); `2` = invalid `--dir` / `--style` / config error.
   - Heuristic ledger checks default to `warning` (never blocking `--strict` by default) and promote to `error` only when `--strict-ledgers` is explicitly enabled.
2. **Lightweight Adapters (`adapters/`)**:
   - `adapters/pre-commit-hook.sh`: Git pre-commit hook preferring `writseal` CLI (fallback `python3 -B -m ai_fixed.pipeline`), safe for empty `WRITSEAL_STYLE` and missing chapters directory.
   - `adapters/writseal-ci.yml`: GitHub Actions workflow template (`pip install --no-deps .` + `writseal check --strict`).
3. **Package Entrypoint, Security Hardening & Version (`8.7.0`)**:
   - Register `writseal = "ai_fixed.pipeline:main"` in `pyproject.toml` `[project.scripts]`.
   - Harden `evaluator.py` (Gemini key in `x-goog-api-key` header, HTTPS or local loopback-only `_validate_url` SSRF guard, non-greedy JSON decoder, `--config` `try/finally` restore).
   - Unify `_schema_version` / docs / tests to `8.7.0`.

## 2. Three-Tier Boundaries
- **Always**: Zero external dependencies; every function `CC <= 28`; preserve all prior tests; warnings/advisories never fail `--strict`.
- **Never**: Require network access or external packages in default `writseal check`; never pass API keys in URL query parameters or allow external plaintext HTTP endpoints.

## 3. Verifiable Success Criteria
- [x] `python3 -B -m ai_fixed.pipeline check --dir <dir> --style structural --strict --json` returns unified `schema_version: "3.0"` JSON, exits `0` on clean/warning-only dirs and `1` on hard hits/errors.
- [x] `adapters/pre-commit-hook.sh` and `adapters/writseal-ci.yml` pass static checks; YAGNI `stdio_bridge.py` removed.
- [x] Real 4-chapter regression (`4 calibration chapters`) exits `0` under `writseal check --strict` (heuristic ledgers as warnings, 0 false-positive blocking) and exits `1` under `writseal check --strict --strict-ledgers` (`memory.error_count == 4`).
- [x] Clean-unzip `/tmp` full `unittest` suite passes `47/47 OK` (`-B -W error`).
