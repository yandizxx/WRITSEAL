# 配置说明（`config/`，v8.2.6）

从 v8.1.0 起，`ai_fixed/sepia_lint.py`（入口命令 `sepia-lint`） 的检测词表、评分权重、判定阈值与 20 位作家参数全部抽离至 `config/`（纯标准库 JSON，零外部依赖）。**默认配置与 v8.1.0 行为保持零变化**；如需按自己的题材或审稿标准调整，直接通过 `--config <你的JSON文件>` 传入局部覆盖即可，无需改源码。

## 文件清单

| 文件 | 作用 |
| --- | --- |
| `config/lint_config.json` | 5 类 AI 味检测正则规则、语言 AI 味权重、四维工艺权重、判定阈值 |
| `config/authors_config.json` | 20 位作家提示词重量分级（减法型/结构型/语感意象型）、路由画像与 8 套混合配方 |

## 字段说明（`lint_config.json`）

| 字段 | 默认值 | 含义与校验约束 |
| --- | --- | --- |
| `score_weights` | `cliche: 40`, `emotion_label: 25`, `metaphor_abuse: 10`, `ending_sublimation: 10`, `parallelism_pileup: 5`, `rhythm_uniformity: 10` | 语言 AI 味 6 项权重上限（均为非负数，总和需 > 0） |
| `four_dim_weights` | `language_clean: 35`, `character: 25`, `plot: 20`, `narrative: 20` | 四维工艺综合分权重（均为非负数，总和需 > 0） |
| `thresholds.rework_threshold` | `30.0` | AI 味返工判定阈值（0~100）；高于该值判为 `需返工` |
| `thresholds.aphorism_cap_per_1k` | `10.0` | 警句密度硬上限（次/千字，非负） |
| `thresholds.short_slop_max_chars` | `160` | 短文本高密度套话加权生效的最大字数（>= 1） |
| `thresholds.short_slop_min_density` | `12.0` | 短文本套话密度触发阈值（次/千字，非负） |
| `thresholds.four_layer_min_long_chars` | `800` | 中文四层连词密度/时间线性度启用硬判分的最小字数（>= 1） |
| `rule_patterns` | 20 条内置规则 | 全量替换基础规则时使用；每条须含 `category`/`label`/`pattern`/`suggestion`，且须至少保留 1 条 `emotion_label` |
| `extra_rule_patterns` | `[]` | 在保留全部 20 条默认规则的前提下**追加**自定义规则（推荐用法） |

## 使用方式（`--config` 局部覆盖）

新建一个仅包含你要修改字段的 JSON 文件，例如 `my_strict.json`：

```json
{
  "thresholds": {
    "rework_threshold": 15.0
  },
  "extra_rule_patterns": [
    {
      "category": "cliche",
      "label": "自定义禁用词",
      "pattern": "宿命感|破碎感",
      "suggestion": "删掉抽象标签词，改写具体物件与身体动作"
    }
  ]
}
```

在任意支持的子命令（`scan` / `stats` / `score` / `compare` / `route` / `polish`）中传入 `--config`：

```bash
python3 -B -m ai_fixed.sepia_lint score --file examples/00_orig_107.txt --config my_strict.json
python3 -B -m ai_fixed.sepia_lint scan --file draft.txt --config my_strict.json
python3 -B -m ai_fixed.sepia_lint polish --file draft.txt --config my_strict.json
```

## 坏配置校验

若传入不存在的文件、JSON 语法错误、负数权重、未知字段、超范围阈值或非法正则表达式，CLI 会直接向 `stderr` 输出带 `[CONFIG ERROR]` 前缀的清晰错误并以退出码 `2` 结束，不会静默吞错或抛出原始堆栈。

### v8.1.0 新增配置字段说明

- `category_labels.sentence_structure`：句式结构特征中文展示名（覆盖不是…而是嵌套、空洞总结、副词堆砌、跨句过渡词清单、跨句清单罗列、句式重复 6 类）。
- `thresholds.flat_sketch_max_score`（默认 `15.0`，范围 `0~100`）：平铺白描检测单结构缺陷扣分上限，不可单独越过 `30.0` 返工阈值。
- `thresholds.flat_sketch_stacked_max_score`（默认 `30.0`，范围 `0~100`，且须 `>= flat_sketch_max_score`）：同时命中 `2+` 真正通用结构缺陷时的叠加上限。

### v8.2.6 密度标定与短样本阈值字段（均支持 `--config` 覆盖）

- `thresholds.attention_density_per_1k`（默认 `1.5`，非负且须 `<= rework_density_per_1k`）：长文本提示关注密度线（次/千字，仅提示行号，不触发 `--strict` 退出码）。
- `thresholds.rework_density_per_1k`（默认 `3.0`，非负）：长文本建议人工复核密度线（次/千字，需同时满足命中数 `>= short_min_hits`）。
- `thresholds.min_score_chars`（默认 `200`，整数 `>= 1`）：低于该字数的样本不算 0–100 参考分与千字密度。
- `thresholds.short_min_hits`（默认 `2`，整数 `>= 1`）：短文本触发「建议人工复核」与长文本密度触发的最小绝对命中条数。
