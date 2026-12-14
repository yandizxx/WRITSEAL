#!/usr/bin/env python3
"""Model-Agnostic Multi-Provider Evidence Aggregator (v8.12.0).

Pure Python >= 3.10 standard library, offline-first, zero external dependencies.
Rules:
  1. Zero blind majority voting: every finding from every model MUST pass deterministic verbatim
     quote verification against `source_text` via `evaluator.verify_findings_against_text`.
  2. Overlapping quote-span deduplication across models (preserving single-model multi-category findings).
  3. Explicit 4-bucket output: `confirmed_issues`, `potential_issues`, `model_disagreements`,
     and `inconclusive` (gracefully handles partial or total provider outages).
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

if __package__:
    from . import evaluator
    from .config_loader import get_package_version
else:
    import evaluator  # type: ignore
    from config_loader import get_package_version  # type: ignore

APP_VERSION: str = f"v{get_package_version()}"
AGGREGATOR_SCHEMA_VERSION: str = "1.0"


def _quote_span(norm_source: str, quote: str) -> Tuple[int, int]:
    nq = evaluator._normalize_for_match(quote)
    if not nq:
        return -1, -1
    idx = norm_source.find(nq)
    if idx == -1:
        return -1, -1
    return idx, idx + len(nq)


def _spans_overlap(a: Tuple[int, int], b: Tuple[int, int], threshold: float = 0.5) -> bool:
    if a[0] < 0 or b[0] < 0:
        return False
    inter = max(0, min(a[1], b[1]) - max(a[0], b[0]))
    if inter <= 0:
        return False
    min_len = min(a[1] - a[0], b[1] - b[0])
    return (inter / float(min_len)) >= threshold if min_len > 0 else False


def _collect_verified_items(
    source_text: str,
    model_results: Sequence[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, str]]:
    norm_source = evaluator._normalize_for_match(source_text)
    provider_statuses: List[Dict[str, Any]] = []
    verified_pool: List[Dict[str, Any]] = []
    dropped_pool: List[Dict[str, Any]] = []
    verdicts_by_model: Dict[str, str] = {}

    seen_ids: Dict[str, int] = {}
    for idx, res in enumerate(model_results, 1):
        base_id = str(res.get("model_id") or f"model_{idx}")
        seen_ids[base_id] = seen_ids.get(base_id, 0) + 1
        model_id = base_id if seen_ids[base_id] == 1 else f"{base_id}#{seen_ids[base_id]}"
        status = str(res.get("status", "ok"))
        if status != "ok":
            provider_statuses.append({
                "model_id": model_id,
                "status": "error",
                "error": str(res.get("error", "provider_failed")),
            })
            continue

        verdict = str(res.get("verdict", "PASS")).upper()
        if verdict not in {"PASS", "REVISE"}:
            verdict = "REVISE" if res.get("findings") else "PASS"
        verdicts_by_model[model_id] = verdict

        raw_findings = res.get("findings", [])
        raw_backed_by_quote = {
            str(f.get("quote", "")).strip(): bool(f.get("deterministic_backed", False))
            for f in (raw_findings if isinstance(raw_findings, list) else [])
            if isinstance(f, dict)
        }
        max_cap = len(raw_findings) + 1 if isinstance(raw_findings, list) else 10
        verified, dropped = evaluator.verify_findings_against_text(
            source_text, raw_findings, max_findings=max(10, max_cap)
        )
        for d in dropped:
            dropped_pool.append({**d, "model_id": model_id})
        for v in verified:
            span = _quote_span(norm_source, v["quote"])
            det_flag = bool(res.get("deterministic_backed", False)) or raw_backed_by_quote.get(v["quote"], False)
            verified_pool.append({
                **v,
                "model_id": model_id,
                "base_model_id": base_id,
                "span": span,
                "deterministic_backed": det_flag,
            })
        provider_statuses.append({
            "model_id": model_id,
            "status": "ok",
            "verdict": verdict,
            "verified_count": len(verified),
            "dropped_count": len(dropped),
        })
    return provider_statuses, verified_pool, dropped_pool, verdicts_by_model


def _cluster_by_span(verified_pool: Sequence[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    clusters: List[List[Dict[str, Any]]] = []
    for item in verified_pool:
        placed = False
        for cl in clusters:
            if any(_spans_overlap(item["span"], existing["span"]) for existing in cl):
                cl.append(item)
                placed = True
                break
        if not placed:
            clusters.append([item])
    return clusters


def _classify_clusters(
    clusters: Sequence[List[Dict[str, Any]]],
    max_findings: int,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], int]:
    confirmed: List[Dict[str, Any]] = []
    potential: List[Dict[str, Any]] = []
    disagreements: List[Dict[str, Any]] = []

    for cl in clusters:
        cats: Dict[str, List[Dict[str, Any]]] = {}
        for it in cl:
            cats.setdefault(it["category"], []).append(it)
        distinct_models = {it["model_id"] for it in cl}
        has_conflict = len(cats) > 1 and len(distinct_models) >= 2
        if has_conflict:
            disagreements.append({
                "type": "category_conflict",
                "quote": cl[0]["quote"],
                "models": {it["model_id"]: it["category"] for it in cl},
                "diagnoses": {it["model_id"]: it["diagnosis"] for it in cl},
            })
        for cat, items in cats.items():
            models = sorted({it["model_id"] for it in items})
            distinct_bases = sorted({it.get("base_model_id", it["model_id"]) for it in items})
            det_backed = any(it.get("deterministic_backed") for it in items)
            if has_conflict and len(distinct_bases) < 2 and not det_backed:
                continue
            rep = max(items, key=lambda x: len(x["quote"]))
            entry = {
                "category": cat,
                "quote": rep["quote"],
                "diagnosis": rep["diagnosis"],
                "fix": rep["fix"],
                "supported_by": models,
                "agreement_count": len(distinct_bases),
                "deterministic_backed": det_backed,
            }
            if len(distinct_bases) >= 2 or det_backed:
                confirmed.append(entry)
            else:
                potential.append(entry)

    confirmed.sort(key=lambda x: (-x["agreement_count"], x["category"], x["quote"]))
    potential.sort(key=lambda x: (x["category"], x["quote"]))
    truncated = max(0, len(confirmed) - max_findings) + max(0, len(potential) - max_findings)
    return confirmed[:max_findings], potential[:max_findings], disagreements, truncated


def aggregate_reviews(
    source_text: str,
    model_results: Sequence[Dict[str, Any]],
    max_findings: int = 8,
) -> Dict[str, Any]:
    """Deterministically verify, deduplicate, and classify multi-model review outputs."""
    provider_statuses, verified_pool, dropped_pool, verdicts = _collect_verified_items(source_text, model_results)
    succeeded = [p for p in provider_statuses if p["status"] == "ok"]
    failed = [p for p in provider_statuses if p["status"] != "ok"]

    clusters = _cluster_by_span(verified_pool)
    confirmed, potential, disagreements, truncated = _classify_clusters(clusters, max_findings=max_findings)

    distinct_verdicts = set(verdicts.values())
    if len(distinct_verdicts) > 1:
        disagreements.append({
            "type": "verdict_conflict",
            "verdicts": dict(sorted(verdicts.items())),
        })

    has_cat_conflict = any(d.get("type") == "category_conflict" for d in disagreements)
    inconclusive = False
    inconclusive_reason = ""
    if not succeeded:
        inconclusive = True
        inconclusive_reason = "all_providers_failed"
    elif distinct_verdicts == {"PASS"} and verified_pool:
        inconclusive = True
        inconclusive_reason = "pass_with_verified_findings"
    elif distinct_verdicts == {"PASS"} and dropped_pool:
        inconclusive = True
        inconclusive_reason = "pass_with_dropped_findings"
    elif len(distinct_verdicts) > 1 and not confirmed:
        inconclusive = True
        inconclusive_reason = "verdict_conflict_without_confirmed_issue"
    elif has_cat_conflict and not confirmed and not potential:
        inconclusive = True
        inconclusive_reason = "category_conflict_without_consensus"
    elif "REVISE" in distinct_verdicts and not confirmed and not potential:
        inconclusive = True
        inconclusive_reason = "revise_without_verified_findings"

    if inconclusive:
        final_verdict = "INCONCLUSIVE"
    elif confirmed or (potential and (distinct_verdicts == {"REVISE"} or len(succeeded) == 1)):
        final_verdict = "REVISE"
    else:
        final_verdict = "PASS"

    return {
        "schema_version": AGGREGATOR_SCHEMA_VERSION,
        "version": APP_VERSION,
        "verdict": final_verdict,
        "inconclusive": inconclusive,
        "inconclusive_reason": inconclusive_reason,
        "provider_count": len(provider_statuses),
        "succeeded_count": len(succeeded),
        "failed_count": len(failed),
        "provider_statuses": provider_statuses,
        "confirmed_issues": confirmed,
        "potential_issues": potential,
        "model_disagreements": disagreements,
        "dropped_findings": dropped_pool,
        "dropped_count": len(dropped_pool),
        "truncated_count": truncated,
    }
