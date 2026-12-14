#!/usr/bin/env python3
"""Unified Five Independent Benchmarks CI Gate Runner (WRITSEAL v2.22.0).

Pure Python >= 3.10 standard library, zero external dependencies.
Executes live deterministic benchmark suites (Suites 1-3) and verifies sealed audit/report
artifacts (Suites 4-5) without metric conflation:
  1. Suite 1 — Legacy Literary Guard & Corpus Manifest (`benchmarks/reproduce_corpus_calibration.py --verify-manifest`)
  2. Suite 2 — Long-Form Cross-Chapter Memory (`benchmark_longform.py --check-gate`)
  3. Suite 3 — Semantic Graph & Hard-Negative Suite (`benchmark_semantic.py --check-gate` + `benchmark_semantic_v2.py --check-schema`)
  4. Suite 4 — Sealed Source-Bias LOMO/LOSO & Meta-Artifact Ablation Verification (`source_bias_audit_v222.json` + `meta_artifact_ablation_v222.json`)
  5. Suite 5 — Sealed >=50 Unseen Modern Novel Report + Literary Blindtest v2 Seal + A+/A/B/C Protocol Verification
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_fixed.chapter_discovery import ensure_no_symlink_in_path  # noqa: E402
from ai_fixed.config_loader import get_package_version  # noqa: E402
from benchmarks import graded_blind_review as gbr  # noqa: E402
from benchmarks import literary_blindtest_v2 as lb2  # noqa: E402
from benchmarks import unseen_longform_blind50 as ulb50  # noqa: E402

DEFAULT_SUBPROCESS_TIMEOUT_SEC = 180


def _run_cmd(args: Sequence[str], timeout_sec: int = DEFAULT_SUBPROCESS_TIMEOUT_SEC) -> Dict[str, Any]:
    t0 = time.perf_counter()
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        proc = subprocess.run(
            [sys.executable, "-B", *args],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=timeout_sec,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return {
            "ok": False,
            "returncode": -1,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "tail": f"Subprocess failure: {exc}",
            "stderr_tail": "",
        }
    out_lines = proc.stdout.strip().splitlines() if proc.stdout else []
    err_lines = proc.stderr.strip().splitlines() if proc.stderr else []
    out_tail = out_lines[-1] if out_lines else ""
    err_tail = err_lines[-1] if err_lines else ""
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "tail": out_tail or err_tail,
        "stderr_tail": err_tail if proc.returncode != 0 else "",
    }


def _verify_suite4_audits() -> Dict[str, Any]:
    sb_p = REPO_ROOT / "benchmarks" / "source_bias_audit_v222.json"
    ab_p = REPO_ROOT / "benchmarks" / "meta_artifact_ablation_v222.json"
    mdl_p = REPO_ROOT / "ai_fixed" / "data" / "flat_sketch_model.json"
    if not sb_p.is_file() or not ab_p.is_file() or not mdl_p.is_file():
        return {"ok": False, "error": "Missing suite 4 audit artifacts or shipped model"}
    try:
        sb = json.loads(sb_p.read_text(encoding="utf-8"))
        ab = json.loads(ab_p.read_text(encoding="utf-8"))
        mdl = json.loads(mdl_p.read_text(encoding="utf-8"))
        if not isinstance(sb, dict) or not isinstance(ab, dict) or not isinstance(mdl, dict):
            return {"ok": False, "error": "Suite 4 audit artifacts and model must be JSON objects"}
        corr = sb.get("source_label_correlation_train") or {}
        overlap = sb.get("blindtest_author_work_overlap") or {}
        after = ab.get("after_meta_cleaned_v33_shipped") or {}
        dse = sb.get("domain_shift_evaluation") or {}
        loso = dse.get("loso_unseen_domains_and_external_genres") or dse.get("loso_unseen_sources") or {}
        if not isinstance(corr, dict) or not isinstance(overlap, dict) or not isinstance(after, dict) or not isinstance(loso, dict):
            return {"ok": False, "error": "Malformed nested objects in suite 4 audit artifacts"}
        import hashlib as _hl
        shipped_sha = _hl.sha256(mdl_p.read_bytes()).hexdigest()[:16]
        audit_sha = str(sb.get("shipped_model_sha256") or "")
        model_sha_synced = (audit_sha == shipped_sha)
        shipped_thr = float(mdl["threshold"])
        thuc_thr = float((loso.get("unseen_external_thucnews") or {}).get("val_threshold", -1.0))
        wn_thr = float((loso.get("unseen_external_webnovel") or {}).get("val_threshold", -1.0))
        model_thr_synced = (abs(thuc_thr - shipped_thr) <= 1e-6) and (abs(wn_thr - shipped_thr) <= 1e-6)
        ok = (
            corr.get("cramers_v") == 0.0
            and overlap.get("blindtest_exact_sha256_overlap_in_train") == 0
            and model_thr_synced
            and model_sha_synced
            and int(after.get("pruned_meta_artifacts", 0)) > 0
            and int(after.get("anxforever_ood_human_fp", 1)) == 0
            and int(after.get("webnovel_heldout_fp", 1)) == 0
            and int(after.get("blindtest_human_fp", 1)) == 0
        )
    except (OSError, json.JSONDecodeError, ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": f"Failed to verify suite 4 audits: {exc}"}
    return {
        "ok": ok,
        "cramers_v_train": corr.get("cramers_v"),
        "shipped_model_threshold": shipped_thr,
        "shipped_model_sha256": shipped_sha,
        "audit_threshold_synced": model_thr_synced,
        "audit_model_sha_synced": model_sha_synced,
        "pruned_meta_artifacts": after.get("pruned_meta_artifacts"),
        "ood_human_fp": {
            "anxforever": after.get("anxforever_ood_human_fp"),
            "webnovel": after.get("webnovel_heldout_fp"),
            "blindtest": after.get("blindtest_human_fp"),
        },
    }


def _verify_suite5_seals() -> Dict[str, Any]:
    s5_unseen = ulb50.verify_saved_report()
    man_p = REPO_ROOT / "benchmarks" / "literary_blindtest_v2_manifest.json"
    if not man_p.is_file():
        s5_seal: Dict[str, Any] = {"ok": False, "error": f"Manifest not found: {man_p}"}
    else:
        try:
            man = json.loads(man_p.read_text(encoding="utf-8"))
            s5_seal = lb2.verify_manifest_seal(man, REPO_ROOT)
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
            s5_seal = {"ok": False, "error": f"Manifest verification failed: {exc}"}
    s5_proto = gbr.verify_protocol()
    return {
        "ok": bool(s5_unseen.get("ok") and s5_seal.get("ok") and s5_proto.get("ok")),
        "unseen_longform_blind50": s5_unseen,
        "literary_blindtest_v2_seal": {
            "ok": s5_seal.get("ok"),
            "disk_files_verified": s5_seal.get("disk_files_verified"),
            "human_verified": s5_seal.get("human_verified"),
        },
        "graded_blind_review_protocol": s5_proto,
    }


def run_five_benchmarks(audits_only: bool = False) -> Dict[str, Any]:
    """Execute live Suites 1-3 (unless `audits_only=True`) and verify sealed Suites 4-5."""
    t0 = time.perf_counter()
    suites: Dict[str, Any] = {}
    if not audits_only:
        s1 = _run_cmd(["benchmarks/reproduce_corpus_calibration.py", "--verify-manifest"])
        s2 = _run_cmd(["benchmark_longform.py", "--check-gate"])
        s3_sem = _run_cmd(["benchmark_semantic.py", "--check-gate"])
        s3_v2 = _run_cmd(["benchmark_semantic_v2.py", "--check-schema"])
        s3 = {"ok": bool(s3_sem["ok"] and s3_v2["ok"]), "semantic_v1": s3_sem, "semantic_v2": s3_v2}
        suites["suite_1_legacy_guard_and_corpus_manifest"] = s1
        suites["suite_2_longform_cross_chapter_memory"] = s2
        suites["suite_3_semantic_graph_and_v2_schema"] = s3
    suites["suite_4_source_bias_and_meta_ablation"] = _verify_suite4_audits()
    suites["suite_5_unseen50_longform_and_graded_protocol"] = _verify_suite5_seals()

    all_ok = all(bool(v.get("ok")) for v in suites.values())
    return {
        "schema_version": "1.1",
        "version": get_package_version(),
        "mode": "audits_only_suites_4_5" if audits_only else "full_5_suites",
        "ok": all_ok,
        "passed_suites": sum(1 for v in suites.values() if v.get("ok")),
        "total_suites": len(suites),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "suites": suites,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError, OSError):
                pass
    ap = argparse.ArgumentParser(description="Run WRITSEAL Five Independent Benchmarks Gate.")
    ap.add_argument("--check-gate", action="store_true", help="Exit non-zero if any executed suite fails.")
    ap.add_argument("--audits-only", action="store_true", help="Verify only sealed Suites 4-5 (avoids duplicating Suites 1-3 in CI).")
    ap.add_argument("--out", default=None, help="Optional JSON summary output path.")
    args = ap.parse_args(argv)

    rep = run_five_benchmarks(audits_only=args.audits_only)
    rendered = json.dumps(rep, ensure_ascii=False, indent=2, allow_nan=False)
    if args.out:
        try:
            out_p = Path(args.out)
            ensure_no_symlink_in_path(out_p)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(rendered + "\n", encoding="utf-8")
        except (ValueError, OSError) as exc:
            print(f"写入基准报告失败：{exc}", file=sys.stderr)
            return 2
    print(rendered)
    if args.check_gate and not rep["ok"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
