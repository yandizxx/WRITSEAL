# 多模型适配、语言边界与实测状态表（COMPATIBILITY · v3.2.7）

本文件记录 **WRITSEAL (`v3.2.7`)**（**46 套 `SKILL.md` 作家技法包 + 45 张即用指令卡** + 零依赖确定性引擎统一 CLI：`writseal` / `sepia-lint` / `novel-memory` / `ai-fixed`）在 **Claude / GPT / Gemini**（提示词与三平台对照）及 **Ollama**（仅用于本地回环 `writseal local-ml` 困惑度检测与可选离线审校）上的加载方式、工具调用映射、语言覆盖边界与实测验证状态。

> **诚实声明**：本仓库绝不用模拟数据冒充实测。凡当前离线沙盒未配置外部 API 密钥的平台，一律标明 **`未验证`**，并附上 1 分钟可复制本地实跑命令与对照表模板。

## 1. 平台适配矩阵（SKILL.md 触发与工具映射）

| 维度 | Gemini（Gems / Agent Skills） | Claude（Claude Code / Projects） | GPT（Custom GPT / Projects / Codex） |
| --- | --- | --- | --- |
| **SKILL.md 触发机制** | 识别 YAML frontmatter 的 `name` 与 `description`，按触发词加载 `SKILL.md` | Claude Code 自动扫描 `.claude/skills/*/SKILL.md`；网页版通过 Projects 知识库手动附带 | Custom GPT / Projects 上传 `SKILL.md` 或 `01-小白复制即用指令卡/`，在系统指令中显式引用 |
| **本地 CLI 执行工具** | `execute_bash` / 本地终端运行 `writseal` 或 `python3 -B -m ai_fixed.pipeline` | `Bash` 工具 / 本地终端运行 `writseal` 或 `python3 -B -m ai_fixed.pipeline` | Code Interpreter（离线容器可直跑标准库）或本地终端运行 `writseal` |
| **零依赖运行环境** | Python 3.10+ 标准库直跑（`dependencies = []`） | Python 3.10+ 标准库直跑（`dependencies = []`） | Python 3.10+ 标准库直跑（`dependencies = []`） |
| **已知文风漂移特征** | 未约束时容易堆砌氛围描写与柔和收尾；建议结合 `sepia-lint score` 复核 | 未约束时倾向文艺化总结与心理独白；建议在润色阶段跑四维与文风基线检查 | 未约束时高频出现排比句、破折号解释与「终于明白」式升华；建议开启 `scan` 逐句复核 |

## 2. 三平台实测状态与预期对照表模板（同一 107 字对照原稿 × 20 位核心代表样本 + 8 配方；36 位全集已接入注册表校验）

> **口径说明**：CLI 三态门禁对 `< 200` 字单章绝不输出 `/100` 门禁判分；下表中的 `AI 味均值` 为 `ab_eval.py` 跨平台对比用的原始套话密度基准，`四维均值` 指 `ab_eval.py` 中的 **节奏 / 感官 / 去套话 / 风格贴合度** 四维 craft 均分（`Ollama` 仅作本地回环 `local-ml` 困惑度工具，不参与三平台云端提示词对照）。

| 模型平台 | 验证状态 | 20 位主样本 AI 味区间 / 均值 (↓) | 20 位四维均值 (↑) | 8 配方 AI 味均值 (↓) | 8 配方四维均值 (↑) | 文风漂移标注 / 复现依据 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| **Gemini**（本仓实跑） | **已验证** | `0.0–11.0` / `2.7`（20/20 达标） | `89.2` | `3.8`（8/8 达标） | `91.6` | `benchmarks/run_five_benchmarks.py` + `examples/ab_eval/` |
| **Claude**（外部 API） | **未验证** | — | — | — | — | 离线环境无 `ANTHROPIC_API_KEY`，拒造模拟分；见下方本地实跑命令 |
| **GPT**（外部 API） | **未验证** | — | — | — | — | 离线环境无 `OPENAI_API_KEY`，拒造模拟分；见下方本地实跑命令 |

## 3. 语言覆盖边界（Language Scope Policy）

WRITSEAL 绝不虚报多语种覆盖率。各语言/字形支持状态明确界定如下：

| 语言 / 字形 | 当前状态 | 规则与基准覆盖说明 |
| --- | --- | --- |
| **简体中文（`zh-Hans`）** | **核心支持（已建 CI 门禁）** | 22 条核心套话/句式规则、1 条 advisory 规则、长篇叙事状态机与语义图谱均面向简体中文设计与测试。 |
| **繁体中文（`zh-Hant`）** | **规划中（未纳入内置规则覆盖）** | 仅支持 UTF-8 无崩溃读取与基础标点切分；词表与称谓规则尚未做繁简映射，后续将建独立测试集。 |
| **英文（`en`）** | **规划中（未纳入内置规则覆盖）** | 0 命中不会触发误报；英文文学套话与叙事实体需独立规则集与评测基准。 |
| **中英混合（`zh+en`）** | **部分支持（仅中文片段生效）** | 中文句子按 `zh-Hans` 规则检查，英文词段默认静默放行，不保证跨语种指代消解。 |

## 4. 可复制本地实跑指南（20 位主样本 + 8 配方一键跑出三平台对照）

```bash
# 查看本地运行指南与模板
python3 -B ab_eval.py --guide

# 1. Claude (Anthropic) — 20 位主样本 + 8 配方 + 自动文风漂移标注
ANTHROPIC_API_KEY=sk-ant-... python3 -B ab_eval.py --provider claude

# 2. GPT (OpenAI) — 20 位主样本 + 8 配方 + 自动文风漂移标注
OPENAI_API_KEY=sk-... python3 -B ab_eval.py --provider gpt

# 3. Gemini (Google) — 20 位主样本 + 8 配方 + 自动文风漂移标注
GEMINI_API_KEY=AIza... python3 -B ab_eval.py --provider gemini
```

运行完成后将自动生成 `examples_<provider>/` 逐字稿件与 `cross_model_<provider>.json`（含每位作家与每套配方的 `ai_score`、`overall_craft` 与 `drift` 漂移标注），可直接回填上表提交社区对比。

## `v3.2.7` 本地 A/B 对照实跑命令（无 Key 时静态对照，绝不伪造在线分数）

```bash
python3 -B ab_eval.py
```
