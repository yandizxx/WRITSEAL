#!/usr/bin/env python3
"""A+/A/B/C 4-Tier AI-Signal & Human Double-Blind Review Protocol Engine (WRITSEAL v2.22.0).

Pure Python >= 3.10 standard library, zero external dependencies.
Provides:
  1. Canonical A+ / A / B / C 4-tier AI-signal & editorial review-priority rubric
     (explicitly separated from literary quality — honoring WRITSEAL's `统计特征 ≠ 文学质量` red line).
  2. Automated local compute tier baseline (zero API cost, deterministic latency telemetry)
     using dynamic thresholds loaded from the report / bundled Layer 1.5 model.
  3. True double-blind CWE-1236-safe CSV export (`export-blind-sheet`): shuffles cases with a
     deterministic seed and replaces `case_id` with opaque `BLIND_001`..`BLIND_N` IDs so neither
     ground-truth labels (`_hu_`/`_ai_`) nor class ordering leak to human reviewers.
  4. Quadratic Weighted Cohen's Kappa (kappa_w), exact/adjacent agreement, and Spearman
     rank correlation scoring once real human CSVs are submitted (`score-human-blind`).

STRICT INTEGRITY RULE: Never fabricates human annotations (`human_reviewers_submitted == 0`
and `human_blind_review_completed == False` until real human CSVs are adjudicated).
"""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_fixed import flat_sketch_classifier as fsc  # noqa: E402
from ai_fixed.config_loader import get_package_version  # noqa: E402

GRADES: Tuple[str, ...] = ("A+", "A", "B", "C")
GRADE_TO_ORD: Dict[str, int] = {"A+": 3, "A": 2, "B": 1, "C": 0}
DEFAULT_PROTOCOL_PATH = REPO_ROOT / "benchmarks" / "graded_blind_review_protocol.json"
DEFAULT_UNSEEN50_PATH = REPO_ROOT / "benchmarks" / "unseen_longform_blind50_report_v222.json"

# Strictly scoped to AI-signal & review-priority tiers (never equated to literary quality).
RUBRIC_SPEC: Dict[str, Dict[str, Any]] = {
    "A+": {
        "ordinal": 3,
        "label_zh": "低 AI 信号（无需优先介入）",
        "criteria": "Layer 1 规则门禁未触发且 Layer 1.5 统计概率低于预警线；仅代表低 AI 模板信号，不等同于文学优劣。",
    },
    "A": {
        "ordinal": 2,
        "label_zh": "轻度复核信号（单层触发/抽查）",
        "criteria": "仅 Layer 1 套话密度偏高或 Layer 1.5 处于预警区间 [elevated, threshold)，建议人工按语境抽查。",
    },
    "B": {
        "ordinal": 1,
        "label_zh": "高统计白描信号（建议重点润色）",
        "criteria": "Layer 1.5 统计探针达到高风险阈值 (>= threshold)，提示明显语篇平滑或模板化分布。",
    },
    "C": {
        "ordinal": 0,
        "label_zh": "双层共振高风险信号（优先核查）",
        "criteria": "Layer 1 确定性规则门禁与 Layer 1.5 统计探针同时触发，建议优先做结构与表达核查。",
    },
}


def sanitize_csv_cell(val: Any) -> str:
    """Neutralize spreadsheet formula injection (CWE-1236) including leading whitespace."""
    s = "" if val is None else str(val)
    stripped = s.lstrip(" \t\r\n")
    if stripped and stripped[0] in ("=", "+", "-", "@"):
        return "'" + s
    return s


def map_automated_tier(l1_review: bool, l15_prob: float, threshold: float = 0.97, elevated: float = 0.79) -> str:
    """Deterministic local compute mapping from WRITSEAL signals to A+/A/B/C review-priority tier."""
    if l15_prob >= threshold and l1_review:
        return "C"
    if l15_prob >= threshold:
        return "B"
    if l15_prob >= elevated or l1_review:
        return "A"
    return "A+"


def compute_quadratic_weighted_kappa(grades_a: Sequence[str], grades_b: Sequence[str]) -> Dict[str, Any]:
    """Compute exact Quadratic Weighted Cohen's Kappa (kappa_w) on 4-tier A+/A/B/C grades."""
    if len(grades_a) != len(grades_b) or not grades_a:
        raise ValueError("grades_a and grades_b must be non-empty sequences of equal length")
    n = len(grades_a)
    k = len(GRADES)
    obs = [[0] * k for _ in range(k)]
    hist_a = [0] * k
    hist_b = [0] * k
    exact = 0
    adjacent = 0
    for ga, gb in zip(grades_a, grades_b):
        if ga not in GRADE_TO_ORD or gb not in GRADE_TO_ORD:
            raise ValueError(f"Invalid grade pair: ({ga}, {gb}); expected one of {GRADES}")
        ia, ib = GRADE_TO_ORD[ga], GRADE_TO_ORD[gb]
        obs[ia][ib] += 1
        hist_a[ia] += 1
        hist_b[ib] += 1
        if ia == ib:
            exact += 1
        if abs(ia - ib) <= 1:
            adjacent += 1

    num = 0.0
    den = 0.0
    denom_w = float((k - 1) ** 2)
    for i in range(k):
        for j in range(k):
            w = ((i - j) ** 2) / denom_w
            exp_ij = (hist_a[i] * hist_b[j]) / float(n)
            num += w * obs[i][j]
            den += w * exp_ij

    if den <= 1e-12:
        return {
            "n": n,
            "kappa_w": None,
            "degenerate_expected_zero": True,
            "exact_agreement": round(exact / float(n), 4),
            "adjacent_agreement": round(adjacent / float(n), 4),
        }
    return {
        "n": n,
        "kappa_w": round(1.0 - (num / den), 4),
        "degenerate_expected_zero": False,
        "exact_agreement": round(exact / float(n), 4),
        "adjacent_agreement": round(adjacent / float(n), 4),
    }


def _ranks(vals: Sequence[float]) -> List[float]:
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    r = [0.0] * len(vals)
    i = 0
    while i < len(vals):
        j = i
        while j + 1 < len(vals) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg_rank = 0.5 * (i + j) + 1.0
        for t in range(i, j + 1):
            r[order[t]] = avg_rank
        i = j + 1
    return r


def spearman_rank_correlation(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    """Compute exact tie-aware Spearman rank correlation."""
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx = sum(rx) / float(len(rx))
    my = sum(ry) / float(len(ry))
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    vy = math.sqrt(sum((b - my) ** 2 for b in ry))
    if vx <= 1e-12 or vy <= 1e-12:
        return None
    return round(cov / (vx * vy), 4)


def build_protocol_from_unseen50(report_path: Path = DEFAULT_UNSEEN50_PATH) -> Dict[str, Any]:
    """Generate the locked A+/A/B/C compute baseline & human blind-review protocol manifest."""
    if not report_path.is_file():
        raise FileNotFoundError(f"Unseen >=50 report not found: {report_path}")
    rep = json.loads(report_path.read_text(encoding="utf-8"))
    rows = rep.get("cases_manifest") or []
    mdl = fsc.load_model()
    thr_meta = rep.get("model_thresholds") or {}
    thr = float(thr_meta.get("threshold", mdl.get("threshold", 0.97)))
    elev = float(thr_meta.get("elevated_threshold", mdl.get("elevated_threshold", 0.79)))

    hu_dist: collections.Counter[str] = collections.Counter()
    ai_dist: collections.Counter[str] = collections.Counter()
    graded_rows: List[Dict[str, Any]] = []
    for r in rows:
        tier = map_automated_tier(bool(r["l1_review"]), float(r["l15_prob"]), threshold=thr, elevated=elev)
        (ai_dist if r["label"] == "ai" else hu_dist)[tier] += 1
        graded_rows.append({
            "case_id": r["case_id"],
            "text_sha256": r["text_sha256"],
            "automated_tier": tier,
            "automated_ordinal": GRADE_TO_ORD[tier],
            "human_tier_r1": None,
            "human_tier_r2": None,
            "human_consensus_tier": None,
        })

    human_status = {
        "human_blind_review_completed": False,
        "human_reviewers_required": 2,
        "human_reviewers_submitted": 0,
        "target_min_kappa_w": 0.70,
        "human_kappa_w": None,
        "human_vs_writseal_spearman_rho": None,
        "integrity_note": (
            "Zero human annotations fabricated; run "
            "`python3 -B benchmarks/graded_blind_review.py export-blind-sheet --out-csv sheet.csv --key-out key.json` "
            "and `python3 -B benchmarks/graded_blind_review.py score-human-blind --csv-a r1.csv --csv-b r2.csv --key key.json` "
            "after real reviewers submit CSVs."
        ),
    }
    mapping_rule = {
        "threshold": thr,
        "elevated_threshold": elev,
        "formula": "C if (l15_prob >= threshold and l1_review) else B if (l15_prob >= threshold) else A if (l15_prob >= elevated or l1_review) else A+",
        "policy_guardrail": "AI-signal & review-priority tiers only; NEVER equated to literary quality or proof of authorship.",
    }
    seal = _compute_protocol_seal(graded_rows, mapping_rule, human_status)

    return {
        "schema_version": "1.1",
        "version": get_package_version(),
        "source_benchmark": "benchmarks/unseen_longform_blind50_report_v222.json",
        "protocol_seal_sha256": seal,
        "mapping_rule": mapping_rule,
        "rubric_tiers": RUBRIC_SPEC,
        "compute_tiers": {
            "tier_0_local_cpu": {
                "engine": "WRITSEAL Layer 1 (22 core rules) + Layer 1.5 v3.3 (meta-cleaned L2 logistic)",
                "api_cost_usd": 0.0,
                "total_cases_scored": len(rows),
                "total_elapsed_ms": rep.get("elapsed_ms"),
                "avg_ms_per_case": round(float(rep.get("elapsed_ms", 0.0)) / max(1, len(rows)), 2),
                "human_tier_distribution": {g: hu_dist.get(g, 0) for g in GRADES},
                "ai_tier_distribution": {g: ai_dist.get(g, 0) for g in GRADES},
            },
            "tier_1_multi_llm_blind_judge": {
                "status": "supported_via_evaluate_and_reliability_cli",
                "prerequisite": "Generate per-case manifests with `sepia-lint evaluate` first, then aggregate with `writseal reliability`.",
                "command": "writseal reliability --manifests ./manifests_dir --arbitration-ledger arbitration.json --json",
                "api_runs_executed_in_sandbox": 0,
            },
        },
        "human_double_blind_status": human_status,
        "cases": graded_rows,
    }


def _load_texts_lookup(texts_jsonl: Optional[Path]) -> Dict[str, str]:
    if texts_jsonl is None:
        return {}
    lookup: Dict[str, str] = {}
    for line in texts_jsonl.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        obj = json.loads(raw)
        if not isinstance(obj, dict):
            continue
        txt = str(obj.get("text") or obj.get("content") or "")
        for k in (obj.get("case_id"), obj.get("text_sha256")):
            if k and txt:
                lookup[str(k)] = txt
    return lookup


def export_blind_csv(
    protocol: Dict[str, Any],
    out_csv: Path,
    seed: int = 20261213,
    key_out: Optional[Path] = None,
    texts_jsonl: Optional[Path] = None,
    out_md: Optional[Path] = None,
    include_structure_cols: bool = False,
) -> int:
    """Export shuffled, opaque-ID (`BLIND_001`..`BLIND_N`), CWE-1236-sanitized blind grading sheet."""
    rows = list(protocol.get("cases") or [])
    rng = random.Random(seed)
    rng.shuffle(rows)
    text_lookup = _load_texts_lookup(texts_jsonl)
    key_map: Dict[str, str] = {}
    md_lines = ["# WRITSEAL 匿名双盲分级评审卷", ""]
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        from ai_fixed.structure_probe import STRUCTURAL_RUBRIC_FIELDS
        extra_cols = list(STRUCTURAL_RUBRIC_FIELDS) if include_structure_cols else []
        w.writerow(["blind_id", "text_sha256", "reviewer_grade_Aplus_A_B_C", "reviewer_notes"] + extra_cols)
        for idx, r in enumerate(rows, 1):
            bid = f"BLIND_{idx:03d}"
            key_map[bid] = r["case_id"]
            w.writerow([sanitize_csv_cell(bid), sanitize_csv_cell(r["text_sha256"]), "", ""] + [""] * len(extra_cols))
            if out_md is not None:
                txt = text_lookup.get(r["case_id"]) or text_lookup.get(r["text_sha256"]) or f"[未提供正文，sha256={r['text_sha256']}]"
                md_lines.extend([f"## {bid}", "", txt, ""])
    key_path = key_out if key_out is not None else out_csv.with_suffix(".key.json")
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_text(
        json.dumps({"seed": seed, "blind_to_case_id": key_map}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    if out_md is not None:
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text("\n".join(md_lines), encoding="utf-8")
    return len(rows)


def score_human_blind_csvs(
    protocol: Dict[str, Any],
    csv_a: Path,
    csv_b: Path,
    key_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Score two real human blind-review CSVs (keyed by opaque `blind_id` or legacy `case_id`)."""
    blind_map: Dict[str, str] = {}
    if key_path is not None:
        blind_map = dict((json.loads(key_path.read_text(encoding="utf-8"))).get("blind_to_case_id") or {})

    from ai_fixed.structure_probe import STRUCTURAL_RUBRIC_FIELDS
    struct_scores: Dict[str, List[int]] = {f: [] for f in STRUCTURAL_RUBRIC_FIELDS}

    def _load(p: Path) -> Dict[str, str]:
        out: Dict[str, str] = {}
        with p.open("r", encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                raw_id = (row.get("blind_id") or row.get("case_id") or "").strip()
                g = (row.get("reviewer_grade_Aplus_A_B_C") or "").strip().upper()
                if not raw_id and not g:
                    continue  # skip trailing blank CSV rows
                if key_path is not None:
                    if raw_id not in blind_map:
                        raise ValueError(f"Unknown blind_id '{raw_id}' in {p} (not found in key {key_path})")
                    cid = blind_map[raw_id]
                else:
                    cid = raw_id
                if cid in out:
                    raise ValueError(f"Duplicate id in {p}: {raw_id}")
                if g not in GRADE_TO_ORD:
                    raise ValueError(f"Invalid grade '{g}' for {raw_id} in {p}; expected one of {GRADES}")
                out[cid] = g
                for sf in STRUCTURAL_RUBRIC_FIELDS:
                    raw_sv = (row.get(sf) or "").strip()
                    if raw_sv.isdigit() and 1 <= int(raw_sv) <= 5:
                        struct_scores[sf].append(int(raw_sv))
        return out

    ra, rb = _load(csv_a), _load(csv_b)
    valid_ids = [c["case_id"] for c in (protocol.get("cases") or [])]
    if set(ra.keys()) != set(valid_ids) or set(rb.keys()) != set(valid_ids):
        raise ValueError("Reviewer CSV ids must match protocol cases 1:1")
    ga = [ra[cid] for cid in valid_ids]
    gb = [rb[cid] for cid in valid_ids]
    kw = compute_quadratic_weighted_kappa(ga, gb)
    human_avg = [0.5 * (GRADE_TO_ORD[ra[cid]] + GRADE_TO_ORD[rb[cid]]) for cid in valid_ids]
    auto_ord = [float(c["automated_ordinal"]) for c in protocol["cases"]]
    rho = spearman_rank_correlation(human_avg, auto_ord)
    target_min_kw = float((protocol.get("human_double_blind_status") or {}).get("target_min_kappa_w", 0.70))
    return {
        "ok": kw.get("kappa_w") is not None and float(kw["kappa_w"]) >= target_min_kw,
        "target_min_kappa_w": target_min_kw,
        "quadratic_weighted_kappa": kw,
        "human_vs_writseal_spearman_rho": rho,
        **(
            {
                "structural_rubric_summary": {
                    sf: {"count": len(vals), "mean": round(sum(vals) / len(vals), 2)}
                    for sf, vals in struct_scores.items()
                    if vals
                }
            }
            if any(struct_scores.values())
            else {}
        ),
        "_reviewer_a": ra,
        "_reviewer_b": rb,
    }


def record_human_blind_csvs(
    protocol: Dict[str, Any],
    csv_a: Path,
    csv_b: Path,
    key_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Ingest 2 real human reviewer CSVs, populate consensus tiers, and re-seal protocol."""
    scored = score_human_blind_csvs(protocol, csv_a, csv_b, key_path=key_path)
    ra = scored.pop("_reviewer_a")
    rb = scored.pop("_reviewer_b")
    updated = json.loads(json.dumps(protocol))
    ord_to_grade = {v: k for k, v in GRADE_TO_ORD.items()}
    for c in updated["cases"]:
        cid = c["case_id"]
        g1, g2 = ra[cid], rb[cid]
        c["human_tier_r1"] = g1
        c["human_tier_r2"] = g2
        avg_ord = round(0.5 * (GRADE_TO_ORD[g1] + GRADE_TO_ORD[g2]))
        c["human_consensus_tier"] = ord_to_grade.get(int(avg_ord), g1)
    hs = dict(updated.get("human_double_blind_status") or {})
    hs["human_blind_review_completed"] = True
    hs["human_reviewers_submitted"] = 2
    hs["human_kappa_w"] = scored["quadratic_weighted_kappa"].get("kappa_w")
    hs["human_vs_writseal_spearman_rho"] = scored["human_vs_writseal_spearman_rho"]
    updated["human_double_blind_status"] = hs
    updated["protocol_seal_sha256"] = _compute_protocol_seal(
        updated["cases"], updated.get("mapping_rule") or {}, hs
    )
    return updated


def _compute_protocol_seal(
    rows: Sequence[Dict[str, Any]],
    mapping_rule: Dict[str, Any],
    human_status: Dict[str, Any],
) -> str:
    payload = {
        "mapping_rule": {
            "threshold": float(mapping_rule.get("threshold", 0.97)),
            "elevated_threshold": float(mapping_rule.get("elevated_threshold", 0.79)),
        },
        "human_double_blind_status": {
            "human_blind_review_completed": bool(human_status.get("human_blind_review_completed", False)),
            "human_reviewers_submitted": int(human_status.get("human_reviewers_submitted", 0)),
            "target_min_kappa_w": float(human_status.get("target_min_kappa_w", 0.70)),
        },
        "cases": [[x["case_id"], x["text_sha256"], x["automated_tier"]] for x in rows],
    }
    return hashlib.sha256(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")).hexdigest()[:16]


def verify_protocol(protocol_path: Path = DEFAULT_PROTOCOL_PATH) -> Dict[str, Any]:
    if not protocol_path.is_file():
        return {"ok": False, "error": f"Protocol file not found: {protocol_path}"}
    try:
        proto = json.loads(protocol_path.read_text(encoding="utf-8"))
        if not isinstance(proto, dict):
            return {"ok": False, "error": "Protocol JSON root must be an object"}
        rows = proto.get("cases")
        if not isinstance(rows, list):
            return {"ok": False, "error": "Protocol 'cases' must be a list"}
        mapping_rule = proto.get("mapping_rule") or {}
        human_status = proto.get("human_double_blind_status") or {}
        if not isinstance(mapping_rule, dict) or not isinstance(human_status, dict):
            return {"ok": False, "error": "Protocol mapping_rule/human_double_blind_status must be dicts"}
        expected = _compute_protocol_seal(rows, mapping_rule, human_status)
        tier0 = ((proto.get("compute_tiers") or {}).get("tier_0_local_cpu") or {})
        hu_dist = tier0.get("human_tier_distribution") or {}
        ai_dist = tier0.get("ai_tier_distribution") or {}
        tier_sum = sum(int(hu_dist.get(g, 0)) + int(ai_dist.get(g, 0)) for g in GRADES)
        tier_sums_match = (tier_sum == len(rows)) and all(
            sum(1 for x in rows if x["automated_tier"] == g) == int(hu_dist.get(g, 0)) + int(ai_dist.get(g, 0))
            for g in GRADES
        )
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": f"Invalid protocol structure: {exc}"}
    ok = proto.get("protocol_seal_sha256") == expected and len(rows) >= 100 and tier_sums_match
    return {
        "ok": ok,
        "seal_match": proto.get("protocol_seal_sha256") == expected,
        "tier_sums_match": tier_sums_match,
        "total_cases": len(rows),
        "human_blind_review_completed": human_status.get("human_blind_review_completed"),
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError, OSError):
                pass
    ap = argparse.ArgumentParser(description="A+/A/B/C graded AI-signal & human double-blind review engine.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_build = sub.add_parser("build-protocol", help="Build locked A+/A/B/C protocol JSON from unseen50 report.")
    p_build.add_argument("--unseen50", default=str(DEFAULT_UNSEEN50_PATH))
    p_build.add_argument("--out", default=str(DEFAULT_PROTOCOL_PATH))
    p_ver = sub.add_parser("verify-protocol", help="Verify protocol seal and structure (CI mode).")
    p_ver.add_argument("--protocol", default=str(DEFAULT_PROTOCOL_PATH))
    p_exp = sub.add_parser("export-blind-sheet", help="Export shuffled opaque-ID CWE-1236-safe blind grading CSV.")
    p_exp.add_argument("--protocol", default=str(DEFAULT_PROTOCOL_PATH))
    p_exp.add_argument("--out-csv", required=True)
    p_exp.add_argument("--key-out", default=None, help="Private blind_id -> case_id JSON mapping path.")
    p_exp.add_argument("--seed", type=int, default=20261213)
    p_exp.add_argument("--texts-jsonl", default=None, help="Optional JSONL with case_id/text_sha256 and text for --out-md.")
    p_exp.add_argument("--out-md", default=None, help="Optional anonymized Markdown review packet path.")
    p_exp.add_argument("--include-structure-cols", action="store_true", help="Append 6 optional StoryScope 1-5 structural rubric columns.")
    p_sc = sub.add_parser("score-human-blind", help="Compute quadratic weighted kappa_w & Spearman rho from 2 reviewer CSVs.")
    p_rec = sub.add_parser("record-human-blind", help="Write 2 real human reviewer CSVs into protocol JSON and re-seal.")
    p_rec.add_argument("--protocol", default=str(DEFAULT_PROTOCOL_PATH))
    p_rec.add_argument("--csv-a", required=True)
    p_rec.add_argument("--csv-b", required=True)
    p_rec.add_argument("--key", default=None)
    p_rec.add_argument("--out", default=str(DEFAULT_PROTOCOL_PATH))
    p_sc.add_argument("--protocol", default=str(DEFAULT_PROTOCOL_PATH))
    p_sc.add_argument("--csv-a", required=True)
    p_sc.add_argument("--csv-b", required=True)
    p_sc.add_argument("--key", default=None, help="Optional blind_id -> case_id key JSON from export-blind-sheet.")
    args = ap.parse_args(argv)

    if args.cmd == "build-protocol":
        proto = build_protocol_from_unseen50(Path(args.unseen50))
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(proto, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(json.dumps({k: v for k, v in proto.items() if k != "cases"}, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    if args.cmd == "verify-protocol":
        res = verify_protocol(Path(args.protocol))
        print(json.dumps(res, ensure_ascii=False, indent=2, allow_nan=False))
        return 0 if res.get("ok") else 1
    if args.cmd == "export-blind-sheet":
        proto = json.loads(Path(args.protocol).read_text(encoding="utf-8"))
        n = export_blind_csv(
            proto,
            Path(args.out_csv),
            seed=args.seed,
            key_out=Path(args.key_out) if args.key_out else None,
            texts_jsonl=Path(args.texts_jsonl) if args.texts_jsonl else None,
            out_md=Path(args.out_md) if args.out_md else None,
            include_structure_cols=bool(args.include_structure_cols),
        )
        print(json.dumps({"ok": True, "exported_rows": n, "out_csv": args.out_csv}, ensure_ascii=False))
        return 0
    if args.cmd == "record-human-blind":
        proto = json.loads(Path(args.protocol).read_text(encoding="utf-8"))
        updated = record_human_blind_csvs(
            proto, Path(args.csv_a), Path(args.csv_b), key_path=Path(args.key) if args.key else None
        )
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(updated, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(json.dumps({"ok": True, "human_double_blind_status": updated["human_double_blind_status"], "protocol_seal_sha256": updated["protocol_seal_sha256"]}, ensure_ascii=False, indent=2))
        return 0
    proto = json.loads(Path(args.protocol).read_text(encoding="utf-8"))
    res = score_human_blind_csvs(proto, Path(args.csv_a), Path(args.csv_b), key_path=Path(args.key) if args.key else None)
    res.pop("_reviewer_a", None)
    res.pop("_reviewer_b", None)
    print(json.dumps(res, ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
