# WRITSEAL (`v3.0.1`) — Model-Agnostic Fiction Quality Assurance Engine

> *Every unverified LLM draft is Schrödinger's cat. Only a deterministic operator collapses it.*
>
> **Zero external dependencies · Local-first · Remind-only by default · MIT License**

**中文定位**：**WRITSEAL（墨契）**的核心是一套**确定性结构与连贯性门禁（Deterministic Core Gate）**＋**45 套 `SKILL.md` 作家技法包 + 44 张即用指令卡**，并附带一层**可选、永不阻断的统计辅助探针（Layer 1.5 Non-Blocking Statistical Probe）**——纯 Python `>= 3.10` 标准库零依赖运行、零上传、默认只提醒不拦截（退出码 `0`）。

## 一、v3.0 架构收敛：四层质量核心 + 统一出口

- **统一小说状态核心（`ai_fixed/novel_state_core.py`）**：将 `novel_memory`、`narrative_state`、`narrative_state_v2`、`semantic_memory`、`semantic_v3` 与 `brief_compiler` 6 个模块收敛至单一编排接口 `audit_chapters_unified()` / `compile_state_brief()`，保留旧模块向后兼容导入。
- **统一质量检测出口（`writseal quality-report` / `ai_fixed/quality_report.py`）**：输出单一 `writseal.quality_report.v3` 协议（`deterministic_errors`、`continuity_issues`、`style_deviations`、非阻断 `ai_risk_advisory`、`review_adjudication`）。
- **30 章跨章冲突基准与双盲评测（`writseal longform-bench` / `writseal blind-pack` & `blind-score`）**：内置 30 章跨章冲突注入回归锁（干净对照组 `0` 误报，全书 Recall `1.0` vs 5 章滑动窗口 `0.25`）与零品牌泄露 6 维加权匿名双盲套件（支持 3+ 评委 Light's Kappa，严禁伪造真人标注）。

### 分层能力明细

1. **Layer 1 · 核心确定性门禁（`sepia-lint` / `writseal check`）**
   - 22 条核心外部化规则 + 1 条 advisory 提醒规则（唯一真源 `ai_fixed/data/lint_config.json`，单向同步至 `config/lint_config.json`），毫秒级标出明显 AI 套话、情绪宣判与 6 类句式结构套路行号。
   - **三态密度门禁**：`< 200` 字绝不输出 `/100`（命中 `>= 2` 条提示`建议人工复核`，`0–1` 条输出`暂不判分`）；`>= 200` 字仅在同时满足 `hit_count >= 2` 且 `raw_density_per_1k >= 3.0` 时触发`建议人工复核`，`reference_score` 仅作辅助参考。
   - 默认只提醒不拦截（退出码 `0`）；CI/预提交可显式开启 `--strict`（按密度门禁阻断）或 `--strict-zero-hits`（零容忍阻断）。
2. **Layer 2 · 长篇连贯性账本（`novel-memory` / `writseal check`）**
   - 自动抽取跨章节时间线、年龄/生日常识、人物称谓、道具与资产状态、估值量级与阶段倒计时，捕获跨章吃书与数值回归；服装/机位切换仅作 `warning` 提醒，不误杀正常写作。
3. **Layer 3 · 可选无上下文结构审校（`sepia-lint evaluate`）**
   - 支持 100% 离线 `--dry-run` 导出零上下文审校包，或通过共享零依赖客户端 `ai_fixed/llm_client.py` 接入 OpenAI / Anthropic / Gemini / 本地 Ollama。
   - 内置原句逐字回查（自动剔除编造引文）、`EVAL_INCONCLUSIVE` 防静默放行门禁，以及 SSRF 私网/环回/重定向/代理/模型名安全防护（默认禁用系统代理，需代理时显式传 `--allow-proxy`）。

## 二、诚实能力边界

- **分数 `< 30` 只说明没踩词表，不代表读起来不像 AI**，最终必须由真人通读；不建议追 `< 10` 刷分（Goodhart 风险）。
- 静态词表与结构规则**抓不住「零套话、无结构套路、仅语义平淡流水账」的白描 AI**（仓内 `blindtest/ai` 实测召回 **`60.0%`，`15/25`，95% Wilson CI `40.7%–76.6%`**；漏报 **`40.0%`，`10/25`，95% CI `23.4%–59.3%`**）。
- **仓内 25 篇 `blindtest/ai` 正式降级说明**：因该批样本曾在早期规则校准期被反复观测，现正式降级为 **Legacy 回归守卫集（v1）**，不再作为全新盲测结论；真正的一次性文学盲测结论须等待 `literary_blindtest_v2` 2022 年前现代中文小说征集完成后产出。
- 仓内 95 篇真人守卫实测 **`0/95` 误报**（95% Wilson CI `0.0%–3.9%`；海明威极简 10 篇全部 `flat_sketch_ai = 0.0`），但属于**仓内防回归守卫**，不承诺全域无误报，建议用你自己的真实手稿做小规模盲测。
- **现代网文长章与跨语料实测边界**：在 Suite 5 跨语料基准（60 篇未见现代网文长章 `wdndev/webnovel-chinese` + 60 篇 `DetectRL-X Novel test` 每模型最长 15 篇 AI 样本）上，Layer 1 规则门禁对完整章人类触发率为 **`15.0%`（`9/60`）**（988 字等长切片为 `28.33%`，`17/60`）、AI 召回仅 **`11.67%`（`7/60`，完整章 `F1=0.1842` / 切片 `F1=0.1667`）**；`writseal detect`（`unified_l1_l15_detector`）相应继承该 `15.0%` 现代网文触发率（完整章 `F1=0.8205`），证明 Layer 1 与联合探针定位是**高频套话编辑提示器**而非作者身份分类器（另注：`0/115` 口径 = 上述 95 篇 + 20 篇 `human_chapters_20` 古典章节）。
- **语言与字形边界**：内置词表与感官库目前仅覆盖**简体中文（`zh-Hans`）**，繁体中文（`zh-Hant`）与英文文本不保证规则覆盖率（0 命中不会触发误报）。


## 二（续）、可选非阻断统计探针 Layer 1.5 v3.4：多源公开 1:1 配对升级与诚实边界（v2.24.0）

- **定位与核心架构区分**：WRITSEAL 的核心门禁是 **Layer 1 确定性规则** 与 **Layer 2 连贯性账本**；**Layer 1.5 v3.4（`flat_sketch_model.json`，`111.3 KB`，0 外部依赖）**仅作为**可选、永不阻断的统计辅助探针**（`advisory_only=True`，不参与 `--strict` 退出码阻断）。模型采用多源公开 1:1 同域配对训练的「**5,796 词去元话术域不变稀疏字符 2/3-gram L2 逻辑回归**」（`stylo_blend=0.0`, `psych_wrap_boost=0.0`，离线与生产评分公式 100% 统一），彻底剥离单标签混淆语料 `AnxForever` 出训练/验证集，并清洗 LLM 字数尾注/提示词话术与新闻作者/来源/电头元数据（剪除 `240` 个元话术/元数据 n-gram，前后对比消融见 `benchmarks/meta_artifact_ablation_v222.json`；严格去元话术与零误报阈值收紧带来配对测试集总体召回 `-10.46 pp`（`79.20% -> 68.74%`）、Novel 子集 `-9.00 pp`（`85.30% -> 76.30%`）的诚实召回代价）。
- **19 维统计特征是否参与最终分类概率**：**不参与（`stylo_blend=0.0`）**，仅用于结构诊断展示，不输出 19 维归因伪报；消融实验（`benchmarks/ablation_v219_report.json`）证明将 19 维特征直接并入概率会导致封闭文学盲测人类误报率显著恶化。
- **四类指标严格分层（严禁混用；同时诚实披露域偏移与现代人类样本缺口）**：
  1. **多源纯同域 1:1 配对训练与无泄露审计（`benchmarks/source_bias_audit_v222.json`）**：融合三大公网开源合规语料——MIT `WUJUNCHAO/DetectRL-X`（6 域 × 4 模型）+ Apache-2.0 `johnson/AI-writing-detector-dataset`（`zh` 25.28 万原始句按文档块 1:1 对齐为 2,476 组训练 + 284 组测试 DeepSeek 改写对）+ CC-BY-SA-4.0 `Hello-SimpleAI/HC3-Chinese`（严格剔除与 `AnxForever test.csv` 重叠的 1,477 对后保留 4,567 组零泄露 ChatGPT 对）——共 **`27,700` 条去重训练行（`19.98M` CJK 字）+ `4,886` 验证行**，覆盖 6 个 AI 模型与 10+ 题材，保持 `Cramér's V == 0.0000`、`blindtest_overlap_rows=0`、`exact_train_test_overlap=0`，在 `--max-val-fpr 0.0025` 下选定 `threshold=0.97`（`elevated=0.79`）。
  2. **多源零接触配对测试集（`12,514` 篇，`6.56M` 字，含 DetectRL-X 6 域 + Johnson DeepSeek 留出测试）**：总体 **P=99.75% / R=62.76% / F1=0.7704 / FPR=0.16%（`10/6,231`）**；其中 **中文小说配对子集（`Novel`，`1,995` 篇）** 提升至 **P=100.0% / R=76.80% / F1=0.8688 / FPR=0.00%（`0/995`）**，**Wiki** 保持 `0/999` 零误报；新增留出 `Academic_DeepSeek`（`568` 篇）实测 **P=98.04% / R=35.21% / FPR=0.70%**。
  3. **无泄露 LOMO/LOSO 域偏移实测与跨语料 OOD 飞跃（对齐 `--max-val-fpr 0.0025` 代理折：`fold_train_cap=3,000`, `top_k=2,000`, `epochs=5`）**：LOMO 未见模型家族召回为 `Qwen 51.20%` / `Gemini 49.00%` / `GPT 42.27%` / `DeepSeek 6.73%`（代理折下整族剥离 DeepSeek 仍为硬短板）；LOSO 未见 `Novel` 域 AI 召回由 `24.90%` 升至 **`31.90%`**（人类误报 `0.10%`, `1/995`），未见 `Academic` 域人类误报由 `1.30%` 骤降至 **`0.40%`（`4/999`）**，未见 `SEO` 召回翻倍至 `26.60%`（`0/998` 误报）。在完全未见外部语料 **`AnxForever test.csv`（`5,772` 篇）** 上，完整 v3.4 模型跨语料 AI 召回由 `15.20%` 跃升至 **`36.00%`（`1,113/3,092`，F1 翻倍 `0.2639 -> 0.5286`，`hc3_chatgpt 0.0% -> 52.53%`，`auto_deepseek 41.38%`，`qwen-max 61.76%`，`Kimi-K2 8.41%`）**，人类总误报 `0.22%`（`6/2,680`，其中 `thucnews 0/1,044`、`Human 0/126` 均零误报）；外部 `webnovel-chinese` 保持 **`0/150`（`0.00%`）**。
  4. **仓内 Legacy 回归守卫集 v1（`blindtest/`，已降级）与五套独立基准（Suite 5 未见现代网文盲测）**：在 `threshold=0.97`（预警线 `elevated=0.79`）下，Layer 1.5 v3.4 仓内人类总误报保持 **`0/115`（`0.00%` FPR）**（95 篇常规守卫 + 20 篇 `human_chapters_20` 全 9 子类零误报），仓内旧 `blindtest/ai`（25 篇短样本）单独召回由 `4.0%`（`1/25`）提升 **5 倍至 `20.0%`（`5/25`）**。在 **Suite 5 跨语料未见现代小说基准（`benchmarks/unseen_longform_blind50_report_v222.json`，60 篇 `>=2,013` 字未见现代网文 + 60 篇未见 `DetectRL-X Novel test` 每模型最长 15 篇 AI，实测训练与盲测重叠均为 `0`）** 中：Layer 1.5 v3.4 完整章人类误报保持 **`0/60`（`0.00%`，均值进一步降至 `0.0257`，最大值 `0.2815`）**、AI 召回 **`78.33%`（`47/60`，`F1=0.8785`，其中 `gemini-2.5-flash 100%`、`qwen-max 93.33%`、`gpt-4o 73.33%`、`deepseek-v3 46.67%`）**；在消除 2.57 倍长度差异的 **988 字等长切片** 上，Layer 1.5 保持 **`0/60`（`0.00%` FPR，均值 `0.0936`）**。配套的 `A+/A/B/C` 复核优先级双盲协议见 `benchmarks/graded_blind_review.py`（当前 `human_reviewers_submitted=0`、`human_blind_review_completed=false`，真人群标挂起未伪造）。
- **12 位公版作家定量文风基线与独立公版文学零误报守卫（v2.23.1，`ai_fixed/data/pd_author_style_baselines.json` + `benchmarks/pd_literary_guard_v2231.json`）**：仅从官方公版源（`zh.wikisource.org` 与 Project Gutenberg）拉取与 `blindtest/` 及训练集零重叠的 **16 篇中文公版名著（76,942 CJK 字，含鲁迅《故事新编》等 10 篇 + 许地山/萧红/郁达夫/朱自清 6 篇）** 与 **11 位外国公版作家英文原著全文（9.68M 字符）**，构建 6 维定量文风基线与跨语言结构节奏指纹（8 位版权期作家严格 0 抓取）；在独立 16 篇中文公版名著守卫集上，Layer 1 触发 **`0/16`（`0.00%`）**、Layer 1.5 v3.4 误报 **`0/16`（`0.00%` FPR，均值 `0.0007`，最大值 `0.0101`）**。
- **核心红线**：**严禁将公开数据集表现包装为中文小说检测准确率**；检测输出内置四条硬护栏（风险分数≠AI生成概率、统计特征≠文学质量、高风险≠作者使用AI证据、低风险≠人工创作证明）。

## 三、核心创作资产（与磁盘 1:1 实时对齐）

- **45 套 `SKILL.md` 进阶技法包**（[`03-进阶Skills完整版/`](03-进阶Skills完整版/)）：
  - **36 位经典作家技法包（19 位公版 + 17 位版权保护 `technique_only`，零在世）**：19 位公版作家（鲁迅、曹雪芹、萧红、简·奥斯汀、艾米莉·勃朗特、夏洛蒂·勃朗特、欧·亨利、王尔德、狄更斯、卡夫卡、托尔斯泰、陀思妥耶夫斯基、马克·吐温、契诃夫、爱伦·坡、太宰治、芥川龙之介、菲茨杰拉德、弗吉尼亚·伍尔夫）+ 17 位版权保护作家（严禁抓取原文，仅保留技法约束：张爱玲、老舍、王小波、钱钟书、古龙、汪曾祺、沈从文、金庸、加缪、马尔克斯、海明威、阿西莫夫、博尔赫斯、阿加莎·克里斯蒂、雷蒙德·钱德勒、雷·布拉德伯里、伊塔洛·卡尔维诺；依据见 [`corpus/COPYRIGHT_AUDIT.md`](corpus/COPYRIGHT_AUDIT.md)）。
  - **9 套故事与语言底层工具**：总纲内功 [`story-chinese-ai-logic`](03-进阶Skills完整版/story-chinese-ai-logic/SKILL.md) + 8 套专项工具（`story-blueprint`、`story-continuity`、`story-dialogue-voice`、`story-fresh-editor`、`story-opening-hook`、`story-review`、`story-scene-polish`、`story-short-write`）。
- **44 张小白复制即用指令卡**（[`01-小白复制即用指令卡/`](01-小白复制即用指令卡/)）：
  - **9 张通用与审校卡**（`01`–`09`，含 [`09-独立无上下文审校卡.md`](01-小白复制即用指令卡/09-独立无上下文审校卡.md)）
  - **8 张黄金混合配方卡**（[`8大黄金混合配方卡/`](01-小白复制即用指令卡/8大黄金混合配方卡/)）
  - **11 张经典作家单人指令卡**（[`新增11位大师单人指令卡/`](01-小白复制即用指令卡/新增11位大师单人指令卡/)）
- **快速导览**：30 秒上手 [`00-必看使用说明（新手30秒上手）.md`](00-必看使用说明（新手30秒上手）.md) ｜ 选型速查 [`SELECTION.md`](SELECTION.md) ｜ 润色闭环 [`docs/polish-workflow.md`](docs/polish-workflow.md) ｜ 兼容性说明 [`COMPATIBILITY.md`](COMPATIBILITY.md)。

## 四、安装与快速上手

分发包名已统一为 **`writseal`**，同时完整保留 `ai_fixed` Python 导入包名与全部 4 个 CLI 入口（`writseal`、`sepia-lint`、`ai-fixed`、`novel-memory`）：

```bash
pip install -e .

# 1. v3.0 统一质量报告（Layer 1 + Style + Layer 1.5 advisory + Novel State Core）
writseal quality-report --chapters-dir ./chapters --style 鲁迅
writseal check --dir ./chapters --json
writseal check --dir ./chapters --strict

# 2. 单文件扫描 / 评分 / 改前后对比 / 润色工单 / 无上下文审校
sepia-lint scan --file draft.txt
sepia-lint score --file draft.txt --json
sepia-lint compare --before raw.txt --after revised.txt
sepia-lint polish --file draft.txt --style 鲁迅
sepia-lint evaluate --file draft.txt --dry-run --json

# 3. 跨章连贯性账本与可选语义记忆底座（Map-Reduce + SHA-256 增量缓存 + Top-K 实体检索）
novel-memory extract --dir ./chapters --out memory.json
novel-memory check --memory memory.json --strict
python3 -B -m ai_fixed.semantic_memory --dir ./chapters --cache .writseal_cache.json --top-k 8
```

### Pre-commit 集成（`.pre-commit-config.yaml`）

```yaml
repos:
  - repo: https://github.com/yandizxx/WRITSEAL
    rev: v3.0.1
    hooks:
      - id: sepia-lint
```

## 五、Skills vs 无 Skills：A/B 验证框架

仓库内置零依赖 [`ab_eval.py`](ab_eval.py)（详见 [`docs/ab-evaluation.md`](docs/ab-evaluation.md)），支持离线对照与本地/远端 API 盲评（共享 `ai_fixed/llm_client.py` 安全传输层）：

```bash
python3 -B ab_eval.py   --raw examples/ab_eval/00_raw_ai.txt   --no-skills examples/ab_eval/01_no_skills_rewrite.txt   --with-skills examples/ab_eval/02_with_skills_camus.txt
```

## 六、测试与自检

```bash
python3 -B -W error -m unittest discover -v -s ai_fixed -p "test_*.py"
python3 -B benchmark_longform.py --check-gate
python3 -B benchmarks/run_five_benchmarks.py --check-gate
```

- 涵盖 95/95 仓内真人零误报守卫、三态密度门禁、深度不可变 `LintConfig` 隔离、SSRF/重定向/代理/模型名安全防护、跨章连贯性账本、真实虚拟环境 `pip install` 验收及文档资产防漂移守卫。
- 长篇跨章回归基准（`dev_set` 开发集 vs `holdout_set` 封存集，8 组案例 / 24 章纯原创合成语料）见 [`benchmark_longform.py`](benchmark_longform.py) 与 [`benchmarks/longform/README.md`](benchmarks/longform/README.md)。
- 版本基线与变更日志见 [`BASELINE.txt`](BASELINE.txt) 与 [`CHANGELOG.md`](CHANGELOG.md)。

### Extended CLI, Arbitration Loop, Reliability 2.0 & Five Independent Benchmarks (v2.8–v2.22)

```bash
# Unified pipeline with semantic graph + cross-chapter narrative state engine (schema 3.5)
# Supports inline markers `<!-- writseal: unreliable_narrator -->` / `<!-- writseal: intentional_style_shift -->`
writseal check --dir ./chapters --semantic-dry-run --state-check --unreliable-chapters 2 --strict

# Build a 6-dimensional author style baseline and check drafts against it (non-blocking)
writseal profile --dir ./reference_works --out author_profile.json
writseal check --dir ./chapters --author-profile author_profile.json

# Optional multi-provider evidence-aggregated review + reproducible manifest & arbitration ledger replay
sepia-lint evaluate --file ./chapters/ch01.txt --providers openai:gpt-4o,gemini:gemini-2.5-pro \
  --save-manifest review_manifest.json --arbitration-ledger arbitration.json --strict

# Record human arbitration decisions (accept | dismiss | intentional) and inspect live calibration stats
writseal arbitrate --ledger arbitration.json --issue-id <12-hex-id> --decision intentional --reason "刻意反讽"
writseal arbitrate --ledger arbitration.json --stats

# Offline multi-model reliability analyzer (error correlation phi, N_eff independence, cost-accuracy Pareto frontier)
writseal reliability --input eval_runs.json --pricing pricing.json --json
# Or analyze directly from saved review manifests + human arbitration ledger
writseal reliability --manifests ./manifests_dir --arbitration-ledger arbitration.json --json

# Local zero-dependency MCP server (JSON-RPC 2.0 stdio) for Claude Code / Cursor / Obsidian AI
writseal mcp --info
writseal mcp

# Optional non-blocking Layer 1 + Layer 1.5 statistical probe (advisory only, never blocks --strict)
writseal detect --file ./chapters/ch01.txt

# Pre-write chapter brief compiler (compiles style lock + unresolved clues from prior chapters)
writseal brief --dir ./chapters --next-chapter 5 --focus "角色/线索"

# Optional local-ml perplexity & burstiness probe via loopback Ollama / llama.cpp (zero upload; separate from Layer 2 novel-memory)
writseal local-ml --file ./chapters/ch01.txt --url http://127.0.0.1:11434 --model qwen2.5:7b --json

# Tiered test runner, deterministic release audit & hard-negative semantic benchmark CI gates
python3 -B -W error -m ai_fixed.test_runner --tier all
writseal author-check --strict
python3 -B -m ai_fixed.release_audit --check-tree
python3 -B benchmark_semantic.py --check-gate
writseal benchmark-v2 --dataset benchmarks/semantic_v2/starter_seed.jsonl --check-schema

# v3.0 Architecture Consolidation: 30ch conflict-injection gate & anonymous double-blind suite
writseal longform-bench --check-gate
writseal blind-pack --use-builtin-demo --out-csv sheet.csv --out-md packet.md --key-out key.json
writseal blind-score --key key.json --scores r1.csv r2.csv
```

### End-to-End Reproduction (`v2.24.0`)
```bash
# 1. Stage open-licensed external corpora outside the git repo
python3 -B benchmarks/prepare_public_datasets.py --out-dir /tmp/writseal_public_data

# 2. Retrain Layer 1.5 v3.4 (multi-source 1:1 same-domain paired, zero blindtest leakage)
python3 -B benchmarks/train_public_l15.py --data-dir /tmp/writseal_public_data   --paired-jsonl /tmp/writseal_public_data/detectrl_x_zh_paired.jsonl --paired-only --max-val-fpr 0.0025

# 3. Verify literary blindtest v2 cryptographic seal & disk hashes
python3 -B benchmarks/literary_blindtest_v2.py verify-seal
```
