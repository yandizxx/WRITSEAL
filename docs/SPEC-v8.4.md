# WRITSEAL v8.4 — Memory Engine (`novel_memory.py`) Verifiable Delta Spec

## 1. Objective
Upgrade `ai_fixed/novel_memory.py` from basic entity/date listing to a high-precision, zero-dependency deterministic continuity & ledger auditor calibrated against real long-form fiction (anonymized long-form calibration corpus 4 calibration chapters):
1. **Zero-FP Name Variant Filter**: Eliminate honorific (`老X/小X/X总/X叔`) and verb-tail (`陈默半/陈默站`) false positives in `name_variant`.
2. **Numeric & Phase Ledger (`ledgers`)**: Detect intra-chapter valuation scale contradictions (`>= 5x` ratio, e.g., 500万估值 vs 4000万投后估值), intra-chapter project phase contradictions (`三期` vs `二期`), and countdown math contradictions (`还有三天` vs `后天`).
3. **Age Anchor & Underage Driving Audit (`age_events`)**: Anchor `18th_birthday` `(year, month)` and flag solo driving actions occurring strictly before the character turns 18 (`underage_action_conflict`, severity `error`).
4. **Cross-Chapter Motif / Character-Sheet Leakage (`motifs`)**: Flag exact height parameters or recurring template motifs repeating `>= 3` times across `>= 2` chapters (`motif_repetition`, severity `warning`).
5. **CLI `--strict` Gate**: Add optional `--strict` to `novel-memory check` (exit `1` iff `error_count > 0`; warnings alone exit `0`).

## 2. Three-Tier Boundaries
- **Always**: Zero external dependencies; preserve existing `extract`/`check` JSON keys (`characters`, `timeline`, `items`, `foreshadowing`, `settings`, `issue_count`, `error_count`, `warning_count`, `issues`); keep every function cyclomatic complexity `CC <= 28`.
- **Never**: Break existing 36 tests or let `warning`-level items trigger `novel-memory check --strict` exit `1`.

## 3. Verifiable Success Criteria
- [ ] `老刘` vs `老吴` and `陈总` vs `陈默` produce `0` `name_variant` warnings.
- [ ] `500万估值` + `5000万投后估值` in one chapter triggers `valuation_scale_conflict` (`error`).
- [ ] `三期项目节点` + `二期采购备忘录` in one chapter triggers `intra_chapter_phase_conflict` (`error`).
- [ ] `还有三天` + `后天` in one scene triggers `countdown_math_conflict` (`error`).
- [ ] `2026年12月` driving + `2027年7月` 18th birthday triggers `underage_action_conflict` (`error`).
- [ ] Repeated exact height (`一米八八` × 3 across 2+ chapters) triggers `motif_repetition` (`warning`), and `--strict` exits `0` on warnings-only vs `1` on errors.
- [ ] Real 4-chapter regression (`4 calibration chapters`) catches the real blockers with `0` `老X` false positives.
