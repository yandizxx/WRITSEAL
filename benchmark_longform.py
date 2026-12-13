#!/usr/bin/env python3
"""Reproducible long-form multi-chapter regression benchmark runner (dev_set vs holdout_set + 2k fault injection).

Runs the full WRITSEAL pipeline (`ai_fixed.pipeline.run_pipeline_check`) across:
  1. Static dev_set / holdout_set suites in `benchmarks/longform/manifest.json` with exact issue-type assertions.
  2. Programmatic 2,000+ char/chapter continuity fault-injection suite (`ai_fixed.longform_injector`).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_fixed import longform_injector, pipeline  # noqa: E402
from ai_fixed.config_loader import get_package_version  # noqa: E402

DEFAULT_MANIFEST = ROOT / "benchmarks" / "longform" / "manifest.json"


def _evaluate_case(case: Dict[str, Any], manifest_dir: Path) -> Dict[str, Any]:
    case_dir = manifest_dir / str(case["dir"])
    report = pipeline.run_pipeline_check(
        chapters_dir=str(case_dir), strict_ledgers=bool(case.get("strict_ledgers", True))
    )
    summary = report["summary"]
    actual_strict = bool(summary["strict_failed"])
    core_reviews = int(summary["core_review_files"])
    mem_errors = int(summary["memory_error_count"])
    issues = (report.get("memory") or {}).get("issues") or []
    detected_types = sorted({str(it.get("type", "")) for it in issues if it.get("type")})

    exp_strict = bool(case["expected_strict_fail"])
    exp_types = sorted(str(t) for t in (case.get("expected_issue_types") or []))
    types_ok = (detected_types == exp_types) if "expected_issue_types" in case else True

    passed = (
        actual_strict == exp_strict
        and int(case["expected_core_review_min"]) <= core_reviews <= int(case["expected_core_review_max"])
        and int(case["expected_memory_error_min"]) <= mem_errors <= int(case["expected_memory_error_max"])
        and types_ok
    )
    return {
        "id": case["id"],
        "split": case["split"],
        "chapter_count": int(summary["chapter_count"]),
        "expected_strict_fail": exp_strict,
        "actual_strict_fail": actual_strict,
        "core_review_files": core_reviews,
        "memory_error_count": mem_errors,
        "memory_warning_count": int(summary["memory_warning_count"]),
        "expected_issue_types": exp_types,
        "detected_issue_types": detected_types,
        "passed": passed,
    }


def _aggregate_split(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    tp = sum(1 for r in results if r["expected_strict_fail"] and r["actual_strict_fail"])
    fp = sum(1 for r in results if (not r["expected_strict_fail"]) and r["actual_strict_fail"])
    tn = sum(1 for r in results if (not r["expected_strict_fail"]) and (not r["actual_strict_fail"]))
    fn = sum(1 for r in results if r["expected_strict_fail"] and (not r["actual_strict_fail"]))
    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 1.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 1.0
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) > 0 else 0.0
    fpr = round(fp / (fp + tn), 4) if (fp + tn) > 0 else 0.0
    passed_cases = sum(1 for r in results if r["passed"])
    total_cases = len(results)
    return {
        "cases": total_cases,
        "chapters": sum(r["chapter_count"] for r in results),
        "passed_cases": passed_cases,
        "case_pass_rate": round(passed_cases / total_cases, 4) if total_cases else 0.0,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "fpr": fpr,
    }


def run_benchmark(
    manifest_path: Path = DEFAULT_MANIFEST,
    split: str = "all",
    include_injection: bool = True,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_dir = manifest_path.parent
    cases = [c for c in data["cases"] if split == "all" or c["split"] == split]
    if not cases:
        raise ValueError(f"No benchmark cases found for split={split!r}")

    results = [_evaluate_case(c, manifest_dir) for c in cases]
    split_names = sorted({r["split"] for r in results})
    splits = {s: _aggregate_split([r for r in results if r["split"] == s]) for s in split_names}
    overall = _aggregate_split(results)
    static_gate = overall["case_pass_rate"] == 1.0 and overall["fpr"] == 0.0

    report: Dict[str, Any] = {
        "version": f"v{get_package_version()}",
        "schema_version": "2.0",
        "split_filter": split,
        "gate_passed": static_gate,
        "elapsed_ms": 0.0,
        "overall": overall,
        "splits": splits,
        "cases": results,
    }
    if include_injection and split == "all":
        inj = longform_injector.run_fault_injection_suite()
        report["injection_suite"] = inj
        report["gate_passed"] = static_gate and bool(inj["gate_passed"])

    report["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return report


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="benchmark_longform.py",
        description="Run WRITSEAL longform multi-chapter regression benchmark (dev_set vs holdout_set + 2k fault injection).",
    )
    p.add_argument("--manifest", default=str(DEFAULT_MANIFEST), help="Path to benchmark manifest.json.")
    p.add_argument("--split", choices=["all", "dev_set", "holdout_set"], default="all", help="Benchmark split to run.")
    p.add_argument("--no-injection", action="store_true", help="Skip the 2,000+ char programmatic fault-injection suite.")
    p.add_argument("--json", action="store_true", help="Emit structured JSON output.")
    p.add_argument("--out", default=None, help="Optional path to save JSON report.")
    p.add_argument("--check-gate", action="store_true", help="Exit 1 if gate_passed is false.")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = run_benchmark(
            Path(args.manifest),
            split=args.split,
            include_injection=not bool(args.no_injection),
        )
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"Benchmark error: {exc}", file=sys.stderr)
        return 2

    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        ov = report["overall"]
        print(f"=== WRITSEAL LONGFORM BENCHMARK ({report['version']}) ===")
        print(
            f"Overall: {ov['passed_cases']}/{ov['cases']} cases ({ov['chapters']} chapters) | "
            f"Precision={ov['precision']} Recall={ov['recall']} F1={ov['f1']} FPR={ov['fpr']} | "
            f"{report['elapsed_ms']}ms"
        )
        for sp_name, sp in report["splits"].items():
            print(
                f"  [{sp_name}] {sp['passed_cases']}/{sp['cases']} passed | "
                f"P={sp['precision']} R={sp['recall']} FPR={sp['fpr']}"
            )
        if "injection_suite" in report:
            inj = report["injection_suite"]
            print(
                f"  [injection_2k+] {inj['cases']} cases ({inj['chapters']} chapters, min={inj['min_chapter_chars']} chars) | "
                f"ExactTypeRecall={inj['exact_type_recall']} FPR={inj['fpr']} | {inj['elapsed_ms']}ms"
            )

    if args.check_gate and not report["gate_passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
