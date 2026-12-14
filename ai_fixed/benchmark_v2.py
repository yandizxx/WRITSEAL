#!/usr/bin/env python3
"""Semantic Benchmark 2.0 — 200+ Hard-Case Annotation Validator & Cross-Genre Evaluator (v2.6.1).

Pure Python >= 3.10 standard library, offline-first, zero external dependencies.
Provides:
  1. Schema 2.0 validation, path-traversal defense on chapter filenames, cross-split AND
     within-split content-hash anti-contamination check, full ANNOTATION_SPEC.md quota
     enforcement (200+ cases, >=120 dev, >=80 sealed_holdout, 5 genres >=30, 8 tags >=20,
     >=35% hard negatives), and full-set dual-annotator Cohen's kappa agreement check.
  2. Multi-task deterministic evaluation running WRITSEAL's `semantic_memory` + `narrative_state`
     engines with Precision / Recall / F1 + 95% Wilson CI broken down by split, genre, and tag.
  3. Honest two-tier gating: `--check-schema` (exits 1 on schema/contamination failure) vs.
     `--check-v3-gate` (requires >=200 human-verified cases, kappa>=0.80, and holdout entity+advisory F1>=0.80).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import narrative_state
    from . import semantic_memory
    from .chapter_discovery import ensure_no_symlink_in_path
    from .config_loader import get_package_version
else:
    import narrative_state  # type: ignore
    import semantic_memory  # type: ignore
    from chapter_discovery import ensure_no_symlink_in_path  # type: ignore
    from config_loader import get_package_version  # type: ignore

APP_VERSION: str = f"v{get_package_version()}"
BENCHMARK_V2_SCHEMA: str = "2.0"

VALID_SPLITS = frozenset({"dev_set", "sealed_holdout"})
VALID_GENRES = frozenset({
    "xianxia",
    "urban_suspense",
    "historical_political",
    "scifi_cyber",
    "literary_realism",
})
VALID_DIFFICULTY_TAGS = frozenset({
    "multi_character_coref",
    "multi_thread_interleave",
    "multi_timeline_flashback",
    "relationship_reversal",
    "knowledge_boundary_leak",
    "unreliable_narrator",
    "alias_homonym_trap",
    "hard_negative_clean",
})
VALID_ORIGINS = frozenset({
    "public_domain_classic",
    "cc_licensed",
    "author_contributed",
    "starter_seed_synthetic",
})

V3_MIN_TOTAL_CASES = 200
V3_MIN_DEV_CASES = 120
V3_MIN_HOLDOUT_CASES = 80
V3_MIN_GENRE_CASES = 30
V3_MIN_TAG_CASES = 20
V3_MIN_HARD_NEG_RATIO = 0.35
V3_MIN_KAPPA = 0.80
V3_MIN_HOLDOUT_F1 = 0.80


def wilson_ci(k: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0
    p = max(0.0, min(1.0, k / float(n)))
    denom = 1.0 + (z * z) / float(n)
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) / n) + (z * z) / (4.0 * n * n))) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


def _prf1(tp: int, fp: int, fn: int) -> Dict[str, Any]:
    if tp == 0:
        prec = rec = f1 = 0.0
    else:
        prec = tp / float(tp + fp)
        rec = tp / float(tp + fn)
        f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(prec, 4),
        "precision_ci_95": list(wilson_ci(tp, tp + fp)) if (tp + fp) > 0 else [0.0, 1.0],
        "recall": round(rec, 4),
        "recall_ci_95": list(wilson_ci(tp, tp + fn)) if (tp + fn) > 0 else [0.0, 1.0],
        "f1": round(f1, 4),
    }


def compute_cohens_kappa(pairs: Sequence[Tuple[bool, bool]]) -> Optional[float]:
    """Compute binary inter-annotator Cohen's kappa; returns None on empty or zero-variance marginals."""
    n = len(pairs)
    if n == 0:
        return None
    n11 = sum(1 for a, b in pairs if a and b)
    n10 = sum(1 for a, b in pairs if a and not b)
    n01 = sum(1 for a, b in pairs if not a and b)
    n00 = sum(1 for a, b in pairs if not a and not b)
    p_o = (n11 + n00) / float(n)
    p_yes = ((n11 + n10) / float(n)) * ((n11 + n01) / float(n))
    p_no = ((n01 + n00) / float(n)) * ((n10 + n00) / float(n))
    p_e = p_yes + p_no
    if abs(1.0 - p_e) < 1e-12:
        return None
    return round((p_o - p_e) / (1.0 - p_e), 4)


def _chapter_hash(text: str) -> str:
    norm = "".join(str(text).split())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def _is_safe_chapter_filename(fname: Any) -> bool:
    if not isinstance(fname, str) or not fname.strip():
        return False
    if "\x00" in fname or any(ord(ch) < 32 for ch in fname):
        return False
    if "/" in fname or "\\" in fname or fname in {".", ".."}:
        return False
    return Path(fname).name == fname


def load_dataset(path: str) -> List[Dict[str, Any]]:
    """Load Semantic Benchmark 2.0 cases from JSONL or JSON file with symlink defense."""
    target = Path(path)
    ensure_no_symlink_in_path(target)
    if not target.is_file():
        raise FileNotFoundError(f"基准数据集文件不存在: {path}")
    raw = target.read_text(encoding="utf-8").strip()
    if not raw:
        raise ValueError(f"基准数据集文件为空: {path}")
    if target.suffix.lower() == ".jsonl":
        return [json.loads(line) for line in raw.splitlines() if line.strip()]
    parsed = json.loads(raw)
    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict) and isinstance(parsed.get("cases"), list):
        return parsed["cases"]
    raise ValueError("数据集 JSON 必须为案例数组或包含 cases 数组的对象。")


def _validate_annotations(cid: str, ann: Any) -> Tuple[List[str], Optional[Tuple[bool, bool]], bool]:
    errs: List[str] = []
    if not isinstance(ann, dict):
        return [f"{cid}: missing annotations dict"], None, False
    for key in ("expected_entities", "forbidden_entities", "expected_advisory_types", "forbidden_advisory_types"):
        val = ann.get(key, [])
        if not isinstance(val, list):
            errs.append(f"{cid}: annotations.{key} must be a list")
    for ent in (ann.get("expected_entities") if isinstance(ann.get("expected_entities"), list) else []):
        if not isinstance(ent, dict) or not isinstance(ent.get("id"), str) or not isinstance(ent.get("type"), str):
            errs.append(f"{cid}: expected_entities items must be dicts with string id and type")
            break
    kappa_pair: Optional[Tuple[bool, bool]] = None
    if "annotator_a_positive" in ann and "annotator_b_positive" in ann:
        va, vb = ann["annotator_a_positive"], ann["annotator_b_positive"]
        if not isinstance(va, bool) or not isinstance(vb, bool):
            errs.append(f"{cid}: annotator_a_positive and annotator_b_positive must be booleans")
        else:
            kappa_pair = (va, vb)
    exp_advs = ann.get("expected_advisory_types")
    is_hard_neg = isinstance(exp_advs, list) and len(exp_advs) == 0
    return errs, kappa_pair, is_hard_neg


def _validate_case_chapters(cid: str, case: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    errs: List[str] = []
    ch_hashes: List[str] = []
    chapters = case.get("chapters")
    if not isinstance(chapters, list) or len(chapters) < 2:
        errs.append(f"{cid}: chapters must contain >= 2 chapter objects")
    else:
        seen_files: set = set()
        for ch in chapters:
            if not isinstance(ch, dict) or not _is_safe_chapter_filename(ch.get("file")) or not isinstance(ch.get("text"), str):
                errs.append(f"{cid}: invalid or unsafe chapter entry (requires safe basename 'file' and string 'text')")
                break
            fname = ch["file"]
            if fname in seen_files:
                errs.append(f"{cid}: duplicate chapter filename {fname!r}")
                break
            seen_files.add(fname)
            ch_hashes.append(_chapter_hash(ch["text"]))
    unrel = case.get("unreliable_chapters")
    if unrel is not None:
        if not isinstance(unrel, list) or not all(isinstance(u, int) and not isinstance(u, bool) and u >= 1 for u in unrel):
            errs.append(f"{cid}: unreliable_chapters must be a list of positive integers")
    return errs, ch_hashes


def _validate_single_case(idx: int, case: Any, seen_ids: set) -> Tuple[List[str], Dict[str, Any]]:
    if not isinstance(case, dict):
        return [f"Row {idx}: case must be a JSON object"], {}
    errs: List[str] = []
    cid = str(case.get("case_id") or "").strip()
    if not cid:
        return [f"Row {idx}: missing case_id"], {}
    if cid in seen_ids:
        errs.append(f"Duplicate case_id: {cid}")
    seen_ids.add(cid)

    if str(case.get("schema_version", "")) != BENCHMARK_V2_SCHEMA:
        errs.append(f"{cid}: schema_version must be '2.0'")
    split = str(case.get("split", ""))
    if split not in VALID_SPLITS:
        errs.append(f"{cid}: invalid split {split!r}")
    genre = str(case.get("genre", ""))
    if genre not in VALID_GENRES:
        errs.append(f"{cid}: invalid genre {genre!r}")

    tags = case.get("difficulty_tags")
    valid_tags: List[str] = []
    if not isinstance(tags, list) or not tags:
        errs.append(f"{cid}: difficulty_tags must be a non-empty list")
    else:
        for t in dict.fromkeys(str(x) for x in tags):
            if t not in VALID_DIFFICULTY_TAGS:
                errs.append(f"{cid}: unknown difficulty_tag {t!r}")
            else:
                valid_tags.append(t)

    prov = case.get("provenance")
    origin = str(prov.get("origin", "")) if isinstance(prov, dict) else ""
    if not isinstance(prov, dict) or origin not in VALID_ORIGINS:
        errs.append(f"{cid}: invalid provenance.origin {origin!r}")
    is_human = isinstance(prov, dict) and bool(prov.get("human_verified")) and origin != "starter_seed_synthetic"

    ch_errs, ch_hashes = _validate_case_chapters(cid, case)
    errs.extend(ch_errs)

    ann_errs, kappa_pair, is_hard_neg = _validate_annotations(cid, case.get("annotations"))
    errs.extend(ann_errs)
    return errs, {
        "split": split if split in VALID_SPLITS else None,
        "genre": genre if genre in VALID_GENRES else None,
        "tags": valid_tags,
        "is_human": is_human,
        "ch_hashes": ch_hashes,
        "kappa_pair": kappa_pair,
        "is_hard_neg": is_hard_neg,
    }


def _collect_v3_blockers(
    total: int,
    split_counts: Dict[str, int],
    genre_counts: Dict[str, int],
    tag_counts: Dict[str, int],
    hard_neg_count: int,
    human_verified: int,
    kappa_count: int,
    kappa: Optional[float],
    within_dups: int,
) -> List[str]:
    blockers: List[str] = []
    if total < V3_MIN_TOTAL_CASES:
        blockers.append(f"total_cases={total} < {V3_MIN_TOTAL_CASES}")
    if split_counts["dev_set"] < V3_MIN_DEV_CASES:
        blockers.append(f"dev_set={split_counts['dev_set']} < {V3_MIN_DEV_CASES}")
    if split_counts["sealed_holdout"] < V3_MIN_HOLDOUT_CASES:
        blockers.append(f"sealed_holdout={split_counts['sealed_holdout']} < {V3_MIN_HOLDOUT_CASES}")
    low_genres = [g for g, c in genre_counts.items() if c < V3_MIN_GENRE_CASES]
    if low_genres:
        blockers.append(f"genres_below_{V3_MIN_GENRE_CASES}={low_genres}")
    low_tags = [t for t, c in tag_counts.items() if c < V3_MIN_TAG_CASES]
    if low_tags:
        blockers.append(f"tags_below_{V3_MIN_TAG_CASES}={low_tags}")
    hn_ratio = (hard_neg_count / float(total)) if total > 0 else 0.0
    if hn_ratio < V3_MIN_HARD_NEG_RATIO:
        blockers.append(f"hard_negative_ratio={hn_ratio:.2f} < {V3_MIN_HARD_NEG_RATIO}")
    if human_verified < total or total == 0:
        blockers.append(f"human_verified_real_cases={human_verified}/{total}")
    if kappa_count < total or total == 0:
        blockers.append(f"dual_annotated_cases={kappa_count}/{total}")
    if kappa is None or kappa < V3_MIN_KAPPA:
        blockers.append(f"cohens_kappa={kappa} < {V3_MIN_KAPPA}")
    if within_dups > 0:
        blockers.append(f"within_split_duplicate_chapters={within_dups}")
    return blockers


def validate_dataset(cases: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Validate Schema 2.0, cross/within-split contamination, full quotas, and Cohen's kappa."""
    errors: List[str] = []
    seen_ids: set = set()
    dev_hashes: set = set()
    holdout_hashes: set = set()
    within_dups = 0
    split_counts: Dict[str, int] = {s: 0 for s in sorted(VALID_SPLITS)}
    genre_counts: Dict[str, int] = {g: 0 for g in sorted(VALID_GENRES)}
    tag_counts: Dict[str, int] = {t: 0 for t in sorted(VALID_DIFFICULTY_TAGS)}
    human_verified = hard_neg_count = 0
    kappa_pairs: List[Tuple[bool, bool]] = []

    for idx, case in enumerate(cases, 1):
        c_errs, meta = _validate_single_case(idx, case, seen_ids)
        errors.extend(c_errs)
        if not meta:
            continue
        if meta["split"]:
            split_counts[meta["split"]] += 1
        if meta["genre"]:
            genre_counts[meta["genre"]] += 1
        for t in meta["tags"]:
            tag_counts[t] += 1
        human_verified += 1 if meta["is_human"] else 0
        hard_neg_count += 1 if meta["is_hard_neg"] else 0
        target_set = dev_hashes if meta["split"] == "dev_set" else (holdout_hashes if meta["split"] == "sealed_holdout" else None)
        if target_set is not None:
            for h in meta["ch_hashes"]:
                if h in target_set:
                    within_dups += 1
                target_set.add(h)
        if meta["kappa_pair"] is not None:
            kappa_pairs.append(meta["kappa_pair"])

    contamination = sorted(dev_hashes & holdout_hashes)
    if contamination:
        errors.append(f"dev_set/sealed_holdout content contamination detected ({len(contamination)} overlapping chapter hashes)")

    total = len(cases)
    kappa = compute_cohens_kappa(kappa_pairs)
    v3_blockers = _collect_v3_blockers(
        total, split_counts, genre_counts, tag_counts, hard_neg_count, human_verified, len(kappa_pairs), kappa, within_dups
    )
    return {
        "schema_ok": len(errors) == 0 and total > 0,
        "errors": errors,
        "total_cases": total,
        "split_counts": split_counts,
        "genre_counts": genre_counts,
        "tag_counts": tag_counts,
        "hard_negative_cases": hard_neg_count,
        "human_verified_real_cases": human_verified,
        "contamination_count": len(contamination),
        "within_split_duplicate_chapters": within_dups,
        "cohens_kappa": kappa,
        "v3_quota_ready": len(errors) == 0 and len(v3_blockers) == 0,
        "v3_quota_blockers": v3_blockers,
    }


def _evaluate_single_case(case: Dict[str, Any]) -> Dict[str, Any]:
    chapters_data = [(Path(str(c["file"])).name, str(c["text"])) for c in case["chapters"]]
    unreliable = [int(x) for x in (case.get("unreliable_chapters") or [])]
    ann = case.get("annotations") or {}

    with tempfile.TemporaryDirectory(prefix="writseal_b2_") as td:
        for fname, txt in chapters_data:
            (Path(td) / fname).write_text(txt, encoding="utf-8")
        sem = semantic_memory.build_semantic_memory(td, chapters_data=chapters_data, top_k=30)
    st = narrative_state.build_narrative_state(
        chapters_data, sem, target_chapter=len(chapters_data), unreliable_chapters=unreliable or None
    )

    nodes = sem.get("entity_index") or {}
    ent_tp = ent_fn = ent_fp = 0
    for exp in (ann.get("expected_entities") or []):
        node = nodes.get(exp["id"])
        if node is not None and node.get("entity_type") == exp["type"]:
            ent_tp += 1
        else:
            ent_fn += 1
    for forb in (ann.get("forbidden_entities") or []):
        if forb in nodes:
            ent_fp += 1

    active_types = {a["type"] for a in st.get("advisories", []) if not (a.get("exempted") or a.get("exempted_reason"))}
    exp_advs = set(ann.get("expected_advisory_types") or [])
    adv_tp = len(exp_advs & active_types)
    adv_fn = len(exp_advs - active_types)
    # Count ALL unexpected active advisories as false positives (zero unenumerated loophole)
    adv_fp = len(active_types - exp_advs)
    is_hard_neg = len(exp_advs) == 0
    hn_fp = 1 if (is_hard_neg and len(active_types) > 0) else 0

    return {
        "case_id": case["case_id"],
        "split": case["split"],
        "genre": case["genre"],
        "source_model": str((case.get("provenance") or {}).get("source_model") or "unknown"),
        "difficulty_tags": list(dict.fromkeys(case.get("difficulty_tags") or [])),
        "entity_tp": ent_tp,
        "entity_fp": ent_fp,
        "entity_fn": ent_fn,
        "advisory_tp": adv_tp,
        "advisory_fp": adv_fp,
        "advisory_fn": adv_fn,
        "is_hard_negative": is_hard_neg,
        "hard_negative_fp": hn_fp,
        "active_advisory_types": sorted(active_types),
        "exempted_count": int(st.get("exempted_advisory_count", 0)),
    }


def _aggregate_slice(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    ent = _prf1(sum(r["entity_tp"] for r in rows), sum(r["entity_fp"] for r in rows), sum(r["entity_fn"] for r in rows))
    adv = _prf1(sum(r["advisory_tp"] for r in rows), sum(r["advisory_fp"] for r in rows), sum(r["advisory_fn"] for r in rows))
    comb = _prf1(ent["tp"] + adv["tp"], ent["fp"] + adv["fp"], ent["fn"] + adv["fn"])
    hn_total = sum(1 for r in rows if r["is_hard_negative"])
    hn_fp = sum(r["hard_negative_fp"] for r in rows)
    return {
        "cases": len(rows),
        **comb,
        "entity_f1": ent["f1"],
        "advisory_f1": adv["f1"],
        "hard_negative_cases": hn_total,
        "hard_negative_fp": hn_fp,
        "hard_negative_fpr": round(hn_fp / float(hn_total), 4) if hn_total > 0 else 0.0,
    }


def _slice_benchmark_rows(
    rows: Sequence[Dict[str, Any]],
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """Group evaluated rows by split, genre, difficulty tag, and source model in one pass."""
    split_b: Dict[str, List[Dict[str, Any]]] = {}
    genre_b: Dict[str, List[Dict[str, Any]]] = {}
    tag_b: Dict[str, List[Dict[str, Any]]] = {}
    model_b: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        split_b.setdefault(r["split"], []).append(r)
        genre_b.setdefault(r["genre"], []).append(r)
        model_b.setdefault(r["source_model"], []).append(r)
        for t in r["difficulty_tags"]:
            tag_b.setdefault(t, []).append(r)
    return (
        {k: _aggregate_slice(split_b[k]) for k in sorted(split_b)},
        {k: _aggregate_slice(genre_b[k]) for k in sorted(genre_b)},
        {k: _aggregate_slice(tag_b[k]) for k in sorted(tag_b)},
        {k: _aggregate_slice(model_b[k]) for k in sorted(model_b)},
    )


def evaluate_benchmark_v2(
    cases: Sequence[Dict[str, Any]],
    validation: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Validate and run Semantic Benchmark 2.0 across all splits, genres, and hard-case tags."""
    t0 = time.perf_counter()
    if validation is None:
        validation = validate_dataset(cases)
    if not validation["schema_ok"]:
        raise ValueError(f"数据集未通过 Schema 2.0 校验: {validation['errors'][:5]}")

    rows = [_evaluate_single_case(c) for c in cases]
    overall = _aggregate_slice(rows)
    ent_metrics = _prf1(sum(r["entity_tp"] for r in rows), sum(r["entity_fp"] for r in rows), sum(r["entity_fn"] for r in rows))
    adv_metrics = _prf1(sum(r["advisory_tp"] for r in rows), sum(r["advisory_fp"] for r in rows), sum(r["advisory_fn"] for r in rows))

    by_split, by_genre, by_tag, by_source_model = _slice_benchmark_rows(rows)

    dev_f1 = by_split.get("dev_set", {}).get("f1")
    hold_slice = by_split.get("sealed_holdout") or {}
    hold_f1 = hold_slice.get("f1")
    overfit_gap = round(float(dev_f1) - float(hold_f1), 4) if (dev_f1 is not None and hold_f1 is not None) else None

    v3_gate_blockers = list(validation["v3_quota_blockers"])
    if hold_slice.get("entity_f1", 0.0) < V3_MIN_HOLDOUT_F1:
        v3_gate_blockers.append(f"sealed_holdout_entity_f1={hold_slice.get('entity_f1', 0.0)} < {V3_MIN_HOLDOUT_F1}")
    if hold_slice.get("advisory_f1", 0.0) < V3_MIN_HOLDOUT_F1:
        v3_gate_blockers.append(f"sealed_holdout_advisory_f1={hold_slice.get('advisory_f1', 0.0)} < {V3_MIN_HOLDOUT_F1}")

    return {
        "schema_version": BENCHMARK_V2_SCHEMA,
        "version": APP_VERSION,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "validation": validation,
        "overall": overall,
        "entity_metrics": ent_metrics,
        "advisory_metrics": adv_metrics,
        "by_split": by_split,
        "by_genre": by_genre,
        "by_difficulty_tag": by_tag,
        "by_source_model": by_source_model,
        "dev_holdout_f1_gap": overfit_gap,
        "v3_gate_blockers": v3_gate_blockers,
        "v3_gate_passed": len(v3_gate_blockers) == 0,
        "cases": rows,
    }


def _format_text(rep: Dict[str, Any]) -> str:
    val = rep["validation"]
    ov = rep["overall"]
    lines = [
        f"=== WRITSEAL SEMANTIC BENCHMARK 2.0 ({rep['version']}, schema {rep['schema_version']}) ===",
        f"Cases: {val['total_cases']} (dev={val['split_counts']['dev_set']}, holdout={val['split_counts']['sealed_holdout']}) | "
        f"HumanVerified={val['human_verified_real_cases']}/{val['total_cases']} | Kappa={val['cohens_kappa']} | {rep['elapsed_ms']}ms",
        f"Overall: P={ov['precision']} R={ov['recall']} F1={ov['f1']} | HardNeg FPR={ov['hard_negative_fpr']} ({ov['hard_negative_fp']}/{ov['hard_negative_cases']})",
        f"  Entity   : P={rep['entity_metrics']['precision']} R={rep['entity_metrics']['recall']} F1={rep['entity_metrics']['f1']}",
        f"  Advisory : P={rep['advisory_metrics']['precision']} R={rep['advisory_metrics']['recall']} F1={rep['advisory_metrics']['f1']}",
        f"v3.0.0 Gate Ready: {rep['v3_gate_passed']} (blockers={rep['v3_gate_blockers']})",
    ]
    for g, m in rep["by_genre"].items():
        lines.append(f"  [genre:{g:20s}] cases={m['cases']:3d} P={m['precision']:.4f} R={m['recall']:.4f} F1={m['f1']:.4f}")
    return "\n".join(lines)


def run_benchmark_v2_cli(
    dataset_path: str,
    check_schema: bool = False,
    check_v3_gate: bool = False,
    as_json: bool = False,
) -> int:
    """Direct callable CLI entrypoint with honest exit-1 on schema failure and exit-2 on I/O errors."""
    try:
        cases = load_dataset(dataset_path)
        validation = validate_dataset(cases)
        if not validation["schema_ok"]:
            fail_payload = {"schema_version": BENCHMARK_V2_SCHEMA, "version": APP_VERSION, "validation": validation, "v3_gate_passed": False}
            if as_json:
                print(json.dumps(fail_payload, ensure_ascii=False, indent=2, allow_nan=False))
            else:
                print(f"Benchmark 2.0 Schema 校验失败: {validation['errors'][:5]}", file=sys.stderr)
            return 1
        rep = evaluate_benchmark_v2(cases, validation=validation)
    except (FileNotFoundError, ValueError, TypeError, OSError, json.JSONDecodeError) as exc:
        print(f"Benchmark 2.0 错误：{exc}", file=sys.stderr)
        return 2
    if as_json:
        print(json.dumps(rep, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print(_format_text(rep))
    if check_v3_gate and not rep["v3_gate_passed"]:
        return 1
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=f"WRITSEAL {APP_VERSION} Semantic Benchmark 2.0 validator & evaluator")
    parser.add_argument("--version", action="version", version=f"writseal-benchmark-v2 {APP_VERSION}")
    parser.add_argument("--dataset", required=True, help="Path to Semantic Benchmark 2.0 JSONL or JSON dataset.")
    parser.add_argument("--check-schema", action="store_true", help="Exit 1 if schema/contamination validation fails.")
    parser.add_argument("--check-v3-gate", action="store_true", help="Strict v3.0.0 gate (>=200 human-verified cases, kappa>=0.80, holdout entity+advisory F1>=0.80).")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON report.")
    args = parser.parse_args(argv)
    return run_benchmark_v2_cli(
        dataset_path=args.dataset,
        check_schema=args.check_schema,
        check_v3_gate=args.check_v3_gate,
        as_json=args.as_json,
    )


if __name__ == "__main__":
    raise SystemExit(main())
