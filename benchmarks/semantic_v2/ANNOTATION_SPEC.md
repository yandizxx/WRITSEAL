# WRITSEAL Semantic Benchmark 2.0 — 200+ 困难案例标注规范与准入门禁

> 版本：`schema_version: "2.0"`（对应 WRITSEAL `v2.6.0+` 与 `v3.0.0` 外部实证门禁）
> 核心原则：**零自欺、零数据污染、零版权侵权**。框架与种子示例随仓库发布，但 `v3.0.0` 准入门禁（`--check-v3-gate`）要求必须使用 **$\ge 200$ 条真实人工标注且经双盲复核的文本**，系统会自动拒绝将合成种子样本充当真实基准。

## 1. 目标配额与切分规则（`200+` 困难案例）

| 维度 | 最低准入配额 | 说明 |
| :--- | :--- | :--- |
| **总案例数** | $\ge 200$ 条 | 每条包含 $2$–$5$ 章连续或交错章节，单案总字数建议 $1,500$–$12,000$ 中文字 |
| **开发集（`dev_set`）** | $\ge 120$ 条 | 允许用于误差分析与规则迭代 |
| **封存测试集（`sealed_holdout`）** | $\ge 80$ 条 | **严格封存**，仅在版本冻结前跑最终评测；禁止用于调参 |
| **跨题材覆盖（5 大题材）** | 每类 $\ge 30$ 条 | `xianxia`（仙侠玄幻）、`urban_suspense`（都市悬疑）、`historical_political`（历史权谋）、`scifi_cyber`（科幻赛博）、`literary_realism`（现实文学） |
| **困难现象标签（8 类）** | 每类 $\ge 20$ 条 | 见第 2 节标签体系，每条案例可标注 $1$–$3$ 个困难标签 |
| **难负样本（Hard Negatives）** | $\ge 35\%$ 案例 | 表面看似矛盾但实际合理的对照样本（回忆杀、不可靠叙述、否定表述、刻意变奏、同姓别名） |

### 零污染铁律
- `dev_set` 与 `sealed_holdout` 必须来自**不同作品/不同作者**，且由评测框架强制校验 `case_id` 与章节正文 `SHA-256` 零重合。
- `provenance.origin` 仅允许 `public_domain_classic`（公版名著）、`cc_licensed`（CC 协议授权）或 `author_contributed`（作者授权原创），严禁抓取未授权在版权网文。

## 2. 困难现象标签体系（`difficulty_tags`）

1. `multi_character_coref`：多人物同场代词指代（含单前指与多前指歧义对照）。
2. `multi_thread_interleave`：双线/多线并行叙事，人物跨章节分头行动。
3. `multi_timeline_flashback`：倒叙、插叙、多时间轴切换与回忆豁免边界。
4. `relationship_reversal`：人物结盟/反目/背叛/和解状态迁移（含“并未反目”等否定难负样本）。
5. `knowledge_boundary_leak`：信息差与认知边界泄露（对某人隐瞒后未获知却提前引用）。
6. `unreliable_narrator`：不可靠叙述者视角导致的表层自相矛盾（应豁免而非误报）。
7. `alias_homonym_trap`：绰号、官职、姓氏简称与同姓非实体干扰词。
8. `hard_negative_clean`：结构复杂但逻辑自洽的零矛盾对照案例（用于测 FPR）。

## 3. JSONL 数据格式（每行 1 条 JSON）

```json
{
  "schema_version": "2.0",
  "case_id": "v2_urban_001",
  "split": "dev_set",
  "genre": "urban_suspense",
  "difficulty_tags": ["multi_character_coref", "knowledge_boundary_leak"],
  "provenance": {
    "origin": "author_contributed",
    "license": "CC-BY-4.0",
    "human_verified": true,
    "annotators": ["ann_01", "ann_02"]
  },
  "unreliable_chapters": [],
  "chapters": [
    {"file": "ch01.txt", "text": "..."},
    {"file": "ch02.txt", "text": "..."}
  ],
  "annotations": {
    "expected_entities": [{"id": "林深", "type": "character"}],
    "forbidden_entities": ["老宅门"],
    "expected_advisory_types": ["knowledge_boundary_leak"],
    "forbidden_advisory_types": ["deceased_character_active"],
    "annotator_a_positive": true,
    "annotator_b_positive": true
  }
}
```

## 4. 双盲人工标注与一致性协议

1. **双人独立标注**：每条案例由两位标注员（`annotator_a`、`annotator_b`）在**不看 WRITSEAL 任何输出**的前提下独立标注：
   - 必填实体表（核心角色/关键道具，排除普通名词）与禁止误抽词表（`forbidden_entities`）；
   - 叙事矛盾类型列表（`expected_advisory_types`）与禁止误报类型（`forbidden_advisory_types`）；
   - 是否存在跨章真实叙事矛盾的二元判定（`annotator_a_positive` / `annotator_b_positive`）。
2. **一致性门槛**：全集双盲标注的 Cohen's $\kappa$ 必须 $\ge 0.80$；分歧案例由第三位资深编辑仲裁定稿后方可置 `provenance.human_verified = true`。
3. **评测指标**：框架统一报告全集、`dev_set`、`sealed_holdout`、5 大题材与 8 类困难标签的 **Precision / Recall / F1 + 95% Wilson CI**、难负样本 **FPR** 与开发/封存集过拟合差值（`dev_f1 - holdout_f1`）。

## 5. 命令行运行方式

```bash
# 1. 在随仓附带的 10 条种子示例上验证标注格式与评测引擎链路
writseal benchmark-v2 --dataset benchmarks/semantic_v2/starter_seed.jsonl --check-schema

# 2. 在真实 200+ 人工标注数据集上运行 v3.0.0 严格准入门禁
writseal benchmark-v2 --dataset /path/to/real_200_annotated.jsonl --check-v3-gate --json
```
