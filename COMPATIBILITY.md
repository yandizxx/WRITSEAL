# 多模型适配与实测状态表（COMPATIBILITY · v8.2.6）

本文件记录大师 Skills `v8.2.6`（20 位作家技法包 + 8 套故事底层工具 + 2 个独立轻量 CLI（`sepia_lint.py` 套话定位器 + 可选 `novel_memory.py` 跨章查吃书））在 **Claude / GPT / Gemini** 三大平台上的加载方式、工具调用映射、已知行为差异与实测验证状态。

> **诚实声明**：本仓库绝不用模拟数据冒充实测。凡当前离线沙盒未配置外部 API 密钥的平台，一律标明 **`未验证`**，并附上 1 分钟可复制本地实跑命令与对照表模板。

---

## 1. 平台适配矩阵（SKILL.md 触发与工具映射）

| 维度 | Gemini（Gems / Agent Skills） | Claude（Claude Code / Projects） | GPT（Custom GPT / Projects / Codex） |
| --- | --- | --- | --- |
| **SKILL.md 触发机制** | 识别 YAML frontmatter 的 `name` 与 `description`，按触发词加载 `SKILL.md` | Claude Code 自动扫描 `.claude/skills/*/SKILL.md`；网页版通过 Projects 知识库手动附带 | Custom GPT / Projects 上传 `SKILL.md` 或 `01-小白复制即用指令卡/`，在系统指令中显式引用 |
| **本地 CLI 执行工具** | `execute_bash` / 本地终端运行 `python3 -B ai_fixed/*.py` | `Bash` 工具 / 本地终端运行 `python3 -B ai_fixed/*.py` | Code Interpreter（需上传 `cli/` 与稿件）或本地终端运行 `python3 -B ai_fixed/*.py` |
| **零依赖 CLI 兼容性** | Python 3.9+ 标准库直跑（无需 `pip install`） | Python 3.9+ 标准库直跑（无需 `pip install`） | Python 3.9+ 标准库直跑（无需 `pip install`） |
| **已知文风漂移特征** | 未约束时容易堆砌氛围描写与柔和收尾；需用 `sepia_lint.py score` 卡住语言维 `<= 30` | 未约束时倾向文艺化总结与心理独白；建议在 `05_polish` 阶段强制跑四维检测 | 未约束时高频出现排比句、破折号解释与「终于明白」式升华；建议开启 `scan` 逐句删改 |

---

## 2. 三平台实测状态与预期对照表模板（同一 107 字原稿 × 20 位主样本 + 8 配方）

| 模型平台 | 验证状态 | 20 位主样本 AI 味区间 / 均值 (↓) | 20 位四维均值 (↑) | 8 配方 AI 味均值 (↓) | 8 配方四维均值 (↑) | 文风漂移标注 / 复现依据 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| **Gemini**（本仓实跑） | **已验证** | `0.0–11.0` / `2.7`（20/20 达标） | `89.2` | `3.8`（8/8 达标） | `91.6` | `voices_benchmark.json` + `recipes_route_benchmark.json`（均自动生成） |
| **Claude**（外部 API） | **未验证** | — | — | — | — | 离线环境无 `ANTHROPIC_API_KEY`，拒造模拟分；见下方本地实跑命令 |
| **GPT**（外部 API） | **未验证** | — | — | — | — | 离线环境无 `OPENAI_API_KEY`，拒造模拟分；见下方本地实跑命令 |

---

## 3. 可复制本地实跑指南（20 位主样本 + 8 配方一键跑出三平台对照）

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

## v8.2.6 本地 A/B 对照实跑命令（无 Key 时静态对照，绝不伪造在线分数）

```bash
python3 -B ab_eval.py
```
