#!/usr/bin/env python3
"""Independent >=50 Unseen Modern Chinese Novel Blind Benchmark (WRITSEAL v2.22.0).

Pure Python >= 3.10 standard library, zero external dependencies.
Evaluates WRITSEAL Layer 1 (deterministic 22-rule Core), Layer 1.5 v3.3 (optional non-blocking
statistical probe), and Unified L1+L1.5 on 100% unseen, disjoint Chinese novel texts:
  - >= 60 unseen modern human webnovel chapters (>= 2,000 CJK chars each) from Apache-2.0
    `wdndev/webnovel-chinese` (strictly disjoint from training, validation, blindtest/, and
    the 150-doc `webnovel_heldout_test` slice).
  - >= 60 unseen multi-model AI Chinese novel passages from MIT `WUJUNCHAO/DetectRL-X`
    held-out `test` split (15 per LLM family: deepseek-v3, gemini-2.5-flash, gpt-4o, qwen-max).

Includes BOTH:
  1. Full-chapter cross-corpus long-form evaluation (explicitly flagging the 2.57x length asymmetry
     between full webnovel chapters and DetectRL-X Novel test passages).
  2. Length-matched evaluation slice (truncating each human chapter to the median AI length band
     so length confounding is isolated and measured transparently).

Outputs full-row canonical SHA-256 sealed evaluation metrics (never stores copyrighted prose in git).
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_fixed import ai_detector  # noqa: E402
from ai_fixed import flat_sketch_classifier as fsc  # noqa: E402
from ai_fixed import sepia_lint  # noqa: E402
from ai_fixed.config_loader import get_package_version  # noqa: E402

_ZH_RE = re.compile(r"[\u4e00-\u9fff]")
DEFAULT_REPORT_PATH = REPO_ROOT / "benchmarks" / "unseen_longform_blind50_report_v222.json"


def _cjk_len(text: str) -> int:
    return len(_ZH_RE.findall(text or ""))


def _norm_hash(text: str) -> str:
    return hashlib.sha256("".join(_ZH_RE.findall(text or "")).encode("utf-8")).hexdigest()


def _truncate_to_cjk_budget(text: str, target_cjk: int) -> str:
    """Slice text cleanly at sentence/newline boundary near `target_cjk` CJK chars."""
    if target_cjk <= 0 or _cjk_len(text) <= target_cjk:
        return text
    cjk_seen = 0
    cut_idx = len(text)
    for i, ch in enumerate(text):
        if "\u4e00" <= ch <= "\u9fff":
            cjk_seen += 1
        if cjk_seen >= target_cjk and ch in "。！？!?\n":
            cut_idx = i + 1
            break
        if cjk_seen >= target_cjk + 80:
            cut_idx = i + 1
            break
    return text[:cut_idx].strip()


def wilson_ci(k: int, n: int, z: float = 1.959964) -> List[float]:
    if n <= 0:
        return [0.0, 0.0]
    p = k / float(n)
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def _prob_summary(probs: Sequence[float]) -> Dict[str, float]:
    if not probs:
        return {"mean": 0.0, "median": 0.0, "p95": 0.0, "max": 0.0}
    s = sorted(probs)
    n = len(s)
    return {
        "mean": round(sum(s) / float(n), 4),
        "median": round(s[n // 2], 4),
        "p95": round(s[min(n - 1, int(math.ceil(0.95 * n)) - 1)], 4),
        "max": round(s[-1], 4),
    }


def _collect_blindtest_hashes(blindtest_dir: Path) -> Set[str]:
    hashes: Set[str] = set()
    if not blindtest_dir.is_dir():
        return hashes
    for root, _, files in os.walk(blindtest_dir):
        for fn in sorted(files):
            if fn.endswith(".txt"):
                txt = Path(os.path.join(root, fn)).read_text(encoding="utf-8", errors="ignore")
                hashes.add(_norm_hash(txt))
    return hashes


def _collect_detectrlx_non_test_hashes(path: Path) -> Set[str]:
    """Collect full 64-char SHA-256 hashes of every non-test DetectRL-X passage for live zero-leak verification."""
    hashes: Set[str] = set()
    if not path.is_file():
        return hashes
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            obj = json.loads(line)
            if str(obj.get("split", "")).lower() == "test":
                continue
            for key in ("human_written_text", "llm_generated_text"):
                val = (obj.get(key) or "").strip()
                if val:
                    hashes.add(_norm_hash(val))
    return hashes


def _load_unseen_webnovel_longform(
    path: Path,
    exclude_hashes: Set[str],
    min_cjk: int = 2000,
    n_samples: int = 60,
) -> List[Dict[str, Any]]:
    """Select n_samples unseen modern Chinese webnovel chapters >= min_cjk chars (disjoint from heldout 150)."""
    if not path.is_file():
        raise FileNotFoundError(f"webnovel JSONL not found: {path}")
    all_rows: List[str] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            txt = (json.loads(line).get("text") or "").strip()
            if _cjk_len(txt) >= 120:
                all_rows.append(txt)
    n = len(all_rows)
    disjoint_pool = all_rows[: int(n * 0.85)]
    selected: List[Dict[str, Any]] = []
    seen: Set[str] = set(exclude_hashes)
    for txt in disjoint_pool:
        cjk = _cjk_len(txt)
        if cjk < min_cjk:
            continue
        h = _norm_hash(txt)
        if h in seen:
            continue
        seen.add(h)
        selected.append({
            "case_id": f"unseen_hu_long_{len(selected) + 1:03d}",
            "label": "human",
            "source": "wdndev/webnovel-chinese (Apache-2.0)",
            "model": "human_webnovel",
            "cjk_chars": cjk,
            "text_sha256_full": h,
            "text_sha256": h[:16],
            "text": txt,
        })
        if len(selected) >= n_samples:
            break
    if len(selected) < n_samples:
        raise RuntimeError(f"Requested {n_samples} unseen longform webnovels >= {min_cjk} CJK, found {len(selected)}")
    return selected


def _load_unseen_detectrlx_novel_ai(
    path: Path,
    exclude_hashes: Set[str],
    per_model: int = 15,
) -> List[Dict[str, Any]]:
    """Select longest unseen DetectRL-X Novel test AI passages (strictly balanced across 4 LLM families)."""
    if not path.is_file():
        raise FileNotFoundError(f"DetectRL-X paired JSONL not found: {path}")
    by_model: Dict[str, List[Tuple[int, str, str]]] = collections.defaultdict(list)
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            obj = json.loads(line)
            if str(obj.get("split", "")).lower() != "test" or str(obj.get("domain", "")) != "Novel":
                continue
            at = (obj.get("llm_generated_text") or "").strip()
            cjk = _cjk_len(at)
            if cjk < 400:
                continue
            h = _norm_hash(at)
            if h in exclude_hashes:
                continue
            by_model[str(obj.get("model") or "unknown")].append((cjk, h, at))

    selected: List[Dict[str, Any]] = []
    seen: Set[str] = set(exclude_hashes)
    for mod in sorted(by_model):
        ranked = sorted(by_model[mod], key=lambda x: (-x[0], x[1]))
        count = 0
        for cjk, h, txt in ranked:
            if h in seen:
                continue
            seen.add(h)
            selected.append({
                "case_id": f"unseen_ai_novel_{len(selected) + 1:03d}",
                "label": "ai",
                "source": "WUJUNCHAO/DetectRL-X Novel test (MIT)",
                "model": mod,
                "cjk_chars": cjk,
                "text_sha256_full": h,
                "text_sha256": h[:16],
                "text": txt,
            })
            count += 1
            if count >= per_model:
                break
        if count < per_model:
            raise RuntimeError(f"Model {mod!r} had only {count}/{per_model} unseen Novel test AI passages >= 400 CJK")
    return selected


def _prf1_dict(tp: int, fp: int, fn: int, tn: int) -> Dict[str, Any]:
    prec = tp / float(max(1, tp + fp))
    rec = tp / float(max(1, tp + fn))
    f1 = 2.0 * prec * rec / max(1e-9, prec + rec)
    fpr = fp / float(max(1, fp + tn))
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "recall_wilson_95_ci": wilson_ci(tp, tp + fn),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
        "fpr_wilson_95_ci": wilson_ci(fp, fp + tn),
    }


def _compute_canonical_seal(rows: Sequence[Dict[str, Any]]) -> str:
    """Hash canonical case rows (ids, labels, hashes, and per-layer verdicts) so metric tampering breaks the seal."""
    canonical = [
        [
            r["case_id"],
            r["label"],
            r["text_sha256"],
            bool(r["l1_review"]),
            round(float(r["l15_prob"]), 4),
            bool(r["l15_triggered"]),
            r["unified_verdict"],
        ]
        for r in rows
    ]
    return hashlib.sha256(json.dumps(canonical, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]


def _evaluate_longform_cases(
    cases: List[Dict[str, Any]], median_ai_cjk: int, cfg: Dict[str, Any], mdl: Dict[str, Any]
) -> Dict[str, Any]:
    """Score full-chapter and length-matched slices across Layer 1, Layer 1.5, and unified detector."""
    c_l1, c_l15, c_uni = collections.Counter(), collections.Counter(), collections.Counter()
    c_l1_lm, c_l15_lm = collections.Counter(), collections.Counter()
    hu_probs: List[float] = []
    hu_probs_lm: List[float] = []
    ai_probs: List[float] = []
    by_model: Dict[str, List[int]] = collections.defaultdict(lambda: [0, 0, 0])
    manifest_rows: List[Dict[str, Any]] = []

    for item in cases:
        txt = item["text"]
        lbl = 1 if item["label"] == "ai" else 0
        sc = sepia_lint.compute_score(txt, config=cfg)
        l1_hit = (sc.get("meter") or {}).get("state") == "review_recommended"
        l15_res = fsc.score_flat_sketch(txt, model=mdl)
        l15_hit = bool(l15_res["triggered"])
        det = ai_detector.detect_ai_prose(txt)
        uni_hit = det["verdict"] == "high_ai_risk"
        prob = float(l15_res["probability"] or 0.0)
        (ai_probs if lbl == 1 else hu_probs).append(prob)

        for ctr, hit in ((c_l1, l1_hit), (c_l15, l15_hit), (c_uni, uni_hit)):
            k = "tp" if (lbl == 1 and hit) else "fp" if (lbl == 0 and hit) else "fn" if (lbl == 1 and not hit) else "tn"
            ctr[k] += 1

        if lbl == 0:
            lm_txt = _truncate_to_cjk_budget(txt, median_ai_cjk)
            sc_lm = sepia_lint.compute_score(lm_txt, config=cfg)
            l1_lm_hit = (sc_lm.get("meter") or {}).get("state") == "review_recommended"
            l15_lm_res = fsc.score_flat_sketch(lm_txt, model=mdl)
            l15_lm_hit = bool(l15_lm_res["triggered"])
            hu_probs_lm.append(float(l15_lm_res["probability"] or 0.0))
        else:
            l1_lm_hit, l15_lm_hit = l1_hit, l15_hit
        for ctr, hit in ((c_l1_lm, l1_lm_hit), (c_l15_lm, l15_lm_hit)):
            k = "tp" if (lbl == 1 and hit) else "fp" if (lbl == 0 and hit) else "fn" if (lbl == 1 and not hit) else "tn"
            ctr[k] += 1

        if lbl == 1:
            by_model[item["model"]][0] += int(l15_hit)
            by_model[item["model"]][1] += int(uni_hit)
            by_model[item["model"]][2] += 1

        manifest_rows.append({
            "case_id": item["case_id"], "label": item["label"], "source": item["source"],
            "model": item["model"], "cjk_chars": item["cjk_chars"], "text_sha256": item["text_sha256"],
            "l1_review": l1_hit, "l15_prob": prob, "l15_triggered": l15_hit, "unified_verdict": det["verdict"],
        })

    return {
        "c_l1": c_l1, "c_l15": c_l15, "c_uni": c_uni,
        "c_l1_lm": c_l1_lm, "c_l15_lm": c_l15_lm,
        "hu_probs": hu_probs, "hu_probs_lm": hu_probs_lm, "ai_probs": ai_probs,
        "by_model": by_model, "manifest_rows": manifest_rows,
    }


def run_unseen_longform_benchmark(
    data_dir: Path,
    n_human: int = 60,
    per_model_ai: int = 15,
    min_human_cjk: int = 2000,
) -> Dict[str, Any]:
    """Execute the >=50 unseen modern Chinese novel blind benchmark (full-chapter + length-matched slice)."""
    t0 = time.perf_counter()
    cfg = sepia_lint.load_runtime_config()
    mdl = fsc.load_model()
    tc = mdl.get("training_corpus") or {}
    if tc.get("training_mode") != "pure_same_domain_paired":
        raise RuntimeError(
            f"Expected pure_same_domain_paired Layer 1.5 model to guarantee webnovel[:85%] is unseen; got {tc.get('training_mode')!r}"
        )

    bt_hashes = _collect_blindtest_hashes(REPO_ROOT / "blindtest")
    train_hashes = _collect_detectrlx_non_test_hashes(data_dir / "detectrl_x_zh_paired.jsonl")
    if not train_hashes:
        raise RuntimeError("No non-test DetectRL-X hashes collected; refusing to claim zero train overlap.")
    exclude_full = bt_hashes | train_hashes

    humans = _load_unseen_webnovel_longform(
        data_dir / "webnovel_example.jsonl", exclude_full, min_cjk=min_human_cjk, n_samples=n_human
    )
    human_full_hashes = {x["text_sha256_full"] for x in humans}
    ais = _load_unseen_detectrlx_novel_ai(
        data_dir / "detectrl_x_zh_paired.jsonl", exclude_full | human_full_hashes, per_model=per_model_ai
    )
    cases = humans + ais
    case_full_hashes = {x["text_sha256_full"] for x in cases}
    train_overlap_cnt = len(case_full_hashes & train_hashes)
    bt_overlap_cnt = len(case_full_hashes & bt_hashes)
    median_ai_cjk = sorted(x["cjk_chars"] for x in ais)[len(ais) // 2]

    ev = _evaluate_longform_cases(cases, median_ai_cjk, cfg, mdl)
    c_l1, c_l15, c_uni = ev["c_l1"], ev["c_l15"], ev["c_uni"]
    c_l1_lm, c_l15_lm = ev["c_l1_lm"], ev["c_l15_lm"]
    hu_probs, hu_probs_lm, ai_probs = ev["hu_probs"], ev["hu_probs_lm"], ev["ai_probs"]
    by_model, manifest_rows = ev["by_model"], ev["manifest_rows"]

    return {
        "schema_version": "1.1",
        "version": get_package_version(),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "seal_sha256": _compute_canonical_seal(manifest_rows),
        "seal_scope": "16-hex-char SHA-256 prefix over canonical (case_id, label, text_sha256, l1_review, l15_prob, l15_triggered, unified_verdict) rows",
        "model_thresholds": {
            "threshold": float(mdl.get("threshold", 0.97)),
            "elevated_threshold": float(mdl.get("elevated_threshold", 0.79)),
        },
        "dataset_summary": {
            "total_cases": len(cases),
            "unseen_modern_human_longform_cases": len(humans),
            "unseen_modern_human_min_cjk": min(x["cjk_chars"] for x in humans),
            "unseen_modern_human_median_cjk": sorted(x["cjk_chars"] for x in humans)[len(humans) // 2],
            "unseen_ai_novel_cases": len(ais),
            "unseen_ai_median_cjk": median_ai_cjk,
            "train_overlap_count": train_overlap_cnt,
            "blindtest_overlap_count": bt_overlap_cnt,
            "train_overlap_verified_zero": train_overlap_cnt == 0,
            "blindtest_overlap_verified_zero": bt_overlap_cnt == 0,
            "cross_corpus_length_confound_note": (
                "Full-chapter slice pairs Apache-2.0 webnovel-chinese human chapters (median ~2,536 CJK) "
                "against DetectRL-X Novel test AI passages (median ~988 CJK, 2.57x shorter, cross-corpus). "
                "See `length_matched_slice` below for length-equalized (~988 CJK) metrics."
            ),
        },
        "layer1_core_deterministic": _prf1_dict(c_l1["tp"], c_l1["fp"], c_l1["fn"], c_l1["tn"]),
        "layer1_5_statistical_probe": _prf1_dict(c_l15["tp"], c_l15["fp"], c_l15["fn"], c_l15["tn"]),
        "unified_l1_l15_detector": _prf1_dict(c_uni["tp"], c_uni["fp"], c_uni["fn"], c_uni["tn"]),
        "length_matched_slice": {
            "target_cjk_budget": median_ai_cjk,
            "layer1_core_deterministic": _prf1_dict(c_l1_lm["tp"], c_l1_lm["fp"], c_l1_lm["fn"], c_l1_lm["tn"]),
            "layer1_5_statistical_probe": _prf1_dict(c_l15_lm["tp"], c_l15_lm["fp"], c_l15_lm["fn"], c_l15_lm["tn"]),
            "human_prob_summary": _prob_summary(hu_probs_lm),
        },
        "probability_distribution": {
            "unseen_modern_human_longform": _prob_summary(hu_probs),
            "unseen_ai_novel": _prob_summary(ai_probs),
        },
        "per_model_ai_recall": {
            mod: {
                "count": tot,
                "l15_flagged": k15,
                "l15_recall": round(k15 / float(max(1, tot)), 4),
                "unified_flagged": ku,
                "unified_recall": round(ku / float(max(1, tot)), 4),
                "unified_wilson_95_ci": wilson_ci(ku, tot),
            }
            for mod, (k15, ku, tot) in sorted(by_model.items())
        },
        "cases_manifest": manifest_rows,
    }


def verify_saved_report(report_path: Path = DEFAULT_REPORT_PATH) -> Dict[str, Any]:
    """Verify saved unseen >=50 report canonical seal, recomputed confusion matrices, and >=50 human floor."""
    if not report_path.is_file():
        return {"ok": False, "error": f"Report not found: {report_path}"}
    try:
        rep = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": f"Invalid JSON report: {exc}"}
    rows = rep.get("cases_manifest") or []
    expected = _compute_canonical_seal(rows)
    ds = rep.get("dataset_summary") or {}

    # Recompute Layer 1, Layer 1.5, and Unified confusion counts directly from manifest rows
    c15 = collections.Counter()
    c1 = collections.Counter()
    c_uni = collections.Counter()
    for r in rows:
        lbl = 1 if r.get("label") == "ai" else 0
        uni_hit = r.get("unified_verdict") == "high_ai_risk"
        for ctr, hit in ((c1, bool(r.get("l1_review"))), (c15, bool(r.get("l15_triggered"))), (c_uni, uni_hit)):
            k = "tp" if (lbl == 1 and hit) else "fp" if (lbl == 0 and hit) else "fn" if (lbl == 1 and not hit) else "tn"
            ctr[k] += 1
    l15_block = rep.get("layer1_5_statistical_probe") or {}
    l1_block = rep.get("layer1_core_deterministic") or {}
    uni_block = rep.get("unified_l1_l15_detector") or {}
    lm_l15 = ((rep.get("length_matched_slice") or {}).get("layer1_5_statistical_probe") or {})
    l15_recomputed_fpr = round(c15["fp"] / float(max(1, c15["fp"] + c15["tn"])), 4)
    counts_match = (
        c15["tp"] == l15_block.get("tp")
        and c15["fp"] == l15_block.get("fp")
        and c15["fn"] == l15_block.get("fn")
        and c15["tn"] == l15_block.get("tn")
        and abs(float(l15_block.get("fpr", -1.0)) - l15_recomputed_fpr) <= 1e-4
        and c1["tp"] == l1_block.get("tp")
        and c1["fp"] == l1_block.get("fp")
        and c1["fn"] == l1_block.get("fn")
        and c1["tn"] == l1_block.get("tn")
        and c_uni["tp"] == uni_block.get("tp")
        and c_uni["fp"] == uni_block.get("fp")
        and c_uni["fn"] == uni_block.get("fn")
        and c_uni["tn"] == uni_block.get("tn")
        and isinstance(lm_l15.get("fpr"), (int, float))
        and float(lm_l15["fpr"]) <= 0.05
    )
    ok = (
        rep.get("seal_sha256") == expected
        and counts_match
        and bool(ds.get("train_overlap_verified_zero"))
        and bool(ds.get("blindtest_overlap_verified_zero"))
        and int(ds.get("unseen_modern_human_longform_cases", 0)) >= 50
        and int(ds.get("unseen_modern_human_min_cjk", 0)) >= 2000
        and l15_recomputed_fpr <= 0.05
    )
    return {
        "ok": ok,
        "seal_match": rep.get("seal_sha256") == expected,
        "counts_match": counts_match,
        "unseen_human_cases": ds.get("unseen_modern_human_longform_cases", 0),
        "unseen_ai_cases": ds.get("unseen_ai_novel_cases", 0),
        "l1_human_fpr": l1_block.get("fpr"),
        "l15_human_fpr": l15_block.get("fpr"),
        "length_matched_l15_fpr": ((rep.get("length_matched_slice") or {}).get("layer1_5_statistical_probe") or {}).get("fpr"),
        "unified_f1": (rep.get("unified_l1_l15_detector") or {}).get("f1"),
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError, OSError):
                pass
    ap = argparse.ArgumentParser(description="Run or verify >=50 unseen modern Chinese novel blind benchmark.")
    ap.add_argument("--data-dir", default=None, help="Directory with webnovel_example.jsonl and detectrl_x_zh_paired.jsonl.")
    ap.add_argument("--out", default=str(DEFAULT_REPORT_PATH), help="Output JSON report path.")
    ap.add_argument("--n-human", type=int, default=60)
    ap.add_argument("--per-model-ai", type=int, default=15)
    ap.add_argument("--min-human-cjk", type=int, default=2000)
    ap.add_argument("--verify-only", action="store_true", help="Verify existing sealed JSON report (CI mode).")
    args = ap.parse_args(argv)

    if args.verify_only:
        res = verify_saved_report(Path(args.out))
        print(json.dumps(res, ensure_ascii=False, indent=2, allow_nan=False))
        return 0 if res.get("ok") else 1

    if not args.data_dir:
        ap.error("--data-dir is required unless --verify-only is specified")
    rep = run_unseen_longform_benchmark(
        Path(args.data_dir),
        n_human=args.n_human,
        per_model_ai=args.per_model_ai,
        min_human_cjk=args.min_human_cjk,
    )
    out_p = Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(rep, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    summary = {k: v for k, v in rep.items() if k != "cases_manifest"}
    print(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
