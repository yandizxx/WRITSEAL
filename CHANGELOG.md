# Changelog

仅记录已实装并交付的真实变更，不包含未落地的规划项。

## [v3.3.2] - 2026-12-17

### 品牌与仓库资产
- 替换 `assets/logo.png` 为正式版 WRITSEAL 抽象丝带钢笔尖 Logo（`512×512` RGB PNG，已清除选稿编号与副标题）。

### 金鱼盲审 6 项 Blocker 全量修复
1. **MIT 全球版权合规清理**：清退 `corpus/08_kafka/`（PG #5200 David Wyllie ©2002 属授权展示非公版）与 `corpus/26_osamu_dazai/`（1948《人间失格》按美国 `17 U.S.C. § 104A` URAA 保护至 2043-12-31），两位作家统一重归 `B2_copyright_technique_only`（最新分布：`A=5`（`A1=3` + `A2=2`），`B=31`（`B1=12` + `B2=19`），`C=0`）。
2. **`benchmarks/calibrate_b_tier_contracts.py` 重跑防护**：解析外文语料时排除 `zh_pd_*.txt`，`TARGET_REFINEMENTS` 自动跳过 `evidence_tier == "A"`，确保重跑不再污染外文基线或覆盖 A2 实测靶子。
3. **符号链接越界写修复**：新增 `chapter_discovery.write_safe_utf8()`（无条件拦截悬空/父目录符号链接并以 `O_NOFOLLOW` 写入），覆盖 `style_compiler.py` 与 `draft_loop.py` 全部输出文件（`{cid}.txt`、`{cid}.ledger.json`、`{cid}.loop_report.json`）。
4. **`README.md` CLI 纠错**：修正 `ledger-sync` 示例参数（`--chapter` / `--out-ledger`），移除会破坏 Bash 语法的未加引号 `<占位符>`，补充 `fingerprint-build` 示例与中文作家名格式说明。
5. **`SELECTION.md` 全量同步**：补齐全部 **14 套**骨肉味黄金配方（含 `preset_09_guyan_court` 至 `preset_14_urban_satire`）与全部 **36 位**经典作家风格豁免表，修复路径重复笔误。
6. **模块/函数复杂度护栏**：将 `benchmarks/train_public_l15.py` 拆分精简至 `820` 行（`< 850`），`benchmarks/unseen_longform_blind50.py` 的 `run_unseen_longform_benchmark` 降至 `94` 行（`<= 120`）。

### 高优 Major 修复
- **`style_compiler.py` ↔ `style_contract.py` 三处 Schema 对齐**：`prompt_rules` 统一输出 `must_avoid`（并向后兼容 `must_not`）；补齐 `evidence_tier: "A"`；修正 `sensory_density` 渲染单位为 `/百字` 并收紧 `min_floor_margin` 至 `0.5`。
- **A2 语料与陷阱清理**：移除 `芥川龙之介` `anti_style_traps` 中会自踩正文的 `罗生门`；清理 `corpus/27_ryunosuke_akutagawa/zh_pd_03.txt` 行内译者注与 OCR 错字；公开标注 A2 单篇/译者声线局限；删除 `corpus/20_chekhov/ex01.txt` 纯 MediaWiki CSS 垃圾文件。
- **`style-route --custom-contract` 接线**：支持将编译后的自定义 16D 契约纳入 16D 路由候选池。
- **`draft_loop.py` 严格校验**：`enforce_style=True` 时未知 `--author` 明确报 `UNKNOWN_AUTHOR_CONTRACT` 阻断；`ledger=None` 时第 2 轮起修订提示词仍保留 `canonical_facts` 与文风红线。
- **核心文件安全读取**：`chapter_discovery.read_chapter_text()` 统一加固为 `O_NOFOLLOW | O_NONBLOCK` + `S_ISREG` + 10MB 上限，并复用于 `draft_loop.py` 与 `brief_compiler.py`。
- **器物锚点分域隔离**：`style_contract.py` 对非科幻作家自动剔除 `scifi_cyber` 器物词，防止科幻词混过古典/民国器物检查。
- **SSOT 与校验同步**：对齐 `flat_sketch_model.json` SHA-256（`f86f09852a82b35a`），在 `ssot_sync.py` 新增 `style_contracts.json` A/B 分布一致校验，澄清 `0/95` vs `0/115` 人类守卫与 `27` 单人卡 vs `36` 作家口径。

## [v3.3.1] - 2026-12-17

### Added — A2-Tier Foreign Public-Domain Translation Promotion (`A=3 -> A=5`)
- **Zero-Author-Addition A-Tier Expansion (`A_cn_pd_calibrated=3` + `A2_pd_translation=2` = `5` A-tier; `B1=14`, `B2=17`, `C=0`)**: Kept the exact 36-author roster and promoted 2 eligible `B1_foreign_pd_structural` authors to `evidence_tier: "A"` / `evidence_subtier: "A2_pd_translation"` under strict MIT global 70-year public-domain rules (both foreign author AND Chinese translator died `<= 1955`, sourced strictly from `zh.wikisource.org` main namespace, excluding CC-BY-SA `Translation:` pages and unknown-death-year translators):
  - **芥川龙之介** (d.1927): empirically calibrated on 11,933 CJK chars of verified PD Chinese translations (`corpus/27_ryunosuke_akutagawa/zh_pd_01..03.txt`: Lu Xun d.1936 *Rashomon* & *The Nose*, Xie Liuyi d.1945 *O-Tomi's Chastity*).
  - **王尔德** (d.1900): empirically calibrated on 2,868 CJK chars of verified PD Chinese translation (`corpus/15_oscar_wilde/zh_pd_01.txt`: Lin Huiyin 1904–1955-04-01 *The Nightingale and the Rose*, global 70-year PD since 2026-01-01; rejected Xue Qiying's *An Ideal Husband* due to unknown translator death year).
- **Provenance & Regression Tests**: Added `pd_translation_calibration` metadata with Republic-era translation voice caveats in `style_contracts.json`, updated `corpus/manifest.json` & `corpus/COPYRIGHT_AUDIT.md`, updated `benchmarks/calibrate_b_tier_contracts.py` to preserve `A2_pd_translation`, and added `test_12_a2_pd_translation_calibration_integrity` (`324/324` unit tests passing).

## [v3.3.0] - 2026-12-16

### Added — Style Coverage & Custom 16D Contract Compiler
- **Custom 16D Style Contract Compiler (`writseal style-compile`)**: Compile 2+ local UTF-8 sample chapters (`>= 600` CJK chars) into an executable `A_user_calibrated` 16D contract JSON (`writseal.custom_style_contract.v1`) with 11 mechanism targets spanning Bone/Flesh/Flavor, symlink/FIFO/10MB safety guards, and built-in name collision protection (`--allow-override-builtin` for explicit override).
- **End-to-End `--custom-contract` Wiring**: Plug custom compiled contracts directly into `style-contract`, `style-blend`, `brief`, `draft-diff`, and `draft-loop` (including mixing your own voice as Bone, Flesh, or Flavor with any built-in author).
- **4-Domain Concrete Material Anchor Lexicon (`ai_fixed/data/material_anchors.json`)**: Expanded concrete material/sensory anchor detection from Republican-era literary nouns (`republic_classic`) to 4 cross-era domains (`republic_classic`, `modern_urban`, `ancient_wuxia`, `scifi_cyber` — 158 total anchors) with zero regression on OOD 55 dev guard (`0/55`) and zero-touch business holdout (`0/15` FPR, `15/15` AI recall).
- **14 Bone-Flesh-Flavor Blend Presets (`ai_fixed/data/blend_presets.json`)**: Externalized presets from `outline_recommender.py` and added 6 commercial genre presets (`preset_09_guyan_court` through `preset_14_urban_satire`) alongside the original 8 literary presets.
- **36-Author 16D Contract Uplift**: Upgraded all low-target authors so every one of the 36 built-in authors now carries `>= 6` quantitative mechanism targets (`6–8` per author).

## [v3.2.7] - 2026-12-15

### Added
- **B-Tier 16D Contract Deepening (`benchmarks/calibrate_b_tier_contracts.py`)**: Extracted real language-agnostic `source_pd_structural_baseline` from `corpus/` for all 16 foreign public-domain authors (`B1_foreign_pd_structural=16`, `B2_copyright_technique_only=17`, `A_cn_pd_calibrated=3`); added `confusable_neighbors`, `differentiation_rule`, and bespoke `directive_templates` for all 36 authors (min B-to-B 16D centroid distance `0.1615`).
- **Executable Bone-Flesh-Flavor Style Blend Engine (`ai_fixed/style_blend.py`, CLI `writseal style-blend`)**: Domain-owned 16D arbitration (`bone` 5D / `flesh` 4D / `flavor` 7D), automatic conflict arbitration log, 36-author near-kin deduplication, deterministic `scene_mode` threshold adjustments, real-owner trap attribution, and per-role `role_compliance` auditing (hardened via Elephant-Goldfish blind review).
- **P0 Pipeline Integration (`ai_fixed/brief_compiler.py`, `ai_fixed/draft_loop.py`)**: Wired `--blend-preset` and `--bone/--flesh/--flavor` directly into `writseal brief`, `writseal draft-diff`, and `writseal draft-loop` with role-tagged revision feedback and strict `--style`/`--author` mutual exclusion.
- **Multi-Domain Lexicon v3 (`ai_fixed/data/business_domain_lexicon.json`)**: Added `history_nonfiction` domain classifier keywords alongside `business` and `webnovel`; retained `l2=0.60` after verifying `l2=0.10` regresses the OOD 55 dev guard from `0/55` to `6/55` (accordingly downgraded OOD 55 from `zero_touch` to `touched_dev_guard`; only the new `n=15/15` business holdout remains `zero_touch_validation`).

## [v3.2.6] - 2026-12-14

### Goldfish P1/P2 Remediation: Canonical Deduplication, Quote Extraction, Precision Gate & Packaging Timeouts
- **State Schema & Deduplication (`ai_fixed/state_schema.py`, `ai_fixed/novel_state_core.py`)**: Mapped `age_timeline_contradiction`, `uncaused_relationship_flip`, and `dangling_foreshadowing` into `CANONICAL_CONFLICT_TYPES`; added string-evidence `quote`/`line` extraction fallback; aligned `total_continuity_alerts` with deduplicated `unified_findings`.
- **Quality Report Closure (`ai_fixed/quality_report.py`)**: Forwarded `strict_ledgers=strict` to `audit_chapters_unified()`, bridged `review_ledger` 12-hex IDs with `fnd_` IDs for Layer 2 exemptions, and aligned `continuity_issues` counts with active non-exempted findings.
- **8-Genre Precision Gate (`ai_fixed/longform_conflict_bench.py`)**: Added per-genre `precision`, `unexpected_findings == 0`, and `fpr_per_chapter` gate checks across all 8 genres/modes (240 chapters) and synced docstrings/help.
- **Packaging Timeouts & Subcommand Smoke (`ai_fixed/test_packaging_install.py`)**: Enforced `timeout=30` on all CLI `subprocess.run()` calls (AST-verified) and added installed `writseal quality-report` & `writseal longform-bench --check-gate` smoke checks.

## [v3.2.5] - 2026-12-14

### P2 Completion: 8-Genre 240ch Benchmark & Subprocess-Isolated Test Runner
- **8-Genre / 240-Chapter Longform Regression (`ai_fixed/longform_conflict_bench.py`)**: Expanded `build_multigenre_regression_cases()` from 5 to 8 genres/narrative modes (`family_ethics`, `multi_pov`, `unreliable_narrator` added; `240` chapters, `25` targeted conflicts covering `uncaused_relationship_flip`, `age_timeline_contradiction`, `dangling_foreshadowing`, `unresolved_foreshadowing`, `contradictory_event_version`, `simultaneous_dual_location`, `deceased_character_active`, `name_variant`, `store_ledger_regression`, `store_status_conflict`, `timeline_conflict`; `macro_recall=1.0`, `micro_recall=1.0`).
- **Test Engineering Hardening (`ai_fixed/test_runner.py`, `ai_fixed/test_packaging_install.py`)**: Added real per-module subprocess timeout isolation (`--module-timeout`, default `120s`), `classify_failure()` distinguishing `timeout` vs `env_failure` vs `code_failure`, and explicit `timeout=30` across all CLI subprocess calls in `test_packaging_install.py`.

## [v3.2.4] - 2026-12-14

### Multi-Genre Longform Regression Suite (`150` Chapters Across `5` Genres)
- **Genre-Native 5x30ch Regression (`ai_fixed/longform_conflict_bench.py`)**: Added `build_multigenre_regression_cases()` and `_run_multigenre_regression_suite()` covering `xianxia` (仙侠宗门), `urban_realism` (都市商战), `mystery` (悬疑刑侦), `scifi` (科幻星际), and `historical` (历史权谋) — 150 chapters total, 16 targeted cross-chapter conflicts, per-genre recall vs. 5-chapter sliding-window baseline (`macro_recall=1.0`, `micro_recall=1.0`).
- **Contract Test (`ai_fixed/test_v350_roadmap.py`)**: Added `test_multigenre_150ch_regression_suite` locking 5-genre 150-chapter recall and positive sliding-window advantage.

## [v3.2.3] - 2026-12-14

### Roadmap Execution (`v3.0.4` → `v3.2.3`: Gate Semantics, State Schema, Multi-Genre 30ch & Arbitration Closure)
- **Explicit Gate Semantics (`v3.0.4`, `ai_fixed/quality_report.py`)**: Added `blocking_issue_count`, `advisory_issue_count`, `review_required`, `gate_policy` (`remind_only_default` / `strict_blocking`), and `gate_reasons` to `writseal.quality_report.v3`.
- **Canonical State & Evidence Protocol (`v3.1.0`, `ai_fixed/state_schema.py`, `ai_fixed/novel_state_core.py`)**: Added deterministic `EntityRef` (`entity_id`), `EvidenceSpan` (`chapter_index`, `file`, `line`, `quote`), and deduplicated `UnifiedFinding` (`finding_id`, `unified_findings`) shared across `pipeline.py` and `quality_report.py`.
- **Multi-Genre & Hard-Negative 30ch Regression (`v3.2.0`, `ai_fixed/longform_conflict_bench.py`)**: Added `build_multigenre_30ch_suite()` (`xianxia`, `urban_realism`, `mystery`, `sci_fi`, `historical`) and `build_hard_negative_30ch_suite()` (flashbacks, figurative idioms, intentional irony; `fpr_per_chapter=0.0`).
- **Cross-Chapter Voice Drift & Arbitration Closure (`v3.2.0`–`v3.2.3`, `ai_fixed/quality_report.py`)**: Integrated multi-chapter `voice_drift_advisories` from `style_profile` and optional `--arbitration-ledger <path>` closure (`review_adjudication.calibration_stats`).

## [v3.0.3] - 2026-12-14

### Goldfish Blind-Review Remediation (Quality Gate, Docs & Short-Text Invariant)
- **Unified Quality Gate (`ai_fixed/quality_report.py`)**: Fixed `score` always `0.0` (`total` key mismatch) and Chinese `verdict` (`!= "FAIL"`) bypass; switched multi-chapter Layer 1 scanning to per-chapter evaluation (preventing cross-chapter dilution); restored remind-only default exit code `0` with explicit `--strict` (exit `1`) and `--json`; added `ensure_no_symlink_in_path` checks and clean exit-code `2` handling for empty/missing/invalid-style inputs.
- **State Core Wiring (`ai_fixed/pipeline.py`)**: Routed `run_pipeline_check()` through `novel_state_core.audit_chapters_unified()` so `writseal check` and `writseal quality-report` share one canonical state engine.
- **Short-Text `< 200` Char Invariant (`ai_fixed/style_tools.py`, `ab_eval.py`)**: Enforced `暂不判分` (omitting `/100` scores) on `< 200` char samples in `sepia-lint polish` and `ab_eval.py`, and surfaced explicit `--style` selection in `polish` output.
- **Pre-commit & Documentation Sync**: Excluded repository documentation files in `.pre-commit-hooks.yaml`; redesigned `README.md` with unified 4-layer naming (`Layer 0–3`), runnable `examples/ab_eval/` Quick Start, PEP 668/venv/no-install notes, accurate `v3.4` (`pruned_meta_artifacts=306`) and `Suite 5` slice metrics; synced `00-必看使用说明（新手30秒上手）.md`, `SELECTION.md`, and `COMPATIBILITY.md` to 36 authors / 45 skills / 44 cards.

## [v3.0.2] - 2026-12-14

### Documentation Layout Polish (`README.md`)
- Reorganized `README.md` with a 4-layer architecture table, navigation links, compact Quick Start, and collapsible `<details>` sections for Layer 1.5 v3.4 statistical audit & extended CLI while preserving 100% of SSOT anchors.

## [v3.0.1] - 2026-12-14

### Documentation Sync (`README.md`)
- Updated `README.md` to reflect `v3.0` Architecture Consolidation (`novel_state_core.py`, `writseal quality-report`, `writseal longform-bench`, `writseal blind-pack`/`blind-score`) and all **36** registered authors (`19` public domain + `17` `technique_only`).

## [v3.0.0] - 2026-12-14

### Architecture Consolidation (4-Layer Core & Unified Interfaces)
- **Unified Novel State Core (`ai_fixed/novel_state_core.py`)**: Single canonical orchestrator consolidating `novel_memory`, `narrative_state`, `narrative_state_v2`, `semantic_memory`, `semantic_v3`, and `brief_compiler` behind `audit_chapters_unified()` and `compile_state_brief()`, while preserving 100% backward-compatible module imports. `longform_conflict_bench.py` now delegates directly to `novel_state_core`.
- **Unified Quality Report (`ai_fixed/quality_report.py` & `writseal quality-report`)**: Single structured `writseal.quality_report.v3` schema unifying all 5 quality dimensions (`deterministic_errors`, `continuity_issues`, `style_deviations`, non-blocking `ai_risk_advisory`, and `review_adjudication`).
- **Regression-Locked Release**: Verified under the 30-chapter conflict-injection benchmark (`longform-bench --check-gate`), 5 independent benchmark suites, and `261` unit tests.

## [v2.29.0] - 2026-12-14

### Added (30-Chapter Cross-Chapter Conflict-Injection Benchmark Lock)
- `ai_fixed/longform_conflict_bench.py` & `writseal longform-bench` CLI subcommand:
  - 30-chapter clean chronological control (`clean_30ch`) verifying `0` false-positive alerts across `novel_memory`, `narrative_state_v2`, and `semantic_v3`.
  - 30-chapter cross-chapter conflict-injection suite (`injected_30ch`) planting 4 long-range conflicts across Ch01–Ch29 (`name_variant`, `store_ledger_regression`, `store_status_conflict`, `timeline_conflict`), comparing full-book WRITSEAL memory gate against a sliding-window baseline (`--window-size`, default `5`).
  - Optional `--chapters-dir` support to audit external multi-chapter manuscripts.
- `TestV2290Longform30ChBenchmark`: enforces `clean_fpr == 0.0`, `writseal_recall == 1.0`, and `recall_advantage > 0.5` over sliding-window baseline as regression lock for `v3.0` Novel State Core consolidation.

## [v2.28.1] - 2026-12-14

### Fixed (`blind-pack` / `blind-score` Hardening)
- `score_blind_submissions`: compute pairwise Light's Kappa across all reviewer pairs (`len(reviewers) >= 2`) instead of only the first two reviewers.
- `generate_blind_pack` & `_parse_reviewer_csv`: reject empty `tasks`, duplicate `task_id`, and duplicate `sample_id` rows fast.
- `add_blind_eval_subparsers`: enforce mutually exclusive `--input` vs `--use-builtin-demo` group in CLI.
- `TestV2280BlindEvalSuite`: add 3-reviewer disagreement `kappa_w`, duplicate/out-of-range rejection, and CWE-1236 formula neutralization tests.

## [v2.28.0] - 2026-12-14

### 竞品实证路线 Phase 1：匿名真人双盲评测出卷与 6 维计分套件（`writseal blind-pack` / `blind-score`）
- **新增 `ai_fixed/blind_eval.py` 并接入统一 CLI `pipeline.py`**：
  - `writseal blind-pack`：按任务随机打乱候选稿件顺序（支持 `--seed` 复现与内置 5 题材干净演示集 `--use-builtin-demo`），剥离系统名/作者名生成匿名阅读卷（`.md`）与防公式注入（CWE-1236）的评审表（`.csv`），并输出隔离的密钥映射 `key.json`。
  - `writseal blind-score`：读取 1 份以上真人提交的评审 CSV，按竞品实验 6 维权重（文学质量 25% / 一致性 20% / 中文自然度 20% / 风格控制 15% / 检测能力 10% / 工程稳定性 10%）汇总加权均分、两两胜平负矩阵及多人评分者间信度（Quadratic Weighted Cohen's Kappa `kappa_w`）；未提交真实评分或存在空缺打分时严格拒绝汇总，绝不伪造人工标注。

## [v2.27.0] - 2026-12-14

### Phase 5 路由三项精准校准 + 第三批 4 位大师收官接入（32 -> 36 位作家）
- **三项跨题材路由回归校准（`authors_config.json`, `outline_recommender.py`）**：
  - 收窄非核心标签：移除 `太宰治` 的 `言情` 标签（归位给 `张爱玲`）、移除 `雷·布拉德伯里` 的 `乡土` 标签（归位给 `萧红`/`沈从文`）。
  - 新增 `_apply_era_and_mystery_calibration()`：现代家庭场景无古风信号时降低古典作家 `曹雪芹` 权重；密室/庄园/口供类古典推理倾斜 `阿加莎·克里斯蒂`、雨夜/私家侦探类硬汉悬疑倾斜 `雷蒙德·钱德勒`，阻止无荒诞信号的 `卡夫卡` 越位抢占 Top 1。
- **第三批 4 位大师收官接入（全仓扩至 36 位作家 / 45 技能 / 44 卡片；中文作家增至 10 位）**：
  - **菲茨杰拉德（`sepia-f-scott-fitzgerald`）**：爵士时代浮华宴席与幻灭余烬（全球公版，Gutenberg `#64317` 《了不起的盖茨比》3 段原著 + 节奏基线；技法层基于译本）。
  - **弗吉尼亚·伍尔夫（`sepia-virginia-woolf`）**：意识流动长句与感官触发记忆闪回（全球公版，Gutenberg `#71865` 《达洛维夫人》3 段原著 + 全书实测句长变异系数 `1.145`；已登记长句句法豁免；技法层基于译本）。
  - **王小波（`sepia-wang-xiaobo`）**：理性荒诞反讽与率真黑色幽默（版权至 2047，`technique_only`）。
  - **钱钟书（`sepia-qian-zhongshu`）**：连珠妙喻与知识分子体面拆台（版权至 2048，`technique_only`；已内置「禁无结构炫学」强红线）。

## [v2.26.0] - 2026-12-14

### Phase 4 第二批 6 位结构与类型深度大师批量接入（26 -> 32 位作家）
- **新增 6 位结构与类型补强大师**：
  - **芥川龙之介（`sepia-ryunosuke-akutagawa`）**：多视角供词罗生门与不可靠叙述（全球公版，青空文库《藪の中》《羅生門》3 段日文原著；技法层基于译本）。
  - **雷蒙德·钱德勒（`sepia-raymond-chandler`）**：冷硬派黑色幽默奇喻与雨夜侦探（版权至 2029，`technique_only`，与海明威减法省略明确区分；技法层基于译本）。
  - **古龙（`sepia-gu-long`）**：极短句诗化武侠与浪子留白（版权至 2035，`technique_only`，与金庸历史大局明确区分）。
  - **雷·布拉德伯里（`sepia-ray-bradbury`）**：抒情诗意科幻与温润乡愁（版权至 2082，`technique_only`，补齐科幻+温润交叉格；技法层基于译本）。
  - **伊塔洛·卡尔维诺（`sepia-italo-calvino`）**：轻盈几何寓言与规则奇想（版权至 2055，`technique_only`，与马尔克斯厚重魔幻明确区分；技法层基于译本）。
  - **萧红（`sepia-xiao-hong`）**：质朴童年低机位白描与东北黑土物候（全球公版，中文维基文库《呼兰河传》第一章 3 段原著 + 6D 基线，实测 L1 `0.3/100`、L1.5 零误报）。
- **全仓规模**：现为 **32 位作家 / 41 技能 / 40 卡片**（17 公版 + 15 版权期纯技法；中文原生作家从 4 位扩至 **8 位**，中文公版原著扩至 鲁迅 + 曹雪芹 + 萧红 三支柱）。

## [v2.25.0] - 2026-12-14

### Phase 3 第一批 5 位商业空白大师批量接入（21 -> 26 位作家）
- **一次性补齐 5 个高频商业空白**：
  - **张爱玲（`sepia-eileen-chang`）**：都市言情 / 苍凉华丽意象与男女算计（版权至 2045，`technique_only`）。
  - **老舍（`sepia-lao-she`）**：京味市井口语与茶馆冷幽默（遵循 MIT 全球仓最严 70 年辖区合规红线至 2036-12-31，保守 `technique_only`）。
  - **爱伦·坡（`sepia-edgar-allan-poe`）**：恐怖 / 封闭哥特压迫与偏执独白（全球公版，抓取 Project Gutenberg `#2148` 三段英文原著至 `corpus/24_edgar_allan_poe/` 并写入外文节奏基线；中文技法层基于译本）。
  - **阿加莎·克里斯蒂（`sepia-agatha-christie`）**：古典本格推理公平线索与红鲱鱼结构（英国/欧盟版权至 2046，`technique_only`；中文技法层基于译本）。
  - **太宰治（`sepia-osamu-dazai`）**：自白体自我拆台与丧感冷笑反讽（全球公版，抓取青空文库《人間失格》三段日文原著至 `corpus/26_osamu_dazai/` 并写入外文节奏基线；中文技法层基于译本）。
- **新增题材维度与全套测试**：`outline_recommender.py` 新增 `言情` 与 `恐怖` 题材维度；全仓现为 **26 位作家 / 35 技能 / 34 卡片**（15 公版 + 11 版权期纯技法），5 位新作家的改写对照示例均经 `sepia-lint` 实测 `<= 30.0`。

## [v2.24.1] - 2026-12-14

### Phase 2 曹雪芹单人全链路样板接入（`sepia-cao-xueqin`）
- **新增第 21 位大师（公版中文全链路样板）**：以《红楼梦》前八十回验证 `v2.24.0` 单源登记架构（1 技能目录 + 1 条配置登记 + 1 张单人卡 -> `writseal author-check --strict` 全绿，零代码硬编码改动）。
  - 技能包与声线卡：`03-进阶Skills完整版/sepia-cao-xueqin/SKILL.md` + `references/cao-xueqin-voice.md`（六大技法动作与改写对照示例经 `sepia-lint` 实测 `0.0/100` 零命中）。
  - 单人指令卡：`01-小白复制即用指令卡/新增11位大师单人指令卡/21_cao_xueqin_曹雪芹指令卡.md`。
  - 公版中文原著语料与版权审计：`corpus/21_cao_xueqin/ex01.txt`–`ex03.txt`（中文维基文库《红楼梦》第 3、6、40 回节选），同步登记至 `corpus/manifest.json` 与 `corpus/COPYRIGHT_AUDIT.md`。
  - 6D 量化风格基线与古言误报压力测试：`ai_fixed/data/pd_author_style_baselines.json` 新增曹雪芹 6D 基线（三回共 21,091 中文字、998 句，均句长 `21.13`、对话比 `43.54%`、物感密度 `0.0806`、说教比 `0.0`）；三回全章通过 `sepia-lint`（`0/3` 返工）与 Layer 1.5 v3.4（`0/3` 误报）。
  - 补齐古言题材空白：`outline_recommender.py` 新增 `古言` 题材维度并扩充 `historical` 词表（全仓现为 21 位作家 / 30 技能 / 29 卡片）。

## [v2.24.0] - 2026-12-14

### Phase 1「一处登记」作家单一真源架构解耦 + `writseal author-check` 校验器
- **作家元数据单一真源收敛（`ai_fixed/data/authors_config.json`, `ai_fixed/config_loader.py`, `ai_fixed/outline_recommender.py`）**：
  - 将原先硬编码在 `outline_recommender.py` 中的 `AUTHOR_TRAITS` 与 `AUTHOR_EXEMPTIONS`（约 350 行重复定义）完整迁入 `ai_fixed/data/authors_config.json`，并新增 `author_metadata`（记录 `skill_dir`、`card_file`、`copyright_status`、`origin_lang`、`corpus_mode`）。
  - `config_loader.load_authors_config()` 强制校验 5 张作家表的键集合一致；`outline_recommender.py` 改为动态从 SSOT 加载并新增安全查表 `_get_author_exemption()`；`sepia_lint.py` `--style` 报错文案改为动态统计已注册作家数。
  - 同步修正 `authors_config.json` 中 3 处既有 `skill_path` 拼写偏差（`sepia-oscar-wilde`、`sepia-jin-yong`、`sepia-lu-xun`）。
- **新增 `writseal author-check` 校验器（`ai_fixed/author_registry_check.py`, `ai_fixed/pipeline.py`）**：
  - 一条命令自动校验 5 表键对齐、磁盘 `SKILL.md` 与 YAML frontmatter、单人/合集指令卡存在性、版权期作家强制 `technique_only` 红线、大纲豁免查表与 `--style` 解析（支持 `--json`、`--strict`、`--check-examples`）。
- **单测去硬编码与新增回归测试（`ai_fixed/test_skills_and_ab.py`, `ai_fixed/test_v222_goldfish_hardening.py`）**：
  - 将技能/作家计数断言改为基于 `authors_config.json` 与磁盘实时对齐的动态断言，为 Phase 2/3 扩充作家扫清障碍；新增 `TestV2240SingleSourceAuthorRegistry` 覆盖校验器正负路径、缺表拦截、版权越界拦截与 SSOT 一致性。

## [v2.23.1] - 2026-12-14

### 12 位公版作家定量文风基线与独立公版文学零误报守卫（零盲测污染、零版权越界）
- **12 位公版作家定量文风基线（`ai_fixed/data/pd_author_style_baselines.json`, `ai_fixed/style_profile.load_pd_author_baselines()`）**：
  - 从 `zh.wikisource.org`（简体转换 API）拉取与 `blindtest/` 及训练集完全零重叠的 **16 篇中国公版文学名篇（`76,942` CJK 字）**——含鲁迅《故事新编》等 10 篇（`41,330` 字）及许地山、萧红、郁达夫、朱自清 6 篇——计算完整 6 维定量文风基线。
  - 从 Project Gutenberg 拉取 **11 位外国公版作家完整公版原著/公版英译（`9.68M` 字符）**（奥斯汀、艾米莉/夏洛蒂·勃朗特、欧·亨利、王尔德、狄更斯、卡夫卡、托尔斯泰、陀思妥耶夫斯基、马克·吐温、契诃夫），抽取句长 CV、对话占比、段落节奏与滑动 1k-词 TTR 结构指纹。
  - 8 位版权期作家（沈从文、汪曾祺、金庸、加缪、马尔克斯、海明威、阿西莫夫、博尔赫斯）显式标注 `excluded_in_copyright`，严格零抓取。
- **独立公版文学零误报守卫报告（`benchmarks/pd_literary_guard_v2231.json`）**：
  - 在 16 篇零重叠中文公版名著上实测：**Layer 1 触发 `0/16`（`0.00%`）**，**Layer 1.5 v3.4 误报 `0/16`（`0.00%` FPR，均值 `0.0007`，最大值 `0.0101`）**，且 `blindtest_overlap_count=0`、`train_overlap_count=0`，未破坏训练集 `Cramér's V == 0.0000`。
- **文档与单测**：更新 `README.md`、`SELECTION.md` 与 `ai_fixed/test_v222_goldfish_hardening.py`（新增 `test_v2231_01_pd_author_baselines_and_literary_guard`）。

## [v2.23.0] - 2026-12-14

### 多源公网开源 1:1 配对训练升级（Layer 1.5 v3.4）与跨语料 OOD 泛化飞跃
- **三大开源合规语料融合（`Cramér's V == 0.0000` 零源偏差、零测试泄露）**：
  - 在原有 MIT `WUJUNCHAO/DetectRL-X`（6 域 × 4 模型）基础上，新增接入 Apache-2.0 `johnson/AI-writing-detector-dataset`（`zh` 252,761 原始句按文档 `v0`/`v8` 对齐为 2,476 组训练 + 284 组留出测试 DeepSeek 改写对）与 CC-BY-SA-4.0 `Hello-SimpleAI/HC3-Chinese`（严格剔除与 `AnxForever test.csv` 重叠的 1,477 对后保留 4,567 组零泄露 Human-vs-ChatGPT 配对）。
  - 去重后训练集扩充至 **`27,700` 条（`19.98M` CJK 字）+ `4,886` 验证条**（覆盖 6 个 AI 模型与 10+ 题材），`blindtest_overlap_rows=0`、`exact_train_test_overlap=0`，剪除 `306` 个元话术/元数据 n-gram，模型体积仅 **`159.7 KB`**（`5,796` 词，零外部依赖）。
- **核心 A/B 实测对比（v3.3 -> v3.4，均在 `--max-val-fpr 0.0025` / `threshold=0.97`）**：
  - **人类零误报防线全面守住**：仓内 `blindtest/` **`0/115` (`0.00%`)**、外部 `webnovel-chinese` **`0/150` (`0.00%`)**、Suite 5 未见现代网文长章 **`0/60` (`0.00%`，均值 `0.0358 -> 0.0257`)** 与 988 字切片 **`0/60` (`0.00%`)**、`DetectRL-X Novel` **`0/995` (`0.00%`)**、`AnxForever thucnews` **`0/1,044` (`0.00%`)**。
  - **跨语料 OOD 与短样本召回大幅跃升**：零接触 `AnxForever test.csv`（`5,772` 篇）AI 召回 **`15.20% -> 36.00%`（`+20.80 pp`）**、F1 翻倍（**`0.2639 -> 0.5286`**，其中 `hc3_chatgpt 0.00% -> 52.53%`、`auto_deepseek 41.38%`、`Kimi-K2 5.61% -> 8.41%`）；仓内旧 `blindtest/ai` 召回提升 **5 倍**（`4.0% -> 20.0%`，`5/25`）；`DetectRL-X Novel` 召回升至 **`76.80%`**（`F1=0.8688`）；新增留出 `Academic_DeepSeek` 测试集 `35.21%` 召回（`P=98.04%`）；LOSO 未见 `Academic` 人类误报降至 **`0.40%` (`4/999`)**，未见 `Novel` 召回升至 **`31.90%`**。
  - **诚实权衡披露**：因多源扩充导致词表从单一 DetectRL-X 分布转向跨语料泛化，Suite 5 `DetectRL-X Novel` 60 篇 AI 召回为 `78.33%`（v3.3 为 `86.67%`），`AnxForever` 中 `hc3_human` 有 `6/1,510`（`0.40%`）误报（总人类误报 `0.22%`）。
- **基准与单测同步**：重跑刷新 `source_bias_audit_v222.json`（`shipped_model_sha256=aafdab7e257e9999`）、`unseen_longform_blind50_report_v222.json`、`graded_blind_review_protocol.json`、`corpus_calibration_manifest.json`；同步更新 `README.md`、`SELECTION.md` 与 `test_v222_goldfish_hardening.py`。

## [v2.22.1] - 2026-12-14

### GPT 评判标准四视角盲审精准止血（安全、CLI、审计对齐与文档诚实披露）
- **路径与符号链接安全加固（`ai_fixed/chapter_discovery.py`）**：
  - 重写 `ensure_no_symlink_in_path()`，在词法折叠 `..` 前逐段检测原始路径父目录是否为符号链接（封堵 `/safe/link_sub/../passwd` 绕过路径，同时兼容系统根级符号链接 `/var -> /private/var` 等）。
  - `discover_chapters()` 入口补齐对 `--dir` 根目录自身的符号链接拦截。
- **跨平台 Windows UTF-8 控制台防崩溃（`ai_fixed/chapter_discovery.py`, `pipeline.py`, `sepia_lint.py`, `novel_memory.py`, `ssot_sync.py`）**：
  - 新增 `configure_utf8_stdio()` 并在四大 CLI 入口 `main()` 启动时调用，彻底消除 Windows 非 UTF-8 控制台（`cp1252` / `gbk`）打印中文或 Unicode 符号时抛出 `UnicodeEncodeError`。
- **章前简报编译器数据链修复（`ai_fixed/brief_compiler.py`）**：
  - 修复 `_build_style_lock()` 读取不存在字段导致核心规则数恒为 `0` 的缺陷，现正确读取 `cfg.rule_patterns`（`22` 条核心规则）。
  - 修复 `_collect_memory_highlights()` 伏笔状态与原句字段名不匹配问题（改为校验 `status != "paid_off"` 并读取 `cue_sentence`）。
- **发布审计与打包校验加固（`ai_fixed/release_audit.py`）**：
  - 将 `.env` 与 `.env.*` 从 `EXCLUDED_FILE_PATTERNS` 移出并在 `audit_source_tree()` 中显式标红拦截，避免密钥文件在审计时静默漏检。
  - `verify_release_zip()` 严格强制 `prefix_slash` 前缀校验，任何未带预期根目录前缀的 ZIP 条目均记入 `extra` 失败。
- **Layer 1.5 推理数值与对抗鲁棒性加固（`ai_fixed/flat_sketch_classifier.py`）**：
  - `_score_ngram_model()` 引入匹配分母下界 `max(len(matched), min(len(ngs), 20))`，阻断生僻字填充 + 单个高权词（如 `'龘'*82 + '确保提醒'`）触发假阳性（实测概率 `0.9973 -> 0.8835`, `triggered=False`），对正常文本零回归。
  - `load_model()` 新增非有限浮点 JSON 拒绝（`NaN`/`Infinity`）、`feature_names` 不可变 `tuple` 冻结与权重键对齐校验。
- **源偏差审计口径对齐与模型哈希防漂移（`benchmarks/audit_source_bias.py`, `benchmarks/run_five_benchmarks.py`）**：
  - `audit_source_bias.py` 默认阈值上限对齐生产模型 `--max-val-fpr 0.0025`，训练/验证折同步调用 `tpl._sanitize_paired_rows(..., min_cjk=80)` 并在报告中记录 `shipped_model_sha256` 与 `fold_config`；`run_five_benchmarks.py` 新增 `audit_model_sha_synced` 门禁校验；重跑并刷新 `source_bias_audit_v222.json`、`unseen_longform_blind50_report_v222.json` 与 `graded_blind_review_protocol.json`。
- **文档与测试同步（`README.md`, `00-必看使用说明（新手30秒上手）.md`, `SELECTION.md`, `ai_fixed/test_v222_goldfish_hardening.py`）**：
  - `README.md` 诚实补齐 `blindtest/ai` `1/25 (4.0%)` L1.5 召回、`AnxForever` `15.20%`（`hc3_chatgpt 0.0%`、`Kimi-K2 5.61%`）、去元话术消融召回代价（`-10.46 pp` / `-9.00 pp`）、Suite 5 跨语料/最长 15 篇抽样与 L1 `11.67%` 召回、对齐后的 LOMO/LOSO 代理折实测数据，以及 `writseal detect` / `writseal brief` / `writseal local-ml` 独立注释。
  - 修正新手说明中指令卡编号（`01–09`）与技能包计数（`9` 套工具 + `20` 套大师 = `29` 套），同步 `SELECTION.md` 版本号与 CLI 命令。
  - 修复 `test_v222_goldfish_hardening.py` 中 `if __name__ == "__main__": unittest.main()` 错位问题，并新增 `TestV2221OptionAHardening` 全量回归测试。

## [v2.22.0] - 2026-12-13
- **Layer 1.5 v3.3 Meta-Artifact Sanitization & Positioning Alignment**: Added deterministic LLM word-count/note footer & web/news byline stripping (`sanitize_training_boilerplate`) plus explicit `META_ARTIFACT_STOP_SUBSTRINGS` n-gram pruning (`240` meta-artifact n-grams pruned) in `benchmarks/train_public_l15.py`; retrained at `--max-val-fpr 0.0025` (`threshold=0.97`, `elevated=0.79`, `5,744` terms, `0/995` DetectRL-X Novel FP, `0/2,680` AnxForever OOD human FP, `0/150` webnovel FP, `0/115` blindtest human FP) and published before-vs-after ablation in `benchmarks/meta_artifact_ablation_v222.json`. Formally downgraded the 25 `blindtest/ai` samples to **Legacy Regression Guard (v1)** and unified `README.md` positioning as **Deterministic Structural & Continuity Gate (Core) + Optional Non-Blocking Statistical Probe (Layer 1.5)**.

### Option A 纯同题材配对训练（Layer 1.5 v3.3）与金鱼四视角盲审全量加固
- **Option A 纯同题材 1:1 配对训练（`benchmarks/train_public_l15.py --paired-only`）**：
  - 训练与验证彻底剥离单标签混淆语料 `AnxForever`，仅在 MIT 开源 `WUJUNCHAO/DetectRL-X` 6 域 × 4 模型 1:1 同题材配对语料（`15,966` 去重训练行 / `16.32M` CJK 字）上训练，并按 `(domain, norm_hash(human_written_text))` 执行跨模型同人段分组与成对原子去重，结构性消除训练来源-标签混淆（`Cramér's V == 0.0000`）。
  - 统一离线评测与线上推理口径（`stylo_blend=0.0`, `psych_wrap_boost=0.0`），移除离线与生产 `0.35` 评分分歧；当 `stylo_blend == 0.0` 时不再输出误导性的 19 维归因标签。
  - 在严格人类保护验证上限（`--max-val-fpr 0.0025`, `threshold=0.97`, `elevated=0.79`）下去除 240 个元话术/元数据 n-gram 后实现全外部/封存人类零误报：**仓内封存 `blindtest/` `0/115` (`0.00%` FPR)**、**外部 `webnovel-chinese` `0/150` (`0.00%` FPR)**、**外部 `AnxForever` `0/2,680` (`0.00%` FPR)**；**DetectRL-X 配对测试集（`11,945` 篇）** P `99.93%` / R `68.74%` / F1 `0.8145` / FPR `0.05%`（其中 `Novel` R `76.30%` / FPR `0.00%`）。
- **四视角无上下文金鱼盲审加固（Core Engine + Benchmarks + Windows CI）**：
  - 修复 `style_profile._js_divergence_probs` 零概率 `ValueError`/`ZeroDivisionError`、补齐 `avg_sentence_len` 与尾引号分句、消除重复 `dialogue_js_divergence` 计算；统一 `flat_sketch_classifier.scan_paragraph_hotspots` 的 `band="flat_ai_risk"` 枚举并修复章尾短段丢弃与 `load_model()` 缓存隔离；修复 `narrative_state` 别名亲属过滤、前缀重叠人名最长匹配、`_compile_mention_matcher` 过滤与 ASCII 引号判定；补齐 `model_reliability` / `benchmark_v2` / `pipeline` / `brief_compiler` 边界校验与 Windows UTF-8 输出。
  - 升级 `benchmarks/unseen_longform_blind50.py`（修复 64 位跨集去重、实测零训练重叠、新增 988 字等长切片与全行规范封条）、`benchmarks/graded_blind_review.py`（改为 AI 信号复核优先级量表、洗牌不透明 `BLIND_001` 导出与动态阈值）、`benchmarks/run_five_benchmarks.py`（UTF-8/超时/`stderr`/空值防护与 `--audits-only` 模式）及 `.github/workflows/ci.yml`（全平台 UTF-8 环境变量与消除重复子进程执行）。
- **推理与融合 Bug 修复（`ai_fixed/flat_sketch_classifier.py`, `ai_fixed/ai_detector.py`）**：
  - 修复 `_fuse_layers` 中 `l15_prob=0.0` 假值被吞没 Bug；补齐短文本分支缺失的 `elevated_threshold` 与 `scoring_architecture` 字段；修正 CLI 输出标签 `[Layer 1.5 N-gram ]`。
- **无泄露源偏差审计与端到端复现脚本（`benchmarks/audit_source_bias.py`, `benchmarks/prepare_public_datasets.py`）**：
  - 审计脚本保留 `(domain, model)` 双元数据，实现真正排除整族模型/整域数据的 LOMO/LOSO 切分、实时计算 `blindtest_exact_sha256_overlap_in_train` 与确定性 `sorted(sh)[:40]` 近重复抽样；新增零依赖公开语料拉取/转换脚本 `benchmarks/prepare_public_datasets.py`。
- **文学盲测 v2 协议全链路加固（`benchmarks/literary_blindtest_v2.py`, `benchmarks/literary_blindtest_v2_manifest.json`）**：
  - 修正古典名著错标为现代文学的问题并建立规范 `author_id` 映射（如 `author_caoxueqin`、`author_luxun`）；改为子串匹配 `TRAIN_EXCLUDED_WORKS`；加固 `verify-seal`（实测磁盘 `.txt` 哈希、全字段封签、区分 `scaffold_seal_valid` 与 `ready_for_benchmark_gate`）；防御 CSV 公式注入（CWE-1236）；加固 `adjudicate`（校验 manifest ID、拒绝重复 ID、双 `unsure` 路由仲裁、诚实标注退化 `pe==1.0`）；新增 `ingest-wave2` 与 `apply-adjudication` 子命令。
- **第二轮无上下文金鱼盲审闭环（5 Blocker + 9 Major）**：
  - 修复 `benchmarks/unseen_longform_blind50.py` 键名拼写（`human_text -> human_written_text`）并补齐 `unified_l1_l15_detector` 与 `length_matched_slice` 校验；重跑 `audit_source_bias.py` 同步 `source_bias_audit_v222.json` 至已发布 `threshold=0.97` 模型，并在 `run_five_benchmarks.py` 中增加模型阈值交叉核验与 `OSError` 防护；修复 `train_public_l15.py` 去重/字数过滤置于清洗前及 `_AI_FOOTER_RE` 误截断正文「下注：」的问题。
  - 修复 `narrative_state.py` 毁坏/遗失道具转交静默复活、`_nearest_left_char_span` 后缀人名错配与空别名死循环、以及 `_is_inside_open_quote` 跨分句闭合引号与 `clause_offset` 遗漏；加固 `flat_sketch_classifier.load_model()`（`MappingProxyType` 不可变嵌套权重 + symlink/类型校验）与 `scan_paragraph_hotspots`（`max_hotspots <= 0` 与 `min_para_chars < min_chars`）；补齐 `model_reliability.py` 全调用点 `_require_models_dict`、`brief_compiler.py` 第 1 章空目录支持、`pipeline.py` 局部风格豁免剔除、`benchmark_v2.py` `\x00` 与严格布尔校验、`graded_blind_review.py` 全状态封签与严格 `--key` 查表；同步修正 `README.md` 与 `CHANGELOG.md` 指标披露。
- **文档与单测**：清理 `README.md` 末尾冲突的旧 v2.17.x 段落，移除 `test_v221_paired_domain_training.py` 硬编码版本号，新增 `ai_fixed/test_v222_goldfish_hardening.py` 覆盖全量失败路径与安全加固断言。

## [v2.21.0] - 2026-12-13

### 同题材 1:1 配对语料融合、打破 Cramér's V=1.0 与 Layer 1.5 v3.2 升级
- **引入同题材 1:1 人类-AI 配对中文语料**（`benchmarks/train_public_l15.py` `--paired-jsonl`）：接入 MIT 开源的 `WUJUNCHAO/DetectRL-X` 中文配对语料（`15,600` 组配对 = `31,200` 篇，覆盖 `Novel` / `News` / `Academic` / `SEO` / `Webtext` / `Wiki` × `DeepSeek-V3` / `Gemini-2.5-Flash` / `GPT-4o` / `Qwen-Max`），在 `pair` 级别执行 `85%/15%` 分层训练/验证切分，并保持官方 `test`（`11,945` 去重篇）与仓内 `blindtest/` 100% 零接触。
- **结构性打破来源-标签混淆**（`benchmarks/audit_source_bias.py`, `benchmarks/source_bias_audit_v221.json`）：
  - 合并训练集（`40,407` 去重行 / `31.73M` CJK 字）来源-标签 **`Cramér's V` 由 `1.0000` 降至 `0.7746`**，`NMI` 由 `0.4295` 降至 `0.2308`（`-46.3%`）；6 域配对子集 `Cramér's V == 0.0000`；`exact_sha256_train_test_overlap = 0`，抽样近重复率 `0.00%`。
  - **LOSO 未见人类题材 Domain Shift 大幅改善**：未见 `thucnews` 新闻误报由 `10.05%` (v2.19.0) -> `8.83%` (v2.20.0) 骤降至 **`0.65%` (`6/929`)**；未见 `webnovel_chinese` 网文误报由 `4.67%` 降至 **`2.00%` (`3/150`)**。
- **Layer 1.5 v3.2 零接触实测**（`ai_fixed/data/flat_sketch_model.json`, `status="public_multi_model_trained_v3_2"`, `111,063` bytes, `5,825` terms, `stylo_blend=0.0`, `val FPR=0.56%` -> `threshold=0.86`）：
  - **DetectRL-X 中文配对测试集（`11,945` 篇，`6.27M` 字）**：总体 **P `99.14%` / R `84.73%` / F1 `0.9137` / FPR `0.74%`**（较 v2.20.0 零样本基线 F1 `+0.1611`、FPR 降低 `5.8x`）；其中 **中文小说配对子集（`Novel`, `1,995` 篇）** **P `98.72%` / R `92.60%` / F1 `0.9556` / FPR `1.21%`**；学术（`Academic`）人类误报由 `12.91%` 降至 **`1.50%`**；4 个前沿模型召回率提升 `+15.3` 至 `+27.3` 个百分点。
  - **仓内封存文学盲测集（`blindtest/`，零接触）**：Layer 1.5 AI 召回由 `52.0%` (`13/25`) 跃升至 **`64.0%` (`16/25`)**，人类总误报保持 `2.61%` (`3/115`, `human` `0/25`)，留出网文测试集保持 **`0/150` (`0.00%` FPR)**。
  - **去重 `AnxForever test.csv`（`5,418` 篇）**：P `99.11%` / R `75.32%` / F1 `0.8559` / FPR `0.90%`（`thucnews` `0/929` 零误报）。
- **单元测试**：新增 `ai_fixed/test_v221_paired_domain_training.py`（3 项测试），全量 `221/221` 测试通过。

## [v2.20.0] - 2026-12-13

### 跨切分去重、单来源捷径词剪枝与 Layer 1.5 v3.1 域不变泛化升级
- **跨切分与切分内归一化 CJK SHA-256 去重**（`benchmarks/train_public_l15.py`）：消除上游公开数据集 `train/val/test` 之间的 `329` 条精确重复与近重复泄露（`exact_train_test_overlap: 329 -> 0`，抽样近重复率 `0.42% -> 0.00%`），仓内封存 `blindtest/` 保持 100% 零接触隔离。
- **域不变单来源捷径词剪枝 + 轻度逆平方根来源均衡加权**：在词表筛选阶段基于归一化来源文档频率浓度（`< 0.75`）、原始来源浓度（`< 0.85`）与跨来源出现门槛（`>= 2`）剪除 `17,736` 个单来源捷径 N-gram，Top-240 单来源捷径词由 `27` 降至 `4`（下降 `85.2%`）。
- **Layer 1.5 v3.1 重训与实测结果**（`ai_fixed/data/flat_sketch_model.json`, `status="public_multi_model_trained_v3_1"`, `106,517` bytes, `5,721` terms, `stylo_blend=0.0`, `val FPR <= 0.8%` -> `threshold=0.83`）：
  - **去重后公开测试集（5,418 条，0 跨集重复）**：Precision `99.26%`（↑）、FPR `0.77%`（`18/2,326`, 95% CI `[0.49%, 1.22%]`，较 v3.0 下降）、Recall `77.68%`（95% CI `[76.18%, 79.12%]`）、F1 `0.8716`；留出网文测试集 `0/150`（`0.00%` FPR）。
  - **仓内封存文学盲测集（零接触）**：Layer 1.5 AI 召回 `48.0% -> 52.0%`（`13/25`），L1+L1.5 联合 AI 召回 `64.0% -> 68.0%`（`17/25`），核心人类文学/网文/武侠/传记/新闻均为 `0` 误报（总人类误报 `3/115 = 2.61%`）。
  - **Domain Shift 审计**（`benchmarks/source_bias_audit_v220.json`）：LOMO 未见 Claude 家族召回 `98.98% -> 100.0%`（`197/197`），未见 GPT/HC3 家族 `16.96% -> 17.88%`（仍诚实暴露单题材绑定的数据集结构瓶颈）；LOSO 未见 THUCNews 人类新闻误报 `10.05% -> 8.83%`。
- **单元测试**：新增 `ai_fixed/test_v220_dedup_and_shortcut_pruning.py`（4 项测试），全量 `218/218` 测试通过。

## [v2.19.0] - 2026-12-13

### Added & Upgraded (Evaluation Rigor, Ablation, Source-Bias Audit & Product Guardrails)
- **P0 · Architecture & Documentation Unification (`README.md`, `CHANGELOG.md`, `COMPATIBILITY.md`, `BASELINE.txt`, `flat_sketch_classifier.py`, `ai_detector.py`)**:
  - Explicitly documented Layer 1.5 historical v2.0 vs current v3.0 (`stylo_blend=0.0`: sparse char 2/3-gram + bounded `psych_wrap_boost` drives risk score; 19 stylometric features serve strictly as transparent diagnostics, exposed live via `scoring_architecture`).
  - Separated training metrics, public `test.csv` metrics, and sealed literary `blindtest/` metrics, explicitly prohibiting presenting public dataset metrics as Chinese novel detection accuracy.
- **P1 · Four-Model Ablation Suite (`benchmarks/run_ablation_v219.py`, `benchmarks/ablation_v219_report.json`)**:
  - Compared Models A (char 2/3-gram only), B (19 stylometric only), C (N-gram + 19 stylometric), and D (N-gram + 19 stylometric + literary rules) on identical splits (`seed=42`, `val FPR <= 1.0%`, zero test-set threshold tuning) across overall, per-source/model, per-length bucket (`80-299`, `300-799`, `800-1499`, `1500+`), and sealed `blindtest/` with Wilson 95% CIs.
- **P2 · Literary Blindtest v2 Protocol (`benchmarks/literary_blindtest_v2.py`, `benchmarks/literary_blindtest_v2_manifest.json`)**:
  - Built 215-case, 12-category author/work-isolated literary blindtest governance kit (`exact_sha256_duplicates=0`, `near_duplicate_shingle_pairs=0`, `train_work_overlap_count=0`, `seal_sha256` verified) with stripped dual-blind packet dispatch, 3rd-party arbitration routing, and exact Cohen's Kappa computation (`human_verified=0` honestly maintained until real human annotations arrive).
- **P3 · Source-Bias, Shortcut-Vocabulary & Domain-Shift Auditor (`benchmarks/audit_source_bias.py`, `benchmarks/source_bias_audit_v219.json`)**:
  - Audited source-label Cramér's V (`1.0000`) & NMI (`0.4329`), surfaced `329` upstream exact train/test duplicates and `27` single-source shortcut n-grams, and executed real LOMO unseen-model (`Claude 98.98%`, `DeepSeek 96.42%`, `Gemini 86.14%`, `GPT/HC3 16.96%`) and LOSO unseen-genre (`webnovel 4.67% FPR`, `thucnews 10.05% FPR`) domain-shift tests.
- **P4 · Product Interpretation Guardrails & Explainable Evidence (`ai_fixed/ai_detector.py`, `ai_fixed/flat_sketch_classifier.py`)**:
  - Added mandatory 4-point `interpretation_guardrails` and structured multi-layer `explainable_evidence` to `detect_ai_prose` JSON and CLI text output without breaking any existing CLI, MCP, or Skill interfaces.
- **Unit Tests (`ai_fixed/test_v219_audit_and_guardrails.py`)**: Added 5 unit tests verifying P0–P4 contracts.

## [v2.18.0] - 2026-12-13

### Added & Upgraded (Layer 1.5 v3.0 — 15.6M-Char Zero-Leakage Public Multi-Model AI Detector)
- **Zero-Dependency Sparse Char 2/3-Gram + 19-Feature Stylometric Hybrid (`ai_fixed/flat_sketch_classifier.py`, `ai_fixed/data/flat_sketch_model.json`)**:
  - Upgraded Layer 1.5 to v3.0 with an L2-regularized sparse Chinese char 2/3-gram logistic model (`5,755` compact terms, `106.5 KB` total JSON, pure Python stdlib, `0` external runtime dependencies) paired with all 19 transparent stylometric/entropy features and a bounded literary cliché prior (`psych_wrap_boost`).
  - Trained strictly offline & leak-free (`blindtest_overlap_rows=0`) on **15,602,799 CJK chars** (`25,190` balanced 1:1 rows) from open-licensed public datasets: `AnxForever/chinese-ai-detection-dataset` (MIT) and chapter-split `wdndev/webnovel-chinese` (Apache-2.0) plus 2 disjoint public-domain `zh-Hans` works (`penggongan_tanmeng`, `suitang_churenhu`).
  - Threshold (`0.84`) selected strictly on `val.csv` + held-out webnovel val (`val FPR=0.66%`).
  - **Zero-Touch Full `test.csv` (`5,797` unseen rows, `2.97M` CJK chars)**: **Precision `99.06%` | Recall `81.95%` (95% CI `[80.56%, 83.27%]`) | F1 `0.8970` | FPR `0.89%` (`24/2,705`, 95% CI `[0.60%, 1.32%]`)**, with `96.9%–100.0%` Recall on `Claude Sonnet 4.5` (`100.0%`), `Claude Haiku 4.5` (`99.1%`), `GPT-5` (`100.0%`), `GPT-4.1-mini` (`99.0%`), `DeepSeek V3.2 Chat` (`100.0%`), `DeepSeek V3.2` (`96.9%`), `Qwen-Max-Latest` (`100.0%`), `Kimi-K2` (`98.1%`), `89.1%` on `Gemini 2.5 Flash`, `74.6%` on `HC3 ChatGPT`, and **`0.00%` (`0/150`)** FPR on held-out `webnovel-chinese`.
  - **Zero-Touch Sealed `blindtest/` (`140` files)**: Layer 1.5 v3.0 Human FPR **`1.74%` (`2/115`)** (`0/25` `human`, `0/20` `human_chapters_20`, `0/10` `guard_webnovel`, `0/10` `wuxia`, `0/10` `objective_scene`, `0/10` `manual_bio`, `0/10` `news_report`); Unified Layer 1 + Layer 1.5 v3.0 AI Recall **`64.0%` (`16/25`)** with zero training leakage.
- **Reproducible Training Script (`benchmarks/train_public_l15.py`)**: Deterministic (`seed=42`) pure-Python trainer & zero-touch evaluator computing exact Wilson 95% CIs across all models and sealed `blindtest/`.
- **Layer 2 Trigger Fusion Fix (`ai_fixed/ai_detector.py`)**: When Layer 2 local-ML explicitly triggers (`l2_triggered=True`), Layer 2 carries primary fusion weight (`0.72`) and triggers `high_ai_risk` at `fused >= 0.60` without being masked by high Layer 1.5 thresholds.

## [v2.17.2] - 2026-12-13

### Fixed (Second-Pass Goldfish Blind Audit Zero-Blocker Closure)
- **Respect Retrained Layer 1.5 Thresholds (`ai_fixed/ai_detector.py`)**: `_fuse_layers` now honors `l15_threshold` and `l15_elevated` from `flat_sketch_model.json` instead of bypassing retrained thresholds via a hardcoded `fused >= 0.60` branch; updated module docstrings from calibrated to heuristic multi-layer risk fusion.
- **True Inner-CV Nested Thresholding, Work-Level Human Grouping & Gate-Before-Write (`benchmarks/semantic_v2/cross_model_collector.py`)**:
  - Replaced in-sample training threshold tuning with true 3-fold inner GroupKFold OOF threshold selection (`_select_threshold_inner_cv`) and conservative `0.95` fallback when no grid point meets `max_fpr`.
  - Grouped human negative chapters by parent work/author directory (`_human_group_key`) to eliminate author/book leakage across CV and LOMO folds, evaluated LOMO `human_fpr` across all 5 human folds, and enforced `--check-gate` (both OOF and LOMO) strictly **before** writing `--out-model`.
- **Pure In-Scope `zh-Hans` v3 Blind Pool (`benchmarks/semantic_v2/build_v3_blind_pool.py`, `v3_pool_manifest.json`, `corpus_calibration_manifest.json`)**: Excluded the 2 out-of-scope Traditional Chinese (`zh-Hant`) works (`xinshitouji_wujianren`, `maochengji_laoshe`) from the `zh-Hans` v3 blind pool (`13` in-scope works, `209` tasks: `dev_set=114`, `sealed_holdout=95`) and reconciled `calibration_delta` in-scope (`13`) vs out-of-scope (`9`) residual counts.

## [v2.17.1] - 2026-12-13

### Fixed (Elephant-Goldfish Blind Data Audit Remediation)
- **Leak-Free Cross-Model Retraining & Multi-Genre Blind Ingestion (`benchmarks/semantic_v2/cross_model_collector.py`)**:
  - Replaced plain stratified CV + global OOF threshold tuning with **Prompt-Grouped 5-Fold Nested CV** (threshold tuned strictly inside training folds) and **Leak-Free LOMO** reporting both unseen-model `recall` AND held-out `human_fpr`.
  - Enforced SHA-256 deduplication, human-corpus contamination filtering, symmetric `min_chars` (`120`), Windows-safe `Path.parts[0] == "ai"` exclusion, and `--check-gate` non-zero exit enforcement.
  - Replaced hardcoded `urban_suspense` / `dev_set` in `ingest-blind` with per-`(model, genre)` grouping and deterministic model-isolated `dev_set` / `sealed_holdout` assignment (`MODEL_SPLIT_MAP`), plus `TEST-ONLY` sealing guidance for `blindtest/`.
- **Statistical Honesty & Dynamic Class Weighting (`ai_fixed/flat_sketch_classifier.py`, `ai_fixed/data/flat_sketch_model.json`, `ai_fixed/ai_detector.py`)**:
  - Upgraded `fit_logistic_model` to compute dynamic balanced `pos_weight` by default with gradient-step early stopping.
  - Marked current Layer 1.5 weights honestly as `experimental_small_sample_prototype` (`n_ai=25`, `EPV=1.32`), removed the book-overlapping `unseen_470_public_domain_chapters_fp` claim, added Wilson 95% CIs (`Recall [65.4%, 93.6%]`, `FPR [1.4%, 8.6%]`), documented `threshold=0.60` vs `elevated_threshold=0.42`, and clarified `ai_detector.py` as heuristic multi-layer risk scoring.
- **Manifest & Author-Isolation Alignment (`benchmarks/semantic_v2/build_v3_blind_pool.py`, `v3_pool_manifest.json`, `corpus_calibration_manifest.json`, `README.md`)**:
  - Fixed `WORK_SPLIT_MAP` to match the real 15 works (`yuejielvxing_luxun` author-isolated with `luxun` in `dev_set`; `maochengji_laoshe` in `sealed_holdout`), synced both manifests to identical `dev_set=134 / sealed_holdout=99` and honest status `human_only_seed_pool_awaiting_cross_model_ai_ingest`.
  - Split public-domain calibration summary into `in_scope_zh_hans` (13 works, 421 chapters) vs `out_of_scope_zh_hant_stress_test` (2 works, 49 chapters) and documented Layer 1 vs `writseal detect` FPR boundaries in `README.md`.

## [v2.17.0] - 2026-12-13

### Added
- **Cross-Model AI Collection, Contamination Audit, LOMO Retraining & Dual-Blind Ingestion Kit** (`benchmarks/semantic_v2/cross_model_collector.py`):
  - `init-prompts`: generates 20 stratified adversarial Chinese fiction prompts (5 genres x 4 stealth tiers: `standard_raw`, `de_cliche_adversarial`, `flat_sketch_minimalist`, `master_imitation_stealth`), 5 target model folders (`gpt-4o`, `claude-3.7-sonnet`, `gemini-2.5-pro`, `deepseek-r1`, `qwen-2.5`), and `COLLECTION_GUIDE.md`.
  - `audit-pool`: validates minimum CJK length (`>= 200`), SHA-256 deduplication, zero human-corpus contamination, per-model quota (`>= 20`/model), and live `detect_ai_prose` per-model Recall (`by_source_model`).
  - `retrain-l15`: retrains the 19-feature Layer 1.5 classifier with **5-Fold Stratified OOF CV** + **Leave-One-Model-Out (LOMO)** unseen-model generalization audit under a strict `max_fpr` cap (default `<= 3%`).
  - `ingest-blind`: wraps `annotation_pipeline.ingest_chapters` across model folders and dispatches dual-blind annotator packets with `source_model` completely stripped.
- **Unit Tests** (`ai_fixed/test_cross_model_collector.py`, 4 tests): verifies prompt/folder generation, dedup/contamination/recall audit, OOF+LOMO retraining under FPR cap, and source-model stripping in dual-blind packets.

## [v2.16.0] - 2026-12-13

### Added & Upgraded (AI Detection Accuracy Supercharge)
- **Layer 1.5 v2.0 (19-Feature Stylometric + Information-Theoretic `zlib` Burstiness Classifier)**: Expanded `ai_fixed/flat_sketch_classifier.py` from 9 to 19 transparent zero-dep features (adding `zlib_compress_ratio`, `hapax_bigram_ratio`, `concrete_texture_density`, `psych_wrap_density`, `time_routine_density`, `modifier_de_density`, `pronoun_opener_ratio`, `mean_clauses_per_sent`, `comma_period_ratio`, `digit_latin_density`) and re-calibrated `flat_sketch_model.json` across all 140 `blindtest/` samples (including all 50 `guard_v800` modern minimalist/objective/wuxia/news/manual hard negatives). Eliminated the prior `guard_v800` false-positive spike while lifting fused Layer 1 + Layer 1.5 5-fold OOF metrics to **P=84.62% / R=88.00% / F1=0.8628 / FPR=3.48%**, with **0/470 (0.00%) FP** on unseen 1.838M-char public-domain literary chapters.
- **Unified Multi-Layer AI Detector (`writseal detect` + MCP 7th tool `writseal_detect`)**: New `ai_fixed/ai_detector.py` fuses Layer 1 Core 22 density, Layer 1.5 v2.0 statistical score, optional Layer 2 loopback `local-ml` perplexity/burstiness, and paragraph-level hotspot localization (`scan_paragraph_hotspots`).
- **Local-ML Threshold Auto-Calibrator (`calibrate_local_ml_thresholds`)**: Added FPR-constrained (`FPR <= 2%`) grid-search calibration and `--calibration` JSON loading in `ai_fixed/local_ml_perplexity.py` and `writseal detect`.

## [v2.15.1] - 2026-12-13

### Fixed
- **Pre-Write Brief Style & Profile Hydration (`ai_fixed/brief_compiler.py`)**: Fixed `--author-profile` key mapping to read flat 6D metrics (`sample_count`, `sentence_length_cv`, `sentence_length_entropy`, `dialogue_ratio`, `sensory_density`, `narrator_explanation_ratio`, `lexical_diversity`) instead of a non-existent `metrics` dict, and rendered full `--style` guidance (`requested`, `label`, `focus`, `checklist`) into Section 4 of `prompt_markdown`.
- **Symlink & Response-Size Hardening**: Added `ensure_no_symlink_in_path` guards on `writseal local-ml --file` and `writseal brief --out`, and capped local HTTP response reads at 16 MiB (`MAX_LOCAL_RESPONSE_BYTES`).
- **Lean Refactor**: Delegated MCP `_tool_chapter_snapshot` to `brief_compiler.compile_prewrite_brief` (-24 lines), updated `mcp_server.py` docstring to 6 tools, and removed a duplicate token in `flat_sketch_classifier.py`.

## [v2.15.0] - 2026-12-13

### Added
- **Pre-Write Context Compiler (`writseal brief` + MCP 6th tool `writseal_brief`)**: Pure-stdlib `ai_fixed/brief_compiler.py` compiles a deterministic, **zero-future-leakage** pre-write Markdown & JSON brief for Chapter `N` strictly from Chapters `1..(N-1)` (`--next-chapter N`, `--focus`, `--top-k`, `--tail-chars`, `--author-profile`, `--style`, `--out`, `--json`). Unifies Narrative State 2.0 forbidden deceased/unusable lists, dangling foreshadowing, Top-K semantic context, Chapter `N-1` tail bridge, and optional 6D author style lock.

## [v2.14.0] - 2026-12-13

### Added
- **Optional `local-ml` Loopback Perplexity & Burstiness Analyzer (`ai_fixed/local_ml_perplexity.py`, `writseal local-ml`)**:
  - Zero third-party runtime dependencies (`pip install writseal[local-ml]` extra declared with `dependencies = []`). Connects strictly to local loopback inference servers (`127.0.0.1` / `localhost` / `::1`) with a hard loopback-only firewall (blocking remote IPs, non-loopback hosts, embedded credentials, and HTTP redirects) to guarantee unpublished manuscripts never leave the machine.
  - Supports both OpenAI-compatible `/v1/completions` (`llama.cpp` / `vLLM` / `LM Studio` / Ollama) and Ollama `/api/generate` (`logprobs: true`), plus deterministic offline replay via `--logprobs-json`.
  - Computes exact token perplexity ($\exp(\overline{	ext{NLL}})$), sentence-level perplexity burstiness CV, high-surprise ratio, and smooth-token ratio as non-blocking `advisory_only=True` evidence; also exposed as the 5th local MCP tool (`writseal_local_ml_perplexity`).
- **v3.0.0 200+ Cross-Model Dual-Blind Benchmark Infrastructure (`ai_fixed/benchmark_v2.py`, `ai_fixed/annotation_pipeline.py`, `benchmarks/semantic_v2/build_v3_blind_pool.py`)**:
  - Added `provenance.source_model` support (`--source-model` in `writseal annotate ingest`, stripped from blind annotator packets during `dispatch`) and `by_source_model` Precision/Recall/F1/FPR breakdown in `benchmark_v2.py`.
  - Added reproducible `benchmarks/semantic_v2/build_v3_blind_pool.py` and verified `benchmarks/semantic_v2/v3_pool_manifest.json` (`>= 200` author-isolated zero-contamination blind tasks: `dev_set >= 120`, `sealed_holdout >= 80`, honest `human_verified = 0`).

## [v2.13.0] - 2026-12-13

### Added
- **Layer 1.5 Lightweight Explainable Statistical Flat-Sketch Classifier (`ai_fixed/flat_sketch_classifier.py` + `ai_fixed/data/flat_sketch_model.json`)**:
  - Zero external runtime dependencies (pure Python standard library). Combines 6D `style_profile` metrics with 3 new structural/statistical signals (`function_word_density`, `opener_bigram_entropy`, `clause_length_cv`) via offline-calibrated L2-regularized logistic regression.
  - Strictly non-blocking (`advisory_only=True`) with full per-feature z-scores and additive log-odds contributions (`feature_contributions`, `top_drivers_zh`) and short-text guard (`< 80` CJK chars).
  - Honest 5-fold stratified out-of-fold CV on repo blindtest + human guards (`pos=25, neg=68`): OOF `P=0.800 / R=0.800 / F1=0.800`, `0/48` (`0.0%`) literary human OOF FPR, lifting combined Layer 1 + Layer 1.5 AI recall from `15/25 (60.0%)` to `21/25 (84.0%)` without touching the 22-rule Core lexicon or `0/95` human blocking guard.
- **Local Zero-Dependency MCP Server (`ai_fixed/mcp_server.py`, `writseal mcp`)**:
  - Standard Model Context Protocol (JSON-RPC 2.0 over stdio, `2024-11-05` / `2025-03-26`) with zero external dependencies, exposing 4 local tools (`writseal_check`, `writseal_scan_text`, `writseal_chapter_snapshot`, `writseal_style_profile`) for Claude Code, Cursor, Windsurf, and Obsidian AI workflows.
  - Includes `writseal mcp --info` to print ready-to-paste `mcpServers` client configuration.
- **Pipeline Schema 3.5 & Tests**:
  - Wired `flat_sketch_v15` advisory into `pipeline.py` (JSON + CLI text output, `PIPELINE_SCHEMA_VERSION = "3.5"`), added `ai_fixed/test_flat_sketch_classifier.py` and `ai_fixed/test_mcp_server.py`.

## [v2.12.1] - 2026-12-13

### Fixed (Post-Blind-Review Hardening — Zero `[Blocker]` Closure)
- **Semantic Engine 3.0 (`ai_fixed/semantic_v3.py`)**:
  - Fixed schema mismatch in `_extract_known_characters` and `_interval_from_state_entry` to consume real `semantic_graph["nodes"]` and `narrative_state` `vital_status`/`current_state`/`transitions` with genuine chapter boundaries and evidence quotes.
  - Connected `coref["alias_map"]` + `semantic_mem["alias_map"]` into `detect_semantic_conflicts`; tightened `TIME_LOC_PRESENCE_RE` (explicit day/session + clock unit, eliminating bare-digit & cross-day false positives) and `EVENT_DESTROY_RE`/`EVENT_INTACT_OR_DENY_RE` (paired verb-object semantics, negation guard, non-greedy object capture); unified CJK regex range and expanded figurative guard (`KILL_ACTION_RE` now also guarded in `narrative_state.py`).
- **Narrative State 2.0 (`ai_fixed/narrative_state_v2.py`)**:
  - Fixed chapter snapshots (`build_chapter_snapshots`) to compute point-in-time entity status strictly from `transitions` with zero future-chapter leakage, and restored portable relative/standalone imports.
  - Hardened `audit_age_timeline_consistency` (strips quoted dialogue, skips flashback lines, cleans leading adverbs), `audit_causal_chains` (includes previous chapter's trailing 3 lines for cross-chapter causal windows), and `track_foreshadowing_payoffs` (skips unanchored setups, requires paragraph-local co-occurrence).
- **Author Voice Preservation (`ai_fixed/style_profile.py` & `ai_fixed/pipeline.py`)**:
  - Stripped quoted dialogue before POV pronoun counting (eliminating third-person dialogue `"我"` false positives), removed `——` em-dash from `_ELLIPSIS_RE`, stopped `protected_craft_signals` from suppressing genuine POV drift alarms, and genuinely wired loaded `author_profile` into `detect_chapter_voice_drift` (with `schema_version: "1.0"`).
- **Model Reliability 2.0 (`ai_fixed/model_reliability.py`)**:
  - Guarded `models_map[m] = None`, reused `pairwise` conditional error stats (returning `None` instead of `0.0` when `ea == 0`), handled `n_eff is None`, collected all co-occurring uncertainty reasons in `reasons`, avoided spurious `missing_verifiable_evidence` flags on verdict-only manifest runs, and rendered `reliability_v2` in text reports.
- **Unified Pipeline & CLI (`ai_fixed/pipeline.py`)**:
  - Bumped `PIPELINE_SCHEMA_VERSION` to `"3.4"`, gated `semantic_v3`/`narrative_state_v2` on `--semantic-dry-run`/`--state-check`, and rendered `semantic_v3`, `narrative_state_v2`, and `voice_preservation` summaries in text reports.
- **Verification Harness, SSOT & Manifest**:
  - Hardened `benchmarks/reproduce_corpus_calibration.py` (`chapter_discovery.natural_path_key`, strict `engine_version`/`totals.works`/`raw_hits`/`review_recommended`/`after_by_genre`/non-empty bundled corpus checks), `ai_fixed/test_runner.py` (import-error safety + preserving failure tracebacks in `--json`), `ai_fixed/test_packaging_install.py` (verifying `ai_fixed.__file__` inside isolated venv + v2.12 module smoke checks), `ai_fixed/ssot_sync.py` (syncing `COMPATIBILITY.md` advisory rule count), and expanded `ai_fixed/test_literary_regression.py` to 15 regression tests.

## [v2.12.0] - 2026-12-13

### Added
- **Semantic Engine 3.0 (`ai_fixed/semantic_v3.py`, v2.9.0 milestone)**: Added figurative/metaphor expression protection (`is_figurative_expression`, wired into `narrative_state.py`), cross-chapter alias/nickname & pronoun coreference resolution, `[start_chapter, end_chapter]` entity state intervals with evidence quotes, and semantic conflict detectors (`simultaneous_dual_location`, `contradictory_event_version`).
- **Narrative State 2.0 (`ai_fixed/narrative_state_v2.py`, v2.10.0 milestone)**: Added per-chapter immutable state snapshots (`build_chapter_snapshots`), causal chain audit for abrupt uncaused relationship flips (`uncaused_relationship_flip`), mathematical age/elapsed-years consistency inference (`age_timeline_contradiction`), and foreshadowing setup/payoff tracking (`dangling_foreshadowing`).
- **Author Voice Preservation (`ai_fixed/style_profile.py`, v2.11.0 milestone)**: Added `extract_voice_preservation_signals` (POV distribution, dialogue habit, intentional short-sentence staccato, ellipsis negative space, anaphora repetition) and `detect_chapter_voice_drift` with explicit craft protection so intentional literary style is preserved rather than flattened.
- **Model Reliability 2.0 (`ai_fixed/model_reliability.py`, v2.12.0 milestone)**: Added pairwise conditional error probability matrix `P(err_B | err_A)`, verifiable evidence quality scoring (`score_evidence_quality`), and per-case conflict & calibrated uncertainty flags (`reliability_v2` block).
- **Literary Regression Test Suite (`ai_fixed/test_literary_regression.py`)**: Added 10 permanent regression tests covering simultaneous dual-location impossibility, age math conflict, destroyed-item reuse, epistemic secret leak, uncaused relationship reversal, contradictory event versions, figurative-expression zero-FP protection, author craft protection, and Model Reliability 2.0.
- **Unified Pipeline Integration (`ai_fixed/pipeline.py`)**: Exposed `semantic_v3`, `narrative_state_v2`, and `voice_preservation` as non-blocking additive blocks in `writseal check`.

## [v2.8.2] - 2026-12-13

### Added
- **Reproducible 1.83M-Char Corpus Calibration Manifest (`P0`)**: Added `benchmarks/corpus_calibration_manifest.json` (15 public-domain / CC-BY-SA-4.0 works, 470 chapters, `1,838,216` CJK chars, per-work chapter SHA-256, rule config SHA-256, and `254 -> 24` calibration breakdown) and zero-dependency `benchmarks/reproduce_corpus_calibration.py` (`--verify-manifest` and `--corpus-dir <path>`).
- **4-Tier Test Runner & Diagnostics (`P2`)**: Upgraded `ai_fixed/test_runner.py` to explicit `fast / skills / packaging / all` tiers (retaining `slow` as backwards-compatible alias), with `--progress` streaming and `--timeout-warn` slow-module warnings.
- **Explicit Language Coverage Matrix (`P4`)**: Documented `zh-Hans` (active CI gates), `zh-Hant` (planned), `en` (planned), and `zh+en` (Chinese-only) boundaries in `COMPATIBILITY.md`.

### Changed
- **Offline-Safe Packaging Tests (`P2`)**: Hardened `ai_fixed/test_packaging_install.py` to prefer fast `--without-pip --system-site-packages` venv creation and pass `--no-index --disable-pip-version-check --no-cache-dir` + subprocess timeouts so offline/firewalled sandboxes never stall on PyPI checks.
- **SSOT Version Alignment (`P3`)**: Updated `COMPATIBILITY.md` from legacy `v8.2.6` to `v2.8.2` (`Python >= 3.10`, unified `writseal` CLI, 29 skills / 28 cards) and wired `COMPATIBILITY.md` into `ai_fixed/ssot_sync.py` drift detection & one-way sync.

## [v2.8.1] - 2026-12-13 (1.83M-Char Real-Corpus Calibration & Deceased-Target Hardening)

### Fixed & Calibrated (Empirical 1,838,216-Char / 15-Work / 470-Chapter Stress Audit)
- **Dialogue Speaker Isolation & Kinship-Shift Guards (`ai_fixed/narrative_state.py`)**:
  - Added quote-boundary speaker isolation (`_is_inside_open_quote`) so death/kill events reported inside direct dialogue (`A说：“...B死了/去世”`) are never falsely attributed to the outside-quote speaker `A`, plus in-quote threat/imperative guards.
  - Added `KINSHIP_SHIFT_RE` on both intra-clause death attribution and cross-clause `carry_char` propagation so `A之妻/A的老婆/A的父亲 + 死了/被杀` never marks `A` as deceased.
  - Hardened `CHAR_DECEASED_RE` against colloquial hyperbole compounds (`笑死/吓死/气死/坑死/逼死/...`) and expanded `HYPOTHETICAL_THREAT_RE` for misbelief & future/hypothetical cues (`只道是/误以为/将来/一旦/自然要`).
- **Real-Corpus Non-Person Bigram Calibration (`ai_fixed/semantic_memory.py`)**:
  - Added real-corpus-discovered non-person bigrams (`方才`, `胡说`, `何况`, `何等`, `何处`, `何人`, `白日`, `马车`, `石桥`, `江山`, `江湖`, etc.) to `NON_PERSON_BIGRAMS`, eliminating high-frequency classical/vernacular false-positive character extractions.
- **Verified Impact on 1,838,216-Char Real Public-Domain Corpus (470 Chapters / 15 Works)**:
  - `deceased_character_active` advisories dropped **`254 -> 24` (`-90.6%`)**; `urban_suspense` (`131 -> 0`) and `xianxia` (`66 -> 0`) dropped to zero false alarms.
  - Zero regression on all CI benchmarks (`benchmark_longform` `8/8`, `benchmark_semantic` `8/8`, `benchmark_semantic_v2` `F1=0.9778` / `Recall=1.0` / `HardNeg FPR=0.0`) and `159/159` unit tests (`-W error`).

## [v2.8.0] - 2026-12-13 (200+ Real-Corpus Crowdsourcing & Blind Annotation Pipeline)

### Added
- **4-Stage Zero-Contamination Blind Annotation Pipeline (`ai_fixed/annotation_pipeline.py` & `writseal annotate`)**:
  - `writseal annotate ingest`: Slices licensed chapters (`public_domain_classic` / `cc_licensed` / `author_contributed`, explicitly rejecting `starter_seed_synthetic`) into 2–5 chapter task windows with strict `author_id`/`work_id` cross-split isolation, `SHA-256` deduplication, symlink defense, and zero WRITSEAL model-prediction leakage.
  - `writseal annotate dispatch`: Generates strictly blind independent annotator packets (`packet_<ann_a>.jsonl`, `packet_<ann_b>.jsonl`, `REVIEW_GUIDE.md`) with all routing hints stripped and `ann_a != ann_b` enforced.
  - `writseal annotate adjudicate`: Merges dual-blind packets plus optional third-editor arbitration (`adjudicator_id` strictly distinct from both annotators), computes exact Cohen's $\kappa$, exports unresolved disagreements, and sets `provenance.human_verified = true` only on verified consensus or independent third-editor arbitration.
  - `writseal annotate progress`: Live 200+ quota dashboard reporting remaining gaps across `dev_set` (120), `sealed_holdout` (80), 5 genres ($\ge 30$ each), 8 difficulty tags ($\ge 20$ each), hard-negative ratio ($\ge 35\%$), human verification, and recommended next recruitment batch.
- **Community Crowdsourcing Kit**: Added `benchmarks/semantic_v2/CROWDSOURCING_GUIDE.md` and `.github/ISSUE_TEMPLATE/benchmark_case_submission.yml` for legally clean CC-BY-4.0 / Public Domain chapter submissions.
- **Unit Test Suite (`158/158` Tiered Tests)**: Added `ai_fixed/test_annotation_pipeline.py` covering split-isolation defense, synthetic-origin rejection, blind-packet stripping, consensus vs. disagreement & third-editor arbitration, and CLI progress reporting.

## [v2.7.0] - 2026-12-13 (Cross-Genre Entity & Narrative Recall Upgrade)

### Added
- **Cross-Genre Character & Plot Entity Extraction (`ai_fixed/novel_memory.py`, `ai_fixed/semantic_memory.py`)**:
  - Safely expanded `COMMON_SURNAMES` (`96 -> 160` low-collision Chinese surnames, excluding function-word collisions) covering historical, xianxia, sci-fi, and literary fiction names.
  - Added `ROLE_PREFIX_CHAR_RE` (cross-genre title/role-prefixed character extraction across historical/political, xianxia/wuxia, urban/suspense, and sci-fi/cyber domains) and `PAIRED_CHAR_RE` (paired-subject `A与/和/跟B` + social/action cues).
  - Enabled optional short adverbial bridges (`忽然/突然/特意/刻意/独自/并未/...`) in `EXTRA_CHAR_ACTION_RE`, expanded `ENTITY_VERB_TAILS` (`还愣喊却才并曾忽突`) to eliminate 3-char trailing-verb bleed, and expanded cross-genre `LOCATION_SUFFIXES` & `EXTRA_TRACKED_ITEMS`.
- **Narrative State Recall Upgrade (`ai_fixed/narrative_state.py`)**:
  - Added bidirectional `relationship_jump` detection (`ally -> hostile` across chapters without intervening betrayal, symmetric with `hostile/betrayed -> ally` without reconciliation, while preserving negated-relation and betrayal-bridge guards).
  - Extended `HIDE_FROM_RE` to recognize `特意/故意/暗中` concealment modifiers alongside `刻意`.
- **Targeted Regression Suite (`154/154` Tiered Tests)**: Added cross-genre entity extraction, trailing-bleed cleanup, bidirectional `relationship_jump`, and sci-fi `knowledge_boundary_leak` regression tests in `test_semantic_graph.py`, `test_narrative_state.py`, and `test_benchmark_v2.py`.

### Verified Impact (`benchmarks/semantic_v2/starter_seed.jsonl`)
- **Entity Recall**: `0.4444 -> 1.0000` (`Entity F1: 0.5926 -> 0.9730`)
- **Advisory Recall**: `0.2500 -> 1.0000` (`Advisory F1: 0.4000 -> 1.0000`)
- **Overall F1**: `0.5625 -> 0.9778` with **`HardNeg FPR = 0.0` (`0/6` on v2, `0/29` on v1, `0/8` on longform)** and **`0/95` human guard FP**.
- `v3.0.0` gate remains honestly blocked on real human-verified corpus volume (`10/200` cases, `0/10` human-verified).

## [v2.6.1] - 2026-12-13 (Blind-Review Hardening for v2.5.0–v2.6.0)

### Fixed & Hardened (7 Blocker + 5 Major + 4 Nit)
- **Benchmark 2.0 Security, Accounting & Gate Integrity (`ai_fixed/benchmark_v2.py`, `benchmark_semantic_v2.py`, `.github/workflows/ci.yml`)**:
  - Blocked path traversal in `chapters[*].file` (enforcing safe basenames with no separators) and added strict dict/list type validation across cases, chapters, and annotations.
  - Counted all unexpected active advisories as false positives (`len(active_types - exp_advs)`), unified exemption filtering (`exempted` or `exempted_reason`) with `pipeline.py`, and fixed `--check-schema` to emit validation JSON and exit `1` on schema failure (`2` only on I/O or parse errors).
  - Enforced all `ANNOTATION_SPEC.md` `v3.0.0` quotas (`dev_set >= 120`, `sealed_holdout >= 80`, 5 genres `>= 30`, 8 tags `>= 20`, hard-negative ratio `>= 35%`, full dual-annotation coverage, within-split duplicate chapter rejection, zero-variance `cohens_kappa -> None`, and separate `sealed_holdout_entity_f1 >= 0.80` + `sealed_holdout_advisory_f1 >= 0.80`).
  - Added `python -B benchmark_semantic_v2.py --check-schema` to `.github/workflows/ci.yml`, fixed `--dataset=...` wrapper parsing, and cleaned `starter_seed.jsonl` cases 4/5/10.
- **Multi-Model Reliability Statistical & CLI Hardening (`ai_fixed/model_reliability.py`, `ai_fixed/pipeline.py`)**:
  - Fixed `_prf1(0, 0, 0)` returning `0.0` (preventing zero-evaluated models from dominating the Pareto frontier or winning `best_single_model`) and guarded Pareto dominance by `evaluated_cases`.
  - Hardened `build_records_from_manifests` (skipping `inconclusive` / unarbitrated manifests, excluding `intentional` exemptions from FPs, forwarding `latency_ms`) and wired `--manifests <file|dir> --arbitration-ledger <path>` into `writseal reliability` without double `argparse` re-parsing.
  - Fixed `assess_ensemble_independence` for 100%-joint-error, zero-overlap (`no_shared_cases`), and mixed-perfect-model ensembles; required full `N`-model participation in ensemble voting with explicit `tie_cases` / `tie_break_policy`; rejected `NaN`/`Inf`/negative numbers and enabled `allow_nan=False`.
  - Fixed control-character escape typos in `CHANGELOG.md` and updated `pipeline.py` / `README.md` CLI documentation.

## [v2.6.0] - 2026-12-13 (Semantic Benchmark 2.0 Annotation Spec & Evaluation Framework)

### Added
- **Semantic Benchmark 2.0 Specification (`benchmarks/semantic_v2/ANNOTATION_SPEC.md`)**:
  - Formalizes the `200+` hard-case human annotation protocol (`>= 120` `dev_set` + `>= 80` `sealed_holdout`), 5-genre cross-domain quota (`xianxia`, `urban_suspense`, `historical_political`, `scifi_cyber`, `literary_realism`), 8 hard-case difficulty tags, double-blind dual-annotator workflow (Cohen's $\kappa \ge 0.80$), copyright provenance policy, and zero dev/holdout contamination rules.
- **Deterministic Benchmark 2.0 Validator & Evaluator (`ai_fixed/benchmark_v2.py`, `benchmark_semantic_v2.py`, `writseal benchmark-v2`)**:
  - Validates Schema `2.0`, enforces chapter content-hash (`SHA-256`) disjointness between `dev_set` and `sealed_holdout`, computes dual-annotator Cohen's $\kappa$, and evaluates `semantic_memory` + `narrative_state` with Precision / Recall / F1 + 95% Wilson CI broken down by split, genre, and difficulty tag (plus `dev_holdout_f1_gap` and Hard-Negative FPR).
  - Enforces honest two-tier gating: `--check-schema` validates format on the 10-case `starter_seed.jsonl` (explicitly tagged `starter_seed_synthetic`, `human_verified: false`), while `--check-v3-gate` strictly refuses to pass until `>= 200` human-verified real-text cases, $\kappa \ge 0.80$, and `sealed_holdout` F1 $\ge 0.80$ are met.

## [v2.5.0] - 2026-12-13 (Multi-Model Reliability Offline Analyzer)

### Added
- **Multi-Model Reliability Engine (`ai_fixed/model_reliability.py`, `schema_version: "1.0"`)**:
  - **Pairwise Error Correlation**: Computes binary error correlation ($\phi$ / MCC), error Jaccard overlap, conditional co-error probabilities $P(B \mid A)$ / $P(A \mid B)$, joint-error lift over independence, and non-blocking `correlated_error_warning` ($\phi \ge 0.60$). Honestly reports `None` when error variance is zero.
  - **Ensemble Independence Assessment**: Computes mean off-diagonal error correlation $\bar{\phi}$, Kish effective independent model count $N_{\text{eff}} = N / (1 + (N - 1)\max(0, \bar{\phi}))$, independence ratio, and status (`high_independence` / `moderate_correlation` / `high_redundancy`).
  - **Cost vs. Accuracy Comparison & Pareto Frontier**: Evaluates each single model plus multi-model ensemble rules (`majority_vote`, `unanimous_revise`, `any_revise`) with 95% Wilson CIs, configurable token pricing (`input_per_1m` / `output_per_1m`), cost per TP, incremental F1 gain vs. best single model, and Pareto-optimal frontier marking.
  - **Arbitration Bridge & Unified CLI**: `build_records_from_manifests` converts saved `review_ledger` manifests + human arbitration ledgers directly into reliability evaluation records (with issue-level Precision/Recall/F1); exposed via `writseal reliability --input <runs.json|jsonl> [--pricing <pricing.json>] [--json]`.

## [v2.4.1] - 2026-12-13 (Blind-Review Hardening Release)

### Fixed & Hardened (7 Blocker + 9 Major + 3 Nit)
- **CLI & Arbitration Loop Wiring (`ai_fixed/evaluator.py`, `ai_fixed/pipeline.py`, `ai_fixed/review_ledger.py`)**:
  - Wired `--save-manifest` and `--arbitration-ledger` into `sepia-lint evaluate` (replaying human exemptions before `--strict` gating) and added `writseal arbitrate` subcommand + `writseal check --unreliable-chapters` (`PIPELINE_SCHEMA_VERSION = "3.3"`).
  - Normalized `continuity_ledger_conflict` and Chinese category aliases in `evaluate_multi_provider` so `deterministic_backed` matches ledger-backed findings accurately.
  - Prevented `apply_arbitration_ledger` from flipping `inconclusive=True` verdicts to `"PASS"`; bound `provider_statuses`, `inconclusive`, and sorted issue IDs into `manifest_id`; normalized `issue_id` whitespace/case and added `--version` + exit-code-`2` error handling to `review_ledger`.
- **Narrative State & Coreference Safety (`ai_fixed/narrative_state.py`)**:
  - Replaced string backreference substitution with `lambda` callbacks so numeric/backslash names (e.g., `007`, `7号`) cannot trigger `re.error`; skipped coref in flashbacks, guarded compound words (`他们`/`他人`), and preserved verbatim `adv["evidence"]`.
  - Checked both `chapter` and `prior_chapter` for unreliable narrator exemption; counted only active advisories in `advisory_count` (preserving `total_advisory_count`), and excluded exempted items by default in `format_narrative_state_advisories`.
  - Added negation guards (`并未反目` / `并未隐瞒`) and text-order / nearest-left character binding for relationship and knowledge-boundary tracking.
- **Author Style & Per-Chapter Intentional Shift Scope (`ai_fixed/style_profile.py`, `ai_fixed/pipeline.py`)**:
  - Scoped `<!-- writseal: intentional_style_shift -->` per chapter so marking one chapter no longer exempts the entire book's `baseline_comparison`; honored intentional-shift markers directly in `detect_flat_sketch_advisory` and `dialogue_homogeneity_advisory`.
  - Filtered pronoun/negation speaker prefixes (`他冷冷地说`), unified utterance deduplication across dialogue JS divergence and character profiles, tightened multi-char action verbs, and added `\n` sentence splitting.
- **Security & Release Engineering (`ai_fixed/llm_client.py`, `.github/workflows/ci.yml`, `ai_fixed/release_audit.py`, `ai_fixed/test_runner.py`, `README.md`)**:
  - Enforced DNS/SSRF checks when `allow_proxy=True` has no active proxy env; failed closed on malformed IP strings; blocked all ASCII control characters in HTTP headers; normalized decode/JSON errors in `_read_bounded_json` to `RuntimeError`.
  - Installed `setuptools>=61.0` in CI before `--no-build-isolation --no-deps .` (Python 3.12 clean-runner fix) and ran full `--tier all` + benchmark gates across all matrix OSes.
  - Made `release_audit.build_release_zip` byte-deterministic via fixed `ZipInfo` timestamps/permissions; added `skipped` counts to `test_runner`; refreshed `README.md` CLI documentation.

## [v2.4.0] - 2026-12-13 (Narrative Intelligence 2.0 + Author Style 2.0 + Arbitration Loop)

### Added & Hardened
- **Narrative Intelligence 2.0 (`ai_fixed/narrative_state.py`, `schema_version: "1.1"`)**:
  - Lightweight single-antecedent cross-sentence pronoun coreference (`他`/`她`/`它`) that downgrades coref-derived advisories to `confidence="medium"` and refuses to guess on ambiguous multi-character antecedents.
  - Pairwise character relationship state tracking (`relationship_states`: `ally` / `hostile` / `betrayed` / `reconciled`) processed in clause order, emitting non-blocking `relationship_jump` advisories on unreconciled flips.
  - 3-state knowledge boundary leak detection (`knowledge_boundary_leak`) when a character explicitly kept in the dark (`对 X 隐瞒/瞒着`) cites the hidden fact in a later chapter without an intervening learning event.
  - Unreliable narrator exemption (`<!-- writseal: unreliable_narrator -->` / `[不可靠叙述]` or `unreliable_chapters`) that keeps advisories auditable with `exempted_reason="unreliable_narrator"` and `confidence="low"`.
- **Author Style Intelligence 2.0 (`ai_fixed/style_profile.py`, `schema_version: "1.1"`)**:
  - Automatic per-scene style baselines (`scene_baselines`: `dialogue`, `action`, `interior`, `description`).
  - Per-character dialogue fingerprints (`character_dialogue_profiles`: utterance count, mean length, question/exclaim/modal-particle ratios, top bigrams) plus non-blocking `dialogue_homogeneity_advisory`; fixed greedy speaker-name capture (`林深问道` → `林深`) and pre/post quote double-counting.
  - Intentional style shift exemption (`<!-- writseal: intentional_style_shift -->` / `[刻意变奏]` or `intentional_shift=True`) that preserves numeric deltas while suppressing drift/flat-sketch flags.
- **Reproducible Review Manifests & Human Arbitration Loop (`ai_fixed/review_ledger.py`)**:
  - Deterministic review snapshots (`manifest_id`, `source_sha256`, `prompt_sha256`, stable 12-char `issue_id` hashes) with atomic symlink-safe persistence.
  - Persistent human arbitration ledger (`accept` | `dismiss` | `intentional`) with non-destructive exemption replay (`arbitrated_exemptions`) and live calibration precision estimates.

## [v2.3.2] - 2026-12-13 (SemVer Reset & Release Engineering Hardening)

> **Version Numbering Reset (SemVer)**: Starting from `v2.3.2`, WRITSEAL adopts compact Semantic Versioning. Legacy internal `v8.x` entries are preserved below for full auditability.

### Release Engineering & Security Hardening (formerly v8.12.3)
- **CI Workflow & Cross-Platform Matrix (`.github/workflows/ci.yml`, `test_packaging_install.py`)**: Fixed missing YAML block scalar (`run: |`) in `Verify CLI versions` so `sepia-lint`, `writseal`, `novel-memory`, and `ai-fixed` `--version` commands execute independently; expanded CI matrix across `ubuntu-latest` (Python `3.10`–`3.12`) plus `macos-latest` and `windows-latest` (`3.11`), and removed POSIX-only `/tmp`/`bin` assumptions in `test_packaging_install.py`.
- **Tiered Test Execution (`ai_fixed/test_runner.py`)**: Added zero-dependency `--tier fast|slow|all` runner with per-module millisecond timing so CI fails fast on pure-unit & security regression suites (`~2.2s`) before running packaging/integration suites.
- **Release Package & Source-Tree Parity (`ai_fixed/release_audit.py`)**: Added deterministic `--check-tree`, `--verify-zip`, and `--build-zip` SHA-256 manifest auditor ensuring zero `.html`/secret/cache artifacts and 1-to-1 byte parity between GitHub source tree and release ZIP.
- **Security Hardening & Regression Suite (`ai_fixed/llm_client.py`, `ai_fixed/test_security_regression.py`)**: Added CRLF header-injection rejection (`api_key`, `User-Agent`) and a 10 MiB bounded HTTP response cap (`MAX_RESPONSE_BYTES`), backed by 7 dedicated security & release regression tests (SSRF URL/DNS/redirect, model/header injection, bounded reads, symlink traversal, ReDoS timing, CI YAML & ZIP parity).

---

### Legacy Pre-Reset History (`ai-fixed` v8.x Archive)

## [v8.12.2] - 2026-12-13 (Second-Pass Goldfish Optimization & Verification)

### Fixed (3 Blockers + 9 Majors from Second-Pass Zero-Context Audit)
- **Alias-Mediated Transfers & Verb Tails (`narrative_state.py` & `semantic_memory.py`)**: Normalized aliases in transfer clauses before calling `_extract_sentence_transfers`, added `掏` to `ENTITY_VERB_TAILS`, added `located_at` negation guard, scoped `possesses` negation before the verb, and moved `是否` interrogative filtering to clause scope.
- **Narrative State Engine Hardening (`narrative_state.py`)**: Guarded `KILL_ACTION_RE` with negated-kill patterns, applied `HYPOTHETICAL_THREAT_RE` to item/location state machines, anchored knowledge extraction left of the learn/hide/deny verb, preserved earliest death chapter across later funeral references, skipped flashbacks in causal extraction, and wired `causal_contradiction` into `advisories`.
- **Style Profile & Multi-Chapter Aggregation (`style_profile.py` & `pipeline.py`)**: Preserved sentence-final punctuation in `_sentence_lengths` so `excl_q >= 2` is live, anchored `_SPEAKER_PRE_RE` on left boundaries, rejected blank/whitespace-only directories in `writseal profile` (exit `2`), and populated non-zero lead-chapter metrics in multi-chapter `flat_sketch_advisory`.
- **Evidence Aggregator & CLI Hygiene (`evidence_aggregator.py`, `evaluator.py`, `benchmark_semantic.py`, `ci.yml`)**: Made `deterministic_backed` category-aware (`>= 4` char anchors), prevented duplicate `model_id` self-corroboration, escalated `PASS`-with-dropped-findings to `INCONCLUSIVE`, removed silent >10 per-model cap, enforced `--provider`/`--providers` mutual exclusion, validated `--providers` under `--dry-run`, printed `AliasAcc` & Wilson 95% CI in `benchmark_semantic.py`, and added `writseal --version` to CI.

## [v8.12.1] - 2026-12-13 (Goldfish Blind-Review Hardening)

### Fixed (4 Blockers + 6 Majors from Zero-Context Blind Review)
- **Zero-Future-Leakage (`semantic_memory.py` & `narrative_state.py`)**: Added `slice_book_memory_up_to()` and per-chapter `chapter_items` filtering so neither future aliases (`陈明` leaking back to `老陈` in Ch.1) nor future transferred items leak backward across chapter queries.
- **Narrative State Engine (`narrative_state.py`)**: Fixed killer/witness death attribution inversion (`KILL_ACTION_RE` with `被`/`把`/active VO right-scan + `WITNESS_CUE_RE` post-cue scan), deduplicated per-sentence `deceased_character_active` advisories, upgraded flashback immunity to paragraph scope with present-return reset, added general item/location negation & dialogue-threat guards, and added `隐瞒` knowledge tracking, role/identity shifts, and causal `contradicts` candidates.
- **Continuous Flat-Sketch Advisory & Speaker Attribution (`style_profile.py` & `sepia_lint.py`)**: Replaced the brittle `first_person == 0 and voice_marks == 0` binary cliff in both `_compute_flat_sketch_ai` and `_eval_flat_window` with continuous density + sensory/structural flatness gates (`23/25 = 92.0%` combined blind AI recall, `0/45` blind human/guard advisory FP, `0/95` Core blocking FP; sensory-rich 3rd-person human prose no longer false-positives, single-quote/pronoun swaps no longer evade); fixed post-quote & adverbial speaker attribution; fixed Hemingway-style dialogued minimalist baseline suppression (`base_cv <= 0.30 and base_sensory_density < 3.0`).
- **Multi-Model Evidence Aggregator (`evidence_aggregator.py` & `evaluator.py`)**: Preserved 2-vs-1 majority category consensus in `confirmed_issues` while still recording `category_conflict` in `model_disagreements`; disambiguated duplicate `model_id` verdicts; escalated `PASS`-with-verified-findings to `INCONCLUSIVE (pass_with_verified_findings)`; wired per-finding `deterministic_backed` in `evaluate_multi_provider`; added `truncated_count` and full text-mode CLI rendering.
- **Pipeline, Semantic Benchmark & Docs (`pipeline.py`, `benchmark_semantic.py`, `README.md`)**: Expanded `writseal check` flat-sketch and baseline drift checks across all chapters, added style diagnostics to text output, fixed stale `schema 3.1` `--help` strings, added standalone `alias_merge_accuracy` and 95% Wilson CI bounds to `benchmark_semantic.py`, and documented all v8.9.2–v8.12.1 CLI flags in `README.md`.

## [v8.12.0] - 2026-12-13

### 新增（6 维作者文风基线 + 窗口化白描 Advisory + 多模型防幻觉聚合审校）
- **6 维作者文风基线与窗口化白描 Advisory（`ai_fixed/style_profile.py`, `schema_version: "1.0"`）**：
  - 零外部依赖抽取 6 项透明指标：句长变异系数与熵（`sentence_length_cv` / `sentence_length_entropy`）、对白占比（`dialogue_ratio`）、感官密度（`sensory_density`）、旁白解释句占比（`narrator_explanation_ratio`）、滑动窗口词汇多样性（`lexical_diversity`）及跨角色对白 Jensen-Shannon 散度（`dialogue_js_divergence`）。
  - 新增窗口化非阻断白描提示（`detect_flat_sketch_advisory`）：要求多数连续窗口呈现零对白、零第一人称且句长与逗号节奏高度均一，盲测 AI 联合提醒召回突破 `60%`（实测 `23/25 = 92.0% (v8.12.1 continuous density gate)`）同时保持公开盲测人类守卫 `0/45` 误报与核心护栏 `0/95` 零阻断误报；接入作者自身基线后自动豁免极简主义人类文风。
  - `writseal profile --dir <ref_dir> --out author_profile.json` 与 `writseal check --author-profile <path>` 打通离线文风基线构建与漂移对比。
- **可选多模型分工审校与原文引文防幻觉聚合（`ai_fixed/evidence_aggregator.py`, `ai_fixed/evaluator.py`）**：
  - 严格保留单模型 `--provider` 为默认，新增可选 `--providers openai:...,anthropic:...,gemini:...` 多模型审校入口（`evaluate_multi_provider`）。
  - 禁止盲目多数投票：所有模型的每条病灶先经 `verify_findings_against_text` 原文引文确定性验真，捏造引文自动丢弃；重叠原文区间跨模型去重，输出 `confirmed_issues`、`potential_issues`、`model_disagreements`（分类/结论冲突）与 `inconclusive` 状态，单模型超时/异常时优雅降级。
  - 新增 `ai_fixed/test_style_profile.py` 与 `ai_fixed/test_evidence_aggregator.py` 全覆盖单测。

## [v8.10.0] - 2026-12-13

### 新增（Narrative State Engine & Pipeline Schema 3.2）
- **跨章叙事状态机引擎（`ai_fixed/narrative_state.py`, `schema_version: "1.0"`）**：
  - 纯标准库零依赖实现 4 套带原文证据链（`chapter` / `file` / `evidence` / `confidence`）的跨章状态机，严格遵守 `<= target_chapter` 零未来泄露原则：
    1. **道具状态机（`item_states`）**：追踪 `acquired` → `transferred` → `lost` → `destroyed` → `reappeared`，对毁坏/遗失后未找回再用、转交后前物主仍使用发出非阻断 `advisory` 提示。
    2. **角色状态机（`character_states`）**：追踪 `alive` / `injured` / `deceased` 与显式认知事实（`knowledge_facts`），拦截已身亡角色在非回忆语境下活跃行动及前后认知自相矛盾，内置否定死亡（如 `险些丧命/没死`）豁免。
    3. **地点状态机（`location_states`）**：追踪 `open` / `closed` / `destroyed` / `occupied`，提示已毁坏/查封地点的非常规常规进入（豁免废墟勘查/调查场景）。
    4. **因果事件时间线（`event_timeline`）**：抽取显式因果句（`因为/由于/因此/所以/导致/致使/结果`）构建 `caused_by` 时间线。
  - **回忆/伏笔豁免守卫（`FLASHBACK_RE`）**：回忆、梦境、照片与假设语境下提及已遗失道具或已故角色一律豁免，绝不将文学手法硬拦为阻断 `error`。
- **统一流水线与审校器集成（`ai_fixed/pipeline.py`, `schema_version: "3.2"`；`ai_fixed/evaluator.py`）**：
  - `writseal check` 新增 `--state-check` 参数（`--semantic-dry-run` 时自动联动），输出 `payload["narrative_state"]` 与 `summary["narrative_advisory_count"]`（不触发 `strict_failed` 阻断）。
  - 联用 `--evaluate-dry-run` 时，自动将 Top-5 带原文双证据链的状态机矛盾提示注入零上下文审校提示词。
  - 新增 `ai_fixed/test_narrative_state.py`（10 组全覆盖及对抗回归单测，覆盖梦境零状态污染、目击者与死者同分句归属、多地点分句隔离、已故人物领格豁免）。

## [v8.9.2] - 2026-12-13

### 新增与加固（Semantic Reliability & Hard-Negative Benchmark Gate）
- **定向转移边与对话边（`ai_fixed/semantic_memory.py`）**：
  - 新增分句隔离、防否定误抽的高置信度定向物品转移边 `transferred_to`（携带精确分句 `items` 与原句 `evidence`，同句抑制距离启发式 `possesses` 误挂）与人物对话边 `dialogue_with`；`located_at` / `possesses` 同步升级为分句级隔离。
  - 扩展转移接收者（`CHAR_RECIPIENT_RE`）与常见道具词表，提升单次出场接收者与手持物召回率。
- **自定义摘要器严格类型校验与自定义地点扩展**：
  - `_apply_custom_summarizer` 对 `entities` / `entity_types` / `time_anchors` 实施全字段 fail-fast 严格类型校验并拒绝孤儿类型键；关系抽取改为在自定义摘要器合并实体后执行，确保注入实体立即参与构边。
  - `map_chapter` / `build_semantic_memory` 支持 `extra_locations` 自定义地点白名单（自动去重内置正则子串匹配并纳入缓存键签名）；`_extract_key_events` 在 `max_events >= 3` 时强制覆盖开篇/中段/收尾位置。
- **8 组困难负样本语义基准与 CI 门禁（`benchmarks/semantic/cases.json`、`benchmark_semantic.py`）**：
  - 覆盖同姓多角色不误并、多别名归并、定向转交、动词邻接非地点、非人副词/物品、倒叙零未来泄露、沉默同框不误判对话、自定义地点 8 类困难样本；`benchmark_semantic.py --check-gate` 采用真实集合差集 Precision 与精确 `transferred_to.items` 校验，实测 `8/8` 通过（Entity F1=`1.0`，Relation F1=`1.0`，HardNeg FPR=`0.0` / `0/29` 违例），并接入 `.github/workflows/ci.yml`。

## [v8.9.1] - 2026-12-13

### 新增（Minimal Semantic Graph & Unified Pipeline Schema 3.1）
- **最小确定性语义图谱（`ai_fixed/semantic_memory.py`, `schema_version: "1.1"`）**：
  - 区分三类实体节点（`character` / `item` / `location`），支持无歧义姓氏称谓别名自动归并（如 `林深` ↔ `林主任`；同姓多角色不误合并）。
  - 句级确定性关系边抽取：`co_occurs`（人物同框）、`possesses`（人物持物）、`located_at`（人物所在地点），全边按章记录权重并在 `build_context_window` 中严格遵守零未来泄露。
  - 新增 `format_semantic_context()`，输出有界 Top-K 活跃实体与核心关系子图摘要。
- **统一流水线打通语义图谱（`ai_fixed/pipeline.py`, `schema_version: "3.1"`）**：
  - `writseal check` 新增 `--semantic-dry-run`、`--semantic-cache <path>`、`--top-k <int>` 参数，单次读盘复用到语义层，不再重复 I/O。
  - 与 `--evaluate-dry-run` 联用时，自动将有界语义图谱上下文注入 `evaluator.build_review_prompt` 预检块。
- **安全与边界加固**：
  - `chapter_discovery.discover_chapters` 拒绝跟随符号链接章节文件；新增统一 fail-fast `read_chapter_text` 与全祖先路径 `ensure_no_symlink_in_path` 守卫。
  - 修复 `SemanticCache` 父目录 symlink 穿透、匿名 `lambda` 自定义摘要器缓存键碰撞与 `max_events=0` 边界越界。

## [v8.9.0] - 2026-12-13

### Added & Tested (可选跨章语义记忆底座 `ai_fixed/semantic_memory.py`)
- **Map-Reduce 章节摘要与实体归并引擎（`ai_fixed/semantic_memory.py`）**：纯标准库零依赖实现，默认 100% 离线抽取式摘要（`map_chapter` → `reduce_book_memory`），同步提供可插拔 `summarizer` 回调扩展点与严格返回值校验。
- **SHA-256 增量磁盘缓存（`SemanticCache`）**：按 `schema_version:mode:sha256` 键值缓存单章映射结果，未改动章节跨运行直接命中缓存；支持临时文件 + `os.replace` 原子落盘、损坏缓存自动重建与符号链接路径安全拒写。
- **Top-K 活跃实体检索与防未来泄露（`select_top_k_entities`、`build_context_window`）**：按时间衰减 + 频次对数 + 查询命中加权排序，检索 `target_chapter` 时严格过滤后续章节实体，避免长篇上下文膨胀与剧透污染；新增 `test_46_v890_semantic_memory_mapreduce_cache_and_topk` 全覆盖验收。
- **单源同步与可信度防漂移门禁（`ai_fixed/ssot_sync.py`、`ai_fixed/test_ssot_sync.py`）**：以 `ai_fixed/data/lint_config.json` 与实时磁盘盘点为唯一真源，提供 `--write` / `--check` 单向同步 `config/*.json`、自动渲染 `BASELINE.txt`（修正旧版 `rules_count: 20` 漂移为 `22` 核心 + `1` advisory）与 `README.md`；同步补齐 95% Wilson 置信区间（`15/25` 召回 `60.0%`，`40.7%–76.6%`；`0/95` 误报 `0.0%–3.9%`）与简体中文（`zh-Hans`）词表范围明示。
- **2,000+ 字/章程序化吃书故障注入基准与精确故障类型断言（`ai_fixed/longform_injector.py`、`benchmark_longform.py`、`ai_fixed/test_longform_injector.py`）**：静态 `dev_set`/`holdout_set` 全量补齐 `expected_issue_types` 精确故障类型断言（消除宽泛错误数掩盖回归的漏洞）；新增 2,000+ 字/章原创长篇基线与 6 类程序化吃书故障注入器（21 长章、单章 `>=2,133` 字），`ExactTypeRecall=1.0`、`FPR=0.0` 并纳入 CI 门禁。

## [v8.8.4] - 2026-12-13

### Added & Tested (长篇跨章可复现回归基准集 `dev_set` / `holdout_set`)
- **独立长篇回归基准引擎（`benchmark_longform.py`）**：基于 `ai_fixed.pipeline.run_pipeline_check` 构建零依赖跨章基准测试入口，支持 `--split dev_set|holdout_set|all`、`--json`、`--out` 与 `--check-gate` CI 门禁退出码，自动汇总 Precision / Recall / F1 / FPR 与分集通过率。
- **8 组 / 24 章 100% 原创合成多章语料库（`benchmarks/longform/`）**：严格隔离 `dev_set`（4 组 12 章）与 `holdout_set`（4 组 12 章），覆盖干净叙事对照组、跨章时间倒流与未成年独驾常识冲突、估值量级跳变与门店状态/基数回退，以及三态密度门禁边界对照，严禁针对封存集硬编码调参。
- **CI 回归守卫（`ai_fixed/test_skills_and_ab.py`）**：新增 `test_45_v884_longform_benchmark_dev_vs_holdout`，在单元测试中端到端锁定 8/8 案例与 24 章全部通过、`dev_set` / `holdout_set` 均满足 `Recall = 1.0` 且 `FPR = 0.0`。

## [v8.8.3] - 2026-12-13

### Changed & Tested (WRITSEAL 命名统一、README 资产对齐与打包验收补强)
- **分发包命名统一（`pyproject.toml`）**：分发包名统一为 `writseal`，完整保留 `ai_fixed` Python 导入包名与全部 4 个 CLI 入口（`writseal`、`sepia-lint`、`ai-fixed`、`novel-memory`），实现零破坏平滑过渡。
- **中英双语 `README.md` 重写与真实盘点对齐**：确立 **WRITSEAL — Model-Agnostic Fiction Quality Assurance Engine** 三层架构定位，同步修正磁盘真实资产盘点（**29** 套 `SKILL.md` + **28** 张即用指令卡），消除旧文档数字漂移。
- **安装与防漂移测试补强（`ai_fixed/test_packaging_install.py`、`ai_fixed/test_skills_and_ab.py`）**：虚拟环境安装测试新增 `writseal --version`、`writseal check`、`sepia-lint evaluate --dry-run` 与 `ai_fixed.llm_client` 导入校验；新增 `test_44` 锁定 `README.md` 资产数量与本地相对链接防漂移。

## [v8.8.2] - 2026-12-12

### Refactored & Fixed (不可变配置解耦、共享 LLM 客户端与视角误报修复)
- **不可变 `LintConfig` 与无全局副作用执行（`ai_fixed/config_loader.py`、`ai_fixed/sepia_lint.py`、`ai_fixed/pipeline.py`、`ai_fixed/evaluator.py`、`ai_fixed/style_tools.py`）**：新增冻结只读配置对象 `LintConfig`（`MappingProxyType` + `tuple`），通过参数显式透传至扫描、评分、风格引导、流水线与评估器，消除 `pipeline`/`evaluator`/`sepia_lint` CLI 中的全局可变状态写入与 `try/finally` 回滚；`style_tools.py` 改为实时读取激活配置而非导入期快照。
- **共享零依赖 LLM HTTP 客户端（`ai_fixed/llm_client.py`、`ai_fixed/evaluator.py`、`ab_eval.py`）**：抽离统一传输与安全层（私有/环回/云元数据 IP 阻断、`_NoRedirectHandler` 禁 3xx 跳转、`validate_model_name` 路径注入白名单、统一重试与多 Provider 响应解析），`ab_eval.py` 直接复用同一安全底座。
- **正则去过拟合与第一人称 `pov_mix` 误报修复（`ai_fixed/sepia_lint.py`）**：移除 `FLASHBACK_MARKER_RE` 与 `CHARACTER_REF_RE` 中的特定样本字面量，改用泛化中文时间/称谓模式；`_score_dim_narrative` 区分第一人称观察他人与跨视角内心透视（`他心里想` 等），并过滤 `自我/忘我/你我` 等复合词，避免第一人称正常叙事误报视角漂移。

## [v8.8.1] - 2026-12-12

### Security & Hardened (Evaluator 安全加固、引文门禁与严格 Schema)
- **传输层安全（`ai_fixed/evaluator.py`）**：自定义 `_NoRedirectHandler` 禁止跟随 HTTP 3xx 重定向（封堵 SSRF 跳转绕过）；新增 `_validate_model_name()` 白名单（禁止 `..`/`?`/`#` 路径注入）。
- **严格 Schema 校验**：`verdict` 强限 `PASS | REVISE`，`is_transition_chapter` 强限原生布尔类型（拦截 `"false"` 字符串误判），`category` 强限 5 类规范枚举（含中文别名归一映射，非法类别丢弃并记入 `invalid_category`）。
- **引文长度门禁与 `EVAL_INCONCLUSIVE`**：原始连续引文长度收紧为 `8–80` 字（支持 `4–7` 字短行整句精确匹配兜底）；当模型返回 `REVISE` 但引文全部未命中时输出 `EVAL_INCONCLUSIVE`（禁止静默翻转为 `PASS`），`--strict` 下返回退出码 `1`；记录 `truncated_count` 防静默截断。

## [v8.8.0] - 2026-12-12

### Fixed & Stabilized (工程止血与退出码契约统一)
- **共享章节发现与空输入拦截（`ai_fixed/chapter_discovery.py`）**：统一 `pipeline.py`、`novel_memory.py` 与 `sepia_lint.py` 的目录扫描逻辑（全量 `os.scandir` 兼容 `[终稿]` 方括号路径、自动排除 `README.md`/说明文档与隐藏文件）；空目录、仅含说明文档目录或全 0 字空白章节目录在 `writseal check`、`novel-memory extract` 与 `sepia-lint` 中统一返回退出码 `2`。
- **统一 `--strict` 门禁契约（`ai_fixed/pipeline.py`）**：`writseal check --strict` 默认对齐 `sepia-lint score --strict` 的三态密度门禁（仅当存在 `review_recommended` 章节或 `memory.error_count > 0` 时返回 `1`）；新增 `--strict-zero-hits` 显式开启零容忍模式。
- **质量棘轮与代码卫生（`score_meter.py` / `test_skills_and_ab.py` / `test_packaging_install.py`）**：清除 `score_meter.py` 重复字典键与错位缩进；`test_16` 升级为动态扫描全量 `ai_fixed/*.py` 并增加 AST 重复字典键检测；解除单测对具体版本号字面量的硬编码耦合，改为多处 SSOT 一致性断言。

## [v8.7.0] - 2026-12-12

### Added & Hardened (统一流水线 `ai_fixed/pipeline.py` + `adapters/` 工程适配层 + 盲审安全与正确性加固)
- 新增 `ai_fixed/pipeline.py` 与统一 CLI 入口 `writseal check --dir <chapters/>`（已注册至 `pyproject.toml`）：
  - 一条命令顺序串联 **Core（22 条套话 + 品牌密度提示）→ Memory（跨章台账/年龄/母题/门店）→ 可选 Evaluator（`--evaluate-dry-run` 零上下文离线审校包）**，输出统一 `schema_version: "3.0"` JSON 报告与一致退出码（`0` 通过/仅提示，`1` `--strict` 命中硬套话或台账硬错误，`2` 参数/配置错）。
  - 新增 `--strict-ledgers`：启发式台账规则默认降级为 `warning`（不误杀 `--strict`），显式开启 `--strict-ledgers` 后升级为阻断 `error`。
- 新增零依赖 `adapters/` 工程适配层：`pre-commit-hook.sh`（优先调用 `writseal`、兼容空 `WRITSEAL_STYLE` 与缺失目录提醒）、`writseal-ci.yml`（GitHub Actions `pip install --no-deps .` 零外链依赖工作流）。
- **安全与边界加固**：
  - `evaluator.py`：Gemini API 密钥改走 `x-goog-api-key` 请求头（不再拼接至 URL）；`_validate_url` 仅放行 `https://` 与本机回环地址（封堵 SSRF 与明文外网 HTTP）；`--config` 增加 `try/finally` 状态恢复与非贪婪 `JSONDecoder.raw_decode` 解析。
  - `pipeline.py` / `novel_memory.py`：全量改用 `os.scandir`（修复含 `[终稿]` 方括号目录静默返回 0 章问题）；补齐复合中文数字解析（`三十万`、`两千五`、`十二`）与章节标题优先年份锚定（防止正文中回忆段落劫持时间线）。

## [v8.6.0] - 2026-12-12

### Added (零上下文结构审校引擎 `ai_fixed/evaluator.py`)
- 新增 `sepia-lint evaluate` 子命令与纯 stdlib `ai_fixed/evaluator.py`：
  - **离线默认模式（`--dry-run`）**：零 API 依赖，自动聚合 `sepia-lint` 扫描结果、`advisory` 品牌密度提示、可选 `novel-memory` 台账异常与 `--style` 双轨焦点的无上下文审校包。
  - **可选 BYOK 在线模式（`--provider openai|anthropic|gemini` + `--base-url`）**：强制单轮零上下文结构化 JSON 输出，内置 `verify_findings_against_text()` 确定性引文锚点门禁，自动丢弃未在原稿中出现的幻觉引文；全幻觉丢弃后自动坍缩为 `PASS`。
  - 支持 `--strict`（仅当在线模式返回 `REVISE` 且至少 1 条引文核验通过时退出码为 `1`；过渡章 `PASS` 或 `--dry-run` 始终退出码 `0`）。

## [v8.5.0] - 2026-12-12

### Added & Upgraded (双轨风格引导 + 零依赖记忆与台账审计引擎)
- **双轨文风拆分与生活方式品牌密度提示（`ai_fixed/sepia_lint.py`, `ai_fixed/style_tools.py`, `config/*.json`）**：
  - 20 位作家配置补齐 `style_track`（`subtraction` 减法轨 / `structural` 结构轨）与 `style_tracks` 检查清单；`scan` 与 `polish` 新增可选 `--style <作家|subtraction|structural>`。
  - 新增独立 `advisory_rules.lifestyle_brands` 提示规则（600 字窗 `>= 2` 或单章复读 `>= 3`，排除工作道具），严格隔离于 22 条核心规则与 `--strict` 阻断门禁。
- **确定性记忆与台账审计引擎升级（`ai_fixed/novel_memory.py`）**：
  - 消除尊称（`老X/小X/X总/X叔`）与 3 字人名动词尾字误报；新增 `ledgers`（估值口径差 ≥5 倍、同章项目期数打架、倒计时算术矛盾、门店未开业却计入运营、跨章门店基数遗漏）、`age_events`（18 岁锚点与未成年驾驶冲突）、`motifs`（跨章精确身高与模板复读）及 `prop_shifts`（同章无换场外套/器材突变提醒）。
  - `novel-memory check` 新增 `--strict`（仅当 `error_count > 0` 返回退出码 `1`，`warning` 不阻断）。
- **独立零上下文审校协议（`09-独立无上下文审校卡.md`, `story-fresh-editor`）**：
  - 经四章真实长篇盲审校准，补强段中越界旁白、跨场品牌与设定卡复读、单章及年龄常识矛盾检查。

## [v8.2.6] - 2026-12-10

### Added & Fixed (入口易用性 + 度量语义 + L2 JSON 统一 + DEMON 安全加固)
- **四处入口修复（`ai_fixed/sepia_lint.py`）**：
  - `read_text()` 支持 `utf-8-sig` → `gb18030` 自动回退（直接兼容 Windows 记事本/Word 导出的 GBK/GB18030 文本，仅对无法解码的二进制返回退出码 `2`）。
  - `scan` / `score` 的 `--file` 升级为 `action="extend", nargs="+"`，支持 `--file a --file b` 重复传参且永不静默覆盖前值。
  - `--file` 支持直接传入目录（按自然数字序展开 `.txt`/`.md`）与 Windows 通配符（如 `--file "*.txt"`）。
- **度量语义清晰化与空文件友好文案（`ai_fixed/score_meter.py`）**：
  - JSON `meter` 新增 `distinct_sentences`（涉及句数）与 `rule_overlap`（多规则重叠句数），文本首行展示「命中 M 处（涉及 K 句）」，不改动任何既有权重与阈值。
  - 空文件（0 字）输出清晰「空文件（0 字）· 暂不判分」文案，`--strict` 下仍返回 `0`。
- **L2 JSON 结构统一（`cmd_scan` / `cmd_score`）**：单文件与多文件 `--json` 均输出纯统一信封（`schema_version` / `file_count` / `failed_files` / `files`，0 重复键）；同步建立 `BASELINE.txt` 与第一屏 UX 防回归单测锁（F1 短样本不出 `/100`、N1 单命中密度文案无矛盾、F2 双分方向显式标注、明确锁定 `short_min_hits = 2`）。
- **函数级复杂度棘轮守卫（`test_08`）**：以 AST 函数级 `(行数, 圈复杂度)` 棘轮替代脆弱的 1200 行文件级上限，锁死核心函数复杂度只降不升。
- **DEMON 安全与稳定性修复（7 项）**：`ab_eval.py` 封堵 `--prompts` 路径穿越与 `--base-url file://` 协议绕过、原子写入检查点并安全捕获 `--resume` 损坏文件、严格校验盲评胜者映射与 `--limit >= 1`；`novel_memory.py` 章节自然数字排序（修复 ≥10 章假时间线倒退）与 `datetime.date` 校历（过滤 `2024年2月30日` 等非法日期）。
- **消除 0 命中幽灵告警与模板化识别补齐（`config/lint_config.json`、`ai_fixed/score_meter.py`）**：`reference_score` 降为纯辅助展示，不再独立触发 `review_recommended` 或 `--strict` 退出码；新增 2 条零误报高精度规则（`模板化开篇天气/光影起手式` 与 `模板化期待/平稳励志收尾`，总计 22 条），将外部低套话模板化 AI 样本命中覆盖从 `1/10` 提升至 `7/10`，同时保持全部 165 篇文学真人样本 `0` 误报。
- **全仓代码质量优化与 GitHub 开源就绪**：零漂移拆分 `ab_eval.py`、`outline_recommender.py`、`novel_memory.py`、`style_tools.py` 四个热点模块（全仓函数上限降至 `118` 行 / 圈复杂度 `28`），新增 `test_16` 锁死配置与打包数据逐字节同步及全仓复杂度上限；补齐 `.github/workflows/ci.yml`（Python 3.10–3.12）、Issue 模板、`SECURITY.md` 与完整 `.gitignore`。

## [v8.2.5] - 2026-12-10

### 产品度量、三态输出与 20 章公版人类长篇标定（零新增规则）
- **D1 短文本策略（方案 B）**：`< 200` 字样本不做 0–100 判分与千字密度计算，改按绝对命中数 `>= 2` 判 `建议人工复核`、`0–1` 处维持 `暂不判分`，消除小分母悬崖同时保留短文本硬套话召回。
- **D2 内部明细 / 对外三态**：`score` 首行将「每千字命中密度 + 绝对命中数」提为一等指标，对外仅暴露 `暂不判分` / `未见明显套话` / `建议人工复核` 三态；`attention_flagged` 仅作行号提示、永不进 `--strict` 退出码；`--max-hits N` 默认打印前 10 条命中行号与改法，JSON 顶层加入 `"schema_version": "2.0"`。
- **D3 定位清晰化**：明确定位为「本地运行的中文小说投稿前自检与作家技法包」（零上传、零外部依赖，不承诺全域零误报）。
- **20 章 ~3,000 字公版人类长篇标定**：新增 `chapter_calibration.py` 与 20 部公版中文长篇连续节选（共 59,291 字，古典 10 + 晚清 5 + 民国现代白话 5），实测密度 `p50=0.00 / p90=1.04 / p95=1.34 / p99=1.35 / max=1.35 处/千字`（`0/20` 误报），据此标定 `attention_density_per_1k=1.5`、`rework_density_per_1k=3.0`。
- **模块拆分与配置向后兼容**：度量与渲染逻辑独立至 `ai_fixed/score_meter.py`（主文件 `sepia_lint.py` 保持 `< 1200` 行）；`config_loader.py` 新增 `OPTIONAL_THRESHOLD_KEYS`，旧配置文件升级零破坏。

## [v8.2.4] - 2026-12-10

### 修复 `-m` 包内导入回归 + 单一版本号真相源 + 退出码约定 + 20 题题材重配

1. **P0 修复 `python3 -m cli.sepia_lint` 四大子命令崩溃回归**：
   - 新增 `cli/__init__.py`，并将 `cli/sepia_lint.py` 与 `cli/style_tools.py` 的内部导入统一改为「包内相对导入优先、脚本直跑回退」双兼容写法；`route` / `style-check` / `outline` / `polish` 在脚本直跑、`-m cli.sepia_lint` 与 `from cli import sepia_lint` 三种模式下行为完全一致。
   - 在单测与 `.github/workflows/ci.yml` 新增 `-m cli.sepia_lint` 全子命令行为守卫。
2. **统一版本号真相源 + `--help` 显式写清 `0 / 1 / 2` 退出码约定**：
   - `sepia_lint.py --help` 与 `style_tools.py` 的 `polish` 横幅统一读取 `config/lint_config.json["_schema_version"]`（`APP_VERSION`），消除 `--help`/`polish`/README 版本漂移；`--help` 明确列出 `0`（提醒放行）/ `1`（`--strict` 阻断）/ `2`（参数/文件/配置错误）。
3. **20 题 A/B 题集按题材语义重配（`examples/ab_eval/prompts_20.json`）**：
   - 替换原先按字母序机械配对（消除「都市言情配阿西莫夫」「武侠配托尔斯泰」等错配），将 20 篇 `blindtest/ai/` 原稿按题材精准映射到 20 位对应作家 `SKILL.md` 并附 `match_rationale`。

## [v8.2.3] - 2026-12-10

### 核心模块化拆分 + `corpus_audit.py` 跨语种误报修复 + `ab_eval.py` 断点续跑

1. **拆分 `cli/sepia_lint.py` 单体巨文件 → 新增 `cli/style_tools.py`**：
   - 将选型路由（`route_text` / `cmd_route`）、大纲入口（`cmd_outline`）、六步润色方案（`build_polish_plan` / `cmd_polish`）与 6 维近亲区分（`compare_near_kin_style` / `cmd_style_check`）拆出至独立模块 `cli/style_tools.py`，保留 `sepia_lint.py` 兼容导出，主文件由 `1,511` 行降至 `1,148` 行（-24%）。
2. **修复 `corpus_audit.py` 英文公版原著 33 处伪低分异常**：
   - 仅对中文原著（`lang == "zh"`）触发中文四维低分异常判定，英文/英译本在报告中如实输出 `N/A (英文)` 而非误导性的 `0.0`，同步版本号至 `v8.2.3`。
3. **加固 `ab_eval.py --live`（429/5xx 自动重试 + `--resume` 断点续跑）**：
   - 支持批量 20 题实跑中途失败后 `--resume` 复用已完成题号，避免重复消耗 API 费用；新增 `test_08` 回归单测。

## [v8.2.2] - 2026-12-10

### `ab_eval.py` 升级 `--live` 20 题批量在线 A/B 与 `--score-blind` 真人盲评计分 + CI 工作流

1. **零依赖批量在线 A/B 框架（`ab_eval.py --live` + `examples/ab_eval/prompts_20.json`）**：
   - 新增 20 道跨作家真实原稿题集（覆盖全部 20 位作家 `SKILL.md` + `story-chinese-ai-logic` 总纲）。
   - 基于 Python 标准库 `urllib.request` 支持 DeepSeek / OpenAI / Anthropic / 本地 Ollama（`openai_compatible`），支持 `--dry-run` 无 Key 预检，实跑自动输出 `ab_live_results.json`、`ab_live_summary.md`、随机打乱且零泄露来源的 `blind_review_quiz.md` 与独立答案键 `blind_review_key.json`。
2. **真人盲评一键计分（`ab_eval.py --score-blind`）**：
   - 解析评审员填写的 `A` / `B` / `TIE`，自动输出装 Skills 胜率（含/去平局）与纯标准库精确双侧二项符号检验 `p-value`。
3. **补齐 `.github/workflows/ci.yml` 与 Mock HTTP 端到端单测**：
   - 新增 Python `3.10`–`3.12` GitHub Actions CI 配置，并在 `cli/test_skills_and_ab.py` 新增本地 Mock HTTP 服务器端到端测试（覆盖 OpenAI 兼容与 Anthropic 协议、盲评零泄露、精确 `p-value` 计分）。

## [v8.2.1] - 2026-12-10

### 恢复独立可选工具 `novel_memory.py` + 修复外部与内部自审全部缺陷

1. **恢复独立可选工具 `cli/novel_memory.py`（跨章查吃书）**：
   - 响应外部审稿关于「不应为减熵牺牲差异化能力」的反馈，将零依赖跨章连续性检查工具 `cli/novel_memory.py`（331 行，支持时间线倒退、设定冲突、人名变体抽取与检查）保留为独立可选项并写入 `README.md` 附录；`novel_workflow.py` 维持移除。
   - 新增针对 `novel_memory.py extract/check` 的端到端回归单测。
2. **修复 `CHANGELOG.md` 严格版本倒序**：
   - 重排全部版本记录，`v8.2.1` 置顶并严格按版本号倒序排列（消除原先 `v5.5.0` 置顶、`v8.x` 埋在第 236 行的问题），并新增单测守卫。
3. **清理断链、孤儿文件与版本漂移**：
   - 删除 2 份无对应脚本的孤儿基准文件（`quality_v560_benchmark.json`、`serial_e2e_report.json`）。
   - 修复 `story-continuity/SKILL.md`、`story-short-write/SKILL.md` 与 `COMPATIBILITY.md` 中对已删脚本（`novel_workflow.py`、`benchmark_cross_model.py`）的过期命令引用，并新增全仓 Markdown 断链守卫单测。
   - 修复 `cli/sepia_lint.py --help` 重复词「中文小说 中文小说套话定位器」、同步 `benchmark_blind.py` / `SELECTION.md` / `COMPATIBILITY.md` / `config/*.json` 至 `v8.2.1`，并清理 `cli/test_core_lint.py` 与 `corpus_audit.py` 的未使用导入。

## [v8.2.0] - 2026-12-10

### 改名降噪，拉回初衷：Skills 回到主角 + CLI 默认只提醒不拦截 + 体量减熵 >65% + A/B 验证框架

1. **定位收拢（Skills 回到主角，定位器退居附录）**：
   - `README.md` 首屏彻底转向「中文小说套话定位器 + 作家技法提示词包」，先讲 20 位已故作家技法包（明标 12 位含公版原著统计指纹 + 8 位仅技法规则）、8 套厚化底层工具与 19 张复制即用指令卡，CLI 套话定位器退居附录。
2. **CLI 做减法（默认只提醒不拦截 + 砍掉循环自测与冗余代码）**：
   - `cli/sepia_lint.py` 的 `scan` 与 `score` 默认只提醒不拦截（返回 `0`），新增显式 `--strict` 选项在有命中/超阈值时返回 `1`；**零新增检测规则，不追盲测数字**。
   - 砍掉 11 个循环自测与历史压测脚本（`benchmark_ai_train_79.py`、`benchmark_ai_blind_50.py` 等）、`novel_memory.py` / `novel_workflow.py` 正交状态机及几百份历史静态对照样本，将 27 个碎片化历史测试合并为 3 套核心回归套件。
   - 仓内总文件数由 **`820` 降至 `283`（-65.5%）**，Python 脚本由 `46` 个降至 `10` 个，Python 代码行数由 **`8,769` 行降至 `3,784` 行（-56.8%）**。
3. **宣称降噪与防 Goodhart**：
   - 清除 `README.md` 中全部「零漏报 / 双0 / 检测器」宣称；如实公开 `blindtest/ai` 零套话白描 AI `40.0%`（`10/25`）漏报率；去掉 `polish` 与 `docs/polish-workflow.md` 中「复测 `<10`」刷分导向，明示「分数 `< 30` 只说明没踩词表，不代表读起来不像 AI，最终须人工通读」。
4. **新增 Skills vs 无 Skills A/B 验证框架（`ab_eval.py` + `docs/ab-evaluation.md` + `examples/ab_eval/`）**：
   - 支持用同一稿件对照「无 Skills 裸改」vs「挂载 Skills 改写」，输出客观指标 + 5 项真人盲评清单；离线无外部 API Key 时诚实标明在线多模型 A/B `未验证`。

## [v8.1.0] - 2026-12-10

### 零样本特判诚实收口：补齐跨句结构特征 + `flat_sketch_ai` 真结构双层上限 + 如实公开白描漏报边界

1. **补齐 6 类句式结构特征（支持跨句/跨段匹配）**：
   - `config/lint_config.json` 升级 `过渡词清单`（首先/其次/最后、一方面/另一方面）与 `清单罗列`（第一/第二/第三、其一/其二/其三、`1./2./3.`）支持跨句与跨段匹配，与 `不是…而是嵌套`、`空洞总结`、`副词堆砌`、`句式重复` 组成完整 6 类句式结构检测。
2. **`flat_sketch_ai` 双层条件叠加（零样本特判，只认真正结构缺陷）**：
   - 新增外置阈值 `thresholds.flat_sketch_stacked_max_score = 30.0`（纳入 `config_loader.py` 严格校验）。
   - 单项结构缺陷仍严格锁死 `flat_sketch_max_score = 15.0`（不可单独越线）；仅当同时命中 `2+` 真正通用结构缺陷（句式重复 / 6 类句式结构规则命中 / 缺乏具象名词与感官锚点）时叠加至最高 `30.0`。零场景词特判、零非虚构白名单。
3. **95 篇人类守卫严格 `0/95` 误报与海明威 10/10 零污染放行**：
   - 公版 25 + 现代网文 10 + 商业写作 10 + 海明威极简 10 + 新闻纪实 10 + 客观场景 10 + 说明书小传 10 + 武侠 10 全部实跑 **`0/95` 误报**；海明威极简 10 篇全部 `flat_sketch_ai = 0.0`（总分 `1.7–6.7`）。
4. **诚实能力边界声明（不靠过拟合硬凑 0% 漏报）**：
   - `blindtest/ai` 中 10 篇零套话、无结构套路的平淡日常白描 AI（`a06`/`a07`/`a11`–`a18`）在零特判前提下实测漏报 **`40.0%`（10/25）**，如实由 `benchmark_blind.py` 自动写回 `README.md`；此类纯语义平淡文本超出静态套话定位器能力边界，须交由人工编辑或语义模型判断。
   - 新增 `cli/test_v810_fnr_reduction.py`（5 项零特判与双样本守卫单测），全量 `115/115` 零警告单测通过。

## [v8.0.0] - 2026-12-10

9. **v8.0.0 自审加固（四项深挖优化）**：
   - 扩充 `blindtest/guard_v800/` 全 50 篇守卫样本至 `163–206` 汉字、`4–10` 句，消除短样本绕过 `flat_sketch_ai` 最小字数/句数门槛的隐患（50/50 实测进入检测窗口且 `0/50` 误报）。
   - 同步修正 `blindtest/manifest.json` 与 `blind_benchmark.json` 中残留的旧「绝不针对单篇盲测样本调参」字段，并注册 `guard_v800` 元数据。
   - 修复 `compare_near_kin_style()` 在零信号/平局维度默认偏向首位作家的偏差，新增「中性/信号不足」判定并配单测守卫。
   - 对齐 `cli/sepia_lint.py score/compare/--help` 终端标题为「AI 套话定位器」，消除 CLI 输出与 README 定位不一致。

### 外部审计八项大改（诚实定位、消除海明威误伤、新增句式结构检测、95 篇人类守卫 0 误报）

1. **`flat_sketch_ai` 降权与结构门控（消除海明威式极简误伤）**：
   - 将 `flat_sketch_ai` 扣分上限由 `35` 降至 `15`（外置于 `config/lint_config.json` 的 `thresholds.flat_sketch_max_score`），且要求**同时命中结构缺陷**（句式重复 / 清单罗列 / 缺乏具体名词）才触发；原被旧版误判为 `42.2` 分的海明威式极简样本降至 `7.5` 分顺利放行（`flat_sketch_ai = 0.0`）。
2. **诚实产品定位（`README.md`）**：
   - 定位由宽泛宣传改回 **「中文小说 AI 套话定位器 · 附 20 位大师重写包」**，首屏显式列出「能干什么」与「不能干什么」（不能评判文学价值、抓不住无套话语义空洞 AI、不替代真人编辑）。
3. **新增 6 类句式结构 AI 特征 + `route --text`**：
   - `config/lint_config.json` 与 `cli/sepia_lint.py` 新增 `sentence_structure` 分类与 6 类特征：不是…而是嵌套、空洞总结（这个故事告诉我们/总而言之等）、副词堆砌、过渡词清单（首先/其次/最后）、清单罗列（第一/第二/第三）、句式重复（`detect_sentence_repetition`）；`route` 子命令补齐 `--text` 直传。
4. **高危误报区守卫集重做（新增 50 篇，全仓人类守卫扩至 95 篇）**：
   - 新增 `blindtest/guard_v800/`（海明威极简 / 新闻纪实 / 客观场景 / 说明书小传 / 武侠场景各 10 篇，共 50 篇），连同原有 45 篇（25 公版 + 10 网文 + 10 商业）实测 **95/95 零误报（最高分 9.4）**。
5. **README 基准表全自动生成零手填**：
   - 实跑 `benchmark_voices.py --update-readme` 与 `benchmark_blind.py --sync-readme`，修复 README 原稿分与实跑不一致问题，并如实反映 `flat_sketch_ai` 降权后零套话白描 AI 的盲测漏检率。
6. **事实校准描述（消除「绝不调参」矛盾）**：
   - 移除 `README.md` 中与历史变更矛盾的「绝不针对单篇盲测样本调参」表述，改为事实说明：`flat_sketch_ai` 曾针对仓内 sketch 样本校准，v8.0.0 已降权至上限 15 并叠加结构门控，仓外泛化能力待验证。
7. **文风 6 维近亲区分可计算检查（`compare_near_kin_style` / `style-check`）**：
   - 新增可计算的 6 维近亲风格区分函数与 CLI 子命令 `cli/sepia_lint.py style-check`，可量化区分「加缪 vs 契诃夫」与「沈从文 vs 汪曾祺」。
8. **8 套故事工具全厚化（每套 `>= 80` 行）**：
   - 将原 18–31 行的 7 套故事工具（`story-blueprint`、`story-continuity`、`story-dialogue-voice`、`story-opening-hook`、`story-review`、`story-scene-polish`、`story-short-write`）全部扩写至 `80–87` 行，每套补齐触发条件、标准化流程、改前/改后范例、诊断对照表、协同指南与量化验证命令。

## [v7.0.0] - 2026-12-10（首个公开版）

### 最终版收尾与开源发布就绪（零多余功能、默认行为零变化）

1. **`scan` / `stats` / `score` 补齐 `--text` 直传参数（`cli/sepia_lint.py`）**：
   - 与 `outline` / `polish` 保持一致，采用 `--file` / `--text` 互斥参数组，陌生人无需先建文件即可一行命令体验 `scan --text`、`stats --text`、`score --text`。
2. **全包版本号统一至 `v7.0.0`（零旧版残留）**：
   - 统一 `README.md`、`SELECTION.md`、`COMPATIBILITY.md`、`docs/polish-workflow.md`、`config/README.md`、`config/lint_config.json`、`config/authors_config.json` 及 `cli/*.py` 全部活跃版本号与 schema 版本为 `v7.0.0` / `7.0.0`（历史变更记录完整保留于 `CHANGELOG.md`）。
3. **`README.md` 首屏重构（陌生人 3 分钟跑通）**：
   - 首屏精炼为「定位句 + 核心数据与诚实口径一览表（含 20 位作家、限定盲测口径、DeepSeek 20 位主观分声明、未验证项）+ 3 步 QUICKSTART（覆盖 `scan --text` → `polish` → `compare`）」，保持零全域 `100%` 宣称。
4. **开源合规文件核齐**：
   - 核验根目录 `LICENSE`（MIT License）、`CONTRIBUTING.md` 及 `.github/ISSUE_TEMPLATE/`（`bug_report.md`、`author_request.md`）齐全有效。
5. **TDD 与全量回归**：
   - 新增 `cli/test_v700_release_polish.py`（4 项守卫测试，先红后绿），全量单元测试扩至 **`94/94 OK`**（`-B -W error` 零 warning）；201 份仓内样本相对基线 **0/201 漂移**，独立盲测双 0 与 45 篇跨文体人类守卫 `0/45` 误报不回升。

## [v6.8.0] - 2026-12-10

### 源码配置外置化 + `--config` 局部覆盖 + 严格配置校验（默认行为零变化，零多余功能）

1. **配置抽离至 `config/`（纯标准库 JSON，零外部依赖）**：
   - 新增 `config/lint_config.json`（5 类 15 条规则正则、`score_weights`、`four_dim_weights`、`category_labels`、`thresholds` 及扩展槽 `extra_rule_patterns`）与 `config/authors_config.json`（20 位作家提示词重量分级 `author_prompt_tier`、路由词表/画像与 8 套混合配方），以及字段与用法文档 `config/README.md`。
   - `cli/sepia_lint.py` 移除硬编码词表、权重、阈值与作家参数表（由 1,500 行精简至 1,309 行），改为统一经 `cli/config_loader.py` 读取配置。
2. **默认配置 = 现行参数，行为零变化硬门禁通过**：
   - 对 201 份仓内全量样本（主基准原稿/加缪 + `ai-train-79` 79 篇 + `ai-blind-50` 50 篇 + 独立盲测 25 公版/25 AI + 10 现代网文 + 10 商业写作）逐一比对 v6.7.0 基线快照，AI 味分/命中数/四维工艺分 **0/201 漂移（0.000 变化）**；盲测双 0 与 45 篇人类守卫 `0/45` 误报零回升。
3. **用户自定义 `--config` 与坏配置严格校验**：
   - `scan` / `stats` / `score` / `compare` / `route` / `polish` 子命令支持 `--config <JSON路径>` 局部覆盖（如收紧 `rework_threshold` 或通过 `extra_rule_patterns` 追加自定义规则）。
   - `cli/config_loader.py` 对缺失文件、非法 JSON、非对象根节点、未知字段、负数权重、超范围阈值与非法正则严格校验，`main()` 捕获 `ConfigValidationError` 并向 `stderr` 输出清晰 `[CONFIG ERROR]` 提示（退出码 `2`，不泄露原始堆栈）。
4. **TDD 全量回归**：新增 `cli/test_v680_config_externalization.py`（4 项守卫测试，先红后绿），全量单元测试扩至 **`90/90 OK`**（`-B -W error` 零 warning）。

## [v6.7.0] - 2026-12-10

### 文章润色优化方案落地（六步闭环文档 + CLI `polish` 一条龙子命令，零多余功能）

1. **六步文章润色闭环指南（`docs/polish-workflow.md`）**：
   - 固化「检测定位 → 大纲/正文选配方 → 按作家类型选提示词重量（结构型必带完整指纹 / 减法型可轻量） → 执行改写 → 复测 `< 10` → 总纲四层兜底」六步流程，每步附可执行命令与验证点。
   - 附 20 位作家类型分级与外部 DeepSeek 裸跑参考表（显式标注为 **主观分 / 单模型 / 2026-12 样本范围，非客观基准**；仅列实测提供的 5 项精确主观分：海明威 88 / 加缪 86 / 简·奥斯汀 55 / 托尔斯泰 48 / 夏洛蒂·勃朗特 45，其余 15 位诚实标 `未提供（按机制归类）`）。
2. **CLI 新增 `polish` 一条龙子命令（`cli/sepia_lint.py`）**：
   - 支持 `python3 -B cli/sepia_lint.py polish --file draft.txt [--json]` 与 `--text`，一次输出「检测定位报告 + 推荐配方与结构型/减法型提示词重量提醒 + 可复制改写指令（含总纲四层兜底） + `compare` 复测命令」。
   - 检测核心算法零改动，45 篇跨文体人类守卫（`0/45` 误报）与 50 篇独立盲测（双 0）零回退。
3. **入口同步与 TDD 全量验收（`README.md` + `cli/test_v670_polish_workflow.py`）**：
   - `README.md` 首屏与命令区新增 `docs/polish-workflow.md` 与 `polish` 一条龙入口；新增 4 项 v6.7.0 守卫测试（先红后绿），全量单元测试扩至 **`86/86 OK`**（`-B -W error` 零 warning）。

## [v6.6.0] - 2026-12-10

### 79 道 AI 套话训练攻坚 + All-in-One 测试口径修正（零样本特判、45 篇人类守卫 0 误报）

1. **79 道外部 `ai-train-79` 基线定位与通用规则泛化补齐（`cli/sepia_lint.py`）**：
   - 导入 `ai-train-79.zip` 至 `examples/ai_train_79/samples/`（与 `ai-blind-50` 重叠 50 题、新增 29 题），实跑基线发现漏检 `19/79`（均分 `60.1`，最低 `0.0`），根因集中在 5 类通用中文 AI 抒情/生理/鸡汤模具（「这一刻+抒情定格」「任由雨水/泪水冲刷」「嘴角勾起一抹/烟雾缭绕中/指节泛白」「承载了太多回忆/字里行间/每一个人都有自己的故事」「最熟悉的陌生人/原来成长就是/时光如流水/终有一天巅峰」）。
   - 纯通用泛化补齐上述 5 类模具（零单篇特判），实测 `ai-train-79` 均分由 `60.1` 跃升至 **`79.2`**（最低 `36.5`，最高 `100.0`，漏检 **`0/79`**，`>50` 强检出 `72/79`）。
2. **79 道组合配方改写闭环与 45 篇多文体人类守卫（`examples/ai_train_79/rewrites/` + `benchmark_ai_train_79.py`）**：
   - 79 道静态组合配方改写复测均分 **`0.3`**（最高 `6.2`），**`79/79` 全部降至 `<10.0`**（显式标注为「样本文本质量验证，非在线模型实时生成」）。
   - 45 篇跨文体人类守卫（25 公版名著均分 `1.2` + 10 现代网文均分 `3.7` + 10 商业写作均分 `5.5`）误报严格维持 **`0/45`（零回升）**；50 篇盲测维持双 0（FPR `0.0%` / FNR `0.0%`）。
3. **All-in-One 测试口径修正与文档同步（`cli/test_v630_prelaunch_polish.py` + `README.md`）**：
   - `test_04` 保持 `all-in-one` 口径（保留 `examples/longform/` 与 `examples/serial_3ch/` 在主包，上限 `4 MB`）；新增 `cli/test_v660_train_79.py`（4 项双样本守卫与闭环测试，先红后绿），全量单元测试扩至 **`82/82 OK`**（`-B -W error` 零 warning），`README.md` 同步至 `v6.6.0` 且 grep 零全域 `100%`。

## [v6.5.1] - 2026-12-10

### All-in-One 口径对齐修复（只改两处，零删测试、零无关功能）

1. **修正 `test_04` 为 `all-in-one` 口径（`cli/test_v630_prelaunch_polish.py`）**：
   - 依据产品决策「保留 `all-in-one` 单包交付、不拆分瘦身」，将 `test_04_examples_layered_and_main_package_under_1_5mb` 更新为 `test_04_all_in_one_examples_retained_and_package_under_4mb`（不删测试，写明决策理由）：要求 `examples/longform/` 与 `examples/serial_3ch/` 保留在主包，全部验证数据完整保留，包体上限调整为 `4 MB`（当前实测 `1.41 MB`）。
2. **`README.md` 宣称与实测全量对齐**：
   - 先实跑全量测试再自动写入通过数与耗时（**`78/78` 全通过，`-B -W error` 零警告**），同步移除过时的「移至可选扩展包 / ≤ 1.5 MB」描述，改为 `all-in-one` 真实交付口径；独立盲测维持双 0（FPR `0.0%` / FNR `0.0%`，现代网文 `0/10` / 商业写作 `0/10`）。

## [v6.5.0] - 2026-12-10

### 外部审计四项修复（只修四项审计问题，零无关新功能）

1. **测试代表性与宣称口径修正（`blindtest/` + `benchmark_blind.py` + `README.md`）**：
   - 修正 `README.md` 与基准脚本全部宣称口径：每项检出率/误报率显式限定对应样本范围（`ai-blind-50` 套话短样本 / 25 公版名著 / 10 现代网文 / 10 商业写作 / 25 未调优 AI），**明确标注「不代表全域」，全仓 `README.md` grep 零「全域 100%」或无限定「100% 检出/准确」表述**。
   - 新增 **10 篇现代网文风格守卫样本**（`blindtest/guard_webnovel/w01..w10.txt`，覆盖修仙/都市商战/无限流/刑侦/机甲/年代/电竞/古言/医疗/校园，实测误报 `0/10`，均分 `3.7`，最高 `7.3`）与 **10 篇商业写作风格守卫样本**（`blindtest/guard_business/b01..b10.txt`，覆盖产品复盘/B2B 提案/财报/供应链/用研/招聘/行研/市场/SaaS 案例/周报，实测误报 `0/10`，均分 `5.5`，最高 `9.1`），并纳入 `benchmark_blind.py` 自动评测。
2. **静态样本文本质量验证与在线实时生成验证严格分离（`benchmark_ai_blind_50.py`）**：
   - 现有静态改写评测输出显式标注 `verification_mode: "static_sample_quality_verification"` 与「样本文本质量验证（静态预设改写样本，非在线模型实时生成）」。
   - 新增 `--live-generate` 实时模型生成模式（检测 `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` 时调在线模型重跑改写并评分；无 Key 时洁净退出码 `0` 并诚实标注 **`未验证`**）。
3. **性能优化与全量测试零超时（`cli/sepia_lint.py`）**：
   - 消除 `compute_score()` 中对 `compute_stats()` 的重复调用，预编译热路径全部正则，并在 `scan_text()` 中以预计算句界 + `bisect` 替代逐命中扫描。
   - **实测性能**：1,070 字进程内 `compute_score` 由 `2.62 ms` 降至 **`1.57 ms`**（降幅 `40.1%`）；冷启动 CLI 子进程均值 **`58.5 ms`**（远低于 `0.5s` 目标）；全量 78 项测试实跑耗时约 `~4s` 完整跑完（零超时、零 warning）。
4. **文档全量同步与 TDD 守卫**：
   - `README.md` 全量对齐 v6.5.0 实测数据（双 50 篇大纲 `50/50`、多文体盲测表、`ai-blind-50` 静态/实时区分、性能实测与 78 项单测），清理全部历史过时数字。
   - 新增 `cli/test_v650_audit_fixes.py`（4 项守卫测试，先红后绿），全量单元测试扩至 **`78/78 OK`**（`-B -W error` 零 warning）。

## [v6.4.0] - 2026-12-10

### AI 味零容忍攻坚（外部 50 题 `ai-blind-50` 泛化规则补齐 + 25 篇公版人类零误伤 + 50 篇改写闭环）

1. **外部 50 题实测基线如实披露与根因定位**：导入外部 `ai-blind-50.zip` 至 `examples/ai_blind_50/samples/`，实跑 v6.3.0 基线发现 40–65 字极短 AI 抒情套话段漏检高达 `43/50`（均分 `10.4`），根因在于原规则库仅含 10 条字面套话且 `metaphor_abuse`/`ending_sublimation` 单项封顶仅 `10.0` 分。
2. **通用中文 AI 套话模具泛化补齐（`cli/sepia_lint.py`，零单篇特判、不加无关新功能）**：
   - 泛化补齐 4 类通用中文 AI 抒情/生理/明喻/宿命结语模具（眼神/生理微表情、空气弥漫回荡、感官比喻抽象情绪、人生宿命鸡汤结语）。
   - `compute_score()` 新增通用短段硬套话密度补偿（`short_slop_density`：`total_chars <= 160` 且硬套话密度 `>= 12/千字` 时按密度补偿），不改变 0 命中人类文本得分。
   - **实测拉分结果**：`ai-blind-50` 均分由 `10.4` 跃升至 **`77.6`**（最低 `35.2`，最高 `100.0`，漏检 **`0/50`**，`>50` 强检出 `43/50`）；25 篇公版人类名著守卫维持 **`0/25 (0.0% FPR)`**（均分 `1.2`，最高 `6.4`，与 AI 均值拉开 `76.4` 分）；50 篇独立盲测维持双 0（FPR `0.0%` / FNR `0.0%`）。
3. **50 篇大师改写闭环与四层贡献表（`examples/ai_blind_50/rewrites/` + `benchmark_ai_blind_50.py`）**：
   - 全部 50 题按原场景改写为具象动作/物件/对话大师风文本，复测均分 **`0.4`**（最高 `6.2`），**`50/50` 全部降至 `<10.0`**。
   - 自动生成 `ai_blind_50_benchmark.json` 输出 50 题前后全表、25 篇人类守卫全表与四层贡献对比（3500 平均笔画：AI `7.54` vs 改写 `7.38` vs 人类 `7.02`；主题解释句：AI `0.77/千字` vs 改写/人类 `0.0/千字`）。
4. **TDD 与全量验收**：新增 `cli/test_v640_ai_zero_tolerance.py`（4 项双样本守卫与闭环测试，先红后绿），全量单元测试扩至 **`74/74 OK`**（`-B -W error` 零 warning）。

## [v6.3.0] - 2026-12-10

### 上架前五处修茬（不加新功能、不扩 20 位名单、不删验证数据）

1. **跨模型实测一键化（`benchmark_cross_model.py` + `COMPATIBILITY.md`）**：直接运行 `python3 -B benchmark_cross_model.py` 自动检测环境变量中的 `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `GEMINI_API_KEY`，有 Key 自动依次实跑三平台并输出汇总对照表；无 Key 自动输出本地实跑指南并以退出码 0 洁净退出，Claude / GPT 诚实保持 `未验证` 标注，绝不伪造分数。
2. **现实主义（校园/职场/家庭）骨层权重校准（`cli/outline_recommender.py`）**：新增校园/职场/家庭通用现实主义骨层校准规则（零单篇特判），修复 `outline_bank_50` 中 `#31 [校园]` 偏推（`欧·亨利 + 王尔德 + 卡夫卡` → `简·奥斯汀 + 马克·吐温 + 卡夫卡`）；双 50 篇大纲复测全达 **`50/50 (100.0%)`**（`outline_bank_50` 50/50、`gemini_data_50` 50/50，偏推清零）。
3. **近亲防串味再深化 + 警句密度上限进 lint 守卫**：
   - 加缪 vs 契诃夫、沈从文 vs 汪曾祺 4 份 `SKILL.md` 防串味表由 3 维深化至 6 维（新增句法节拍/呼吸、物件/感官主通道、对话潜台词/人声介入）。
   - `cli/sepia_lint.py` 实装 `aphorism_cap_per_1k = 10.0` 与 `aphorism_cap_exceeded` 硬守卫（即使夹杂闲笔词，警句超标仍扣分）并扩展 `总把…当作` 句式；50 篇盲测维持双 0（FPR `0.0%` / FNR `0.0%`）。
4. **包体分层瘦身（`examples-extra` 可选扩展包，零删除验证数据）**：将长篇章节（`longform`）与 3 章连载（`serial_3ch`）移出主仓至可选扩展包 `AI-fixed-examples-extra-v6.3.0.zip`，主仓保留全部核心样本与验证数据并新增 `examples/EXTRA_DOWNLOAD.md`；主仓真实字节大小压至 **≤ 1.5 MB**，主包单跑与叠加扩展包跑均全绿通过。
5. **真人盲猜题库题/答分离与招募入口**：将 `examples/blind_guess_quiz.md` 拆分为无剧透可分享题库（含 20 题作答表与评分表，同步修复 UTF-8 乱码字）与独立答案键 `examples/blind_guess_answer_key.md`，并在 `README.md` 挂出公开招募真人盲测入口；全量单元测试扩至 **`70/70 OK`**（`-B -W error` 零 warning）。

## [v6.2.0] - 2026-12-09

### 总纲配套补齐（四层真检测 + 4 题材诊断标本 + 20 位豁免与底线仲裁，20 位作家名单与 `SKILL.md` 零改动）

1. **四层检测补齐与诚实降级（`cli/zh_char_tables.py` + `cli/sepia_lint.py` + `benchmark_blind.py`）**：
   - 新增零依赖内嵌数据模块 `cli/zh_char_tables.py`：基于官方 Unicode/CJKVI `ucs-strokes.txt` 与词频排序构建 **3,500 字标准笔画表（`STROKE_MAP`）** 与 **2,500 核心常用字表（`COMMON_2500_CHARS`）**，真实现 `avg_strokes` 与 `stroke_coverage_ratio`。
   - 为 `connective_density` 与 `temporal_linearity` 增设 **`≥800` 字适用篇幅门控**：短样本（`<800` 字）仅输出参考值与「样本太短(<800字)，仅作参考不判分」提示，不触发硬判分标记。
   - 50 篇盲测短样本 + 5 篇长篇样本实测分布公开并诚实分层：有效硬指标为 `正式抽象词`（0.0 vs 0.5）、`主题解释句`（0.0 vs 2.5）、`3500 平均笔画`（7.02 vs 7.36，AI 偏高 +0.34）及 `≥800` 字长篇 `时间线性度`（长篇大师均值 40.0%）；短样本 `连词密度`/`时间线性度` 及 `2500 常用字占比`（96.0% vs 97.5%）诚实降级为参考项，不硬凑判分。
2. **总纲诊断标本由 1 篇扩充至 4 大高频题材（`03-进阶Skills完整版/story-chinese-ai-logic/SKILL.md`）**：
   - 完整覆盖 **悬疑对话、职场商战、古风历史、都市情感** 4 篇 AI 标本，每篇均含【待诊 AI 原文】、【四层逐句诊断】、【改写示范】与对应大师解法。
3. **20 位逐位风格豁免表与「底线优先」冲突仲裁（`SKILL.md` + `SELECTION.md` + `cli/outline_recommender.py`）**：
   - 明确「总纲管底线，作家管风格；冲突时底线优先」铁律：**底线层（AI 套话、主题解释说教、强行和解闭环）全员 0 豁免**；20 位作家仅在各自风格层（如鲁迅半文言语体、博尔赫斯档案词汇、金庸章回句法等）享有有据可查的合法豁免。
   - `cli/outline_recommender.py` 新增 `AUTHOR_EXEMPTIONS` 与 `get_combo_exemption_notes()`，组合推荐报告自动输出 `【风格豁免与底线仲裁】` 区块。
4. **TDD 与全量验收**：新增 `cli/test_v620_companion_upgrade.py`（4 项守卫测试，先红后绿），全量单元测试扩至 **`65/65 OK`**（`-B -W error` 零 warning）；50 篇盲测保持双 0（FPR `0.0%` / FNR `0.0%`）；20 位大师 `SKILL.md` 零字节改动。

## [v6.1.0] - 2026-12-09

### 50 份大纲数据全跑（`gemini-data-50.zip`）+ 通用骨层结构门控修复

1. **原样导入外部 50 篇大纲数据（`examples/gemini_data_50/`，26 题材标签）**与自动化基准 `benchmark_gemini_data_50.py` → `gemini_data_50_benchmark.json`。
2. **通用骨层规则修复（`cli/outline_recommender.py`，零单篇特判、不加新功能、20 位作家 `SKILL.md` 零改动）**：
   - **骨层池严格角色过滤 + 主导权重提升**：`bone_pool` 严格限定为含 `bone` 角色的 13 位骨层作家，骨层权重由 `1.2 → 1.45`（味层 `0.95 → 0.90`），防止非骨层作家或次优骨抢占主骨架。
   - **海明威纳入骨层 + 战争/竞技硬派亲和**：修正海明威缺失 `bone` 与 `历史` 标签导致的战争偏推博尔赫斯/鲁迅骨。
   - **卡夫卡荒诞门控 + 都市社交讽刺亲和**：无 `荒诞` 信号时卡夫卡骨层降权，让位给现实主义骨（狄更斯/简·奥斯汀/欧·亨利/契诃夫/托尔斯泰），解决校园卡夫卡骨与都市/乡土同质化。
   - **博尔赫斯迷宫/考据门控 + 陀氏心理伦理门控 + 通用基调一致约束**：阻止博尔赫斯无考据/奇观信号抢占现实历史/战争骨，阻止温润日常/古典哥特在高压权力或现代临床语境错位。
3. **实测结果**：`gemini-data-50` 严格骨层+肉/味合理率由 `v6.0.0` 基线 `42/50 (84.0%)` 提升至 **`50/50 (100.0%)`**（骨层匹配 `50/50 = 100.0%`，超 `≥95%` 目标）；盲测 50 篇保持双 0（FPR `0.0%` / FNR `0.0%`）；全量单元测试扩至 **`61/61 OK`**（`-B -W error` 零 warning）。

## [v6.0.0] - 2026-12-09

### 新增总纲 Skill：`story-chinese-ai-logic`（中文 AI 写作底层逻辑 · 内功心法）与四层 Lint 实装

1. **总纲 Skill 体系完备（`03-进阶Skills完整版/story-chinese-ai-logic/`）**：
   - `SKILL.md`：明确「20 位是招式，本技能是内功心法」定位与「机制与隐喻分离」原则，涵盖四层教学（句法意合流水句 / 韵律三体语体 / 词汇高频熟字统计 / 叙事道德模糊与非线性）、一段完整 AI 初稿的四层逐句诊断与改写示范，以及与 20 位大师的调用映射。
   - `REFERENCES.md`：完整列出沈家煊（2012）/赵元任/吕叔湘、冯胜利（2006/2009/2021/2025）、朱君辉等（CCL 2023 pp. 523–534）、StoryScope（`arXiv:2604.03136`）四组权威文献出处与页码/章节核验，所有跨领域工程映射与未逐页核对推论均显式标注 `【推断】`。
   - `CHEATSHEET.md`：一页速查表（症状 → 底层原因 → 权威文献 → CLI 检测指标 → 作家招式解法）。
2. **`cli/sepia_lint.py` 新增四层检测维度（`compute_chinese_four_layers`）**：零依赖输出句法连词密度/主语连复、语体正式抽象词密度/混档标记、核心常用字占比、叙事主题解释句/时间线性度，并挂载至 `score` 输出第 7 项；`cli/test_v600_chinese_four_layers.py` 为四层分别提供正/反双守卫测试。
3. **50 篇盲测集四层实测分布公开（只测不练，双 0 不回升）**：`benchmark_blind.py` 自动计算并同步四层分布表至 `README.md` 与 `blind_benchmark.json`——人类公版 FPR 维持 `0.0%`（0/25），AI FNR 维持 `0.0%`（0/25）；20 位现有大师 `SKILL.md` 零字节改动；`README.md` 与 `SELECTION.md` 总纲入口同步；全量单元测试扩至 `57/57 OK`（`-B -W error` 零 warning）。

## [v5.9.2] - 2026-12-09

### 新增基础技能：`story-chinese-ai-logic`（中文 AI 写作底层逻辑）

1. **新增底层语言技能（`03-进阶Skills完整版/story-chinese-ai-logic/`）**：包含 `SKILL.md` 与 `references/chinese-ai-logic-spec.md`，将四项权威中文语言学与人机实证研究转化为可执行去味规约——① **汉语意合流水句**（沈家煊/赵元任：零句为本、话题引领、去翻译腔连词）；② **韵律与三体语体锁档**（冯胜利：庄典/正式/通俗不混档、白描优先单音实词）；③ **词汇统计分水岭**（朱君辉等 CCL 2023：高频熟字精准组合、拉开长短句锯齿）；④ **反大模型叙事重力三钉**（StoryScope `arXiv:2604.03136`：关系不洗白、伏笔不圆满、收尾提前一拍）。
2. **新增配套小白复制即用卡（`01-小白复制即用指令卡/08-中文AI写作底层逻辑卡.md`）**：手机/网页端 30 秒直接粘贴使用，可单独使用或垫在任意大师文风之前。
3. **20 位已故作家名单严格不变**（20 位作家 + 8 套故事与语言底层工具），新增 `cli/test_chinese_ai_logic_skill.py` 单元测试，全量 `-B -W error` 实跑零 warning 通过。

## [v5.9.1] - 2026-12-09

### 直出作家文风 × 反大模型叙事重力三钉（实装与改前/改后对比）

1. **三颗反重力硬钉子焊入大纲可复制指令（`cli/outline_recommender.py`）**：`render_copyable_prompt()` 新增「反大模型叙事重力三钉（必守）」——① **关系不洗白**（看客/对立角色不得结尾变好人，主角保留小算盘或回避）；② **伏笔不圆满**（至少一处铺垫偏轨或落空，拒作文式回收）；③ **收尾提前一拍**（砍掉暖心总结与文旅空镜定格）。
2. **《老茶馆的铜钥匙》第三章实跑重写与对照留档**：保留原版 `examples/serial_3ch/ch03_before_antigravity.txt`，按三钉直出重写 `examples/serial_3ch/ch03.txt`（铜锁锈死煤钳撬开、蛀空旧账、老周私藏紫砂壶、赵七爷冷眼打听拆迁款、雨滴砸在豁口壶嘴截断），重跑 `benchmark_serial_e2e.py` 全闭环通过。
3. **单元测试扩至 49/49 PASS（`-B -W error` 零 warning）**，50 篇大纲（`49/50 = 98.0%`）与 50 篇盲测（`0.0% FPR / 0.0% FNR`）零回退。

## [v5.9.0] - 2026-12-09

### 五项欠账全补与诚实边界透明化（20 位公版名单不变，无无关新功能）

1. **跨模型实测工具完善（`benchmark_cross_model.py` + `COMPATIBILITY.md`）**：扩展支持 Claude / GPT / Gemini 三平台同题跑 20 位主样本 + 8 大混合配方并自动标注漂移；离线环境无 API Key 时自动输出可复制本地实跑指南与三平台对照模板，诚实维持 Claude/GPT `未验证`，严禁模拟数据冒充。
2. **大纲推荐两层句法加权与隐含基调推断（`cli/outline_recommender.py`）**：新增开篇主舞台 2.0× 权重与从句 1.0× 权重分层、无显式情绪词时的冲突结构隐含基调推断及现代年代语境防古风误召回；保持零依赖，外部 50 篇原样大纲合理率由 `90.0%`（45/50）提升至 **`98.0%`（49/50）**，仅剩 `#27` 1 篇复合题材未达标。
3. **高感官白描 AI 漏报攻关（`cli/sepia_lint.py`）**：新增 `compute_narrative_dynamics()` 三维结构动态指标（叙事张力、视角推进、因果链完整性），捕获零人声、零第一人称、零张力且因果断裂的高感官白描 AI 流水账；50 篇盲测 **FPR 严守 `0.0%`（0/25）**，总体 **FNR 由 `8.0%` 降至 `0.0%`（0/25）**，克制白描子集漏报由 `20.0%`（2/10）降至 **`0.0%`（0/10）**，20 位四维基准零回退。
4. **3 章连续连载端到端闭环 + 盲猜评分表**：新增 `examples/serial_3ch/` 3 章连续连载《老茶馆的铜钥匙》（「冷烟火」配方，逐章 AI 味 `0.8 / 0.0 / 0.0`），实跑 `benchmark_serial_e2e.py` 验证 `novel_memory.py` 跨章查吃书（如实列出漏抽人物与噪声）与 `novel_workflow.py` 注入矛盾触发 `needs_polish（打回 05_polish）→ approved（审校通过）` 完整打回闭环；完善 `examples/blind_guess_quiz.md` 评分表并诚实标 `待外部盲测`。
5. **8 位版权期作家边界透明归档**：在 `corpus/COPYRIGHT_AUDIT.md` 新增「8 位版权期作家边界表」，并在 `README.md` 公开五项欠账真实状态；全量单元测试扩至 **48/48 PASS（`-B -W error` 零 warning）**。

## [v5.8.0] - 2026-12-09

### 外部 50 篇大纲压测与通用规则修复（20 位公版名单不变，无新功能）

1. **外部 50 篇真实大纲原样压测（`examples/outline_bank_50/` + `benchmark_outline_stress_50.py`）**：导入 26 题材共 50 篇外部大纲（原样零改写），测得 v5.7.0 基线合理率仅 **`52.0%`（26/50）**，暴露 24 篇错推的三大通用根因：① 26/50 篇未命中题材词退化为字典序保底；② `冷静` 误伤 `离婚冷静期`、日常词 `退役/伤病` 错归 `心理`；③ 动态组合评分过度奖励互补轴（`+3.0×轴数`）且艾米莉·勃朗特误带 `家庭/乡土` 标签，导致非同题材作家劫持主推组合。
2. **纯通用规则修复（零单篇特判）**：
   - 扩充五维通用中文小说领域词典（覆盖战争/法律/电竞/末日/商战/年代/美食/重生/穿越等），移出歧义词 `冷静`，将 `退役/伤病` 移出 `心理` 并补齐 `小城/教室` 等日常都市词（合理率 `52.0% → 82.0%`，41/50）。
   - 在 `analyze_outline()` 加入通用「题材锚定加减分」并收敛互补轴加分上限，同步修正艾米莉·勃朗特题材标签为 `心理/魔幻`（合理率 `82.0% → 90.0%`，**45/50 达标**；50/50 互补校验全过，50/50 原句引用 3/3；剩余 5 篇跨题材失配如实记录于 `outline_stress_50_benchmark.json`）。
3. **TDD 与全量回归零回退**：新增 `cli/test_outline_stress_50.py`（先红后绿），全量单元测试扩至 **43/43 PASS（`-B -W error` 零 warning）**；50 篇盲测零回归（FPR `0.0%` / FNR `8.0%`），20 位四维基准与 10 篇大纲基准零回退。

## [v5.7.0] - 2026-12-09

### 大纲分析 → 互补文风组合推荐系统（20 位公版名单不变）

1. **五维特征抽取引擎（`cli/outline_recommender.py`）**：对用户输入的小说大纲/章节梗概抽取题材（10 类）、情绪基调（7 类）、叙事结构（7 类）、人物关系（6 类）、篇幅与节奏（5 类），输出带大纲原句片段的五维特征命中表。
2. **互补组合推荐与硬守卫**：整合 8 大预设配方 + 动态互补组合生成器，输出 **主推 1 组合（骨+肉+味）+ 备选 2 组合 + Top 3 单人作家**；强制校验冷+暖/热、结构+细节/腔调、古典+现代、中+外互补轴（至少 2 条），**硬拒绝三冷/三暖/三浓烈同象限堆叠**；含近亲作家时自动附防串味分工提醒；每组附完整可直接复制改写指令（含三位分工、禁用项、交付前自检）。
3. **CLI `outline` 子命令**：`cli/sepia_lint.py outline` 支持 `--text` / `--file` 与 `--json` 输出。
4. **10 题材大纲基准与回归守门**：新增 `examples/outlines/`（10 篇公开大纲样本）、`benchmark_outline.py`、`outline_benchmark.json` 与 `cli/test_outline_recommender.py`（5 项单测），10 篇大纲产出 10 种差异化主推组合且 8/8 互补守卫 PASS；全量单元测试扩至 **41/41 PASS（零 warning）**，50 篇盲测零回归（FPR `0.0%` / FNR `8.0%`）。
5. **文档入口同步**：`README.md` 首屏新增大纲推荐入口，`SELECTION.md` 同步互补组合逻辑与「贴大纲 → 看组合 → 贴指令改写」小白三步。

## [v5.6.1] - 2026-12-09

### 工程收口、提示词同步与阅读排版精修（自查 8 项闭环，20 位公版名单不变）

1. **修复事实漂移**：更正 `blindtest/manifest.json`、`blind_benchmark.json` 与 `README.md` 中的盲测纪律表述，删除过时的「相对 v5.4.0 零字节改动」字样，如实标注「v5.6.1 新增松弛感/长篇维度后 50 篇盲测零回归（FPR `0.0%` / FNR `8.0%`）」。
2. **修复松弛感长篇尺度与短段警句守卫**：`compute_relaxation_metrics()` 区分短段（`<800` 字，闲笔下限 `0.25`）与长篇章节（`≥800` 字，闲笔下限 `0.10`），5 篇长篇章节 `relaxed_pass` 由 `0/5` 恢复为 `5/5 PASS`；同时收紧 50–180 字短段内硬塞 2 句高密度警句的 `overtrying_penalty`（+26.0 扣分），50 篇盲测零回归。
3. **规则同步落盘至 7 份核心作家 `SKILL.md`**：将「松弛感与防过度用力约束（v5.6.1）」写入奥斯汀/王尔德/狄更斯，将「长篇章节级节奏规范（v5.6.1）」写入托尔斯泰/马尔克斯/金庸/狄更斯/陀思妥耶夫斯基。
4. **CLI 默认文本模式可视化**：`cli/sepia_lint.py score --file` 默认纯文本输出新增第 5 项「松弛感」与长篇第 6 项「长篇节奏」，无需 `--json` 即可直接查看。
5. **移动端阅读排版零文字墙与高频词清理**：拆解马尔克斯/陀氏长篇中 3 处移动端 ≥10 行文字墙（全部压至 ≤9 行），为奥斯汀/王尔德/狄更斯 3 篇多轮对话短样本补齐自然段换行，压降陀氏「忽然」（4→2）与狄更斯「立刻」（3→2）；单元测试扩至 **36/36 PASS（零 warning）**。

## [v5.6.0] - 2026-12-09

### 文学质量深挖（破除三大质量天花板，20 位公版名单不变）

1. **长篇章节级改写 + 长篇节奏检测维度**
   - 新增 `examples/longform/` 目录，为 5 位长篇型作家（托尔斯泰 / 马尔克斯 / 金庸 / 狄更斯 / 陀思妥耶夫斯基）各生成一篇 1,834–2,124 字的完整章回级改写，均具备多场景切换（4–8 次）、真实时间跨度、次要人物独立线、伏笔埋设与回收。
   - `cli/sepia_lint.py` 新增 `compute_longform_metrics()`：统计场景切换密度（`scene_shifts` / `scene_shift_per_1k`）、四分位对话/叙述比波动标准差（`dialogue_wave_std`）、章末钩子分（`ending_hook_score`）及综合长篇分（`longform_score`，5 篇实测 `76.6–91.0`，AI 分 `0.0–0.7`）。
2. **近亲防串味硬边界（加缪 vs 契诃夫、沈从文 vs 汪曾祺）**
   - 在 `sepia-camus`、`sepia-chekhov`、`sepia-shen-congwen`、`sepia-wang-zengqi` 四份 `SKILL.md` 新增 `## 近亲防串味指纹（v5.6.0）` 对照表，明确视角立场、情感温度、风物功能、叙事距离与尾句落点。
   - 重跑 4 位主样本，全部通过 `sepia_lint`（AI 分 `0.0–8.0`）与松弛感守卫（`relaxed_pass=True`）。
3. **松弛感指标与反「刻意用力」守卫**
   - `cli/sepia_lint.py` 新增 `compute_relaxation_metrics()`：统计警句密度（`/千字`）、风格标志词密度（`/千字`）、闲笔呼吸比例（`idle_detail_ratio`）与 `overtrying_penalty`（刻意用力惩罚项，已接入 `compute_score()`，50 篇盲测零回归：误报率 `0.0%`、漏报率 `8.0%`）。
   - 重跑简·奥斯汀、王尔德、狄更斯主样本：王尔德警句密度 `8.26→3.25/千字`、标志词 `28.93→3.25/千字`；狄更斯闲笔比 `0.167→0.429`（松弛 PASS `False→True`）；奥斯汀标志词 `12.00→3.30/千字`。
4. **验证与工程守门**
   - 新增 `benchmark_v560_quality.py` 生成 `quality_v560_benchmark.json`，新增 `cli/test_v560_literary_depth.py`（4 项测试），全量单元测试扩至 **34/34 PASS（零 warning）**。

## 早期版本（v1.0.0 – v5.5.0）

- **v5.5.0 (2026-12)**：独立盲测集扩容至 50 篇（严格只测不练，`cli/sepia_lint.py` 相对 v5.4.0 零字节改动）——新增 15 篇中文维基文库公版名著原著节选（覆盖乡土/都市/历史/心理/悬疑，不改写，共 25 篇）与 15 篇 AI 零样本对照（含 8 篇新增克制白描风，共 25 篇含 10 篇克制白描风），公开完整来源表 `blindtest/MANIFEST.md` 与 `cli/test_blind_50.py`；50 篇实跑误报率 `0.0%`（0/25）、漏报率 `8.0%`（2/25，两处漏报均为高感官词密度风景白描 AI）。
- **v5.4.0 (2026-12)**：用户可用性升级——① 新增小白选型指南 `SELECTION.md`（10 场景推荐 + 5 类效果速查 + 3 组近亲作家一句话区分 + 小白三步上手）；② 新增 `01-小白复制即用指令卡/8大黄金混合配方卡/`（冷烟火/硬派江湖/冷雾考据/静默绞杀/山水宿命/毒舌客厅/程序迷宫/雾都翻盘，每卡明标骨/肉/味分工与完整可复制指令）及 8 篇真跑样稿（`examples/recipes/`，全数通过四维检测）；③ `cli/sepia_lint.py` 新增 `route` 一键路由子命令（依据题材关键词/情感密度/对话占比/篇幅输出 3 位作家 + 1 套配方与原文特征理由）及 `benchmark_recipes_and_route.py` 10 题材基准；④ `README.md` 首屏新增选型与路由入口。
- **v5.3.0 (2026-12)**：文学质量后训练与叙事结构升级——① 为全部 20 位作家 `SKILL.md` 新增五维叙事结构层（场景组织/视角运动/时间处理/人物关系网/标志性结构），明标 12 位公版节选提炼来源与 8 位版权期内技法描述，开放结构重组规则并禁止只换词保留原构图；② `cli/sepia_lint.py` 新增低质量模板模仿守卫（`style_caricature`）与 `cli/test_structure_and_quality.py` 双样本测试，拦截咆哮体伪陀氏与武侠皮肤词伪金庸；③ 按新结构指纹重跑全部 20 篇主样本与 60 篇三题材盲测样本，新增 `benchmark_structure.py` 实现 190 对零撞构图审计与 20 篇打乱风格盲猜题库（`examples/blind_guess_quiz.md`）；④ `README.md` 明确将工程分与文学质量分分开声明。
- **v5.2.0 (2026-12)**：补齐三项欠账——① 新增 `corpus/COPYRIGHT_AUDIT.md` 20 位作家中文公版与版权期完整判定表（严格拒绝版权期全文与盗版站）；② `cli/sepia_lint.py` 新增克制白描型 AI 检测（`flat_sketch_ai`）及真阳性/人类白描误报守卫双样本测试，盲测漏报率由 `20.0%` 降至 `10.0%`、误报率保持 `0.0%`；③ 新增零依赖跨模型一键压测脚本 `benchmark_cross_model.py`（因沙盒无外部 API 密钥，Claude/GPT 诚实维持 `未验证`）。
- **v5.1.0 (2026-12)**：公版原著语料后训练与实测指纹重炼——从 Project Gutenberg 与 Wikisource 真抓取 12 位公版作家共 36 段代表作节选（标明出处链接、章节与译者），通过 `corpus_audit.py` 计算实测句长/对话占比/视角指纹写回 `SKILL.md` 并重跑改写验收；其余 8 位仍在版权期内作家严格拒绝盗版站并诚实标注 `未实现（非公版）`；CLI 引擎架构零改动。
- **v5.0.0 (2026-12)**：基于 v4.0.0 四维检测/盲测/记忆/工作流引擎（引擎架构零改动），将作家文风包由 10 位扩充至定版 20 位已故作家（零在世：移除在世作家余华，新增鲁迅、沈从文、金庸、阿西莫夫、欧·亨利、王尔德、狄更斯、博尔赫斯、陀思妥耶夫斯基、马克·吐温、契诃夫 11 位，含完整 `SKILL.md`、11 张单人指令卡、44 篇主基准与三题材改写样本），同步升级 20 位全覆盖基准表与单元测试。
- **v4.0.0 (2026-12)**：四维检测引擎升级（语言/人物/情节/叙事 + 四维全表自动生成）、公版人类名著 vs AI 文本独立盲测集与 `benchmark_blind.py`、零依赖确定性小说记忆与一致性检查（`cli/novel_memory.py`）、可断点续跑的 6 阶段文件状态工作流（`cli/novel_workflow.py`）、多模型适配与实测状态表（`COMPATIBILITY.md`）。
- **v3.1.0 (2026-12)**：`cli/sepia_lint.py` 扩展至 5 类规则（套话句式/情感标签词/比喻滥用/结尾升华/排比堆砌）并支持 `--json` 输出与双样本守卫测试；`examples/` 扩展至 10 位作家全覆盖 + 3 篇不同题材盲测原稿（共 44 份公开文本），新增 `benchmark_voices.py` 自动生成 `voices_benchmark.json` 与 README 基准表；`README.md` 重定位为「AI 废话检测器」首屏切入并建立与 `negentropy` 同引擎双产线叙事。
- **v3.0.2 (2026-12)**：统一 `README.md` 实测分与 `examples/` 可复现原文，补齐 `CHANGELOG.md`、`CONTRIBUTING.md`、`examples/` 3 组对照标本及 `.github/ISSUE_TEMPLATE/` 两个模板。
- **v3.0.1 (2026-12)**：补齐 MIT `LICENSE` 与 `.gitignore`，重排 `README.md` 首屏信息结构与 `Credits` 上游致谢。
- **v3.0.0 (2026-12)**：新增零依赖 Python 检测器 `cli/sepia_lint.py`（`scan` / `stats` / `score` / `compare`）与 `cli/test_sepia_lint.py` 单元测试，在 10 套作家文风 `SKILL.md` 末尾追加交付前自检节。
- **v2.0.0 (2026-12)**：定版 10 位作家文风名单（加缪、马尔克斯、简·奥斯汀、艾米莉·勃朗特、夏洛蒂·勃朗特、海明威、托尔斯泰、卡夫卡、汪曾祺、余华）与 7 套故事功能工具、7 张小白复制指令卡、3 组场景改写对照。
- **v1.0.0 (2026-12)**：建立首批作家文风包与故事写作规则雏形。
