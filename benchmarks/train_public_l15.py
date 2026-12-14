#!/usr/bin/env python3
"""Reproducible Zero-Leakage Trainer for WRITSEAL Layer 1.5 v3.1 (Domain-Invariant & Deduplicated).

Pure Python >= 3.10 standard library, zero external dependencies.
Trains a compact L2-regularized sparse Chinese char 2/3-gram logistic model alongside
the 19 transparent stylometric features (diagnostic/explanation only; stylo_blend=0.0)
on open-licensed public-web datasets:
  1. AnxForever/chinese-ai-detection-dataset (MIT License)
     https://huggingface.co/datasets/AnxForever/chinese-ai-detection-dataset
  2. wdndev/webnovel-chinese (Apache-2.0 License, chapter-split 70/15/15)
     https://huggingface.co/datasets/wdndev/webnovel-chinese
  3. Optional disjoint public-domain zh-Hans classical works (excluding any blindtest author/work).

v3.1 Hardening (v2.20.0):
  - Cross-split normalized CJK SHA-256 deduplication eliminates intra-train duplicates
    and upstream train->val/test exact overlaps (0 train/test leakage).
  - Domain-Invariant Feature Pruning removes single-source shortcut n-grams using
    both normalized per-source document-rate concentration and raw concentration caps.
  - Mild inverse-sqrt source-balanced SGD weighting reduces dominant-source overfitting.
  - `blindtest/` is NEVER read for training, vocabulary selection, or threshold tuning.
  - Decision threshold is selected strictly on deduplicated `val.csv` + held-out webnovel val
    (`FPR <= max_val_fpr`), with zero test-set or blindtest threshold tuning.
"""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
import os
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_fixed import flat_sketch_classifier as fsc  # noqa: E402
from ai_fixed import sepia_lint  # noqa: E402
from ai_fixed.config_loader import get_package_version  # noqa: E402

_ZH_RE = re.compile(r"[\u4e00-\u9fff]")


def _cjk_len(text: str) -> int:
    return len(_ZH_RE.findall(text or ""))


def _norm_hash(text: str) -> str:
    return hashlib.sha256("".join(_ZH_RE.findall(text or "")).encode("utf-8")).hexdigest()


def wilson_ci(k: int, n: int, z: float = 1.959964) -> List[float]:
    """Compute exact 95% Wilson score confidence interval [lo, hi]."""
    if n <= 0:
        return [0.0, 0.0]
    p = k / float(n)
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def load_blindtest_for_eval(blindtest_dir: Path) -> Tuple[Set[str], List[Tuple[str, str, int, str]]]:
    """Load sealed blindtest/ strictly for leakage hashing and final zero-touch evaluation."""
    hashes: Set[str] = set()
    items: List[Tuple[str, str, int, str]] = []
    if not blindtest_dir.is_dir():
        return hashes, items
    for root, _, files in os.walk(blindtest_dir):
        for fn in sorted(files):
            if not fn.endswith(".txt"):
                continue
            txt = Path(os.path.join(root, fn)).read_text(encoding="utf-8", errors="ignore")
            hashes.add(_norm_hash(txt))
            rel = os.path.relpath(root, blindtest_dir)
            items.append((rel, fn, 1 if rel == "ai" else 0, txt))
    return hashes, items


def deduplicate_rows(
    rows: Sequence[Tuple[str, int, str]],
    exclude_hashes: Set[str],
) -> Tuple[List[Tuple[str, int, str]], Set[str], Dict[str, int]]:
    """Remove rows overlapping exclude_hashes or duplicating earlier rows in the split."""
    clean: List[Tuple[str, int, str]] = []
    seen: Set[str] = set()
    dropped_overlap = 0
    dropped_intra = 0
    for txt, lbl, src in rows:
        h = _norm_hash(txt)
        if h in exclude_hashes:
            dropped_overlap += 1
            continue
        if h in seen:
            dropped_intra += 1
            continue
        seen.add(h)
        clean.append((txt, lbl, src))
    stats = {
        "input_rows": len(rows),
        "kept_rows": len(clean),
        "dropped_cross_split_overlap": dropped_overlap,
        "dropped_intra_split_duplicate": dropped_intra,
    }
    return clean, seen, stats


def load_csv_buckets(path: Path, exclude_hashes: Set[str]) -> Dict[Tuple[int, str], List[Tuple[str, int, str]]]:
    buckets: Dict[Tuple[int, str], List[Tuple[str, int, str]]] = collections.defaultdict(list)
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            txt = (row.get("text") or "").strip()
            if _cjk_len(txt) < 80 or _norm_hash(txt) in exclude_hashes:
                continue
            lbl = int(row["label"])
            src = (row.get("source") or row.get("category") or "unknown").strip()
            buckets[(lbl, src)].append((txt, lbl, src))
    return buckets


def load_webnovel_splits(path: Path, exclude_hashes: Set[str]) -> Tuple[List[str], List[str], List[str]]:
    if not path.is_file():
        return [], [], []
    rows: List[str] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            txt = (json.loads(line).get("text") or "").strip()
            if _cjk_len(txt) >= 120 and _norm_hash(txt) not in exclude_hashes:
                rows.append(txt[:1500])
    n = len(rows)
    return rows[:int(n * 0.70)], rows[int(n * 0.70):int(n * 0.85)], rows[int(n * 0.85):]



def load_paired_detectrlx_splits(
    path: Path,
    exclude_hashes: Set[str],
    val_ratio: float = 0.15,
    seed: int = 42,
) -> Tuple[
    List[Tuple[str, int, str]],
    List[Tuple[str, int, str]],
    List[Tuple[str, int, str, str]],
]:
    """Load 1-to-1 paired Chinese Human vs LLM corpus (e.g. WUJUNCHAO/DetectRL-X, MIT).

    Splits upstream `train` pairs at PAIR level (stratified by domain & model) into train/val
    so human/AI twins never cross splits, and keeps upstream `test` strictly zero-touch.
    Both human and AI rows share `paired_detectrlx_<domain>` so source-label Cramér's V == 0.0.
    """
    if not path.is_file():
        return [], [], []
    train_groups: Dict[Tuple[str, str], List[Tuple[str, str, str, str]]] = collections.defaultdict(list)
    paired_test: List[Tuple[str, int, str, str]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            obj = json.loads(line)
            ht = (obj.get("human_written_text") or "").strip()
            at = (obj.get("llm_generated_text") or "").strip()
            if _cjk_len(ht) < 80 or _cjk_len(at) < 80:
                continue
            if _norm_hash(ht) in exclude_hashes or _norm_hash(at) in exclude_hashes:
                continue
            dom = str(obj.get("domain") or "unknown").strip()
            mod = str(obj.get("model") or "unknown").strip()
            split = str(obj.get("split") or "train").strip().lower()
            src_tag = f"paired_detectrlx_{dom}"
            if split == "test":
                paired_test.append((ht, 0, dom, "human"))
                paired_test.append((at, 1, dom, mod))
            else:
                train_groups[(dom, mod)].append((ht, at, src_tag, mod))

    rng = random.Random(seed)
    paired_train: List[Tuple[str, int, str]] = []
    paired_val: List[Tuple[str, int, str]] = []
    for key in sorted(train_groups):
        items = train_groups[key]
        rng.shuffle(items)
        n_val = max(1, int(round(len(items) * val_ratio)))
        for ht, at, src_tag, _ in items[:n_val]:
            paired_val.append((ht, 0, src_tag))
            paired_val.append((at, 1, src_tag))
        for ht, at, src_tag, _ in items[n_val:]:
            paired_train.append((ht, 0, src_tag))
            paired_train.append((at, 1, src_tag))
    return paired_train, paired_val, paired_test


def evaluate_paired_detectrlx_test(
    paired_test: Sequence[Tuple[str, int, str, str]],
    exclude_hashes: Set[str],
    model: Dict[str, Any],
) -> Dict[str, Any]:
    """Zero-touch evaluation on deduplicated paired Chinese test set (overall, per-domain, per-model)."""
    thr = float(model["threshold"])
    ngram_model = model["ngram_model"]
    seen: Set[str] = set()
    overall = collections.Counter()
    by_dom: Dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    by_mod: Dict[str, List[int]] = collections.defaultdict(lambda: [0, 0])
    total_cjk = 0
    for txt, lbl, dom, mod in paired_test:
        h = _norm_hash(txt)
        if h in exclude_hashes or h in seen:
            continue
        seen.add(h)
        total_cjk += _cjk_len(txt)
        hit = fsc._sigmoid(fsc._score_ngram_model(txt, ngram_model)[0]) >= thr
        key = "tp" if (lbl == 1 and hit) else "fp" if (lbl == 0 and hit) else "fn" if (lbl == 1 and not hit) else "tn"
        overall[key] += 1
        by_dom[dom][key] += 1
        if lbl == 1:
            by_mod[mod][0] += int(hit)
            by_mod[mod][1] += 1

    def _summarize(c: collections.Counter[str]) -> Dict[str, Any]:
        tp, fp, fn, tn = c["tp"], c["fp"], c["fn"], c["tn"]
        prec = tp / float(max(1, tp + fp))
        rec = tp / float(max(1, tp + fn))
        f1 = 2.0 * prec * rec / max(1e-9, prec + rec)
        fpr = fp / float(max(1, fp + tn))
        return {
            "samples": tp + fp + fn + tn,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "recall_wilson_95_ci": wilson_ci(tp, tp + fn),
            "f1": round(f1, 4),
            "fpr": round(fpr, 4),
            "fpr_wilson_95_ci": wilson_ci(fp, fp + tn),
        }

    return {
        "cjk_chars": total_cjk,
        "overall": _summarize(overall),
        "per_domain": {dom: _summarize(by_dom[dom]) for dom in sorted(by_dom)},
        "per_model_ai_recall": {
            mod: {
                "count": n, "flagged": k, "recall": round(k / float(max(1, n)), 4),
                "wilson_95_ci": wilson_ci(k, n),
            }
            for mod, (k, n) in sorted(by_mod.items())
        },
    }


def build_balanced_train_rows(
    data_dir: Path,
    exclude_hashes: Set[str],
    pd_dir: Optional[Path],
    seed: int = 42,
) -> Tuple[List[Tuple[str, int, str]], List[str], List[str]]:
    rng = random.Random(seed)
    tr_buckets = load_csv_buckets(data_dir / "train.csv", exclude_hashes)
    pos_rows: List[Tuple[str, int, str]] = []
    neg_rows: List[Tuple[str, int, str]] = []

    for (lbl, src), items in sorted(tr_buckets.items()):
        rng.shuffle(items)
        if lbl == 1:
            cap = 4500 if src == "hc3_chatgpt" else (800 if src in ("C2", "C3", "C4") else 700)
            pos_rows.extend(items[:cap])
        else:
            cap = 6500 if src == "hc3_human" else (4000 if src == "thucnews" else 1100)
            neg_rows.extend(items[:cap])

    wn_tr, wn_val, wn_te = load_webnovel_splits(data_dir / "webnovel_example.jsonl", exclude_hashes)
    rng.shuffle(wn_tr)
    for txt in wn_tr[:1000]:
        neg_rows.append((txt, 0, "webnovel_chinese"))

    if pd_dir and pd_dir.is_dir():
        for work in ("penggongan_tanmeng", "suitang_churenhu"):
            wdir = pd_dir / work
            if not wdir.is_dir():
                continue
            for fn in sorted(os.listdir(wdir)):
                if not fn.endswith(".txt"):
                    continue
                txt = (wdir / fn).read_text(encoding="utf-8", errors="ignore")
                if _cjk_len(txt) >= 120 and _norm_hash(txt) not in exclude_hashes:
                    neg_rows.append((txt[:1800], 0, f"pd_{work}"))

    rng.shuffle(pos_rows)
    rng.shuffle(neg_rows)
    n_bal = min(len(pos_rows), len(neg_rows))
    combined = pos_rows[:n_bal] + neg_rows[:n_bal]
    rng.shuffle(combined)
    return combined, wn_val, wn_te


def _is_single_source_shortcut(
    src_counts_for_ng: collections.Counter[str],
    total_count: int,
    label_src_totals: Dict[str, int],
    max_norm_conc: float,
    max_raw_conc: float,
    min_sources: int,
) -> bool:
    """Return True if an n-gram is concentrated in a single source by rate or raw share."""
    if total_count < 15 or len(label_src_totals) < 2:
        return False
    rates = [
        cnt / float(label_src_totals[src])
        for src, cnt in src_counts_for_ng.items()
        if cnt > 0 and label_src_totals.get(src, 0) > 0
    ]
    if len(rates) < min_sources:
        return True
    norm_share = max(rates) / float(max(1e-12, sum(rates)))
    raw_share = max(src_counts_for_ng.values()) / float(total_count)
    return norm_share >= max_norm_conc or raw_share >= max_raw_conc


def select_domain_invariant_vocab(
    train_rows: Sequence[Tuple[str, int, str]],
    top_k: int = 6000,
    max_norm_conc: float = 0.70,
    max_raw_conc: float = 0.80,
    min_sources: int = 2,
    enable_pruning: bool = True,
) -> Tuple[Dict[str, int], Dict[str, Any]]:
    """Select top-K discriminative char 2/3-grams while pruning single-source shortcuts."""
    n_pos = sum(1 for _, l, _ in train_rows if l == 1)
    n_neg = len(train_rows) - n_pos
    pos_totals: Dict[str, int] = collections.Counter(s for _, l, s in train_rows if l == 1)
    neg_totals: Dict[str, int] = collections.Counter(s for _, l, s in train_rows if l == 0)

    pos_df: collections.Counter[str] = collections.Counter()
    neg_df: collections.Counter[str] = collections.Counter()
    pos_src: Dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    neg_src: Dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)

    for txt, lbl, src in train_rows:
        ngs = fsc.extract_char_ngrams(txt)
        if lbl == 1:
            pos_df.update(ngs)
            for ng in ngs:
                pos_src[ng][src] += 1
        else:
            neg_df.update(ngs)
            for ng in ngs:
                neg_src[ng][src] += 1

    alpha = 3.0
    cand: List[Tuple[float, str]] = []
    pruned_pos = 0
    pruned_neg = 0
    for ng in set(pos_df.keys()) | set(neg_df.keys()):
        pc, nc = pos_df[ng], neg_df[ng]
        if pc + nc < 25:
            continue
        if enable_pruning:
            if pc > nc and _is_single_source_shortcut(
                pos_src[ng], pc, pos_totals, max_norm_conc, max_raw_conc, min_sources
            ):
                pruned_pos += 1
                continue
            if nc > pc and _is_single_source_shortcut(
                neg_src[ng], nc, neg_totals, max_norm_conc, max_raw_conc, min_sources
            ):
                pruned_neg += 1
                continue
        lo = math.log(((pc + alpha) / (n_pos + 2.0 * alpha)) / ((nc + alpha) / (n_neg + 2.0 * alpha)))
        cand.append((abs(lo) * math.sqrt((pc + nc) / float(len(train_rows))), ng))

    cand.sort(reverse=True)
    vocab = {ng: i for i, (_, ng) in enumerate(cand[:top_k])}
    stats = {
        "enabled": enable_pruning,
        "max_norm_source_concentration": max_norm_conc,
        "max_raw_source_concentration": max_raw_conc,
        "min_distinct_sources": min_sources,
        "pruned_pos_shortcuts": pruned_pos,
        "pruned_neg_shortcuts": pruned_neg,
        "pruned_total_shortcuts": pruned_pos + pruned_neg,
        "selected_vocab_before_l2": len(vocab),
    }
    return vocab, stats


def train_sparse_ngram_sgd(
    train_rows: Sequence[Tuple[str, int, str]],
    top_k: int = 6000,
    epochs: int = 14,
    lr: float = 0.45,
    l2: float = 8e-5,
    seed: int = 42,
    enable_pruning: bool = True,
    max_norm_conc: float = 0.70,
    max_raw_conc: float = 0.80,
    min_sources: int = 2,
    source_balanced_weighting: bool = True,
    return_stats: bool = False,
) -> Any:
    rng = random.Random(seed)
    vocab, prune_stats = select_domain_invariant_vocab(
        train_rows,
        top_k=top_k,
        max_norm_conc=max_norm_conc,
        max_raw_conc=max_raw_conc,
        min_sources=min_sources,
        enable_pruning=enable_pruning,
    )
    x_idx = [[vocab[ng] for ng in fsc.extract_char_ngrams(t) if ng in vocab] for t, _, _ in train_rows]
    ys = [l for _, l, _ in train_rows]

    sample_w = [1.0] * len(train_rows)
    if source_balanced_weighting:
        src_counts = collections.Counter((l, s) for _, l, s in train_rows)
        pos_n = sum(1 for _, l, _ in train_rows if l == 1)
        neg_n = len(train_rows) - pos_n
        mean_pos = pos_n / float(max(1, sum(1 for (l, _) in src_counts if l == 1)))
        mean_neg = neg_n / float(max(1, sum(1 for (l, _) in src_counts if l == 0)))
        sample_w = [
            min(2.0, max(0.5, math.sqrt((mean_pos if l == 1 else mean_neg) / float(max(1, src_counts[(l, s)])))))
            for _, l, s in train_rows
        ]

    w = [0.0] * len(vocab)
    b = 0.0
    for ep in range(epochs):
        order = list(range(len(ys)))
        rng.shuffle(order)
        step_lr = lr / (1.0 + 0.15 * ep)
        for i in order:
            idxs = x_idx[i]
            if not idxs:
                continue
            inv_norm = 1.0 / math.sqrt(float(len(idxs)))
            z = b + sum(w[j] for j in idxs) * inv_norm
            err = (fsc._sigmoid(z) - ys[i]) * sample_w[i]
            b -= step_lr * err
            g = step_lr * err * inv_norm
            for j in idxs:
                w[j] -= g + step_lr * l2 * w[j]

    compact = {ng: round(w[i], 4) for ng, i in vocab.items() if abs(w[i]) >= 0.05}
    prune_stats["source_balanced_weighting"] = source_balanced_weighting
    prune_stats["final_compact_vocab"] = len(compact)
    if return_stats:
        return round(b, 6), compact, prune_stats
    return round(b, 6), compact


def fit_stylo_stats_sample(
    train_rows: Sequence[Tuple[str, int, str]],
    max_samples: int = 2400,
    seed: int = 42,
) -> Dict[str, Any]:
    """Fit 19-feature stylometric standardization & weights on a balanced subsample for explanations."""
    rng = random.Random(seed)
    pos = [r for r in train_rows if r[1] == 1]
    neg = [r for r in train_rows if r[1] == 0]
    rng.shuffle(pos)
    rng.shuffle(neg)
    half = min(max_samples // 2, len(pos), len(neg))
    sub = pos[:half] + neg[:half]
    samples = [(fsc.extract_statistical_features(t)[1], l) for t, l, _ in sub]
    return fsc.fit_logistic_model(samples, l2=4.0, lr=0.12, epochs=600, pos_weight=1.0)


def select_val_threshold(
    val_rows: Sequence[Tuple[str, int, str]],
    ngram_model: Dict[str, Any],
    max_val_fpr: float = 0.007,
) -> Tuple[float, Dict[str, Any]]:
    preds = [(fsc._sigmoid(fsc._score_ngram_model(t, ngram_model)[0]), l) for t, l, _ in val_rows]
    best_thr = 0.84
    best_f1 = -1.0
    best_stats: Dict[str, Any] = {}
    for step in range(50, 95, 1):
        thr = round(step / 100.0, 2)
        tp = sum(1 for p, l in preds if l == 1 and p >= thr)
        fp = sum(1 for p, l in preds if l == 0 and p >= thr)
        fn = sum(1 for p, l in preds if l == 1 and p < thr)
        tn = sum(1 for p, l in preds if l == 0 and p < thr)
        prec = tp / float(max(1, tp + fp))
        rec = tp / float(max(1, tp + fn))
        f1 = 2.0 * prec * rec / max(1e-9, prec + rec)
        fpr = fp / float(max(1, fp + tn))
        if fpr <= max_val_fpr and f1 > best_f1:
            best_f1 = f1
            best_thr = thr
            best_stats = {
                "val_samples": len(preds),
                "threshold": thr,
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1": round(f1, 4),
                "fpr": round(fpr, 4),
            }
    return best_thr, best_stats


def evaluate_zero_touch(
    test_rows: Sequence[Tuple[str, int, str]],
    wn_te: Sequence[str],
    bt_items: Sequence[Tuple[str, str, int, str]],
    model: Dict[str, Any],
) -> Dict[str, Any]:
    thr = float(model["threshold"])
    ngram_model = model["ngram_model"]
    tp = fp = fn = tn = 0
    by_src: Dict[Tuple[int, str], List[bool]] = collections.defaultdict(list)
    test_cjk = 0
    for txt, lbl, src in test_rows:
        test_cjk += _cjk_len(txt)
        hit = fsc._sigmoid(fsc._score_ngram_model(txt, ngram_model)[0]) >= thr
        by_src[(lbl, src)].append(hit)
        if lbl == 1:
            tp += int(hit)
            fn += int(not hit)
        else:
            fp += int(hit)
            tn += int(not hit)

    prec = tp / float(max(1, tp + fp))
    rec = tp / float(max(1, tp + fn))
    f1 = 2.0 * prec * rec / max(1e-9, prec + rec)
    fpr = fp / float(max(1, fp + tn))

    per_source: Dict[str, Any] = {}
    for (lbl, src), hits in sorted(by_src.items()):
        if len(hits) < 20:
            continue
        k = sum(hits)
        n = len(hits)
        per_source[f"{'ai' if lbl == 1 else 'human'}:{src}"] = {
            "count": n,
            "flagged": k,
            "rate": round(k / float(n), 4),
            "wilson_95_ci": wilson_ci(k, n),
        }

    wn_eval = wn_te[:150]
    wn_fp = sum(1 for t in wn_eval if fsc._sigmoid(fsc._score_ngram_model(t, ngram_model)[0]) >= thr)

    cfg = sepia_lint.load_runtime_config()
    bt_l15_ai = bt_l15_hum = bt_uni_ai = bt_uni_hum = bt_hum_tot = bt_ai_tot = 0
    bt_sub: Dict[str, List[int]] = collections.defaultdict(lambda: [0, 0])
    for rel, _, lbl, txt in bt_items:
        res15 = fsc.score_flat_sketch(txt, model=model)
        trig15 = bool(res15["triggered"])
        sc = sepia_lint.compute_score(txt, config=cfg)
        l1_rev = (sc.get("meter") or {}).get("state") == "review_recommended"
        uni_high = l1_rev or trig15
        bt_sub[rel][0] += int(trig15)
        bt_sub[rel][1] += 1
        if lbl == 1:
            bt_ai_tot += 1
            bt_l15_ai += int(trig15)
            bt_uni_ai += int(uni_high)
        else:
            bt_hum_tot += 1
            bt_l15_hum += int(trig15)
            bt_uni_hum += int(uni_high)

    return {
        "public_test_csv_dedup": {
            "samples": len(test_rows),
            "cjk_chars": test_cjk,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "recall_wilson_95_ci": wilson_ci(tp, tp + fn),
            "f1": round(f1, 4),
            "fpr": round(fpr, 4),
            "fpr_wilson_95_ci": wilson_ci(fp, fp + tn),
            "per_source": per_source,
        },
        "webnovel_heldout_test": {
            "samples": len(wn_eval),
            "fp": wn_fp,
            "fpr": round(wn_fp / float(max(1, len(wn_eval))), 4),
            "fpr_wilson_95_ci": wilson_ci(wn_fp, len(wn_eval)),
        },
        "sealed_blindtest_zero_touch": {
            "ai_samples": bt_ai_tot,
            "human_samples": bt_hum_tot,
            "layer15_ai_recall": round(bt_l15_ai / float(max(1, bt_ai_tot)), 4),
            "layer15_ai_hits": bt_l15_ai,
            "layer15_human_fp": bt_l15_hum,
            "layer15_human_fpr": round(bt_l15_hum / float(max(1, bt_hum_tot)), 4),
            "unified_l1_l15_ai_recall": round(bt_uni_ai / float(max(1, bt_ai_tot)), 4),
            "unified_l1_l15_ai_hits": bt_uni_ai,
            "unified_l1_l15_human_fp": bt_uni_hum,
            "unified_l1_l15_human_fpr": round(bt_uni_hum / float(max(1, bt_hum_tot)), 4),
            "per_subfolder_l15_hits": {k: f"{v[0]}/{v[1]}" for k, v in sorted(bt_sub.items())},
        },
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Train WRITSEAL Layer 1.5 v3.1 (deduplicated & domain-invariant).")
    ap.add_argument("--data-dir", required=True, help="Directory containing train.csv, val.csv, test.csv, webnovel_example.jsonl.")
    ap.add_argument("--pd-dir", default=None, help="Optional disjoint public-domain chapters directory.")
    ap.add_argument("--paired-jsonl", default=None, help="Optional 1-to-1 paired Chinese corpus JSONL (e.g. DetectRL-X MIT).")
    ap.add_argument("--out", default=str(fsc.DEFAULT_MODEL_PATH), help="Output JSON path for flat_sketch_model.json.")
    ap.add_argument("--top-k", type=int, default=6000)
    ap.add_argument("--max-val-fpr", type=float, default=0.008)
    ap.add_argument("--max-norm-conc", type=float, default=0.75)
    ap.add_argument("--max-raw-conc", type=float, default=0.85)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args(argv)

    data_dir = Path(args.data_dir)
    pd_dir = Path(args.pd_dir) if args.pd_dir else None
    bt_hashes, bt_items = load_blindtest_for_eval(REPO_ROOT / "blindtest")

    raw_train, wn_val, wn_te = build_balanced_train_rows(data_dir, bt_hashes, pd_dir, seed=args.seed)
    paired_train: List[Tuple[str, int, str]] = []
    paired_val: List[Tuple[str, int, str]] = []
    paired_test: List[Tuple[str, int, str, str]] = []
    if args.paired_jsonl:
        paired_train, paired_val, paired_test = load_paired_detectrlx_splits(
            Path(args.paired_jsonl), bt_hashes, val_ratio=0.15, seed=args.seed
        )
        raw_train = list(raw_train) + paired_train
        random.Random(args.seed).shuffle(raw_train)
    train_rows, train_hashes, tr_dedup = deduplicate_rows(raw_train, bt_hashes)
    train_cjk = sum(_cjk_len(t) for t, _, _ in train_rows)
    ng_bias, ng_weights, prune_stats = train_sparse_ngram_sgd(
        train_rows,
        top_k=args.top_k,
        seed=args.seed,
        enable_pruning=True,
        max_norm_conc=args.max_norm_conc,
        max_raw_conc=args.max_raw_conc,
        min_sources=2,
        source_balanced_weighting=True,
        return_stats=True,
    )
    stylo_mdl = fit_stylo_stats_sample(train_rows, max_samples=2400, seed=args.seed)

    ngram_model = {
        "mode": "sparse_char_2_3_gram_l2_logistic",
        "stylo_blend": 0.0,
        "psych_wrap_boost": 0.35,
        "vocab_size": len(ng_weights),
        "bias": ng_bias,
        "weights": ng_weights,
    }
    raw_val = [item for items in load_csv_buckets(data_dir / "val.csv", bt_hashes).values() for item in items]
    raw_val.extend((t, 0, "webnovel_val") for t in wn_val[:150])
    if paired_val:
        raw_val.extend(paired_val)
    val_rows, val_hashes, val_dedup = deduplicate_rows(raw_val, bt_hashes | train_hashes)
    thr, val_stats = select_val_threshold(val_rows, ngram_model, max_val_fpr=args.max_val_fpr)

    raw_test = [item for items in load_csv_buckets(data_dir / "test.csv", bt_hashes).values() for item in items]
    test_rows, _, test_dedup = deduplicate_rows(raw_test, bt_hashes | train_hashes | val_hashes)

    model: Dict[str, Any] = {
        **stylo_mdl,
        "model_version": get_package_version(),
        "status": "public_multi_model_trained_v3_2" if paired_train else "public_multi_model_trained_v3_1",
        "threshold": thr,
        "elevated_threshold": round(max(0.45, thr - 0.18), 2),
        "ngram_model": ngram_model,
        "training_corpus": {
            "total_train_rows": len(train_rows),
            "pos_rows": sum(1 for _, l, _ in train_rows if l == 1),
            "neg_rows": sum(1 for _, l, _ in train_rows if l == 0),
            "total_train_cjk_chars": train_cjk,
            "blindtest_overlap_rows": 0,
            "exact_train_test_overlap": 0,
            "seed": args.seed,
            "deduplication_summary": {
                "train": tr_dedup,
                "val": val_dedup,
                "test": test_dedup,
            },
            "domain_invariant_pruning": prune_stats,
            "sources": [
                {
                    "name": "AnxForever/chinese-ai-detection-dataset",
                    "license": "MIT",
                    "url": "https://huggingface.co/datasets/AnxForever/chinese-ai-detection-dataset",
                },
                {
                    "name": "wdndev/webnovel-chinese",
                    "license": "Apache-2.0",
                    "url": "https://huggingface.co/datasets/wdndev/webnovel-chinese",
                },
            ],
        },
        "validation_calibration": val_stats,
    }
    if paired_train:
        model["training_corpus"]["sources"].append({
            "name": "WUJUNCHAO/DetectRL-X",
            "license": "MIT",
            "url": "https://huggingface.co/datasets/WUJUNCHAO/DetectRL-X",
        })
        model["training_corpus"]["paired_same_domain_train_rows"] = len(paired_train)
        model["training_corpus"]["paired_same_domain_val_rows"] = len(paired_val)
    model["zero_touch_evaluation"] = evaluate_zero_touch(test_rows, wn_te, bt_items, model)
    if paired_test:
        model["zero_touch_evaluation"]["paired_detectrlx_test"] = evaluate_paired_detectrlx_test(
            paired_test, bt_hashes | train_hashes | val_hashes, model
        )

    out_path = Path(args.out)
    out_path.write_text(json.dumps(model, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    summary = {k: v for k, v in model.items() if k != "ngram_model"}
    summary["ngram_vocab_size"] = len(ng_weights)
    summary["model_file_bytes"] = out_path.stat().st_size
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
