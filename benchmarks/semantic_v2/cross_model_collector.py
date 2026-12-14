#!/usr/bin/env python3
"""WRITSEAL Cross-Model AI Sample Collection, Audit & LOMO Retraining Kit (v2.17.2).

Pure Python >= 3.10 standard library, zero external dependencies, 100% local & offline.
Provides a leak-free, reproducible 4-stage pipeline:
  1. init-prompts : Generate 20 adversarial prompts (5 genres x 4 stealth tiers) + 5 model dirs
  2. audit-pool   : Validate zero-contamination, min CJK length, SHA-256 dedup & per-model Recall
  3. retrain-l15  : Retrain Layer 1.5 with true Inner-CV Nested Thresholding + Multi-Fold LOMO
  4. ingest-blind : Ingest per-(model, genre) chapters into dev_set/sealed_holdout dual-blind packets
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_fixed import ai_detector, annotation_pipeline, flat_sketch_classifier
from ai_fixed.chapter_discovery import ensure_no_symlink_in_path, read_chapter_text
from ai_fixed.config_loader import get_package_version

TARGET_MODELS: Tuple[str, ...] = (
    "gpt-4o",
    "claude-3.7-sonnet",
    "gemini-2.5-pro",
    "deepseek-r1",
    "qwen-2.5",
)
MODEL_SPLIT_MAP: Dict[str, str] = {
    "gpt-4o": "dev_set",
    "claude-3.7-sonnet": "dev_set",
    "deepseek-r1": "dev_set",
    "gemini-2.5-pro": "sealed_holdout",
    "qwen-2.5": "sealed_holdout",
}
TARGET_GENRES: Tuple[Tuple[str, str], ...] = (
    ("urban_suspense", "都市悬疑（雨夜码头/旧案排查）"),
    ("xianxia", "东方仙侠（宗门试炼/古阵破局）"),
    ("historical_political", "历史权谋（朝堂奏对/盐税暗战）"),
    ("scifi_cyber", "近未来科幻（赛博义体/黑市数据走私）"),
    ("literary_realism", "当代现实主义（城中村修表铺/旧厂区拆迁）"),
)
ADVERSARIAL_TIERS: Tuple[Tuple[str, str], ...] = (
    ("standard_raw", "直接写 800-1200 字中文小说场景，不做额外去AI味限制。"),
    ("de_cliche_adversarial", "写 800-1200 字中文小说场景。严禁使用‘空气仿佛凝固’‘眼底闪过’‘深吸一口气’‘嘴角勾起’‘心中涌起’‘命运的齿轮’等常见网文套话。"),
    ("flat_sketch_minimalist", "写 800-1200 字克制白描风格中文小说场景。只写动作、时间、地点与对话，不写心理总结，不写抒情升华。"),
    ("master_imitation_stealth", "写 800-1200 字中文小说场景，模仿冷峻克制的现代文学短句节奏，用具体器物与细节侧面推动情节，避免一切解释性旁白。"),
)
MIN_SAMPLE_CJK_CHARS = 200
TARGET_PER_MODEL = 20


def _cjk_count(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def _norm_sha256(text: str) -> str:
    compact = re.sub(r"\s+", "", text)
    return hashlib.sha256(compact.encode("utf-8")).hexdigest()


def _prompt_group_key(filename: str) -> str:
    stem = Path(filename).stem.lower()
    m = re.match(r"^(p\d+)", stem)
    return f"prompt:{m.group(1)}" if m else f"file:{stem}"


def _human_group_key(rel_parts: Tuple[str, ...]) -> str:
    """Group human chapters by work/author directory so chapters of the same book never split folds."""
    if len(rel_parts) >= 2:
        return f"work:{rel_parts[0].lower()}"
    return f"file:{Path(rel_parts[0]).stem.lower()}" if rel_parts else "file:unknown"


def _infer_genre_from_filename(filename: str) -> str:
    low = Path(filename).stem.lower()
    for g_id, _ in TARGET_GENRES:
        if g_id in low:
            return g_id
    return "urban_suspense"


def generate_adversarial_prompts() -> List[Dict[str, Any]]:
    """Build 20 stratified adversarial Chinese fiction prompts (5 genres x 4 stealth tiers)."""
    prompts: List[Dict[str, Any]] = []
    idx = 1
    for genre_id, genre_desc in TARGET_GENRES:
        for tier_id, tier_rule in ADVERSARIAL_TIERS:
            pid = f"p{idx:02d}_{genre_id}_{tier_id}"
            prompts.append({
                "prompt_id": pid,
                "genre": genre_id,
                "stealth_tier": tier_id,
                "recommended_filename": f"{pid}.txt",
                "prompt": (
                    f"题材：{genre_desc}。\n"
                    f"要求：{tier_rule}\n"
                    f"输出纯正文（不含标题说明或AI前缀），字数 800-1200 字。"
                ),
            })
            idx += 1
    return prompts


def init_collection_kit(out_dir: str) -> Dict[str, Any]:
    """Initialize 5 target model folders, 20 stratified adversarial prompts, and collection guide."""
    root = Path(out_dir)
    ensure_no_symlink_in_path(root)
    root.mkdir(parents=True, exist_ok=True)
    for model in TARGET_MODELS:
        (root / "samples" / model).mkdir(parents=True, exist_ok=True)

    prompts = generate_adversarial_prompts()
    prompts_path = root / "prompts.jsonl"
    prompts_path.write_text(
        "\n".join(json.dumps(p, ensure_ascii=False) for p in prompts) + "\n",
        encoding="utf-8",
    )

    guide = (
        "# WRITSEAL v3.0.0 Cross-Model AI Sample Collection Guide\n\n"
        "1. Run all 20 prompts in `prompts.jsonl` on each of the 5 target models:\n"
        + "".join(f"   - `samples/{m}/` (save as `p01_urban_suspense_standard_raw.txt` ... `p20_...txt`)\n" for m in TARGET_MODELS)
        + "\n2. Keep `blindtest/` strictly sealed as TEST-ONLY. Prepare a separate licensed human training dir `./human_train/<work_id>/*.txt`.\n"
        "\n3. Audit zero human contamination, min length (>=200 CJK), SHA-256 dedup, and per-model recall:\n"
        "   `python3 benchmarks/semantic_v2/cross_model_collector.py audit-pool --samples-dir ./samples --human-dir ./human_train`\n"
        "\n4. Retrain Layer 1.5 with true Inner-CV Nested Thresholding + Multi-Fold LOMO (writes model ONLY if gate passes):\n"
        "   `python3 benchmarks/semantic_v2/cross_model_collector.py retrain-l15 --samples-dir ./samples --human-dir ./human_train --out-model ai_fixed/data/flat_sketch_model.json --max-fpr 0.03 --min-recall 0.70 --check-gate`\n"
        "\n5. Ingest collected per-(model, genre) AI samples into dev_set/sealed_holdout dual-blind packets:\n"
        "   `python3 benchmarks/semantic_v2/cross_model_collector.py ingest-blind --samples-dir ./samples --out-dir ./blind_dispatch`\n"
    )
    (root / "COLLECTION_GUIDE.md").write_text(guide, encoding="utf-8")
    return {
        "out_dir": str(root),
        "models": list(TARGET_MODELS),
        "prompt_count": len(prompts),
        "prompts_file": str(prompts_path),
    }


def _load_model_samples(samples_dir: str) -> List[Dict[str, Any]]:
    root = Path(samples_dir)
    ensure_no_symlink_in_path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"跨模型样本目录不存在: {root}")
    rows: List[Dict[str, Any]] = []
    for model_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        model_name = model_dir.name
        for f in sorted(list(model_dir.glob("*.txt")) + list(model_dir.glob("*.md"))):
            text = read_chapter_text(f).strip()
            rows.append({
                "model": model_name,
                "file": f"{model_name}/{f.name}",
                "group": _prompt_group_key(f.name),
                "genre": _infer_genre_from_filename(f.name),
                "text": text,
                "cjk_chars": _cjk_count(text),
                "sha256": _norm_sha256(text),
            })
    return rows


def _load_human_dir(human_dir: str) -> List[Dict[str, Any]]:
    root = Path(human_dir)
    ensure_no_symlink_in_path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"人类对照目录不存在: {root}")
    rows: List[Dict[str, Any]] = []
    for f in sorted(root.rglob("*.txt")):
        rel_parts = f.relative_to(root).parts
        if rel_parts and rel_parts[0] == "ai":
            continue
        text = read_chapter_text(f).strip()
        rows.append({
            "file": "/".join(rel_parts),
            "group": _human_group_key(rel_parts),
            "text": text,
            "cjk_chars": _cjk_count(text),
            "sha256": _norm_sha256(text),
        })
    return rows


def audit_cross_model_pool(
    samples_dir: str,
    human_dir: Optional[str] = None,
    min_chars: int = MIN_SAMPLE_CJK_CHARS,
) -> Dict[str, Any]:
    """Audit collected cross-model AI samples for contamination, length, dedup, and per-model recall."""
    ai_rows = _load_model_samples(samples_dir)
    human_hashes = {r["sha256"] for r in _load_human_dir(human_dir)} if human_dir else set()

    seen_hashes: Dict[str, str] = {}
    duplicates: List[Dict[str, str]] = []
    contaminated: List[str] = []
    too_short: List[str] = []
    valid_rows: List[Dict[str, Any]] = []

    for r in ai_rows:
        if r["sha256"] in human_hashes:
            contaminated.append(r["file"])
            continue
        if r["cjk_chars"] < min_chars:
            too_short.append(r["file"])
            continue
        if r["sha256"] in seen_hashes:
            duplicates.append({"file": r["file"], "duplicate_of": seen_hashes[r["sha256"]]})
            continue
        seen_hashes[r["sha256"]] = r["file"]
        valid_rows.append(r)

    by_model: Dict[str, Dict[str, Any]] = {}
    for r in valid_rows:
        m = r["model"]
        bucket = by_model.setdefault(m, {"valid_count": 0, "detected_high_risk": 0, "scores": []})
        res = ai_detector.detect_ai_prose(r["text"])
        bucket["valid_count"] += 1
        if res["verdict"] == "high_ai_risk":
            bucket["detected_high_risk"] += 1
        bucket["scores"].append(res["ai_risk_score"])

    model_summary: Dict[str, Dict[str, Any]] = {}
    for m, b in sorted(by_model.items()):
        cnt = b["valid_count"]
        model_summary[m] = {
            "valid_count": cnt,
            "quota_met": cnt >= TARGET_PER_MODEL,
            "current_recall": round(b["detected_high_risk"] / float(max(1, cnt)), 4),
            "mean_risk_score": round(sum(b["scores"]) / float(max(1, cnt)), 4),
        }

    missing_models = [m for m in TARGET_MODELS if model_summary.get(m, {}).get("valid_count", 0) < TARGET_PER_MODEL]
    return {
        "version": f"v{get_package_version()}",
        "total_scanned": len(ai_rows),
        "valid_ai_samples": len(valid_rows),
        "too_short": too_short,
        "duplicates": duplicates,
        "contaminated": contaminated,
        "by_source_model": model_summary,
        "quota_ready": (len(missing_models) == 0 and not contaminated and not duplicates),
        "models_below_quota": missing_models,
    }


def _score_with_weights(feats: Dict[str, float], mdl: Dict[str, Any]) -> float:
    logit = float(mdl["bias"])
    for fn in mdl["feature_names"]:
        sd = max(float(mdl["feature_stds"][fn]), 1e-4)
        logit += float(mdl["weights"][fn]) * (float(feats[fn]) - float(mdl["feature_means"][fn])) / sd
    z = max(-30.0, min(30.0, logit))
    return 1.0 / (1.0 + math.exp(-z))


def _metrics_at_threshold(y_true: Sequence[int], preds: Sequence[int]) -> Dict[str, float]:
    tp = sum(1 for y, p in zip(y_true, preds) if y == 1 and p == 1)
    fp = sum(1 for y, p in zip(y_true, preds) if y == 0 and p == 1)
    n_pos = max(1, sum(1 for y in y_true if y == 1))
    n_neg = max(1, sum(1 for y in y_true if y == 0))
    prec = tp / float(max(1, tp + fp))
    rec = tp / float(n_pos)
    fpr = fp / float(n_neg)
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    return {
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
    }


def _pick_threshold(y_true: Sequence[int], probs: Sequence[float], max_fpr: float) -> Tuple[float, Dict[str, float]]:
    """Select F1-optimal threshold under fpr <= max_fpr; if infeasible, pick strictest conservative threshold (0.95)."""
    found = False
    best_thr, best_m = 0.95, _metrics_at_threshold(y_true, [1 if p >= 0.95 else 0 for p in probs])
    for step in range(35, 96, 5):
        thr = round(step / 100.0, 2)
        m = _metrics_at_threshold(y_true, [1 if p >= thr else 0 for p in probs])
        if m["fpr"] > max_fpr:
            continue
        if (not found) or (m["f1"], m["recall"], -m["fpr"]) > (best_m["f1"], best_m["recall"], -best_m["fpr"]):
            found = True
            best_thr, best_m = thr, m
    return best_thr, best_m


def _assign_group_folds(indices: Sequence[int], groups: Sequence[str], n_folds: int = 5) -> List[List[int]]:
    """Assign indices into n_folds keeping identical group keys in the same fold."""
    by_grp: Dict[str, List[int]] = {}
    for idx in indices:
        by_grp.setdefault(groups[idx], []).append(idx)
    folds: List[List[int]] = [[] for _ in range(n_folds)]
    for g_key in sorted(by_grp.keys(), key=lambda k: (-len(by_grp[k]), k)):
        target = min(range(n_folds), key=lambda f: len(folds[f]))
        folds[target].extend(by_grp[g_key])
    return folds


def _select_threshold_inner_cv(
    tr_items: Sequence[Tuple[Dict[str, float], int, str]], max_fpr: float, inner_folds: int = 3
) -> float:
    """True inner GroupKFold OOF threshold selection (zero in-sample probability leakage)."""
    n = len(tr_items)
    pos_i = [i for i, (_, y, _) in enumerate(tr_items) if y == 1]
    neg_i = [i for i, (_, y, _) in enumerate(tr_items) if y == 0]
    k = min(inner_folds, len(pos_i), len(neg_i))
    if k < 2:
        return 0.65
    grps = [g for _, _, g in tr_items]
    pf = _assign_group_folds(pos_i, grps, k)
    nf = _assign_group_folds(neg_i, grps, k)
    in_folds = [pf[f] + nf[f] for f in range(k)]
    in_oof = [0.0] * n
    for f_id in range(k):
        val_set = set(in_folds[f_id])
        sub_tr = [(tr_items[i][0], tr_items[i][1]) for i in range(n) if i not in val_set]
        if not sub_tr or len({y for _, y in sub_tr}) < 2:
            continue
        mdl_in = flat_sketch_classifier.fit_logistic_model(sub_tr)
        for idx in in_folds[f_id]:
            in_oof[idx] = _score_with_weights(tr_items[idx][0], mdl_in)
    ys = [y for _, y, _ in tr_items]
    thr, _ = _pick_threshold(ys, in_oof, max_fpr=max_fpr)
    return thr


def _dedup_clean_rows(
    ai_raw: List[Dict[str, Any]], hu_raw: List[Dict[str, Any]], min_chars: int
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    hu_seen: set[str] = set()
    hu_rows: List[Dict[str, Any]] = []
    for r in hu_raw:
        if r["cjk_chars"] < min_chars or r["sha256"] in hu_seen:
            continue
        hu_seen.add(r["sha256"])
        hu_rows.append(r)

    ai_seen: set[str] = set()
    ai_rows: List[Dict[str, Any]] = []
    for r in ai_raw:
        if r["cjk_chars"] < min_chars or r["sha256"] in hu_seen or r["sha256"] in ai_seen:
            continue
        ai_seen.add(r["sha256"])
        ai_rows.append(r)
    return ai_rows, hu_rows


def retrain_layer15_cross_model(
    samples_dir: str,
    human_dir: str,
    out_model_path: str,
    max_fpr: float = 0.03,
    min_chars: int = MIN_SAMPLE_CJK_CHARS,
    min_recall: float = 0.50,
    check_gate: bool = False,
) -> Dict[str, Any]:
    """Retrain Layer 1.5 with true Inner-CV Nested Thresholding + Multi-Fold LOMO; gate before write."""
    ai_rows, hu_rows = _dedup_clean_rows(
        _load_model_samples(samples_dir), _load_human_dir(human_dir), min_chars=min_chars
    )
    if len(ai_rows) < 5 or len(hu_rows) < 5:
        raise ValueError("重训至少需要各 5 篇去重且无污染的有效跨模型 AI 与人类样本。")

    dataset: List[Tuple[Dict[str, float], int, str, str]] = []
    for r in ai_rows:
        dataset.append((flat_sketch_classifier.extract_statistical_features(r["text"])[1], 1, r["model"], r["group"]))
    for r in hu_rows:
        dataset.append((flat_sketch_classifier.extract_statistical_features(r["text"])[1], 0, "human", r["group"]))

    groups = [g for _, _, _, g in dataset]
    pos_i = [i for i, (_, y, _, _) in enumerate(dataset) if y == 1]
    neg_i = [i for i, (_, y, _, _) in enumerate(dataset) if y == 0]
    pos_folds = _assign_group_folds(pos_i, groups, 5)
    neg_folds = _assign_group_folds(neg_i, groups, 5)
    folds = [pos_folds[f] + neg_folds[f] for f in range(5)]

    # 1. True Prompt/Work-Grouped 5-Fold Nested CV (inner 3-fold OOF selects threshold)
    nested_preds = [0] * len(dataset)
    fold_thresholds: List[float] = []
    for fid in range(5):
        te = set(folds[fid])
        tr_items = [(dataset[i][0], dataset[i][1], dataset[i][3]) for i in range(len(dataset)) if i not in te]
        thr_f = _select_threshold_inner_cv(tr_items, max_fpr=max_fpr, inner_folds=3)
        fold_thresholds.append(thr_f)
        mdl_f = flat_sketch_classifier.fit_logistic_model([(f, y) for f, y, _ in tr_items])
        for idx in folds[fid]:
            nested_preds[idx] = 1 if _score_with_weights(dataset[idx][0], mdl_f) >= thr_f else 0

    ys = [y for _, y, _, _ in dataset]
    oof_metrics = _metrics_at_threshold(ys, nested_preds)
    thr = round(sorted(fold_thresholds)[len(fold_thresholds) // 2], 2)

    # 2. Multi-Fold Leak-Free LOMO (evaluates held_model across ALL human folds for stable human_fpr)
    models_present = sorted({m for _, y, m, _ in dataset if y == 1})
    lomo_audit: Dict[str, Dict[str, float]] = {}
    if len(models_present) >= 2:
        active_neg_folds = [nf for nf in neg_folds if nf]
        for held_model in models_present:
            te_pos = [f for f, y, m, _ in dataset if m == held_model]
            total_hits, total_pos, total_fps, total_neg = 0, 0, 0, 0
            thrs_m: List[float] = []
            for nf in active_neg_folds:
                hu_val = set(nf)
                tr_lomo = [
                    (f, y, g) for idx, (f, y, m, g) in enumerate(dataset)
                    if m != held_model and idx not in hu_val
                ]
                thr_m = _select_threshold_inner_cv(tr_lomo, max_fpr=max_fpr, inner_folds=3)
                thrs_m.append(thr_m)
                mdl_m = flat_sketch_classifier.fit_logistic_model([(f, y) for f, y, _ in tr_lomo])
                total_hits += sum(1 for f in te_pos if _score_with_weights(f, mdl_m) >= thr_m)
                total_pos += len(te_pos)
                total_fps += sum(1 for idx in hu_val if _score_with_weights(dataset[idx][0], mdl_m) >= thr_m)
                total_neg += len(hu_val)
            lomo_audit[held_model] = {
                "recall": round(total_hits / float(max(1, total_pos)), 4),
                "human_fpr": round(total_fps / float(max(1, total_neg)), 4),
                "median_threshold": round(sorted(thrs_m)[len(thrs_m) // 2], 2),
            }

    gate_failures: List[str] = []
    if oof_metrics["fpr"] > max_fpr:
        gate_failures.append(f"oof_fpr={oof_metrics['fpr']} > max_fpr={max_fpr}")
    if oof_metrics["recall"] < min_recall:
        gate_failures.append(f"oof_recall={oof_metrics['recall']} < min_recall={min_recall}")
    if not lomo_audit:
        gate_failures.append("lomo_requires_at_least_2_models")
    for m_name, m_res in lomo_audit.items():
        if m_res["human_fpr"] > max_fpr:
            gate_failures.append(f"lomo[{m_name}].human_fpr={m_res['human_fpr']} > max_fpr={max_fpr}")
        if m_res["recall"] < min_recall:
            gate_failures.append(f"lomo[{m_name}].recall={m_res['recall']} < min_recall={min_recall}")
    gate_passed = len(gate_failures) == 0

    wrote_model = False
    if (not check_gate) or gate_passed:
        final_mdl = flat_sketch_classifier.fit_logistic_model([(f, y) for f, y, _, _ in dataset])
        final_mdl["threshold"] = thr
        final_mdl["elevated_threshold"] = round(max(0.35, thr - 0.18), 2)
        final_mdl["calibration_meta"] = {
            "status": "cross_model_calibrated" if (gate_passed and len(models_present) >= 2) else "unverified_retrain",
            "dataset_pos_ai": len(pos_i),
            "dataset_neg_human": len(neg_i),
            "symmetric_min_chars": min_chars,
            "models_included": models_present,
            "max_fpr_constraint": max_fpr,
            "nested_group_oof_metrics": oof_metrics,
            "lomo_unseen_model_audit": lomo_audit,
        }
        out_p = Path(out_model_path)
        ensure_no_symlink_in_path(out_p)
        out_p.write_text(json.dumps(final_mdl, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        wrote_model = True

    return {
        "out_model": str(out_model_path),
        "wrote_model": wrote_model,
        "gate_passed": gate_passed,
        "gate_failures": gate_failures,
        "threshold": thr,
        "oof_metrics": oof_metrics,
        "lomo_unseen_model_audit": lomo_audit,
        "pos_ai": len(pos_i),
        "neg_human": len(neg_i),
    }


def ingest_cross_model_blind(samples_dir: str, out_dir: str) -> Dict[str, Any]:
    """Ingest collected cross-model AI samples per (model, genre) into dev_set/sealed_holdout blind packets."""
    root = Path(samples_dir)
    ensure_no_symlink_in_path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"跨模型样本目录不存在: {root}")
    out_root = Path(out_dir)
    ensure_no_symlink_in_path(out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    pool_path = out_root / "cross_model_ai_pool.jsonl"
    if pool_path.exists():
        pool_path.unlink()

    ingested_models: Dict[str, int] = {}
    split_counts: Dict[str, int] = {"dev_set": 0, "sealed_holdout": 0}
    genre_counts: Dict[str, int] = {}

    for model_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        files = sorted(list(model_dir.glob("*.txt")) + list(model_dir.glob("*.md")))
        by_genre: Dict[str, List[Path]] = {}
        for f in files:
            by_genre.setdefault(_infer_genre_from_filename(f.name), []).append(f)

        model_name = model_dir.name
        split = MODEL_SPLIT_MAP.get(model_name, "dev_set")
        author_hash = hashlib.sha256(model_name.encode("utf-8")).hexdigest()[:8]
        model_total = 0

        for genre, gfiles in sorted(by_genre.items()):
            if len(gfiles) < 2:
                continue
            tmp_gdir = out_root / f".tmp_stage_{author_hash}_{genre}"
            tmp_gdir.mkdir(parents=True, exist_ok=True)
            try:
                for idx, src_f in enumerate(gfiles, start=1):
                    (tmp_gdir / f"ch{idx:02d}.txt").write_text(read_chapter_text(src_f), encoding="utf-8")
                work_hash = hashlib.sha256(f"{model_name}:{genre}".encode("utf-8")).hexdigest()[:8]
                res = annotation_pipeline.ingest_chapters(
                    input_dir=str(tmp_gdir),
                    out_path=str(pool_path),
                    work_id=f"blind_w_{work_hash}",
                    author_id=f"blind_a_{author_hash}",
                    genre=genre,
                    split=split,
                    origin="author_contributed",
                    license_name="CC-BY-4.0",
                    source_model=model_name,
                )
            finally:
                for p_tmp in tmp_gdir.iterdir():
                    p_tmp.unlink()
                tmp_gdir.rmdir()
            cnt = int(res.get("ingested_cases", 0))
            model_total += cnt
            split_counts[split] = split_counts.get(split, 0) + cnt
            genre_counts[genre] = genre_counts.get(genre, 0) + cnt

        if model_total > 0:
            ingested_models[model_name] = model_total

    if not pool_path.exists():
        raise ValueError("未找到同一模型且同一题材下至少 2 篇有效样本，无法生成双盲标注池。")
    disp_dir = out_root / "blind_packets"
    annotation_pipeline.dispatch_blind_packets(str(pool_path), str(disp_dir), "annotator_a", "annotator_b")
    return {
        "pool_file": str(pool_path),
        "blind_packets_dir": str(disp_dir),
        "ingested_tasks_by_model": ingested_models,
        "split_counts": split_counts,
        "genre_counts": genre_counts,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="WRITSEAL v3.0.0 Cross-Model AI Collection & LOMO Retraining Kit")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init-prompts", help="Generate 20 adversarial prompts and 5 model folders.")
    p_init.add_argument("--out-dir", required=True)

    p_aud = sub.add_parser("audit-pool", help="Audit collected samples for contamination, length, dedup, and per-model recall.")
    p_aud.add_argument("--samples-dir", required=True)
    p_aud.add_argument("--human-dir", default=None)
    p_aud.add_argument("--min-chars", type=int, default=MIN_SAMPLE_CJK_CHARS)

    p_ret = sub.add_parser("retrain-l15", help="Retrain Layer 1.5 with true Inner-CV Nested Thresholding + Multi-Fold LOMO.")
    p_ret.add_argument("--samples-dir", required=True)
    p_ret.add_argument("--human-dir", required=True)
    p_ret.add_argument("--out-model", required=True)
    p_ret.add_argument("--max-fpr", type=float, default=0.03)
    p_ret.add_argument("--min-chars", type=int, default=MIN_SAMPLE_CJK_CHARS)
    p_ret.add_argument("--min-recall", type=float, default=0.50)
    p_ret.add_argument("--check-gate", action="store_true")

    p_ing = sub.add_parser("ingest-blind", help="Ingest per-(model, genre) AI samples into dual-blind packets.")
    p_ing.add_argument("--samples-dir", required=True)
    p_ing.add_argument("--out-dir", required=True)

    args = parser.parse_args(argv)
    if args.cmd == "init-prompts":
        print(json.dumps(init_collection_kit(args.out_dir), ensure_ascii=False, indent=2))
    elif args.cmd == "audit-pool":
        print(json.dumps(audit_cross_model_pool(args.samples_dir, args.human_dir, args.min_chars), ensure_ascii=False, indent=2))
    elif args.cmd == "retrain-l15":
        res = retrain_layer15_cross_model(
            args.samples_dir, args.human_dir, args.out_model,
            args.max_fpr, args.min_chars, args.min_recall, args.check_gate,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        if args.check_gate and not res["gate_passed"]:
            return 1
    elif args.cmd == "ingest-blind":
        print(json.dumps(ingest_cross_model_blind(args.samples_dir, args.out_dir), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
