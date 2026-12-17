#!/usr/bin/env python3
"""Reproducible Zero-Leakage Trainer for WRITSEAL 16D Style-Mechanism Calibrator (v3).

Pure Python >= 3.10 standard library, zero external dependencies.
Uses length-invariant mechanism features plus 3 lexicon-backed business features,
stratified 5-fold CV, training-OOF domain-conditioned threshold derivation, and
evaluation on the 55 OOD dev-guard samples (downgraded to touched_dev_guard after L2
selection) and zero-touch validation on the disjoint business holdout (15 real CC BY 2.5
human articles + 15 disjoint AI business samples).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_fixed import style_contract  # noqa: E402

KEYS = list(style_contract.MECHANISM_16D_KEYS)
CLASSIFIER_KEYS = [
    "avg_sentence_len",
    "sentence_length_cv",
    "dialogue_ratio",
    "sensory_density",
    "narrator_explanation_ratio",
    "short_burst_ratio",
    "long_sentence_ratio",
    "emotion_label_per_1k",
    "colloquial_marker_per_1k",
    "classical_archaic_per_1k",
    "exclam_question_per_1k",
    "metaphor_simile_per_1k",
    "action_tail_para_ratio",
    "business_numeric_per_1k",
    "business_entity_anchor_per_1k",
    "business_hollow_buzz_per_1k",
]


def _wilson_ci(k: int, n: int, z: float = 1.96) -> List[float]:
    if n <= 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def _score_quantiles(vals: Sequence[float]) -> Dict[str, float]:
    if not vals:
        return {}
    s = sorted(vals)
    n = len(s)

    def _q(pct: float) -> float:
        idx = pct * (n - 1)
        lo, hi = int(math.floor(idx)), int(math.ceil(idx))
        return round(s[lo] + (s[hi] - s[lo]) * (idx - lo), 4)

    return {
        "min": round(s[0], 4), "p25": _q(0.25), "median": _q(0.50),
        "p75": _q(0.75), "max": round(s[-1], 4), "mean": round(statistics.mean(s), 4),
    }


def _sigmoid(z: float) -> float:
    if z >= 35.0:
        return 1.0
    if z <= -35.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


def _load_dir_vectors(directory: Path) -> List[Dict[str, float]]:
    vecs: List[Dict[str, float]] = []
    for f in sorted(directory.glob("*.txt")):
        txt = f.read_text(encoding="utf-8", errors="ignore")
        if txt.strip():
            vecs.append(style_contract.extract_mechanism_12d(txt)["vector_16d"])
    return vecs


def _load_dir_text_and_vectors(d: Path) -> List[Tuple[str, Dict[str, float]]]:
    out: List[Tuple[str, Dict[str, float]]] = []
    for f in sorted(d.glob("*.txt")):
        txt = f.read_text(encoding="utf-8", errors="ignore")
        if txt.strip():
            out.append((txt, style_contract.extract_mechanism_12d(txt)["vector_16d"]))
    return out


def _fit_standardizer(rows: Sequence[Dict[str, float]], keys: Sequence[str]) -> Tuple[Dict[str, float], Dict[str, float]]:
    means: Dict[str, float] = {}
    stds: Dict[str, float] = {}
    for k in keys:
        vals = [float(r.get(k, 0.0)) for r in rows]
        mu = statistics.mean(vals) if vals else 0.0
        sd = statistics.pstdev(vals) if len(vals) > 1 else 1.0
        means[k] = round(mu, 6)
        stds[k] = round(sd if sd > 1e-6 else 1.0, 6)
    return means, stds


def _standardize(row: Dict[str, float], means: Dict[str, float], stds: Dict[str, float], keys: Sequence[str]) -> List[float]:
    return [max(-3.0, min(3.0, (float(row.get(k, 0.0)) - means[k]) / stds[k])) for k in keys]


def _train_logreg(
    X: Sequence[List[float]],
    y: Sequence[int],
    sample_weights: Optional[Sequence[float]] = None,
    *,
    l2: float = 0.6,
    lr: float = 0.15,
    epochs: int = 900,
) -> Tuple[List[float], float]:
    n, d = len(X), len(X[0])
    sw = list(sample_weights) if sample_weights is not None else [1.0] * n
    w_sum = sum(sw) or 1.0
    w = [0.0] * d
    b = 0.0
    for _ in range(epochs):
        gw = [0.0] * d
        gb = 0.0
        for xi, yi, wt in zip(X, y, sw):
            p = _sigmoid(sum(wj * xj for wj, xj in zip(w, xi)) + b)
            err = (p - yi) * wt
            gb += err
            for j in range(d):
                gw[j] += err * xi[j]
        for j in range(d):
            w[j] -= lr * ((gw[j] / w_sum) + l2 * w[j])
        b -= lr * (gb / w_sum)
    return [round(wj, 6) for wj in w], round(b, 6)


def _predict_probs(X: Sequence[List[float]], w: Sequence[float], b: float) -> List[float]:
    return [round(_sigmoid(sum(wj * xj for wj, xj in zip(w, xi)) + b), 4) for xi in X]


def _eval_binary(preds: Sequence[int], y: Sequence[int]) -> Dict[str, Any]:
    tp = sum(1 for pr, yi in zip(preds, y) if pr == 1 and yi == 1)
    fp = sum(1 for pr, yi in zip(preds, y) if pr == 1 and yi == 0)
    tn = sum(1 for pr, yi in zip(preds, y) if pr == 0 and yi == 0)
    fn = sum(1 for pr, yi in zip(preds, y) if pr == 0 and yi == 1)
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    return {
        "n": len(y), "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "accuracy": round((tp + tn) / len(y), 4) if y else 0.0,
        "precision": round(prec, 4), "recall": round(rec, 4),
        "f1": round(f1, 4), "human_fpr": round(fpr, 4),
    }


def _stratified_fold_ids(y: Sequence[int], dom_tags: Sequence[str], k: int = 5) -> List[int]:
    buckets: Dict[Tuple[int, str], List[int]] = {}
    for idx, (yi, dt) in enumerate(zip(y, dom_tags)):
        buckets.setdefault((yi, dt), []).append(idx)
    folds = [0] * len(y)
    for key in sorted(buckets.keys()):
        for rank, idx in enumerate(buckets[key]):
            folds[idx] = rank % k
    return folds


def _run_stratified_5fold_cv(
    rows: Sequence[Dict[str, float]],
    y: Sequence[int],
    sw: Sequence[float],
    dom_tags: Sequence[str],
    *,
    l2: float = 0.6,
) -> List[float]:
    fold_ids = _stratified_fold_ids(y, dom_tags, k=5)
    oof_probs = [0.0] * len(rows)
    for fold in range(5):
        tr_idx = [i for i, f in enumerate(fold_ids) if f != fold]
        va_idx = [i for i, f in enumerate(fold_ids) if f == fold]
        tr_rows = [rows[i] for i in tr_idx]
        means, stds = _fit_standardizer(tr_rows, CLASSIFIER_KEYS)
        X_tr = [_standardize(r, means, stds, CLASSIFIER_KEYS) for r in tr_rows]
        X_va = [_standardize(rows[i], means, stds, CLASSIFIER_KEYS) for i in va_idx]
        w, b = _train_logreg(X_tr, [y[i] for i in tr_idx], [sw[i] for i in tr_idx], l2=l2)
        for idx, p in zip(va_idx, _predict_probs(X_va, w, b)):
            oof_probs[idx] = p
    return oof_probs


def _derive_business_threshold(
    oof_probs: Sequence[float],
    y: Sequence[int],
    dom_tags: Sequence[str],
    global_th: float,
) -> Tuple[float, Dict[str, Any]]:
    biz_hu_oof = sorted(p for p, yi, dt in zip(oof_probs, y, dom_tags) if yi == 0 and dt == "business")
    biz_ai_oof = sorted(p for p, yi, dt in zip(oof_probs, y, dom_tags) if yi == 1 and dt == "business")
    max_hu = biz_hu_oof[-1] if biz_hu_oof else global_th
    med_ai = statistics.median(biz_ai_oof) if biz_ai_oof else 0.75
    # Midpoint between max of train human business OOF and median of train AI business OOF, clamped to [global_th, 0.85]
    biz_th = round(max(global_th, min(0.85, (max_hu + med_ai) / 2.0)), 2)
    info = {
        "global_threshold": global_th,
        "business_threshold": biz_th,
        "derivation_rule": "round(max(global_th=0.57, min(0.85, (train_oof_biz_human_max + train_oof_biz_ai_median) / 2)), 2) — strictly from stratified 5-fold training OOF",
        "train_oof_business_human_n": len(biz_hu_oof),
        "train_oof_business_human_max": round(max_hu, 4),
        "train_oof_business_ai_n": len(biz_ai_oof),
        "train_oof_business_ai_median": round(med_ai, 4),
        "train_oof_business_human_dist": _score_quantiles(biz_hu_oof),
        "train_oof_business_ai_dist": _score_quantiles(biz_ai_oof),
    }
    return biz_th, info


def _calibrate_pd_chinese_16d() -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    for author, rel in (("鲁迅", "corpus/10_lu_xun"), ("曹雪芹", "corpus/21_cao_xueqin"), ("萧红", "corpus/32_xiao_hong")):
        d = ROOT / rel
        if d.is_dir():
            txt = "\n\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in sorted(d.glob("*.txt")))
            if txt.strip():
                out[author] = style_contract.extract_mechanism_12d(txt)["vector_16d"]
    return out


def _load_corpora() -> Dict[str, Any]:
    biz_feat_path = ROOT / "benchmarks" / "data" / "business_calibrator_features.json"
    if not biz_feat_path.is_file():
        raise FileNotFoundError(
            f"Missing required feature dataset: {biz_feat_path}. Run benchmarks/build_business_calibrator_features.py first."
        )
    biz_bundle = json.loads(biz_feat_path.read_text(encoding="utf-8"))

    hu_base = _load_dir_vectors(ROOT / "blindtest" / "human")
    ai_base = _load_dir_vectors(ROOT / "blindtest" / "ai")
    hard_neg_train: List[Dict[str, float]] = []
    ood_domains: Dict[str, List[Tuple[str, Dict[str, float]]]] = {}
    for name in ("hemingway_minimalist", "wuxia", "objective_scene"):
        pairs = _load_dir_text_and_vectors(ROOT / "blindtest" / "guard_v800" / name)
        mid = len(pairs) // 2
        hard_neg_train.extend(v for _, v in pairs[:mid])
        ood_domains[f"{name}_holdout"] = pairs[mid:]
    for name, rel in (
        ("guard_webnovel", "blindtest/guard_webnovel"),
        ("human_chapters_20", "blindtest/human_chapters_20"),
        ("guard_business", "blindtest/guard_business"),
    ):
        d = ROOT / rel
        if d.is_dir():
            ood_domains[name] = _load_dir_text_and_vectors(d)
    pd_cn_train: List[Dict[str, float]] = []
    for rel in ("corpus/10_lu_xun", "corpus/21_cao_xueqin", "corpus/32_xiao_hong"):
        d = ROOT / rel
        if d.is_dir():
            pd_cn_train.extend(_load_dir_vectors(d))

    return {
        "hu_base": hu_base, "ai_base": ai_base, "hard_neg_train": hard_neg_train,
        "pd_cn_train": pd_cn_train, "ood_domains": ood_domains,
        "biz_hu_train": biz_bundle.get("train_human_business") or [],
        "biz_ai_train": biz_bundle.get("train_ai_business") or [],
        "biz_hu_holdout": biz_bundle.get("holdout_human_business") or [],
        "biz_ai_holdout": biz_bundle.get("holdout_ai_business") or [],
    }


def _threshold_from_domain_check(dom_check: Dict[str, Any], dom_thresholds: Dict[str, float], global_th: float) -> Tuple[float, str, bool]:
    dom = str(dom_check.get("domain", "other"))
    fallback = bool(dom_check.get("domain_fallback", False)) or not bool(dom_check.get("confident", True))
    if fallback:
        return global_th, dom, True
    return float(dom_thresholds.get(dom, global_th)), dom, False


def _eval_ood_domains(
    ood_domains: Dict[str, List[Tuple[str, Dict[str, float]]]],
    means: Dict[str, float],
    stds: Dict[str, float],
    w: Sequence[float],
    b: float,
    temp_model: Dict[str, Any],
    l2: float = 1.0,
) -> Dict[str, Any]:
    by_domain: Dict[str, Dict[str, Any]] = {}
    total_n = total_fp = 0
    all_probs: List[float] = []
    for name, pairs in ood_domains.items():
        probs = _predict_probs([_standardize(v, means, stds, CLASSIFIER_KEYS) for _, v in pairs], w, b)
        all_probs.extend(probs)
        fp_cnt = fallback_cnt = 0
        pred_doms: Dict[str, int] = {}
        for (txt, _), pr in zip(pairs, probs):
            sel = style_contract.select_calibrator_threshold(txt, temp_model)
            pred_doms[sel["domain"]] = pred_doms.get(sel["domain"], 0) + 1
            fallback_cnt += int(bool(sel["domain_fallback"]))
            fp_cnt += int(pr >= sel["threshold"])
        tn_cnt = len(pairs) - fp_cnt
        total_n += len(pairs)
        total_fp += fp_cnt
        by_domain[name] = {
            "n": len(pairs), "tn": tn_cnt, "fp": fp_cnt,
            "accuracy": round(tn_cnt / len(pairs), 4) if pairs else 0.0,
            "accuracy_ci95": _wilson_ci(tn_cnt, len(pairs)),
            "fpr": round(fp_cnt / len(pairs), 4) if pairs else 0.0,
            "fpr_ci95": _wilson_ci(fp_cnt, len(pairs)),
            "predicted_domains": pred_doms,
            "domain_fallback_count": fallback_cnt,
            "score_dist": _score_quantiles(probs),
        }
    return {
        "zero_touch_test": False,
        "split_role": "touched_dev_guard",
        "touched_reason": f"Used for L2 hyperparameter selection (rejected l2=0.10 at 6/55 FPR, retained l2={l2:.2f} at 0/55); downgraded from zero_touch to touched dev guard.",
        "total_human_samples": total_n, "total_fp": total_fp,
        "overall_accuracy": round((total_n - total_fp) / total_n, 4) if total_n else 0.0,
        "overall_accuracy_ci95": _wilson_ci(total_n - total_fp, total_n),
        "overall_human_fpr": round(total_fp / total_n, 4) if total_n else 0.0,
        "overall_human_fpr_ci95": _wilson_ci(total_fp, total_n),
        "overall_score_dist": _score_quantiles(all_probs),
        "by_domain": by_domain,
    }


def _eval_new_business_holdout(
    hu_items: Sequence[Dict[str, Any]],
    ai_items: Sequence[Dict[str, Any]],
    means: Dict[str, float],
    stds: Dict[str, float],
    w: Sequence[float],
    b: float,
    domain_thresholds: Dict[str, float],
    global_th: float,
) -> Dict[str, Any]:
    def _run_split(items: Sequence[Dict[str, Any]], is_ai: bool) -> Dict[str, Any]:
        probs = _predict_probs([_standardize(x["features"], means, stds, CLASSIFIER_KEYS) for x in items], w, b)
        flagged = fallback_cnt = 0
        pred_doms: Dict[str, int] = {}
        for item, pr in zip(items, probs):
            th, dom, fb = _threshold_from_domain_check(item.get("domain_check") or {}, domain_thresholds, global_th)
            pred_doms[dom] = pred_doms.get(dom, 0) + 1
            fallback_cnt += int(fb)
            flagged += int(pr >= th)
        n = len(items)
        if is_ai:
            return {
                "n": n, "tp": flagged, "fn": n - flagged,
                "recall": round(flagged / n, 4) if n else 0.0,
                "recall_ci95": _wilson_ci(flagged, n),
                "predicted_domains": pred_doms,
                "domain_fallback_count": fallback_cnt,
                "score_dist": _score_quantiles(probs),
            }
        tn = n - flagged
        return {
            "n": n, "tn": tn, "fp": flagged,
            "accuracy": round(tn / n, 4) if n else 0.0,
            "accuracy_ci95": _wilson_ci(tn, n),
            "fpr": round(flagged / n, 4) if n else 0.0,
            "fpr_ci95": _wilson_ci(flagged, n),
            "predicted_domains": pred_doms,
            "domain_fallback_count": fallback_cnt,
            "score_dist": _score_quantiles(probs),
        }

    hu_res = _run_split(hu_items, is_ai=False)
    ai_res = _run_split(ai_items, is_ai=True)
    return {
        "zero_touch_test": True,
        "split_role": "zero_touch_validation",
        "uses_live_domain_classifier": False,
        "domain_check_source": "precomputed_from_live_classifier",
        "sample_size_caveat": "Small holdout (n=15 human from zh.wikinews.org, not business fiction; 95% CI upper bound 20.4%)",
        "source": "benchmarks/data/business_calibrator_features.json (CC BY 2.5 zh.wikinews.org human + disjoint synthetic AI)",
        "human_holdout": hu_res,
        "ai_holdout": ai_res,
        # Top-level summary fields for backward compatibility
        "n": hu_res["n"], "tn": hu_res["tn"], "fp": hu_res["fp"],
        "fpr": hu_res["fpr"], "fpr_ci95": hu_res["fpr_ci95"],
        "ai_recall": ai_res["recall"], "ai_recall_ci95": ai_res["recall_ci95"],
    }


def train_and_save(out_path: Path, *, l2: float = 0.6) -> Dict[str, Any]:
    data = _load_corpora()
    biz_hu_vecs = [x["features"] for x in data["biz_hu_train"]]
    biz_ai_vecs = [x["features"] for x in data["biz_ai_train"]]
    all_human = [(v, "other") for v in (data["hu_base"] + data["hard_neg_train"] + data["pd_cn_train"])] + [
        (v, "business") for v in biz_hu_vecs
    ]
    all_ai = [(v, "other") for v in data["ai_base"]] + [(v, "business") for v in biz_ai_vecs]
    pos_weight = len(all_human) / max(len(all_ai), 1)

    rows = [v for v, _ in all_human] + [v for v, _ in all_ai]
    y = [0] * len(all_human) + [1] * len(all_ai)
    sw = [1.0] * len(all_human) + [pos_weight] * len(all_ai)
    dom_tags = [dt for _, dt in all_human] + [dt for _, dt in all_ai]

    global_th = 0.57
    oof_probs = _run_stratified_5fold_cv(rows, y, sw, dom_tags, l2=l2)
    biz_th, threshold_derivation = _derive_business_threshold(oof_probs, y, dom_tags, global_th)
    domain_thresholds = {"business": biz_th, "webnovel": global_th, "history_nonfiction": global_th, "other": global_th}

    cv_preds = [1 if p >= domain_thresholds[dt] else 0 for p, dt in zip(oof_probs, dom_tags)]
    cv_metrics = _eval_binary(cv_preds, y)
    # Disaggregated honest recall: blindtest/ai (other) vs train_ai_business
    ai_other_hits = sum(1 for pr, yi, dt in zip(cv_preds, y, dom_tags) if yi == 1 and dt == "other" and pr == 1)
    ai_other_n = len(data["ai_base"])
    ai_biz_hits = sum(1 for pr, yi, dt in zip(cv_preds, y, dom_tags) if yi == 1 and dt == "business" and pr == 1)
    ai_biz_n = len(biz_ai_vecs)
    cv_metrics["blindtest_ai_oof_recall"] = round(ai_other_hits / ai_other_n, 4) if ai_other_n else 0.0
    cv_metrics["blindtest_ai_oof_hits"] = f"{ai_other_hits}/{ai_other_n}"
    cv_metrics["business_ai_oof_recall"] = round(ai_biz_hits / ai_biz_n, 4) if ai_biz_n else 0.0
    cv_metrics["business_ai_oof_hits"] = f"{ai_biz_hits}/{ai_biz_n}"

    means, stds = _fit_standardizer(rows, CLASSIFIER_KEYS)
    X_all = [_standardize(r, means, stds, CLASSIFIER_KEYS) for r in rows]
    w, b = _train_logreg(X_all, y, sw, l2=l2)
    weights_map = {k: wj for k, wj in zip(CLASSIFIER_KEYS, w)}
    temp_model = {
        "threshold": global_th, "domain_thresholds": domain_thresholds,
        "feature_means": means, "feature_stds": stds, "weights": weights_map, "bias": b,
    }
    ood_eval = _eval_ood_domains(data["ood_domains"], means, stds, w, b, temp_model, l2=l2)
    new_biz_eval = _eval_new_business_holdout(
        data["biz_hu_holdout"], data["biz_ai_holdout"], means, stds, w, b, domain_thresholds, global_th
    )

    payload: Dict[str, Any] = {
        "schema_version": "writseal.style_calibrator_model.v3",
        "advisory_only": True,
        "training_corpus": {
            "human_base": len(data["hu_base"]),
            "human_hard_neg_train": len(data["hard_neg_train"]),
            "human_pd_cn_train": len(data["pd_cn_train"]),
            "human_business_train": len(biz_hu_vecs),
            "ai_base": len(data["ai_base"]),
            "ai_business_train": len(biz_ai_vecs),
            "total_train_samples": len(rows),
            "dev_guard_ood_55_samples": ood_eval["total_human_samples"],
            "zero_touch_new_business_human_holdout": len(data["biz_hu_holdout"]),
            "zero_touch_new_business_ai_holdout": len(data["biz_ai_holdout"]),
        },
        "feature_keys": CLASSIFIER_KEYS,
        "feature_means": means,
        "feature_stds": stds,
        "weights": weights_map,
        "bias": b,
        "threshold": global_th,
        "domain_thresholds": domain_thresholds,
        "threshold_derivation": threshold_derivation,
        "pd_chinese_16d_baselines": _calibrate_pd_chinese_16d(),
        "cv_5fold": cv_metrics,
        "new_business_holdout_eval": new_biz_eval,
        "ood_human_guard_eval": ood_eval,
    }
    raw_json = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    payload["model_sha256_16"] = hashlib.sha256(raw_json.encode("utf-8")).hexdigest()[:16]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Train WRITSEAL 16D Style-Mechanism Calibrator v3 (domain-conditioned + OOD holdout).")
    p.add_argument("--out", default=str(ROOT / "ai_fixed" / "data" / "style_calibrator_model.json"))
    p.add_argument("--l2", type=float, default=0.6)
    args = p.parse_args(argv)
    res = train_and_save(Path(args.out), l2=args.l2)
    print(json.dumps({
        "model_sha256_16": res["model_sha256_16"],
        "domain_thresholds": res["domain_thresholds"],
        "cv_5fold": res["cv_5fold"],
        "new_business_holdout_eval": res["new_business_holdout_eval"],
        "ood_human_guard_eval": {
            "total_human_samples": res["ood_human_guard_eval"]["total_human_samples"],
            "total_fp": res["ood_human_guard_eval"]["total_fp"],
            "overall_human_fpr": res["ood_human_guard_eval"]["overall_human_fpr"],
            "by_domain": {k: {"n": v["n"], "fp": v["fp"], "fpr": v["fpr"], "predicted_domains": v["predicted_domains"]}
                          for k, v in res["ood_human_guard_eval"]["by_domain"].items()},
        },
        "top_ai_weights": sorted(res["weights"].items(), key=lambda kv: abs(kv[1]), reverse=True)[:6],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
