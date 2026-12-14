# WRITSEAL 200+ 跨题材真实语料众包与半自动盲标指南

> 目标：在零版权侵权、零数据污染、零确认偏误的前提下，协同社区作者与编辑构建 $\ge 200$ 条真实中文小说跨章节困难案例，解锁 `WRITSEAL v3.0.0` 外部实证门禁（`writseal benchmark-v2 --check-v3-gate`）。

## 1. 合法语料白名单（仅限以下三类来源）

1. **`public_domain_classic`**：中国古典公版章回小说与已入公版近现代名著（须确认著作权保护期已届满）。
2. **`cc_licensed`**：明确采用 CC-BY-4.0 / CC0 等开放协议发布的多题材中文作品。
3. **`author_contributed`**：作者本人自愿签署 CC-BY-4.0 授权提交的原创 2–5 章片段（严禁提交未经授权的在版权网文）。

## 2. 四步零污染双盲流水线（`writseal annotate`）

### 第一步：入池切分与防污染校验（`ingest`）
将单部授权作品的连续章节（`.txt`/`.md`）放入目录后运行：

```bash
writseal annotate ingest \
  --input-dir ./raw_chapters/work_alpha \
  --out ./work/blind_tasks.jsonl \
  --work-id work_alpha \
  --author-id author_001 \
  --genre xianxia \
  --split dev_set \
  --origin author_contributed \
  --license CC-BY-4.0 \
  --window-size 2 --stride 2 --min-chars 400
```

- **硬防线**：同一 `author_id` 或 `work_id` 严禁同时进入 `dev_set` 与 `sealed_holdout`；任意重复章节 `SHA-256` 自动跳过；**绝不附带任何 WRITSEAL 预测结果**。

### 第二步：双盲工作包分发（`dispatch`）

```bash
writseal annotate dispatch \
  --tasks ./work/blind_tasks.jsonl \
  --out-dir ./work/packets_batch01 \
  --annotator-a editor_lin \
  --annotator-b editor_chen
```

- 系统自动剥离所有路由提示，生成 `packet_editor_lin.jsonl`、`packet_editor_chen.jsonl` 与 `REVIEW_GUIDE.md`。
- 两位标注员在**互不可见、且不看 WRITSEAL 任何输出**的前提下独立填写：`difficulty_tags`、`expected_entities`、`forbidden_entities`、`expected_advisory_types`、`forbidden_advisory_types` 与布尔值 `positive`。

### 第三步：一致性合并与第三人仲裁（`adjudicate`）

```bash
# 初次合并：输出已达成共识的案例，并将分歧案例导出至 disagreements.jsonl
writseal annotate adjudicate \
  --tasks ./work/blind_tasks.jsonl \
  --ann-a ./work/packets_batch01/packet_editor_lin.jsonl \
  --ann-b ./work/packets_batch01/packet_editor_chen.jsonl \
  --out ./work/annotated_v2.jsonl \
  --disagreements-out ./work/disagreements.jsonl

# 第三位资深编辑完成 disagreements.jsonl（填写独立 adjudicator_id 与定稿标注）后复核合并：
writseal annotate adjudicate \
  --tasks ./work/blind_tasks.jsonl \
  --ann-a ./work/packets_batch01/packet_editor_lin.jsonl \
  --ann-b ./work/packets_batch01/packet_editor_chen.jsonl \
  --adjudications ./work/disagreements.jsonl \
  --out ./work/annotated_v2.jsonl
```

- **铁律**：仅当两位独立初标员完全一致，或由第三位独立编辑（`adjudicator_id` 不同于两位初标员）仲裁定稿时，案例才会被标记为 `human_verified = true`；未解决分歧自动保持 `human_verified = false`，无法绕过 `v3.0.0` 门禁。

### 第四步：配额缺口看板与门禁验收（`progress` + `benchmark-v2`）

```bash
# 查看 5 大题材 / 8 类困难标签 / dev vs holdout / 难负样本比例 / Cohen's kappa 实时缺口
writseal annotate progress --dataset ./work/annotated_v2.jsonl

# 运行完整 Schema 与 v3.0.0 严格准入门禁
writseal benchmark-v2 --dataset ./work/annotated_v2.jsonl --check-v3-gate --json
```

## 3. 社区投稿方式

欢迎作者与编辑直接通过 GitHub Issue 表单「Semantic Benchmark 2.0 真实语料投稿」或 Pull Request 提交经脱敏与授权确认的章节片段。
