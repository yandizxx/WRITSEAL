# WRITSEAL (`v8.9.0`) — Model-Agnostic Fiction Quality Assurance Engine

> *Every unverified LLM draft is Schrödinger's cat. Only a deterministic operator collapses it.*
>
> **Zero external dependencies · Local-first · Remind-only by default · MIT License**

**中文定位**：**WRITSEAL（墨契）**是一套模型无关的中文小说质量保障引擎与作家技法实战包——纯 Python `>= 3.10` 标准库零依赖运行、零上传、默认只提醒不拦截（退出码 `0`），由 **三层确定性/无上下文质检流水线** 与 **29 套 `SKILL.md` 作家技法包 + 28 张即用指令卡** 组成。

## 一、三层质量保障架构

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
- 仓内 95 篇真人守卫实测 **`0/95` 误报**（95% Wilson CI `0.0%–3.9%`；海明威极简 10 篇全部 `flat_sketch_ai = 0.0`），但属于**仓内防回归守卫**，不承诺全域无误报，建议用你自己的真实手稿做小规模盲测。

- **语言与字形边界**：内置词表与感官库目前仅覆盖**简体中文（`zh-Hans`）**，繁体中文（`zh-Hant`）与英文文本不保证规则覆盖率（0 命中不会触发误报）。

## 三、核心创作资产（与磁盘 1:1 实时对齐）

- **29 套 `SKILL.md` 进阶技法包**（[`03-进阶Skills完整版/`](03-进阶Skills完整版/)）：
  - **20 位已故经典作家技法包（零在世，明标语料边界）**：12 位公版作家（鲁迅、简·奥斯汀、艾米莉·勃朗特、夏洛蒂·勃朗特、欧·亨利、王尔德、狄更斯、卡夫卡、托尔斯泰、陀思妥耶夫斯基、马克·吐温、契诃夫）+ 8 位版权期作家（仅保留公开叙事技法描述，严禁抓取原文：加缪、马尔克斯、海明威、汪曾祺、沈从文、金庸、阿西莫夫、博尔赫斯；依据见 [`corpus/COPYRIGHT_AUDIT.md`](corpus/COPYRIGHT_AUDIT.md)）。
  - **9 套故事与语言底层工具**：总纲内功 [`story-chinese-ai-logic`](03-进阶Skills完整版/story-chinese-ai-logic/SKILL.md) + 8 套专项工具（`story-blueprint`、`story-continuity`、`story-dialogue-voice`、`story-fresh-editor`、`story-opening-hook`、`story-review`、`story-scene-polish`、`story-short-write`）。
- **28 张小白复制即用指令卡**（[`01-小白复制即用指令卡/`](01-小白复制即用指令卡/)）：
  - **9 张通用与审校卡**（`01`–`09`，含 [`09-独立无上下文审校卡.md`](01-小白复制即用指令卡/09-独立无上下文审校卡.md)）
  - **8 张黄金混合配方卡**（[`8大黄金混合配方卡/`](01-小白复制即用指令卡/8大黄金混合配方卡/)）
  - **11 张经典作家单人指令卡**（[`新增11位大师单人指令卡/`](01-小白复制即用指令卡/新增11位大师单人指令卡/)）
- **快速导览**：30 秒上手 [`00-必看使用说明（新手30秒上手）.md`](00-必看使用说明（新手30秒上手）.md) ｜ 选型速查 [`SELECTION.md`](SELECTION.md) ｜ 润色闭环 [`docs/polish-workflow.md`](docs/polish-workflow.md) ｜ 兼容性说明 [`COMPATIBILITY.md`](COMPATIBILITY.md)。

## 四、安装与快速上手

分发包名已统一为 **`writseal`**，同时完整保留 `ai_fixed` Python 导入包名与全部 4 个 CLI 入口（`writseal`、`sepia-lint`、`ai-fixed`、`novel-memory`）：

```bash
pip install -e .

# 1. 统一三层质检流水线（Core + Ledger Memory + 可选 --evaluate-dry-run）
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
    rev: v8.9.0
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
```

- 涵盖 95/95 仓内真人零误报守卫、三态密度门禁、深度不可变 `LintConfig` 隔离、SSRF/重定向/代理/模型名安全防护、跨章连贯性账本、真实虚拟环境 `pip install` 验收及文档资产防漂移守卫。
- 长篇跨章回归基准（`dev_set` 开发集 vs `holdout_set` 封存集，8 组案例 / 24 章纯原创合成语料）见 [`benchmark_longform.py`](benchmark_longform.py) 与 [`benchmarks/longform/README.md`](benchmarks/longform/README.md)。
- 版本基线与变更日志见 [`BASELINE.txt`](BASELINE.txt) 与 [`CHANGELOG.md`](CHANGELOG.md)。
