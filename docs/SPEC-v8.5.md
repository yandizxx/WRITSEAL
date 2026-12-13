# WRITSEAL v8.5 — Memory Ledger Completion & Official Release Spec

## 1. Objective
Close the final two empirical continuity blind spots in `ai_fixed/novel_memory.py` and unify the repository version to **`v8.5.0`**:
1. **Store/Branch Status & Count Ledger (`store_ledger`)**:
   - Detect intra-chapter **pending-store-counted-as-active** conflict (`store_status_conflict`, severity `error`): e.g. `五号店尚未动工` + `全市十家门店...跑过四万三千张`.
   - Detect cross-chapter **baseline store count regression** (`store_ledger_regression`, severity `error`): e.g. Ch07 establishes `10` stores, Ch12 refers to `原本九家`.
2. **Intra-Chapter Wardrobe / Camera Shift Advisory (`prop_shifts`)**:
   - Flag `>= 2` distinct outerwear types (`夹克` vs `冲锋衣/硬壳外套` etc.) or `>= 2` distinct camera types (`微单` vs `胶片机` etc.) in one chapter without an explicit change/dual-carry cue (`prop_or_wardrobe_shift`, severity `warning`; never fails `--strict`).
3. **Version Unification (`8.5.0`)**:
   - Sync `_schema_version` (`8.5.0`) across `config/*.json` and `ai_fixed/data/*.json`, add `## [v8.5.0]` to `CHANGELOG.md`, update `README.md`, `BASELINE.txt`, and version-pin tests.

## 2. Three-Tier Boundaries
- **Always**: Zero external dependencies; keep every function `CC <= 28`; preserve 22-rule core gate & 0/95 human FP baseline; `warning` items never fail `--strict`.
- **Never**: Delete prior `CHANGELOG.md` entries or break backward compatibility of `extract`/`check` JSON keys.

## 3. Verifiable Success Criteria
- [ ] `sepia-lint --version` and `novel-memory --version` both report `v8.5.0`.
- [ ] `test_27` catches `store_status_conflict` and `store_ledger_regression` as `error`.
- [ ] `test_28` catches `prop_or_wardrobe_shift` as `warning` (never fails `--strict`) and suppresses it when explicit swap cue (`换上`) is present.
- [ ] Real 4-chapter regression (`4 calibration chapters`) catches both store conflicts + camera shift + outerwear shift with 0 `name_variant` false positives.
- [ ] Fresh clean-unzip `/tmp` test suite passes 42/42 OK with `-B -W error`.
