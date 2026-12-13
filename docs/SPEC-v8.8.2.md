# WRITSEAL v8.8.2 规格说明（架构解耦与减熵）

## 目标（1+2 组合：常规解耦 + 反转做减法）
1. **不可变 `LintConfig`（消除全局可变状态污染）**
   - 在 `ai_fixed/config_loader.py` 引入冻结不可变数据类 `LintConfig` 与工厂函数 `build_lint_config(override_path=None) -> LintConfig`。
   - `sepia_lint.scan_text` / `compute_stats` / `compute_score` / `resolve_style_guidance` / `scan_lifestyle_brand_advisory` 全部支持显式传入 `config: Optional[LintConfig] = None`，不再依赖模块全局变量突变。
   - `pipeline.py`、`evaluator.py` 与 `sepia_lint.py` CLI 子命令彻底移除 `apply_config(override) ... finally: apply_config(None)` 全局状态来回覆写，改为局部构建不可变 `LintConfig` 透传；保留 `apply_config` 作为向后兼容入口。
   - `style_tools.py` 改为实时读取活跃配置，消除 import 时静态快照导致的配置漂移。
2. **清除残留过拟合硬编码正则（减熵）**
   - `sepia_lint.py` 中 `FLASHBACK_MARKER_RE` 删除硬编码年份字面量（`<特定年份字面量>|<特定年份字面量>|<特定年份字面量>|<特定年份字面量>`），替换为通用 `[一二三四五六七八九十百两\d]+年前`。
   - `CHARACTER_REF_RE` 移除特定场景职业硬编码，改为通用中文称谓/姓氏结构。
3. **修复第一人称 `pov_mix` 误报**
   - `_score_dim_narrative` 剔除对白后，先过滤含「我」的固定复合词（`自我|忘我|无我|敌我|你我|你争我夺|我行我素`等）。
   - 第一人称主导叙述（`first_p >= 2` 且 `first_p >= third_p * 0.2`）中，叙述者观察他人使用「他/她」不再误判为视角混杂，仅在出现第三人称内心透视（head-hopping，如「他心里想」「她暗自思忖」）时计入 `pov_mix`。
   - 第三人称主导叙述中若叙述层混入孤立「我」，继续准确计入 `pov_mix` 并给出针对性提示。
4. **提取统一零依赖 `ai_fixed/llm_client.py`**
   - 统一 `ai_fixed/evaluator.py` 与 `ab_eval.py` 的 LLM HTTP 客户端、SSRF 校验（禁 3xx 重定向、公网/环回白名单、IPv4-mapped/Zone-ID、`socket.getaddrinfo` 解析校验）、模型名正则校验、指数退避重试与多厂商响应解析（`openai` / `deepseek` / `openai_compatible` / `anthropic` / `gemini`）。
   - `evaluator.py` 保留内部安全辅助函数导出以保持 100% 向后兼容；`ab_eval.py` 自动继承完整 SSRF 与无重定向防线。

## 验收门禁
- 全套 `unittest` 零失败（`-B -W error`），含 `test_16` 动态复杂度/AST 重复键/配置字节同步校验。
- 新增 `v8.8.2` 专项回归测试：不可变 `LintConfig` 隔离性、第一人称/第三人称 `pov_mix` 边界、`llm_client` 统一安全校验、过拟合正则清除验证。
- 95 篇人类基准样本误报率保持 `0/95`，全仓私人敏感词扫描命中 `0`。
