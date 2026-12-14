#!/usr/bin/env python3
"""WRITSEAL v2.19.0 Four-Model Ablation Suite (A / B / C / D) — Pure Python Stdlib.

Compares four strictly isolated models on identical train/val/test splits (seed=42)
under an identical validation FPR constraint (default max_val_fpr=0.010; test set is
NEVER used for threshold tuning):
  - Model A: Char 2/3-gram L2 logistic only
  - Model B: 19-feature stylometric/entropy L2 logistic only
  - Model C: Char 2/3-gram + 19-feature stylometric joint L2 logistic (2-fold OOF fusion)
  - Model D: Char 2/3-gram + 19-feature stylometric + Literary rules (psych_wrap + Layer 1 Core)

Outputs Precision, Recall, F1, FPR, and exact Wilson 95% CIs overall, by source/genre,
by AI model, by CJK text length bucket, and on zero-touch sealed `blindtest/`.
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_fixed import flat_sketch_classifier as fsc  # noqa: E402
from ai_fixed import sepia_lint  # noqa: E402
from benchmarks import train_public_l15 as tpl  # noqa: E402

LENGTH_BUCKETS: Tuple[Tuple[str, int, int], ...] = (
    ("80-299", 80, 299),
    ("300-799", 300, 799),
    ("800-1499", 800, 1499),
    ("1500+", 1500, 10**9),
)


def _length_bucket(cjk_len: int) -> str:
    for name, lo, hi in LENGTH_BUCKETS:
        if lo <= cjk_len <= hi:
            return name
    return "<80"


def compute_binary_metrics(preds: Sequence[Tuple[bool, int]]) -> Dict[str, Any]:
    tp = sum(1 for h, y in preds if y == 1 and h)
    fp = sum(1 for h, y in preds if y == 0 and h)
    fn = sum(1 for h, y in preds if y == 1 and not h)
    tn = sum(1 for h, y in preds if y == 0 and not h)
    prec = tp / float(max(1, tp + fp))
    rec = tp / float(max(1, tp + fn))
    f1 = 2.0 * prec * rec / max(1e-9, prec + rec)
    fpr = fp / float(max(1, fp + tn))
    return {
        "n": len(preds),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(prec, 4),
        "precision_ci": tpl.wilson_ci(tp, tp + fp),
        "recall": round(rec, 4),
        "recall_ci": tpl.wilson_ci(tp, tp + fn),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
        "fpr_ci": tpl.wilson_ci(fp, fp + tn),
    }


def select_threshold_on_val(
    val_scores: Sequence[Tuple[float, int]],
    max_val_fpr: float = 0.010,
) -> Tuple[float, Dict[str, Any]]:
    """Select decision threshold strictly on validation set under max_val_fpr."""
    best_thr = 0.95
    best_f1 = -1.0
    best_m: Dict[str, Any] = {}
    for step in range(30, 97, 2):
        thr = round(step / 100.0, 2)
        m = compute_binary_metrics([(p >= thr, y) for p, y in val_scores])
        if m["fpr"] <= max_val_fpr and m["f1"] > best_f1:
            best_f1 = m["f1"]
            best_thr = thr
            best_m = m
    if best_f1 < 0.0:
        best_m = compute_binary_metrics([(p >= best_thr, y) for p, y in val_scores])
    return best_thr, {"threshold": best_thr, **best_m}


def _fit_joint_c_model(
    train_rows: Sequence[Tuple[str, int, str]],
    top_k: int,
    seed: int,
    max_stylo_rows: int = 3000,
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, float], Dict[str, float], List[float], float]:
    """Fit Model C (2-fold OOF n-gram logit + 19 stylometric features -> L2 logistic)."""
    rng = random.Random(seed)
    pos = [r for r in train_rows if r[1] == 1]
    neg = [r for r in train_rows if r[1] == 0]
    rng.shuffle(pos)
    rng.shuffle(neg)
    half_sub = min(max_stylo_rows // 2, len(pos), len(neg))
    sub = pos[:half_sub] + neg[:half_sub]
    rng.shuffle(sub)

    mid = len(sub) // 2
    b1, w1 = tpl.train_sparse_ngram_sgd(sub[mid:], top_k=min(top_k, 4000), epochs=10, seed=seed)
    b2, w2 = tpl.train_sparse_ngram_sgd(sub[:mid], top_k=min(top_k, 4000), epochs=10, seed=seed + 1)
    m1 = {"bias": b1, "weights": w1}
    m2 = {"bias": b2, "weights": w2}

    feat_names = list(fsc.FEATURE_NAMES) + ["ngram_logit"]
    raw_rows: List[Tuple[Dict[str, float], int]] = []
    for idx, (txt, lbl, _) in enumerate(sub):
        _, st = fsc.extract_statistical_features(txt)
        ng_l, _ = fsc._score_ngram_model(txt, m1 if idx < mid else m2)
        st["ngram_logit"] = ng_l
        raw_rows.append((st, lbl))

    n = len(raw_rows)
    means: Dict[str, float] = {}
    stds: Dict[str, float] = {}
    for fn in feat_names:
        vals = [r[0][fn] for r in raw_rows]
        mu = sum(vals) / float(n)
        sd = max(math.sqrt(sum((v - mu) ** 2 for v in vals) / float(n)), 1e-4)
        means[fn] = mu
        stds[fn] = sd

    x_mat = [[(r[0][fn] - means[fn]) / stds[fn] for fn in feat_names] for r in raw_rows]
    ys = [r[1] for r in raw_rows]
    d = len(feat_names)
    w = [0.0] * d
    b = 0.0
    for _ in range(500):
        gw = [0.0] * d
        gb = 0.0
        for row, y in zip(x_mat, ys):
            err = fsc._sigmoid(sum(wj * xj for wj, xj in zip(w, row)) + b) - y
            gb += err
            for j in range(d):
                gw[j] += err * row[j]
        inv_n = 1.0 / float(n)
        b -= 0.15 * gb * inv_n
        for j in range(d):
            w[j] -= 0.15 * (gw[j] * inv_n + 6.0 * w[j] * inv_n)

    full_b, full_w = tpl.train_sparse_ngram_sgd(train_rows, top_k=top_k, seed=seed)
    stylo_only = fsc.fit_logistic_model(
        [( {k: v for k, v in r[0].items() if k != "ngram_logit"}, r[1]) for r in raw_rows],
        l2=4.0,
        lr=0.12,
        epochs=600,
        pos_weight=1.0,
    )
    return {"bias": full_b, "weights": full_w}, stylo_only, means, stds, w, b


def _eval_model_slices(
    name: str,
    scorer: Callable[[str], bool],
    test_rows: Sequence[Tuple[str, int, str]],
    wn_te: Sequence[str],
    bt_items: Sequence[Tuple[str, str, int, str]],
) -> Dict[str, Any]:
    overall_preds: List[Tuple[bool, int]] = []
    by_src: Dict[Tuple[int, str], List[Tuple[bool, int]]] = collections.defaultdict(list)
    by_len: Dict[str, List[Tuple[bool, int]]] = collections.defaultdict(list)
    for txt, lbl, src in test_rows:
        hit = scorer(txt)
        overall_preds.append((hit, lbl))
        by_src[(lbl, src)].append((hit, lbl))
        by_len[_length_bucket(tpl._cjk_len(txt))].append((hit, lbl))

    per_source: Dict[str, Any] = {}
    for (lbl, src), arr in sorted(by_src.items()):
        if len(arr) < 20:
            continue
        k = sum(1 for h, _ in arr if h)
        n = len(arr)
        per_source[f"{'ai' if lbl == 1 else 'human'}:{src}"] = {
            "count": n,
            "flagged": k,
            "rate": round(k / float(n), 4),
            "wilson_95_ci": tpl.wilson_ci(k, n),
        }

    per_length = {b: compute_binary_metrics(by_len[b]) for b, _, _ in LENGTH_BUCKETS if by_len[b]}
    wn_eval = wn_te[:150]
    wn_fp = sum(1 for t in wn_eval if scorer(t))

    bt_preds: List[Tuple[bool, int]] = []
    bt_sub: Dict[str, List[int]] = collections.defaultdict(lambda: [0, 0])
    for rel, _, lbl, txt in bt_items:
        hit = scorer(txt)
        bt_preds.append((hit, lbl))
        bt_sub[rel][0] += int(hit)
        bt_sub[rel][1] += 1

    return {
        "model_name": name,
        "public_test_overall": compute_binary_metrics(overall_preds),
        "public_test_by_source": per_source,
        "public_test_by_length": per_length,
        "webnovel_heldout_fpr": {
            "samples": len(wn_eval),
            "fp": wn_fp,
            "fpr": round(wn_fp / float(max(1, len(wn_eval))), 4),
            "wilson_95_ci": tpl.wilson_ci(wn_fp, len(wn_eval)),
        },
        "sealed_blindtest": {
            **compute_binary_metrics(bt_preds),
            "per_subfolder": {k: f"{v[0]}/{v[1]}" for k, v in sorted(bt_sub.items())},
        },
    }


def run_ablation(
    data_dir: Path,
    pd_dir: Optional[Path],
    max_val_fpr: float = 0.010,
    top_k: int = 6000,
    seed: int = 42,
) -> Dict[str, Any]:
    bt_hashes, bt_items = tpl.load_blindtest_for_eval(REPO_ROOT / "blindtest")
    train_rows, wn_val, wn_te = tpl.build_balanced_train_rows(data_dir, bt_hashes, pd_dir, seed=seed)
    val_buckets = tpl.load_csv_buckets(data_dir / "val.csv", bt_hashes)
    val_rows = [item for items in val_buckets.values() for item in items]
    val_rows.extend((t, 0, "webnovel_val") for t in wn_val[:150])
    te_buckets = tpl.load_csv_buckets(data_dir / "test.csv", bt_hashes)
    test_rows = [item for items in te_buckets.values() for item in items]

    ng_mdl, stylo_mdl, c_means, c_stds, c_w, c_b = _fit_joint_c_model(train_rows, top_k=top_k, seed=seed)
    c_feats = list(fsc.FEATURE_NAMES) + ["ngram_logit"]
    l1_cfg = sepia_lint.load_runtime_config()

    def prob_a(txt: str) -> float:
        return fsc._sigmoid(fsc._score_ngram_model(txt, ng_mdl)[0])

    def prob_b(txt: str) -> float:
        _, st = fsc.extract_statistical_features(txt)
        return fsc._sigmoid(fsc._compute_stylo_logit(st, stylo_mdl)[0])

    def prob_c(txt: str) -> float:
        _, st = fsc.extract_statistical_features(txt)
        st["ngram_logit"] = fsc._score_ngram_model(txt, ng_mdl)[0]
        z = c_b + sum(c_w[j] * ((st[fn] - c_means[fn]) / c_stds[fn]) for j, fn in enumerate(c_feats))
        return fsc._sigmoid(z)

    def prob_d(txt: str) -> float:
        _, st = fsc.extract_statistical_features(txt)
        st["ngram_logit"] = fsc._score_ngram_model(txt, ng_mdl)[0]
        z = c_b + sum(c_w[j] * ((st[fn] - c_means[fn]) / c_stds[fn]) for j, fn in enumerate(c_feats))
        pw = float(st.get("psych_wrap_density", 0.0))
        if pw >= 2.0:
            z += min(2.5, 0.35 * pw)
        return fsc._sigmoid(z)

    # Pre-score validation set once per model (never touching test_rows for threshold!)
    val_a = [(prob_a(t), l) for t, l, _ in val_rows]
    val_b = [(prob_b(t), l) for t, l, _ in val_rows]
    val_c = [(prob_c(t), l) for t, l, _ in val_rows]
    val_d = [(prob_d(t), l) for t, l, _ in val_rows]

    thr_a, vm_a = select_threshold_on_val(val_a, max_val_fpr=max_val_fpr)
    thr_b, vm_b = select_threshold_on_val(val_b, max_val_fpr=max_val_fpr)
    thr_c, vm_c = select_threshold_on_val(val_c, max_val_fpr=max_val_fpr)
    thr_d, vm_d = select_threshold_on_val(val_d, max_val_fpr=max_val_fpr)

    def hit_d(txt: str) -> bool:
        if prob_d(txt) >= thr_d:
            return True
        sc = sepia_lint.compute_score(txt, config=l1_cfg)
        return (sc.get("meter") or {}).get("state") == "review_recommended"

    models = {
        "A_char_ngram_only": {
            "val_calibration": vm_a,
            **_eval_model_slices("A_char_ngram_only", lambda t: prob_a(t) >= thr_a, test_rows, wn_te, bt_items),
        },
        "B_stylo_19_only": {
            "val_calibration": vm_b,
            **_eval_model_slices("B_stylo_19_only", lambda t: prob_b(t) >= thr_b, test_rows, wn_te, bt_items),
        },
        "C_ngram_plus_stylo_19": {
            "val_calibration": vm_c,
            **_eval_model_slices("C_ngram_plus_stylo_19", lambda t: prob_c(t) >= thr_c, test_rows, wn_te, bt_items),
        },
        "D_ngram_stylo_19_plus_literary_rules": {
            "val_calibration": vm_d,
            **_eval_model_slices("D_ngram_stylo_19_plus_literary_rules", hit_d, test_rows, wn_te, bt_items),
        },
    }
    return {
        "protocol": {
            "seed": seed,
            "max_val_fpr": max_val_fpr,
            "train_rows": len(train_rows),
            "train_cjk_chars": sum(tpl._cjk_len(t) for t, _, _ in train_rows),
            "val_rows": len(val_rows),
            "test_rows": len(test_rows),
            "blindtest_rows": len(bt_items),
            "threshold_tuned_on_test": False,
        },
        "models": models,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="WRITSEAL v2.19.0 4-Model Ablation Suite (A/B/C/D).")
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--pd-dir", default=None)
    ap.add_argument("--max-val-fpr", type=float, default=0.010)
    ap.add_argument("--top-k", type=int, default=6000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(REPO_ROOT / "benchmarks" / "ablation_v219_report.json"))
    args = ap.parse_args(argv)

    rep = run_ablation(
        data_dir=Path(args.data_dir),
        pd_dir=Path(args.pd_dir) if args.pd_dir else None,
        max_val_fpr=args.max_val_fpr,
        top_k=args.top_k,
        seed=args.seed,
    )
    out_p = Path(args.out)
    out_p.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for k, m in rep["models"].items():
        pub = m["public_test_overall"]
        bt = m["sealed_blindtest"]
        print(
            f"{k:38s} | thr={m['val_calibration']['threshold']:.2f} "
            f"| TEST P={pub['precision']:.4f} R={pub['recall']:.4f} F1={pub['f1']:.4f} FPR={pub['fpr']:.4f} "
            f"| BLINDTEST R={bt['recall']:.4f} ({bt['tp']}/25) FPR={bt['fpr']:.4f} ({bt['fp']}/115)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
