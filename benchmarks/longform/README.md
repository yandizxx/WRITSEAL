# WRITSEAL Long-Form Regression Benchmark (`dev_set` vs `holdout_set`)

本目录为 WRITSEAL 三层流水线（Layer 1 核心密度门禁 + Layer 2 跨章连贯性账本）的可复现长篇回归基准套件，全部样本为 100% 原创无版权、无隐私合成多章微长篇（共 8 组 24 章）。

## 纪律边界
- `dev_set/`（4 组 12 章）：用于开发期回归验证与阈值调试。
- `holdout_set/`（4 组 12 章）：封存泛化集，**严禁**针对 `holdout_set` 的词句、人名或数值做硬编码或过拟合调参。

## 运行方式
```bash
python3 -B benchmark_longform.py --json --check-gate
```

## 2,000+ 字/章程序化吃书故障注入基准（`ai_fixed/longform_injector.py`）

- `benchmark_longform.py --check-gate` 默认同步运行 7 组 × 3 章（共 21 长章、单章 `>= 2,000` 可见字符）的纯原创长篇基线与 6 类确定性故障注入（`timeline_conflict`、`underage_action_conflict`、`valuation_scale_conflict`、`store_status_conflict`、`store_ledger_regression`、`prop_or_wardrobe_shift`），并按精确故障类型断言 `ExactTypeRecall = 1.0` 与 `FPR = 0.0`。
