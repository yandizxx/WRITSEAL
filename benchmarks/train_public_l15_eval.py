"""Zero-touch evaluation helper extracted from train_public_l15.py to keep modules under 850 lines."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ai_fixed import flat_sketch_classifier as fsc
from ai_fixed import sepia_lint

REPO_ROOT = Path(__file__).resolve().parent.parent


def evaluate_zero_touch(
    test_rows: Sequence[Tuple[str, int, str]],
    wn_te: Sequence[str],
    bt_items: Sequence[Tuple[str, str, int, str]],
    model: Dict[str, Any],
) -> Dict[str, Any]:
    """Zero-touch evaluation on external OOD test sets and sealed blindtest/ via production scorer."""
    tp = fp = fn = tn = 0
    by_src: Dict[Tuple[int, str], List[bool]] = collections.defaultdict(list)
    test_cjk = 0
    for txt, lbl, src in test_rows:
        test_cjk += _cjk_len(txt)
        hit = bool(fsc.score_flat_sketch(txt, model=model)["triggered"])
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
        k, n = sum(hits), len(hits)
        per_source[f"{'ai' if lbl == 1 else 'human'}:{src}"] = {
            "count": n, "flagged": k, "rate": round(k / float(n), 4),
            "wilson_95_ci": wilson_ci(k, n),
        }

    wn_eval = wn_te[:150]
    wn_fp = sum(1 for t in wn_eval if fsc.score_flat_sketch(t, model=model)["triggered"])

    cfg = sepia_lint.load_runtime_config()
    bt_l15_ai = bt_l15_hum = bt_uni_ai = bt_uni_hum = bt_hum_tot = bt_ai_tot = 0
    bt_sub: Dict[str, List[int]] = collections.defaultdict(lambda: [0, 0])
    for rel, _, lbl, txt in bt_items:
        trig15 = bool(fsc.score_flat_sketch(txt, model=model)["triggered"])
        l1_rev = (sepia_lint.compute_score(txt, config=cfg).get("meter") or {}).get("state") == "review_recommended"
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
            "samples": len(test_rows), "cjk_chars": test_cjk,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": round(prec, 4), "recall": round(rec, 4),
            "recall_wilson_95_ci": wilson_ci(tp, tp + fn),
            "f1": round(f1, 4), "fpr": round(fpr, 4),
            "fpr_wilson_95_ci": wilson_ci(fp, fp + tn),
            "per_source": per_source,
        },
        "webnovel_heldout_test": {
            "samples": len(wn_eval), "fp": wn_fp,
            "fpr": round(wn_fp / float(max(1, len(wn_eval))), 4),
            "fpr_wilson_95_ci": wilson_ci(wn_fp, len(wn_eval)),
        },
        "sealed_blindtest_zero_touch": {
            "ai_samples": bt_ai_tot, "human_samples": bt_hum_tot,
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

