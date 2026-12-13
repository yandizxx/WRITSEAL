# Changelog

仅记录已实装并交付的真实变更，不包含未落地的规划项。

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
