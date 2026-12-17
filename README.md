<p align="center">
  <img src="assets/logo.png" alt="WRITSEAL" width="160" />
</p>

# WRITSEAL (`v3.3.2`) — 中文长篇叙事的确定性审校与风格契约引擎

<p align="center">
  <strong>把 AI 写中文长篇的质量管理，从「写完肉眼挑错」前移为「写前简报 → 写后核验 → 定点补丁」的本地确定性闭环。</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-%3E%3D3.10-3776AB?style=flat-square" alt="Python >= 3.10" />
  <img src="https://img.shields.io/badge/Dependencies-Zero%20External-2E7D32?style=flat-square" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/Tests-330%20Passed-2E7D32?style=flat-square" alt="330 Tests Passed" />
  <img src="https://img.shields.io/badge/Authors-36%20Contracts-1565C0?style=flat-square" alt="36 Authors" />
  <img src="https://img.shields.io/badge/License-MIT-black?style=flat-square" alt="MIT License" />
</p>

<p align="center">
  <a href="#10-秒看效果">10 秒看效果</a> ·
  <a href="#一安装与快速上手">快速上手</a> ·
  <a href="#二五层架构与统一出口">五层架构</a> ·
  <a href="#三核心创作资产">36 位作家资产</a> ·
  <a href="#四诚实能力边界">诚实边界</a> ·
  <a href="#五skills-vs-无-skillsab-验证框架">A/B 验证</a> ·
  <a href="#六测试与自检">测试与自检</a>
</p>

**WRITSEAL（墨契）** 是一套面向中文长篇创作的本地零依赖引擎与提示词资产库，包含 **46 套 `SKILL.md` 作家技法包 + 45 张即用指令卡** 以及纯 Python 标准库 CLI（`writseal` / `sepia-lint` / `novel-memory`）：本地零上传、自动核对字数区间（默认 `4,500–5,500`）与中阿数字账本一致（`301`/`三〇一`）、拦截提示词泄漏、逐章抽取账本并注入下一章；默认只提醒不拦截（退出码 `0`），显式加 `--strict` 开启门禁阻断，`--style-pressure high`（`style-blend` / `style-contract` 中为 `--pressure high`）开启强压文风红线与防坍缩核对。

---

## 10 秒看效果

| 改前（典型 AI 审讯段） | 改后（接入 WRITSEAL 后） |
| :--- | :--- |
| 虽然审讯室里的灯光非常昏暗，但是林警官依然保持着冷静……嫌疑人眼中闪过一丝难以言喻的慌乱，空气仿佛瞬间凝固了，林警官终于明白，真相往往就隐藏在最不起眼的谎言背后。 | 审讯室顶灯滋滋响。林诚把两张门禁记录推过铁桌：“十一点零四分刷卡进门，十一点零九分又刷了一次——门坏了？”对面的人没抬头，只用拇指搓着塑料杯沿，搓出一声轻响：“风大，没带严。”林诚把第二张单子压回档案袋，没再问。 |

---

## 选你的入口（30 秒上手）

| 使用人群 | 怎么用 | 一句话说明 |
| :--- | :--- | :--- |
| **零代码作者（手机 / 网页对话框）** | 复制 [`01-小白复制即用指令卡/`](01-小白复制即用指令卡/) 贴进任意 AI 对话框 | 30 秒看懂见 [新手 30 秒上手](00-必看使用说明（新手30秒上手）.md)，选作家看 [选型指南](SELECTION.md) |
| **Agent 客户端（Claude Code / Gemini / Codex）** | `npx skills add yandizxx/WRITSEAL` | 需 Node.js；**仅安装 `SKILL.md` 提示词包，不含 Python CLI** |
| **长篇闭环 / 批量体检 / CI 门禁** | 按下方 [一、安装与快速上手](#一安装与快速上手) 执行 `pip install -e .` | 解锁本地 `writseal`、`sepia-lint`、`novel-memory` 全套确定性命令 |

### 36 位大师覆盖证据分级（如实分级，不混称）

| 等级 | 数量 | 数据与校准口径 |
| :--- | ---: | :--- |
| **A1 · 母语中文公版实测** | **3** | 鲁迅、曹雪芹、萧红：中文公版原著 16 维实测指纹校准 + 可执行数值靶子 |
| **A2 · 外文公版×公版中译实测** | **2** | 芥川龙之介（鲁迅/谢六逸译，57.9% 为鲁迅译文受译者声线影响）、王尔德（林徽因译单篇童话 `N=1`，与客厅警句体裁有差异），均附透明局限标注 |
| **B1 · 外国公版源语结构参考** | **12** | 全球公版外文源语结构基线 + 16 维可执行数值靶子，尚无中文实测指纹 |
| **B2 · 版权期及最严 MIT 清退纯技法** | **19** | 零原文抓取，配 16 维可执行靶子（含按最严 MIT 口径清退的卡夫卡 PG #5200 ©2002 授权英译与太宰治美区 URAA 保护至 2043 文本）；自有版权语料可本地跑 `writseal style-compile` 编译专属 16D 契约 |
| **C · 仅说明书无数值靶子** | **0** | 全部 36 位均已覆盖可执行 16 维契约 |

---

## 一、安装与快速上手

分发包名 **`writseal`**，保留 `ai_fixed` Python 导入包名。主入口为 **`writseal`**（全链路多章与统一报告）与 **`sepia-lint`**（单章扫描与离线审校）；`novel-memory`（独立跨章账本）与 `ai-fixed` 为兼容别名。

### 1. 安装（支持虚拟环境与免安装直跑）

```bash
git clone https://github.com/yandizxx/WRITSEAL.git
cd WRITSEAL

# 推荐在虚拟环境中安装（避免现代 Linux/macOS 系统 Python 的 PEP 668 限制；离线可加 --no-build-isolation）
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
```

> 若暂不安装，仓库内所有命令均可直接在根目录用 `python3 -B -m ai_fixed.pipeline ...`、`python3 -B -m ai_fixed.sepia_lint ...` 或 `python3 -B -m ai_fixed.novel_memory ...` 替代运行。

### 2. 真实小说 3 步最短路径

1. **单章去 AI 味扫描**：`sepia-lint scan --file your_ch01.txt`（零配置，立即标出套话行号）。
2. **写前注入防吃书简报与骨肉味契约**：`writseal brief --dir your_chapters/ --blend-preset preset_09_guyan_court`（自动读取已写章节并锁定死人/损毁道具禁区）。
3. **多章防吃书闭环**：整本检查跑 `writseal check --dir your_chapters/`；若需字数区间（`target_cjk_min/max` 在 `--spec` JSON 中配置，默认 `4,500–5,500`）与逐章账本闭环，先用 `writseal ledger-sync --chapter ch01.txt --chapter-label ch01 --out-ledger ch01.ledger.json` 抽取本章账本，再把 `--ledger ch01.ledger.json` 传入下一章的 `writseal draft-diff` / `writseal draft-loop`。

### 3. 开箱即跑示例（直接复用仓库自带样稿）

```bash
# 1. Layer 3 统一质量报告与多章综合体检（默认只提醒退出码 0；加 --strict 才在未通过门禁时返回 1）
writseal quality-report --input examples/ab_eval/00_raw_ai.txt --style "鲁迅"
writseal check --dir examples/novel_chapters --json
writseal check --dir examples/novel_chapters --strict

# 2. Layer 1 单文件扫描 / 评分 / 改前后对比 / 润色工单 / 离线审校包
sepia-lint scan --file examples/ab_eval/00_raw_ai.txt
sepia-lint score --file examples/ab_eval/00_raw_ai.txt --json
sepia-lint compare --before examples/ab_eval/00_raw_ai.txt --after examples/ab_eval/01_no_skills_rewrite.txt
sepia-lint polish --file examples/ab_eval/00_raw_ai.txt --style "鲁迅"
sepia-lint evaluate --file examples/ab_eval/00_raw_ai.txt --dry-run --json

# 3. Layer 2 跨章连贯性账本（examples/novel_chapters 为按顺序编号的多章示例目录，可替换为你的章节目录）
novel-memory extract --dir examples/novel_chapters --out /tmp/writseal_memory.json
novel-memory check --memory /tmp/writseal_memory.json

# 4. Layer 4 弱模型生成闭环、账本抽取与 16 维文风契约/路由（合法作家名用中文全称，见 style-contract --list-authors）
writseal style-contract --list-authors
# 注：00_raw_ai.txt 为 AI 套话反例，以下两条带 --strict 的门禁命令预期返回退出码 1
writseal style-contract --author "鲁迅" --file examples/ab_eval/00_raw_ai.txt --pressure high --strict
writseal style-route --file examples/ab_eval/00_raw_ai.txt --top-n 3
# 16D 完整文风契约编译（需 >=600 汉字样稿目录）vs 6D 轻量标点/句长指纹
writseal style-compile --dir blindtest/human_chapters_20 --name "自定义风格" --out /tmp/my_style16d.json
writseal fingerprint-build --author "自定义作者" --dir examples/novel_chapters --out /tmp/my_fp6d.json
writseal style-blend --list-presets
writseal style-blend --preset preset_09_guyan_court --scene-mode transition --pressure high --print-prompt
writseal style-blend --bone "金庸" --flesh "海明威" --flavor "鲁迅" --file examples/ab_eval/00_raw_ai.txt --pressure high --strict
writseal draft-diff --draft examples/ab_eval/00_raw_ai.txt --spec benchmarks/fixtures/weak_model_ab_outline.json --chapter-id ch01 --author "鲁迅"
writseal draft-loop --spec benchmarks/fixtures/weak_model_ab_outline.json --chapter-id ch01 --author "鲁迅" --style-pressure high --dry-run
writseal ledger-sync --chapter examples/ab_eval/00_raw_ai.txt --chapter-label ch01 --out-ledger /tmp/ch01.ledger.json
```

### 4. Pre-commit 集成（`.pre-commit-config.yaml`）

```yaml
repos:
  - repo: https://github.com/yandizxx/WRITSEAL
    rev: v3.3.2
    hooks:
      - id: sepia-lint
```

> 默认排除仓库说明文档，仅对 `.txt`/`.md` 稿件执行 `--strict` 阈值检查。

---

## 二、五层架构与统一出口

| 层级 | 核心模块 / 命令 | 职责定位 | 阻断策略 |
| :--- | :--- | :--- | :--- |
| **Layer 0 · 创作与文风引导** | `03-进阶Skills完整版/` · `01-小白复制即用指令卡/` · `sepia-lint outline` | 36 位作家技法调度与 4 层中文去 AI 底层逻辑 | 创作引导（无阻断） |
| **Layer 1 · 确定性门禁** | `sepia_lint.py` / `writseal check`（附可选 `Layer 1.5` 统计探针） | 22 条核心规则 + 三态密度门禁，逐章定位套话与句式套路 | 默认提醒；`--strict` 阻断；Layer 1.5 永不阻断 |
| **Layer 2 · 小说状态核心** | `novel_state_core.py` · `novel-memory` | 统一核对跨章时间线、年龄/生日、称谓、道具与资产状态账本 | 跨章硬冲突提示；`--strict` 阻断 |
| **Layer 3 · 审校与统一报告** | `writseal quality-report` · `sepia-lint evaluate` · `longform-bench` / `blind-pack` | 输出 `writseal.quality_report.v3`、可选无上下文审校与双盲评测 | 默认退出码 `0`；`--strict` 阻断 |
| **Layer 4 · 结构代理与生成闭环** | `structure_probe.py` · `draft-diff` / `draft-loop` / `ledger-sync` / `style-contract` / `style-route` / `style-blend` / `style-compile` | 句长 CV、躯体套话、副词密度、感官方差；弱模型生成-质检-补丁闭环与自定义 16D 契约编译 | 探针永不阻断（`advisory_only=True`）；闭环默认提醒、`--strict` 阻断 |

<details>
<summary><b>展开查看：五层能力与校验参数明细</b></summary>

1. **Layer 0 · 创作提示词与文风调度（`SKILL.md` / 指令卡 / `sepia-lint route`）**
   - 小白复制即用卡直接粘贴到任意 AI 对话框即可；`SKILL.md` 适用于支持 Agent Skills 规范的客户端（Claude Code / Gemini / Codex 等）；CLI 通过 `--style "作家名"` 附加双轨文风焦点约束。
2. **Layer 1 · 核心确定性门禁（`sepia-lint` / `writseal check`）**
   - 22 条核心外部化规则 + 1 条 advisory 提醒规则（唯一真源 `ai_fixed/data/lint_config.json`，单向同步至 `config/lint_config.json`），毫秒级标出明显 AI 套话、情绪宣判与 6 类句式结构套路行号。
   - **三态密度门禁**：`< 200` 字绝不输出 `/100`（命中 `>= 2` 条提示`建议人工复核`，`0–1` 条输出`暂不判分`）；`>= 200` 字仅在同时满足 `hit_count >= 2` 且 `raw_density_per_1k >= 3.0` 时触发`建议人工复核`，`reference_score` 仅作辅助参考。
   - 默认只提醒不拦截（退出码 `0`）；CI/预提交可显式开启 `--strict`（按密度门禁阻断）或 `--strict-zero-hits`（零容忍阻断）。
3. **Layer 2 · 统一小说状态核心（`ai_fixed/novel_state_core.py`）**
   - 被 `writseal check` 与 `writseal quality-report` 共同调用，一次读取章节序列并统一核对跨章时间线、年龄/生日常识、人物称谓、道具与资产状态，并输出规范化实体/证据编号（`state_schema.py`）。
4. **Layer 3 · 审校、统一出口与回归基准（`quality-report` / `evaluate` / `longform-bench` / `blind-pack`）**
   - `writseal quality-report`：逐章执行 Layer 1、Style Engine、Layer 2 与非阻断 Layer 1.5，输出单一 `writseal.quality_report.v3` JSON，支持 `--arbitration-ledger` 挂载并豁免人工已裁定为刻意表达（`intentional`）的命中项，可选开启 `--structure-probe` 附带 Layer 4 非阻断结构代理证据（`structure_advisory`）。
   - `sepia-lint evaluate`：支持 100% 离线 `--dry-run` 导出审校包（可选 `--structural-rubric` 附加 6 维结构诊断量表），或通过 `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` / `DEEPSEEK_API_KEY` 或本地 Ollama 接入无上下文审校（支持 `--providers openai:gpt-4o,gemini:gemini-2.5-pro`，内置原句回查、`EVAL_INCONCLUSIVE` 防静默放行及 SSRF 防护）。
   - `writseal longform-bench --check-gate`：30 章合成冲突注入与硬负例冒烟回归基准（用于验证跨章记忆相对于短窗口的回归稳定性，不代表真实长篇的绝对准确率）。
   - `writseal blind-pack` / `blind-score`：零品牌泄露匿名双盲卷生成、防表格公式注入、6 维加权计分与多评委一致性统计（Light's Kappa）。
5. **Layer 4 · 结构代理与弱模型闭环（`structure_probe` / `draft-diff` / `draft-loop` / `ledger-sync` / `style-contract` / `style-route` / `style-blend` / `style-compile`）**
   - `draft-diff` / `draft-loop`：依据 `--spec` JSON（含 `chapter_id`、`target_cjk_min/max`、`required_beats`、`canonical_facts`、`decision_characters`，样板见 `benchmarks/fixtures/weak_model_ab_outline.json`）做确定性字数/泄漏/账本/节拍/尾钩/决策核对并生成定向补丁指令；`draft-loop` 支持 `--dry-run` 或 BYOK `--provider` 闭环，默认退出码 `0`，加 `--strict` 在未通过时返回 `1`，未通过草稿仅写 `*.failed_ledger.json` 不污染下章账本。
   - `style-contract` / `style-route` / `style-compile`：36 位大师 16 维可执行机制契约（`A=5`［`A1=3` + `A2=2`］/ `B1=12` / `B2=19`，全 36 位配备近亲防串味红线与专属改写模板，支持 `--custom-contract` 接入本地编译的自定义 16D 契约），`--pressure high`（`draft-diff`/`draft-loop` 中为 `--style-pressure high`）下仅按确定性契约红线生成返工项，配合 `--strict` 返回非零退出码；附带的 16 维域条件校准器（`n=124`，商战阈值 `0.58`/其他域 `0.57`）分层 5 折 CV 总准确率 `86.3%` / 精确率 `100%` / 总召回 `66.0%`（`blindtest/ai` `40.0%` `10/25`，合成商战 AI `92.0%` `23/25`）；全新商战 `zero_touch` holdout 真人误报 `0.0%`（`0/15`，95% CI `0.0%–20.4%`）、合成商战 AI 召回 `100.0%`（`15/15`，95% CI `79.6%–100.0%`）；已触碰开发守卫集 `touched_dev_guard` 总误报 `0.0%`（`0/55`）；坚持 `calibrator_advisory_only=True` 永不阻断。
   - `style-blend`：可执行「骨·肉·味」三家融合契约编译器与分角色质检器（`bone` 主控句法骨架 5 维、`flesh` 主控场景质感 4 维、`flavor` 主控腔调修辞 7 维；自动裁决区间冲突、支持 14 组内置黄金配方与任意三家自由组合，已打通 `writseal brief` / `draft-diff` / `draft-loop`）。

</details>

---

## 三、核心创作资产

- **46 套 `SKILL.md` 进阶技法包**（[`03-进阶Skills完整版/`](03-进阶Skills完整版/)）：
  - **36 位经典作家技法包（17 位全球公版 + 19 位版权期/最严 MIT 清退 `technique_only`，零在世）**：
    - **17 位全球公版作家**：`A1` 母语中文公版 3 位、`A2` 外文公版×全球 70 年公版中译本实测 2 位、`B1` 外文公版源语结构参考 12 位（完整名录见 [`SELECTION.md`](SELECTION.md) 与 [`corpus/COPYRIGHT_AUDIT.md`](corpus/COPYRIGHT_AUDIT.md)）。
    - **19 位版权期及最严 MIT 清退作家（`B2` 级，仅保留 16 维技法约束，0 原文抓取）**：版权判定依据见 [`corpus/COPYRIGHT_AUDIT.md`](corpus/COPYRIGHT_AUDIT.md)。
  - **10 套故事与语言底层工具**：总纲 [`story-chinese-ai-logic`](03-进阶Skills完整版/story-chinese-ai-logic/SKILL.md) + `story-blueprint`、`story-continuity`、`story-dialogue-voice`、`story-fresh-editor`、`story-narrative-subtext`、`story-opening-hook`、`story-review`、`story-scene-polish`、`story-short-write`。
- **45 张小白复制即用指令卡**（[`01-小白复制即用指令卡/`](01-小白复制即用指令卡/)）：通用与审校卡（`01`–`10`）＋ [`8大黄金混合配方卡/`](01-小白复制即用指令卡/8大黄金混合配方卡/) ＋ [`27 张单人大师指令卡`](01-小白复制即用指令卡/新增11位大师单人指令卡/)（目录保留历史命名 `新增11位大师单人指令卡/`，含 27 位单人大师卡；其余 9 位核心作家已覆盖于通用卡、8 大混合配方卡与 `03-进阶Skills完整版/` 全 36 位 SKILL.md）。
- **快速导览**：[新手 30 秒上手](00-必看使用说明（新手30秒上手）.md) · [选型指南（含 14 套配方与全 36 位豁免表）](SELECTION.md) · [润色闭环](docs/polish-workflow.md) · [兼容性说明](COMPATIBILITY.md)

---

## 四、诚实能力边界

- **分数 `< 30` 只说明没踩词表，不代表读起来不像 AI**，最终必须由真人通读；不建议追 `< 10` 刷分（Goodhart 风险）。
- 静态词表与结构规则**抓不住「零套话、无结构套路、仅语义平淡流水账」的白描 AI**（仓内 `blindtest/ai` 实测召回 **`60.0%`，`15/25`，95% Wilson CI `40.7%–76.6%`**；漏报 **`40.0%`，`10/25`，95% CI `23.4%–59.3%`**）。
- 仓内 95 篇真人守卫实测 **`0/95` 误报**（95% Wilson CI `0.0%–3.9%`；极简白描 10 篇全部 `flat_sketch_ai = 0.0`），但属于**仓内防回归守卫**，不承诺全域无误报，建议用你自己的真实手稿做小规模盲测。
- **语言与字形边界**：内置词表与感官库目前仅覆盖**简体中文（`zh-Hans`）**，繁体中文（`zh-Hant`）与英文文本不保证规则覆盖率（0 命中不会触发误报）。
- **数据集边界**：**严禁将公开数据集表现包装为中文小说检测准确率**；检测输出内置四条硬护栏（风险分数≠AI生成概率、统计特征≠文学质量、高风险≠作者使用AI证据、低风险≠人工创作证明）。

<details>
<summary><b>展开查看：Layer 1.5 统计探针、外部数据集消融与 17 位全球公版定量基线详情</b></summary>

- **定位与特征隔离**：Layer 1.5（`ai_fixed/data/flat_sketch_model.json`，`111.3 KB`，SHA-256 前 16 位 `f86f09852a82b35a`）仅作为**可选、永不阻断的统计辅助探针**（`advisory_only=True`），采用「5,796 词去元话术稀疏字符 2/3-gram L2 逻辑回归」。模型关闭了文风混入权重（`stylo_blend=0.0`）与心理模板加权（`psych_wrap_boost=0.0`），剔除了单标签混淆语料 `AnxForever`，并剪除 `306` 个元话术/元数据 n-gram。
- **未见现代网文长章实测（五套基准中的 Suite 5）**：在 60 篇未见现代网文长章（`wdndev/webnovel-chinese`）+ 60 篇 `DetectRL-X Novel` 测试样本上，Layer 1 完整章人类触发率为 `15.0%`（`9/60`、`F1=0.1842`；988 字等长切片下为 `28.33%`，`17/60`）；Layer 1.5 完整章人类误报保持 **`0/60`（`0.00%`）**、AI 召回 **`78.33%`（`47/60`，`F1=0.8785`）**；988 字等长切片保持 **`0/60`（`0.00%` FPR）**。人工分级双盲协议见 `benchmarks/graded_blind_review.py`（当前 `human_reviewers_submitted=0`、`human_blind_review_completed=false`）。
- **多源同域训练与零重叠校验（`benchmarks/source_bias_audit_v222.json`）**：融合 `DetectRL-X` + `johnson/AI-writing-detector-dataset` + `HC3-Chinese`，共 `27,700` 条训练行，来源与标签相关性 `Cramér's V == 0.0000`（无来源偏差）、与盲测集重叠 `0` 行；在 `12,514` 篇配对测试集上总体 **P=99.75% / R=62.76% / F1=0.7704 / FPR=0.16%**（中文小说 `Novel` 子集 **P=100.0% / R=76.80% / FPR=0.00%**）；在去重后的外部 `AnxForever` 测试集（`5,772` 篇）上召回 **`36.00%`（FPR `0.22%`）**，外部 `webnovel-chinese` 保持 **`0/150`（`0.00%`）**。
- **公版作家定量基线与零误报守卫**：基于 `zh.wikisource.org` 与 Project Gutenberg 官方公版源构建 6 维定量文风基线（覆盖母语中文公版原著、全球 70 年公版中译本及外国公版原著），19 位版权期及最严 MIT 清退作家严格执行 `technique_only`（0 抓取）。

</details>

---

## 五、Skills vs 无 Skills：A/B 验证框架

仓库内置零依赖 [`ab_eval.py`](ab_eval.py)（详见 [`docs/ab-evaluation.md`](docs/ab-evaluation.md)），支持离线对照与本地/远端 API 盲评：

```bash
python3 -B ab_eval.py \
  --raw examples/ab_eval/00_raw_ai.txt \
  --no-skills examples/ab_eval/01_no_skills_rewrite.txt \
  --with-skills "your_with_skills.txt"
```

---

## 六、测试与自检

```bash
python3 -B -W error -m unittest discover -v -s ai_fixed -p "test_*.py"
python3 -B -m ai_fixed.pipeline author-check --strict --check-examples
python3 -B -m ai_fixed.pipeline longform-bench --check-gate
python3 -B benchmarks/run_five_benchmarks.py --check-gate
```

<details>
<summary><b>展开查看：进阶 CLI（仲裁台账 / MCP / 30 章回归 / 匿名双盲 / 语料复现）</b></summary>

```bash
# 语义图谱 + 叙事状态机 + 6D 作家风格基线（请将 ./chapters 替换为你的章节目录）
writseal check --dir examples/novel_chapters --semantic-dry-run --state-check --strict
writseal profile --dir ./reference_works --out author_profile.json
writseal check --dir examples/novel_chapters --author-profile author_profile.json

# 多模型证据聚合审校（需配置 API Key）+ 人工仲裁台账（issue_id 可从 review_manifest.json 中读取）
sepia-lint evaluate --file examples/ab_eval/00_raw_ai.txt --providers openai:gpt-4o,gemini:gemini-2.5-pro \
  --save-manifest review_manifest.json --arbitration-ledger arbitration.json --strict
writseal arbitrate --ledger arbitration.json --issue-id "a1b2c3d4e5f6" --decision intentional --reason "刻意反讽"
writseal reliability --manifests ./manifests_dir --arbitration-ledger arbitration.json --json

# 本地零依赖 MCP Server / Layer 1.5 统计探针 / 写前简报 / 实验性本地困惑度探针（local-ml 需本地运行 Ollama）
writseal mcp --info
writseal detect --file examples/ab_eval/00_raw_ai.txt
writseal brief --dir examples/novel_chapters --next-chapter 4 --focus "角色/线索" --scene-mode transition
writseal local-ml --file examples/ab_eval/00_raw_ai.txt --url http://127.0.0.1:11434 --model qwen2.5:7b --json

# 30 章合成回归基准与匿名双盲同台评测（先将 sheet.csv 分发给 3+ 位评委各自填表保存为 r1.csv r2.csv r3.csv）
writseal longform-bench --check-gate
writseal blind-pack --use-builtin-demo --out-csv sheet.csv --out-md packet.md --key-out key.json
writseal blind-score --key key.json --scores r1.csv r2.csv r3.csv

# 分层测试、发布树审计与公开基准复现
python3 -B -W error -m ai_fixed.test_runner --tier all
python3 -B -m ai_fixed.release_audit --check-tree
python3 -B benchmarks/literary_blindtest_v2.py verify-seal
```

</details>

- 版本基线与变更日志见 [`BASELINE.txt`](BASELINE.txt) 与 [`CHANGELOG.md`](CHANGELOG.md)。
