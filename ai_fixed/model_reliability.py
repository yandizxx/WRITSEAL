#!/usr/bin/env python3
"""Offline Multi-Model Reliability, Error Correlation & Cost-Accuracy Analyzer (v2.6.1).

Pure Python >= 3.10 standard library, offline-first, zero external dependencies.
Provides:
  1. Pairwise Model Error Correlation (phi / MCC, error Jaccard overlap, conditional
     co-error rate, and joint-error lift over independence).
  2. Ensemble Independence Assessment (mean off-diagonal error correlation and
     effective independent model count N_eff).
  3. Review Cost vs. Accuracy Comparison across single models and ensemble voting
     rules (majority, unanimous, any-revise) with 95% Wilson CIs and Pareto frontier.
  4. CLI-accessible bridge from saved `review_ledger` manifests + human arbitration ledger.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from .chapter_discovery import ensure_no_symlink_in_path
    from .config_loader import get_package_version
    from . import review_ledger
else:
    from chapter_discovery import ensure_no_symlink_in_path  # type: ignore
    from config_loader import get_package_version  # type: ignore
    import review_ledger  # type: ignore

APP_VERSION: str = f"v{get_package_version()}"
RELIABILITY_SCHEMA_VERSION: str = "1.1"
CORRELATED_ERROR_THRESHOLD: float = 0.60


def wilson_ci(k: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    """Return 95% Wilson score confidence interval (low, high) for k successes in n trials."""
    if n <= 0:
        return 0.0, 1.0
    p = max(0.0, min(1.0, k / float(n)))
    denom = 1.0 + (z * z) / float(n)
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) / n) + (z * z) / (4.0 * n * n))) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


def _prf1(tp: int, fp: int, fn: int) -> Tuple[float, float, float]:
    if tp == 0:
        return 0.0, 0.0, 0.0
    prec = tp / float(tp + fp)
    rec = tp / float(tp + fn)
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    return round(prec, 4), round(rec, 4), round(f1, 4)


def _finite_nonneg(raw: Any, field: str) -> float:
    if isinstance(raw, bool):
        raise ValueError(f"字段 {field} 不能为布尔值: {raw!r}")
    try:
        val = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"字段 {field} 必须为有限非负数值: {raw!r}") from exc
    if not math.isfinite(val) or val < 0.0:
        raise ValueError(f"字段 {field} 不能为 NaN/Inf 或负数: {raw!r}")
    return val


def _norm_verdict(raw: Any) -> Optional[str]:
    if raw is None:
        return None
    val = str(raw).strip().upper()
    return val if val in {"PASS", "REVISE"} else None


def _validate_pricing_table(pricing_table: Optional[Dict[str, Any]]) -> Optional[Dict[str, Dict[str, float]]]:
    if pricing_table is None:
        return None
    if not isinstance(pricing_table, dict):
        raise ValueError("pricing 配置必须为 JSON 对象 {model_id: {input_per_1m, output_per_1m}}。")
    out: Dict[str, Dict[str, float]] = {}
    for mid, rates in pricing_table.items():
        if not isinstance(rates, dict):
            raise ValueError(f"pricing[{mid!r}] 必须为对象。")
        out[str(mid)] = {
            "input_per_1m": _finite_nonneg(rates.get("input_per_1m", 0.0), f"pricing[{mid}].input_per_1m"),
            "output_per_1m": _finite_nonneg(rates.get("output_per_1m", 0.0), f"pricing[{mid}].output_per_1m"),
        }
    return out


def _compute_run_cost(
    model_id: str,
    entry: Dict[str, Any],
    pricing_table: Optional[Dict[str, Dict[str, float]]] = None,
) -> float:
    if entry.get("cost_usd") is not None:
        return _finite_nonneg(entry["cost_usd"], f"{model_id}.cost_usd")
    if not pricing_table or model_id not in pricing_table:
        return 0.0
    rates = pricing_table[model_id]
    raw_in = entry.get("input_tokens")
    raw_out = entry.get("output_tokens")
    in_tok = _finite_nonneg(0.0 if raw_in is None else raw_in, f"{model_id}.input_tokens")
    out_tok = _finite_nonneg(0.0 if raw_out is None else raw_out, f"{model_id}.output_tokens")
    cost = (in_tok * rates["input_per_1m"] + out_tok * rates["output_per_1m"]) / 1_000_000.0
    return _finite_nonneg(cost, f"{model_id}.computed_cost_usd")


def _resolve_gold_verdict(rec: Dict[str, Any]) -> str:
    if not isinstance(rec, dict):
        raise ValueError("每条评测样本必须为 JSON 对象。")
    gv = _norm_verdict(rec.get("gold_verdict"))
    if gv is not None:
        return gv
    gold_ids = rec.get("gold_issue_ids")
    if isinstance(gold_ids, list):
        return "REVISE" if len(gold_ids) > 0 else "PASS"
    raise ValueError(f"案例 {rec.get('case_id', '<unknown>')} 缺少合法 gold_verdict（PASS|REVISE）或 gold_issue_ids")


def _require_models_dict(rec: Dict[str, Any]) -> Dict[str, Any]:
    models = rec.get("models")
    if models is None:
        return {}
    if not isinstance(models, dict):
        raise ValueError(f"样本 models 字段必须为 JSON 对象，实际为: {type(models).__name__}")
    return models


def _discover_models(records: Sequence[Dict[str, Any]]) -> List[str]:
    names = set()
    for rec in records:
        if not isinstance(rec, dict):
            raise ValueError("每条评测样本必须为 JSON 对象。")
        models = _require_models_dict(rec)
        names.update(str(k) for k in models.keys())
    return sorted(names)


def _accumulate_issue_overlap(rec: Dict[str, Any], entry: Dict[str, Any]) -> Tuple[bool, int, int, int]:
    if not (isinstance(rec.get("gold_issue_ids"), list) and isinstance(entry.get("issue_ids"), list)):
        return False, 0, 0, 0
    gset = {str(x).strip().lower() for x in rec["gold_issue_ids"] if str(x).strip()}
    pset = {str(x).strip().lower() for x in entry["issue_ids"] if str(x).strip()}
    return True, len(gset & pset), len(pset - gset), len(gset - pset)


def _build_model_summary(
    model_id: str,
    counts: Tuple[int, int, int, int],
    issue_counts: Tuple[bool, int, int, int],
    total_cost: float,
    total_in: int,
    total_out: int,
    latencies: Sequence[float],
) -> Dict[str, Any]:
    tp, fp, tn, fn = counts
    evaluated = tp + fp + tn + fn
    correct = tp + tn
    prec, rec_v, f1 = _prf1(tp, fp, fn)
    summary: Dict[str, Any] = {
        "model_id": model_id,
        "evaluated_cases": evaluated,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "accuracy": round(correct / float(evaluated), 4) if evaluated > 0 else 0.0,
        "accuracy_ci_95": list(wilson_ci(correct, evaluated)),
        "precision": prec,
        "recall": rec_v,
        "f1": f1,
        "error_rate": round((fp + fn) / float(evaluated), 4) if evaluated > 0 else 0.0,
        "total_cost_usd": round(total_cost, 6),
        "avg_cost_per_case_usd": round(total_cost / float(evaluated), 6) if evaluated > 0 else 0.0,
        "cost_per_tp_usd": round(total_cost / float(tp), 6) if tp > 0 else None,
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "avg_latency_ms": round(sum(latencies) / float(len(latencies)), 2) if latencies else None,
    }
    has_issue_gold, iss_tp, iss_fp, iss_fn = issue_counts
    if has_issue_gold:
        ip, ir, if1 = _prf1(iss_tp, iss_fp, iss_fn)
        summary["issue_level"] = {
            "tp": iss_tp, "fp": iss_fp, "fn": iss_fn,
            "precision": ip, "recall": ir, "f1": if1,
        }
    return summary


def evaluate_single_model(
    model_id: str,
    records: Sequence[Dict[str, Any]],
    pricing_table: Optional[Dict[str, Dict[str, float]]] = None,
) -> Tuple[Dict[str, Any], List[Optional[int]]]:
    """Compute verdict/issue accuracy, Wilson CI, cost, and binary error vector for one model."""
    tp = fp = tn = fn = 0
    iss_tp = iss_fp = iss_fn = 0
    has_issue_gold = False
    total_cost = 0.0
    total_in = total_out = 0
    latencies: List[float] = []
    error_vec: List[Optional[int]] = []

    for rec in records:
        gold_v = _resolve_gold_verdict(rec)
        entry = _require_models_dict(rec).get(model_id)
        pred_v = _norm_verdict(entry.get("verdict")) if isinstance(entry, dict) else None
        if pred_v is None or not isinstance(entry, dict):
            error_vec.append(None)
            continue
        error_vec.append(1 if pred_v != gold_v else 0)
        if pred_v == "REVISE":
            tp += int(gold_v == "REVISE")
            fp += int(gold_v == "PASS")
        else:
            tn += int(gold_v == "PASS")
            fn += int(gold_v != "PASS")
        has_g, d_tp, d_fp, d_fn = _accumulate_issue_overlap(rec, entry)
        if has_g:
            has_issue_gold = True
            iss_tp += d_tp
            iss_fp += d_fp
            iss_fn += d_fn
        total_cost += _compute_run_cost(model_id, entry, pricing_table)
        raw_in = entry.get("input_tokens")
        raw_out = entry.get("output_tokens")
        total_in += int(_finite_nonneg(0 if raw_in is None else raw_in, f"{model_id}.input_tokens"))
        total_out += int(_finite_nonneg(0 if raw_out is None else raw_out, f"{model_id}.output_tokens"))
        if entry.get("latency_ms") is not None:
            latencies.append(_finite_nonneg(entry["latency_ms"], f"{model_id}.latency_ms"))

    summary = _build_model_summary(
        model_id, (tp, fp, tn, fn), (has_issue_gold, iss_tp, iss_fp, iss_fn),
        total_cost, total_in, total_out, latencies,
    )
    return summary, error_vec


def compute_pairwise_error_correlation(
    model_a: str,
    err_a: Sequence[Optional[int]],
    model_b: str,
    err_b: Sequence[Optional[int]],
) -> Dict[str, Any]:
    """Compute binary error correlation (phi), error Jaccard, and independence lift for a pair."""
    n11 = n10 = n01 = n00 = 0
    for a, b in zip(err_a, err_b):
        if a is None or b is None:
            continue
        if a == 1 and b == 1:
            n11 += 1
        elif a == 1 and b == 0:
            n10 += 1
        elif a == 0 and b == 1:
            n01 += 1
        else:
            n00 += 1

    shared = n11 + n10 + n01 + n00
    denom_sq = (n11 + n10) * (n01 + n00) * (n11 + n01) * (n10 + n00)
    phi: Optional[float] = round((n11 * n00 - n10 * n01) / math.sqrt(denom_sq), 4) if denom_sq > 0 else None
    union_err = n11 + n10 + n01
    jaccard = round(n11 / float(union_err), 4) if union_err > 0 else 0.0
    p_b_given_a = round(n11 / float(n11 + n10), 4) if (n11 + n10) > 0 else None
    p_a_given_b = round(n11 / float(n11 + n01), 4) if (n11 + n01) > 0 else None
    all_both_err = shared > 0 and n11 == shared

    lift: Optional[float] = None
    if shared > 0 and (n11 + n10) > 0 and (n11 + n01) > 0:
        p_ab = n11 / float(shared)
        p_a = (n11 + n10) / float(shared)
        p_b = (n11 + n01) / float(shared)
        lift = round(p_ab / (p_a * p_b), 4)

    return {
        "pair": [model_a, model_b],
        "shared_cases": shared,
        "both_err": n11,
        "only_a_err": n10,
        "only_b_err": n01,
        "both_correct": n00,
        "phi_correlation": phi,
        "error_jaccard": jaccard,
        "p_b_err_given_a_err": p_b_given_a,
        "p_a_err_given_b_err": p_a_given_b,
        "joint_error_lift": lift,
        "correlated_error_warning": bool((phi is not None and phi >= CORRELATED_ERROR_THRESHOLD) or all_both_err),
    }


def assess_ensemble_independence(
    model_ids: Sequence[str],
    pairwise: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Estimate effective independent model count N_eff from mean off-diagonal error correlation."""
    n_models = len(model_ids)
    warn_pairs = [p["pair"] for p in pairwise if p.get("correlated_error_warning")]
    if n_models <= 1:
        return {
            "model_count": n_models,
            "defined_pairs": 0,
            "total_pairs": 0,
            "mean_error_phi": None,
            "effective_independent_models": float(n_models),
            "independence_ratio": 1.0 if n_models == 1 else 0.0,
            "status": "single_model" if n_models == 1 else "empty",
            "redundant_pairs": [],
        }

    shared_pairs = [p for p in pairwise if int(p.get("shared_cases", 0)) > 0]
    if not shared_pairs:
        return {
            "model_count": n_models,
            "defined_pairs": 0,
            "total_pairs": len(pairwise),
            "mean_error_phi": None,
            "effective_independent_models": None,
            "independence_ratio": None,
            "status": "no_shared_cases",
            "redundant_pairs": [],
        }

    defined_phis: List[float] = []
    effective_phis: List[float] = []
    for p in shared_pairs:
        if p.get("phi_correlation") is not None:
            val = float(p["phi_correlation"])
            defined_phis.append(val)
            effective_phis.append(val)
        elif p["both_err"] == p["shared_cases"]:
            effective_phis.append(1.0)
        elif p["both_err"] == 0 and (p["only_a_err"] > 0 or p["only_b_err"] > 0):
            effective_phis.append(0.0)

    if not effective_phis:
        return {
            "model_count": n_models,
            "defined_pairs": 0,
            "total_pairs": len(pairwise),
            "mean_error_phi": None,
            "effective_independent_models": float(n_models),
            "independence_ratio": 1.0,
            "status": "insufficient_error_variance",
            "redundant_pairs": [],
        }

    mean_eff_phi = sum(effective_phis) / float(len(effective_phis))
    mean_raw_phi = round(sum(defined_phis) / float(len(defined_phis)), 4) if defined_phis else round(mean_eff_phi, 4)
    n_eff = n_models / (1.0 + (n_models - 1) * max(0.0, mean_eff_phi))
    ratio = n_eff / float(n_models)
    status = "high_independence" if ratio >= 0.80 else ("moderate_correlation" if ratio >= 0.55 else "high_redundancy")

    return {
        "model_count": n_models,
        "defined_pairs": len(defined_phis),
        "total_pairs": len(pairwise),
        "mean_error_phi": mean_raw_phi,
        "effective_independent_models": round(n_eff, 4),
        "independence_ratio": round(ratio, 4),
        "status": status,
        "redundant_pairs": warn_pairs,
    }


def _evaluate_ensemble_rule(
    rule_name: str,
    model_ids: Sequence[str],
    records: Sequence[Dict[str, Any]],
    pricing_table: Optional[Dict[str, Dict[str, float]]] = None,
) -> Dict[str, Any]:
    tp = fp = tn = fn = tie_cases = 0
    total_cost = 0.0
    n_req = len(model_ids)
    for rec in records:
        gold_v = _resolve_gold_verdict(rec)
        models_map = _require_models_dict(rec)
        votes: List[str] = []
        case_cost = 0.0
        for mid in model_ids:
            entry = models_map.get(mid)
            if not isinstance(entry, dict):
                continue
            v = _norm_verdict(entry.get("verdict"))
            if v is not None:
                votes.append(v)
                case_cost += _compute_run_cost(mid, entry, pricing_table)
        # Require all participating models to return a valid verdict (no 1-model silent fallback)
        if len(votes) < n_req:
            continue
        revise_cnt = sum(1 for v in votes if v == "REVISE")
        if rule_name == "majority_vote":
            if revise_cnt * 2 == len(votes):
                tie_cases += 1
            pred_v = "REVISE" if revise_cnt > (len(votes) / 2.0) else "PASS"
        elif rule_name == "unanimous_revise":
            pred_v = "REVISE" if revise_cnt == len(votes) else "PASS"
        else:
            pred_v = "REVISE" if revise_cnt >= 1 else "PASS"
        total_cost += case_cost
        if pred_v == "REVISE" and gold_v == "REVISE":
            tp += 1
        elif pred_v == "REVISE" and gold_v == "PASS":
            fp += 1
        elif pred_v == "PASS" and gold_v == "PASS":
            tn += 1
        else:
            fn += 1

    evaluated = tp + fp + tn + fn
    correct = tp + tn
    prec, rec_v, f1 = _prf1(tp, fp, fn)
    return {
        "strategy": f"ensemble:{rule_name}",
        "kind": "ensemble",
        "models": list(model_ids),
        "evaluated_cases": evaluated,
        "tie_cases": tie_cases,
        "tie_break_policy": "pass_on_tie" if rule_name == "majority_vote" else "n/a",
        "accuracy": round(correct / float(evaluated), 4) if evaluated > 0 else 0.0,
        "accuracy_ci_95": list(wilson_ci(correct, evaluated)),
        "precision": prec,
        "recall": rec_v,
        "f1": f1,
        "total_cost_usd": round(total_cost, 6),
        "avg_cost_per_case_usd": round(total_cost / float(evaluated), 6) if evaluated > 0 else 0.0,
        "cost_per_tp_usd": round(total_cost / float(tp), 6) if tp > 0 else None,
    }


def _mark_pareto_frontier(strategies: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for idx, cur in enumerate(strategies):
        if int(cur.get("evaluated_cases", 0)) <= 0:
            out.append({**cur, "pareto_optimal": False, "pareto_excluded_reason": "no_evaluated_cases"})
            continue
        dominated = False
        for jdx, other in enumerate(strategies):
            if idx == jdx or int(other.get("evaluated_cases", 0)) < int(cur["evaluated_cases"]):
                continue
            better_or_eq_f1 = float(other["f1"]) >= float(cur["f1"])
            cheaper_or_eq = float(other["avg_cost_per_case_usd"]) <= float(cur["avg_cost_per_case_usd"])
            strictly_better = (
                float(other["f1"]) > float(cur["f1"])
                or float(other["avg_cost_per_case_usd"]) < float(cur["avg_cost_per_case_usd"])
            )
            if better_or_eq_f1 and cheaper_or_eq and strictly_better:
                dominated = True
                break
        out.append({**cur, "pareto_optimal": not dominated})
    return out



_EVIDENCE_SCHEMA_KEYS = frozenset({"quote", "evidence", "reason", "rationale", "line_no", "chapter", "span"})


def compute_conditional_error_matrix(
    model_ids: List[str],
    records: List[Dict[str, Any]],
    pairwise: Optional[Sequence[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Compute pairwise conditional error probabilities P(err_B | err_A) and raw agreement rate."""
    pw_map = {tuple(p["pair"]): p for p in (pairwise or []) if isinstance(p, dict) and p.get("pair")}
    out: List[Dict[str, Any]] = []
    for i in range(len(model_ids)):
        for j in range(i + 1, len(model_ids)):
            ma, mb = model_ids[i], model_ids[j]
            ea = eb = both_err = agree = total = 0
            for rec in records:
                gold = _resolve_gold_verdict(rec)
                if gold is None:
                    continue
                models_map = _require_models_dict(rec)
                ea_map, eb_map = models_map.get(ma), models_map.get(mb)
                if not isinstance(ea_map, dict) or not isinstance(eb_map, dict):
                    continue
                va = _norm_verdict(ea_map.get("verdict"))
                vb = _norm_verdict(eb_map.get("verdict"))
                if va is None or vb is None:
                    continue
                total += 1
                if va == vb:
                    agree += 1
                fa, fb = (va != gold), (vb != gold)
                ea += int(fa)
                eb += int(fb)
                both_err += int(fa and fb)
            pw = pw_map.get((ma, mb))
            p_b_a = pw["p_b_err_given_a_err"] if pw is not None else (round(both_err / ea, 4) if ea else None)
            p_a_b = pw["p_a_err_given_b_err"] if pw is not None else (round(both_err / eb, 4) if eb else None)
            out.append({
                "pair": [ma, mb],
                "shared_cases": total,
                "raw_agreement_rate": round(agree / total, 4) if total else None,
                "p_err_b_given_err_a": p_b_a,
                "p_err_a_given_err_b": p_a_b,
            })
    return out


def score_evidence_quality(entry: Dict[str, Any]) -> float:
    """Score a single model review entry's evidence quality in [0.0, 1.0]."""
    if not isinstance(entry, dict):
        return 0.0
    score = 0.0
    quote = str(entry.get("quote") or entry.get("evidence") or "").strip()
    reason = str(entry.get("reason") or entry.get("rationale") or "").strip()
    if len(quote) >= 6:
        score += 0.45
    if entry.get("line_no") is not None or entry.get("chapter") is not None or entry.get("span") is not None:
        score += 0.25
    if len(reason) >= 8:
        score += 0.30
    return round(min(score, 1.0), 4)


def detect_model_conflicts_and_uncertainty(
    model_ids: List[str],
    records: List[Dict[str, Any]],
    independence: Dict[str, Any],
) -> Dict[str, Any]:
    """Detect per-case model opinion conflicts, evidence quality, and calibrated uncertainty flags."""
    conflicts: List[Dict[str, Any]] = []
    uncertain_cases: List[Dict[str, Any]] = []
    ev_scores: Dict[str, List[float]] = {m: [] for m in model_ids}
    raw_n_eff = independence.get("effective_independent_models")
    n_eff = float(raw_n_eff) if raw_n_eff is not None else None
    has_evidence_schema = any(
        isinstance(_require_models_dict(rec).get(m), dict)
        and bool(_EVIDENCE_SCHEMA_KEYS.intersection(_require_models_dict(rec)[m].keys()))
        for rec in records
        for m in model_ids
    )

    for idx, rec in enumerate(records):
        case_id = str(rec.get("case_id") or rec.get("id") or f"case_{idx + 1}")
        models_map = _require_models_dict(rec)
        verdicts: Dict[str, str] = {}
        case_ev: List[float] = []
        for m in model_ids:
            entry = models_map.get(m)
            if isinstance(entry, dict):
                v = _norm_verdict(entry.get("verdict"))
                if v is not None:
                    verdicts[m] = v
                q = score_evidence_quality(entry)
                ev_scores[m].append(q)
                case_ev.append(q)
        reasons: List[str] = []
        if len(set(verdicts.values())) > 1:
            conflicts.append({"case_id": case_id, "verdicts": verdicts})
            reasons.append("model_opinion_conflict")
        if len(verdicts) >= 2 and n_eff is not None and n_eff < 1.5:
            reasons.append("low_effective_independence")
        if has_evidence_schema and case_ev and max(case_ev) == 0.0:
            reasons.append("missing_verifiable_evidence")
        if reasons:
            uncertain_cases.append({"case_id": case_id, "reason": reasons[0], "reasons": reasons})

    avg_ev = {m: round(sum(vals) / len(vals), 4) if vals else 0.0 for m, vals in ev_scores.items()}
    return {
        "conflict_count": len(conflicts),
        "conflicts": conflicts[:20],
        "uncertain_case_count": len(uncertain_cases),
        "uncertain_cases": uncertain_cases[:20],
        "avg_evidence_quality_by_model": avg_ev,
    }


def analyze_model_reliability(
    records: Sequence[Dict[str, Any]],
    pricing_table: Optional[Dict[str, Dict[str, float]]] = None,
) -> Dict[str, Any]:
    """Run full offline Multi-Model Reliability analysis (correlation, independence, cost-accuracy)."""
    if not records:
        raise ValueError("分析样本 records 不能为空。")
    clean_pricing = _validate_pricing_table(pricing_table)
    model_ids = _discover_models(records)
    if not model_ids:
        raise ValueError("样本中未找到任何模型审校结果（models 字段为空）。")

    per_model: Dict[str, Dict[str, Any]] = {}
    err_vectors: Dict[str, List[Optional[int]]] = {}
    strategies: List[Dict[str, Any]] = []

    for mid in model_ids:
        summary, err_vec = evaluate_single_model(mid, records, pricing_table=clean_pricing)
        per_model[mid] = summary
        err_vectors[mid] = err_vec
        strategies.append({
            "strategy": f"single:{mid}",
            "kind": "single",
            "models": [mid],
            "evaluated_cases": summary["evaluated_cases"],
            "accuracy": summary["accuracy"],
            "accuracy_ci_95": summary["accuracy_ci_95"],
            "precision": summary["precision"],
            "recall": summary["recall"],
            "f1": summary["f1"],
            "total_cost_usd": summary["total_cost_usd"],
            "avg_cost_per_case_usd": summary["avg_cost_per_case_usd"],
            "cost_per_tp_usd": summary["cost_per_tp_usd"],
        })

    pairwise = [
        compute_pairwise_error_correlation(ma, err_vectors[ma], mb, err_vectors[mb])
        for ma, mb in itertools.combinations(model_ids, 2)
    ]
    independence = assess_ensemble_independence(model_ids, pairwise)

    if len(model_ids) >= 2:
        for rule in ("majority_vote", "unanimous_revise", "any_revise"):
            strategies.append(_evaluate_ensemble_rule(rule, model_ids, records, pricing_table=clean_pricing))

    ranked = _mark_pareto_frontier(strategies)
    valid_singles = [s for s in ranked if s["kind"] == "single" and int(s["evaluated_cases"]) > 0]
    best_single = (
        max(valid_singles, key=lambda x: (x["f1"], x["evaluated_cases"], -x["avg_cost_per_case_usd"]))
        if valid_singles
        else None
    )
    if best_single is not None:
        for s in ranked:
            if s["kind"] == "ensemble" and int(s["evaluated_cases"]) > 0:
                f1_gain = round(float(s["f1"]) - float(best_single["f1"]), 4)
                extra_cost = round(float(s["avg_cost_per_case_usd"]) - float(best_single["avg_cost_per_case_usd"]), 6)
                s["f1_gain_vs_best_single"] = f1_gain
                s["extra_cost_per_case_vs_best_single_usd"] = extra_cost
                s["cost_per_0_01_f1_gain_usd"] = round(extra_cost / (f1_gain * 100.0), 6) if f1_gain > 0 else None

    return {
        "schema_version": RELIABILITY_SCHEMA_VERSION,
        "version": APP_VERSION,
        "case_count": len(records),
        "model_count": len(model_ids),
        "models": per_model,
        "pairwise_error_correlation": pairwise,
        "independence": independence,
        "cost_accuracy_comparison": ranked,
        "pareto_frontier": [s["strategy"] for s in ranked if s["pareto_optimal"]],
        "best_single_model": best_single["strategy"] if best_single is not None else None,
        "reliability_v2": {
            "schema_version": "2.0",
            "conditional_error_matrix": compute_conditional_error_matrix(model_ids, records, pairwise=pairwise),
            "conflict_and_uncertainty": detect_model_conflicts_and_uncertainty(model_ids, records, independence),
        },
    }


def build_records_from_manifests(
    manifests: Sequence[Dict[str, Any]],
    arbitration_ledger: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Convert saved `review_ledger` manifests + human arbitration ledger into reliability records."""
    decisions = arbitration_ledger.get("decisions") if isinstance(arbitration_ledger, dict) else {}
    decisions = decisions if isinstance(decisions, dict) else {}
    records: List[Dict[str, Any]] = []
    for idx, man in enumerate(manifests, 1):
        if not isinstance(man, dict) or man.get("inconclusive"):
            continue
        all_issues = list(man.get("confirmed_issues") or []) + list(man.get("potential_issues") or [])
        gold_ids: List[str] = []
        issues_by_model: Dict[str, List[str]] = {}
        unarbitrated = False
        for item in all_issues:
            iid = str(item.get("issue_id", "")).strip().lower()
            if not iid:
                continue
            rec = decisions.get(iid)
            dec = rec.get("decision") if isinstance(rec, dict) else None
            if dec is None:
                unarbitrated = True
                break
            if dec == "intentional":
                continue
            if dec == "accept":
                gold_ids.append(iid)
            for sup in (item.get("supported_by") or []):
                issues_by_model.setdefault(str(sup), []).append(iid)
        if unarbitrated:
            continue

        models_map: Dict[str, Dict[str, Any]] = {}
        for ps in (man.get("provider_statuses") or []):
            if not isinstance(ps, dict) or ps.get("status") != "ok":
                continue
            mid = str(ps.get("model_id", "")).strip()
            if not mid:
                continue
            m_issues = sorted(set(issues_by_model.get(mid, [])))
            v = _norm_verdict(ps.get("verdict"))
            entry: Dict[str, Any] = {"verdict": v, "issue_ids": m_issues}
            for k in ("cost_usd", "input_tokens", "output_tokens", "latency_ms"):
                if ps.get(k) is not None:
                    entry[k] = ps[k]
            models_map[mid] = entry

        records.append({
            "case_id": str(man.get("manifest_id") or f"manifest_{idx}"),
            "gold_verdict": "REVISE" if gold_ids else "PASS",
            "gold_issue_ids": sorted(set(gold_ids)),
            "models": models_map,
        })
    return records


def load_manifests_from_path(path: str) -> List[Dict[str, Any]]:
    """Load one manifest JSON file or all *.json manifest files in a directory (symlink-safe)."""
    target = Path(path)
    ensure_no_symlink_in_path(target)
    if target.is_file():
        return [review_ledger.load_review_manifest(str(target))]
    if target.is_dir():
        files = sorted(p for p in target.glob("*.json") if p.is_file() and not p.is_symlink())
        if not files:
            raise ValueError(f"审校记录目录内未找到 JSON 文件: {path}")
        return [review_ledger.load_review_manifest(str(p)) for p in files]
    raise FileNotFoundError(f"审校记录路径不存在: {path}")


def load_json_records(path: str) -> List[Dict[str, Any]]:
    """Load evaluation records from a JSON list/object (`{"records": [...]}`) or JSONL file."""
    target = Path(path)
    ensure_no_symlink_in_path(target)
    if not target.is_file():
        raise FileNotFoundError(f"审校评测样本文件不存在: {path}")
    raw = target.read_text(encoding="utf-8").strip()
    if not raw:
        raise ValueError(f"审校评测样本文件为空: {path}")
    if target.suffix.lower() == ".jsonl":
        items = [json.loads(line) for line in raw.splitlines() if line.strip()]
    else:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            items = parsed
        elif isinstance(parsed, dict) and isinstance(parsed.get("records"), list):
            items = parsed["records"]
        else:
            raise ValueError("输入 JSON 必须为记录数组或包含 records 数组的对象。")
    if not all(isinstance(x, dict) for x in items):
        raise ValueError("评测样本数组中的所有元素必须为 JSON 对象。")
    return items


def run_reliability_cli(
    input_path: Optional[str] = None,
    manifests_path: Optional[str] = None,
    arbitration_ledger_path: Optional[str] = None,
    pricing_path: Optional[str] = None,
    as_json: bool = False,
) -> int:
    """Direct callable CLI entrypoint (avoids double argparse re-parsing on leading-hyphen paths)."""
    try:
        if input_path:
            records = load_json_records(input_path)
        elif manifests_path:
            if not arbitration_ledger_path:
                raise ValueError("使用 --manifests 时必须同时提供 --arbitration-ledger。")
            manifests = load_manifests_from_path(manifests_path)
            ledger = review_ledger.load_arbitration_ledger(arbitration_ledger_path)
            records = build_records_from_manifests(manifests, ledger)
            if not records:
                raise ValueError("所选审校记录均未完成人工仲裁或处于 inconclusive 状态，无法生成有效评测样本。")
        else:
            raise ValueError("必须提供 --input 或 --manifests。")

        pricing: Optional[Dict[str, Any]] = None
        if pricing_path:
            ppath = Path(pricing_path)
            ensure_no_symlink_in_path(ppath)
            pricing = json.loads(ppath.read_text(encoding="utf-8"))
        rep = analyze_model_reliability(records, pricing_table=pricing)
    except (FileNotFoundError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"多模型可靠性分析错误：{exc}", file=sys.stderr)
        return 2
    if as_json:
        print(json.dumps(rep, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print(_format_text_report(rep))
    return 0


def _format_text_report(rep: Dict[str, Any]) -> str:
    ind = rep["independence"]
    lines = [
        f"=== WRITSEAL // MULTI-MODEL RELIABILITY ({rep['version']}, schema {rep['schema_version']}) ===",
        f"样本数: {rep['case_count']} | 模型数: {rep['model_count']} | "
        f"等效独立模型数 N_eff={ind['effective_independent_models']} ({ind['status']}, mean_phi={ind['mean_error_phi']})",
        f"帕累托前沿: {', '.join(rep['pareto_frontier']) or '无'}",
    ]
    for s in rep["cost_accuracy_comparison"]:
        star = " [PARETO]" if s["pareto_optimal"] else ""
        lines.append(
            f"  - {s['strategy']:30s} n={s['evaluated_cases']:3d} F1={s['f1']:.4f} Acc={s['accuracy']:.4f} "
            f"CI={s['accuracy_ci_95']} AvgCost=${s['avg_cost_per_case_usd']:.5f}{star}"
        )
    for p in rep["pairwise_error_correlation"]:
        warn = " [REDUNDANT]" if p["correlated_error_warning"] else ""
        lines.append(
            f"  [CORR] {p['pair'][0]} <-> {p['pair'][1]} | phi={p['phi_correlation']} "
            f"jaccard={p['error_jaccard']} lift={p['joint_error_lift']}{warn}"
        )
    rv2 = rep.get("reliability_v2") or {}
    cu = rv2.get("conflict_and_uncertainty") or {}
    if rv2:
        lines.append(
            f"Reliability 2.0: 意见冲突 {cu.get('conflict_count', 0)} 例 | "
            f"不确定性标记 {cu.get('uncertain_case_count', 0)} 例"
        )
        for c in (rv2.get("conditional_error_matrix") or []):
            lines.append(
                f"  [COND] {c['pair'][0]} <-> {c['pair'][1]} | agree={c['raw_agreement_rate']} "
                f"P(errB|errA)={c['p_err_b_given_err_a']} P(errA|errB)={c['p_err_a_given_err_b']}"
            )
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=f"WRITSEAL {APP_VERSION} Multi-Model Reliability offline analyzer")
    parser.add_argument("--version", action="version", version=f"writseal-reliability {APP_VERSION}")
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--input", default=None, help="Path to JSON/JSONL multi-model evaluation records.")
    grp.add_argument("--manifests", default=None, help="Path to a saved review manifest JSON file or directory of manifests.")
    parser.add_argument("--arbitration-ledger", default=None, help="Path to human arbitration ledger JSON (required with --manifests).")
    parser.add_argument("--pricing", default=None, help="Optional JSON pricing table {model_id: {input_per_1m, output_per_1m}}.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON report.")
    args = parser.parse_args(argv)
    return run_reliability_cli(
        input_path=args.input,
        manifests_path=args.manifests,
        arbitration_ledger_path=args.arbitration_ledger,
        pricing_path=args.pricing,
        as_json=args.as_json,
    )


if __name__ == "__main__":
    raise SystemExit(main())
