#!/usr/bin/env python3
"""WRITSEAL v8.9.2 Semantic Graph Hard-Negative Benchmark (Entity / Relation / Alias / Future Isolation)."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ai_fixed import semantic_memory
from ai_fixed.config_loader import get_package_version

DEFAULT_CASES_PATH = Path(__file__).resolve().parent / "benchmarks" / "semantic" / "cases.json"


def _wilson_ci(k: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0
    p = k / float(n)
    denom = 1.0 + (z * z) / float(n)
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * ((p * (1.0 - p) / n + (z * z) / (4.0 * n * n)) ** 0.5)) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


def _f1(tp: int, fp: int, fn: int) -> Tuple[float, float, float]:
    prec = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    return round(prec, 4), round(rec, 4), round(f1, 4)


def _match_edge(edge: Dict[str, Any], spec: Dict[str, Any], *, exact_items: bool = True) -> bool:
    rel = spec["relation"]
    if edge.get("relation") != rel:
        return False
    if rel in {"co_occurs", "dialogue_with"}:
        pair_ok = {edge.get("source"), edge.get("target")} == {spec["source"], spec["target"]}
    else:
        pair_ok = edge.get("source") == spec["source"] and edge.get("target") == spec["target"]
    if not pair_ok:
        return False
    actual_items = set(edge.get("items") or [])
    if "items" in spec:
        exp_items = set(spec["items"])
        return actual_items == exp_items if exact_items else bool(actual_items & exp_items)
    if "item" in spec:
        return actual_items == {spec["item"]} if exact_items else (spec["item"] in actual_items)
    return True


def _eval_case(case: Dict[str, Any]) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        cdir = Path(tmp) / "chapters"
        cdir.mkdir()
        for ch in case["chapters"]:
            (cdir / ch["file"]).write_text(ch["text"], encoding="utf-8")
        target_ch = case.get("target_chapter")
        rep = semantic_memory.build_semantic_memory(
            str(cdir),
            top_k=30,
            target_chapter=target_ch,
            extra_locations=case.get("extra_locations"),
        )

    if target_ch is not None:
        cw = rep["context_window"]
        nodes_by_id = {e["name"]: e for e in cw["active_entities"]}
        edges = cw["active_edges"]
    else:
        nodes_by_id = {n["id"]: n for n in rep["semantic_graph"]["nodes"]}
        edges = rep["semantic_graph"]["edges"]

    ent_tp = ent_fn = ent_fp = 0
    rel_tp = rel_fn = rel_fp = 0
    alias_ok = alias_total = 0
    hn_violations: List[str] = []
    extra_entities: List[str] = []
    extra_relations: List[str] = []

    expected_ent_pairs = {(exp["id"], exp["type"]) for exp in case.get("expected_entities", [])}
    allowed_extra_ents = set(case.get("allowed_extra_entities", []))
    for exp in case.get("expected_entities", []):
        node = nodes_by_id.get(exp["id"])
        if node is not None and node.get("entity_type") == exp["type"]:
            ent_tp += 1
        else:
            ent_fn += 1

    for nid, node in nodes_by_id.items():
        et = node.get("entity_type")
        if (nid, et) not in expected_ent_pairs and nid not in allowed_extra_ents:
            ent_fp += 1
            extra_entities.append(f"{nid}:{et}")

    for bad_ent in case.get("forbidden_entities", []):
        if bad_ent in nodes_by_id:
            hn_violations.append(f"forbidden_entity:{bad_ent}")

    for exp_al in case.get("expected_aliases", []):
        alias_total += 1
        node = nodes_by_id.get(exp_al["canonical"])
        if node is not None and exp_al["alias"] in (node.get("aliases") or []):
            ent_tp += 1
            alias_ok += 1
        else:
            ent_fn += 1

    for bad_al in case.get("forbidden_aliases", []):
        alias_total += 1
        node = nodes_by_id.get(bad_al["canonical"])
        if node is not None and bad_al["alias"] in (node.get("aliases") or []):
            ent_fp += 1
            hn_violations.append(f"forbidden_alias:{bad_al['canonical']}<-{bad_al['alias']}")
        else:
            alias_ok += 1

    expected_rels = case.get("expected_relations", [])
    allowed_extra_rels = case.get("allowed_extra_relations", [])
    for exp_r in expected_rels:
        if any(_match_edge(e, exp_r, exact_items=True) for e in edges):
            rel_tp += 1
        else:
            rel_fn += 1

    for edge in edges:
        if not any(_match_edge(edge, spec, exact_items=True) for spec in expected_rels) and not any(
            _match_edge(edge, spec, exact_items=False) for spec in allowed_extra_rels
        ):
            rel_fp += 1
            extra_relations.append(f"{edge['source']}-{edge['relation']}->{edge['target']}({edge.get('items', [])})")

    for bad_r in case.get("forbidden_relations", []):
        if any(_match_edge(e, bad_r, exact_items=False) for e in edges):
            hn_violations.append(f"forbidden_relation:{bad_r['source']}-{bad_r['relation']}->{bad_r['target']}")

    return {
        "id": case["id"],
        "passed": ent_fn == 0 and ent_fp == 0 and rel_fn == 0 and rel_fp == 0 and not hn_violations,
        "ent_tp": ent_tp,
        "ent_fp": ent_fp,
        "ent_fn": ent_fn,
        "rel_tp": rel_tp,
        "rel_fp": rel_fp,
        "rel_fn": rel_fn,
        "alias_ok": alias_ok,
        "alias_total": alias_total,
        "extra_entities": extra_entities,
        "extra_relations": extra_relations,
        "hn_violations": hn_violations,
    }


def run_semantic_benchmark(cases_path: Optional[Path] = None) -> Dict[str, Any]:
    path = Path(cases_path) if cases_path is not None else DEFAULT_CASES_PATH
    raw = json.loads(path.read_text(encoding="utf-8"))
    t0 = time.perf_counter()
    results = [_eval_case(c) for c in raw.get("cases", [])]
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    ent_tp = sum(r["ent_tp"] for r in results)
    ent_fp = sum(r["ent_fp"] for r in results)
    ent_fn = sum(r["ent_fn"] for r in results)
    rel_tp = sum(r["rel_tp"] for r in results)
    rel_fp = sum(r["rel_fp"] for r in results)
    rel_fn = sum(r["rel_fn"] for r in results)

    ent_p, ent_r, ent_f1 = _f1(ent_tp, ent_fp, ent_fn)
    rel_p, rel_r, rel_f1 = _f1(rel_tp, rel_fp, rel_fn)
    alias_ok_sum = sum(r["alias_ok"] for r in results)
    alias_tot_sum = sum(r["alias_total"] for r in results)
    alias_acc = round(alias_ok_sum / alias_tot_sum, 4) if alias_tot_sum else 1.0
    total_hn_checks = sum(
        len(c.get("forbidden_entities", []))
        + len(c.get("forbidden_aliases", []))
        + len(c.get("forbidden_relations", []))
        for c in raw.get("cases", [])
    )
    total_hn_hits = sum(len(r["hn_violations"]) for r in results)
    hn_fpr = round(total_hn_hits / total_hn_checks, 4) if total_hn_checks else 0.0
    gate_passed = (
        len(results) >= 8
        and ent_f1 >= 0.90
        and rel_f1 >= 0.90
        and hn_fpr == 0.0
        and all(r["passed"] for r in results)
    )
    return {
        "version": f"v{get_package_version()}",
        "schema_version": "1.0",
        "case_count": len(results),
        "passed_cases": sum(1 for r in results if r["passed"]),
        "entity_precision": ent_p,
        "entity_recall": ent_r,
        "entity_f1": ent_f1,
        "relation_precision": rel_p,
        "relation_recall": rel_r,
        "relation_f1": rel_f1,
        "alias_merge_accuracy": alias_acc,
        "alias_checks": alias_tot_sum,
        "entity_recall_wilson_95ci": list(_wilson_ci(ent_tp, ent_tp + ent_fn)),
        "relation_recall_wilson_95ci": list(_wilson_ci(rel_tp, rel_tp + rel_fn)),
        "hard_negative_checks": total_hn_checks,
        "hard_negative_violations": total_hn_hits,
        "hard_negative_fpr": hn_fpr,
        "elapsed_ms": elapsed_ms,
        "gate_passed": gate_passed,
        "cases": results,
    }


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Run WRITSEAL Semantic Graph 8 Hard-Negative Benchmark.")
    p.add_argument("--cases", default=str(DEFAULT_CASES_PATH), help="Path to semantic benchmark cases JSON.")
    p.add_argument("--check-gate", action="store_true", help="Exit 1 if any benchmark gate fails.")
    p.add_argument("--json", action="store_true", help="Emit JSON report.")
    args = p.parse_args(argv)
    rep = run_semantic_benchmark(Path(args.cases))
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(f"=== WRITSEAL SEMANTIC BENCHMARK ({rep['version']}) ===")
        print(
            f"Cases: {rep['passed_cases']}/{rep['case_count']} | "
            f"Entity F1={rep['entity_f1']} (P={rep['entity_precision']} R={rep['entity_recall']} CI={rep['entity_recall_wilson_95ci']}) | "
            f"Relation F1={rep['relation_f1']} (P={rep['relation_precision']} R={rep['relation_recall']} CI={rep['relation_recall_wilson_95ci']}) | "
            f"AliasAcc={rep['alias_merge_accuracy']} ({rep['alias_checks']}) | "
            f"HardNeg FPR={rep['hard_negative_fpr']} ({rep['hard_negative_violations']}/{rep['hard_negative_checks']}) | "
            f"{rep['elapsed_ms']}ms"
        )
        for c in rep["cases"]:
            if not c["passed"]:
                print(f"  [FAIL] {c['id']}: {c}")
    return 0 if (not args.check_gate or rep["gate_passed"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
