#!/usr/bin/env python3
"""Tiered zero-dependency unittest runner for WRITSEAL (fast / skills / packaging / slow / all)."""

from __future__ import annotations

import argparse
import io
import json
import sys
import time
import traceback
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

SKILLS_MODULES = frozenset({"test_skills_and_ab"})
PACKAGING_MODULES = frozenset({"test_packaging_install"})
SLOW_MODULES = SKILLS_MODULES | PACKAGING_MODULES

TIER_CHOICES = ("fast", "skills", "packaging", "slow", "all")


def _module_tier(stem: str) -> str:
    if stem in PACKAGING_MODULES:
        return "packaging"
    if stem in SKILLS_MODULES:
        return "skills"
    return "fast"


def discover_test_modules(tier: str = "all", pkg_dir: Optional[Path] = None) -> List[str]:
    """Return sorted `ai_fixed.test_*` module names filtered by tier."""
    root = pkg_dir or Path(__file__).resolve().parent
    names = sorted(p.stem for p in root.glob("test_*.py") if p.stem != "test_runner")
    if tier == "fast":
        selected = [n for n in names if n not in SLOW_MODULES]
    elif tier == "skills":
        selected = [n for n in names if n in SKILLS_MODULES]
    elif tier == "packaging":
        selected = [n for n in names if n in PACKAGING_MODULES]
    elif tier == "slow":
        selected = [n for n in names if n in SLOW_MODULES]
    elif tier == "all":
        selected = names
    else:
        raise ValueError(f"Unsupported test tier: {tier!r} (expected {'|'.join(TIER_CHOICES)})")
    return [f"ai_fixed.{n}" for n in selected]


def run_tier(
    tier: str = "all",
    verbose: bool = False,
    progress: bool = False,
    timeout_warn_sec: float = 30.0,
) -> Dict[str, Any]:
    """Execute selected test modules and collect per-module timing and status."""
    modules = discover_test_modules(tier=tier)
    loader = unittest.defaultTestLoader
    results: List[Dict[str, Any]] = []
    total_tests = 0
    total_failures = 0
    total_errors = 0
    total_skipped = 0
    slow_warnings: List[str] = []
    t_start = time.perf_counter()

    for mod in modules:
        stem = mod.rsplit(".", 1)[-1]
        mod_tier = _module_tier(stem)
        if progress:
            print(f"[RUN ] [{mod_tier:9s}] {mod} ...", file=sys.stderr, flush=True)
        t0 = time.perf_counter()
        buf = io.StringIO()
        try:
            suite = loader.loadTestsFromName(mod)
            stream = sys.stderr if verbose else buf
            res = unittest.TextTestRunner(stream=stream, verbosity=2 if verbose else 1).run(suite)
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            tests_run = res.testsRun
            fail_cnt = len(res.failures)
            err_cnt = len(res.errors)
            skip_cnt = len(res.skipped)
            ok = res.wasSuccessful()
            fail_out = "" if (ok or verbose) else buf.getvalue()
        except Exception:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            tests_run, fail_cnt, err_cnt, skip_cnt, ok = 0, 0, 1, 0, False
            fail_out = traceback.format_exc()
        total_tests += tests_run
        total_failures += fail_cnt
        total_errors += err_cnt
        total_skipped += skip_cnt
        if timeout_warn_sec > 0 and elapsed_ms > timeout_warn_sec * 1000.0:
            slow_warnings.append(f"{mod} ({elapsed_ms}ms > {timeout_warn_sec * 1000.0:.0f}ms)")
        if progress:
            tag = "OK  " if ok else "FAIL"
            print(
                f"[{tag}] [{mod_tier:9s}] {mod} tests={tests_run} elapsed={elapsed_ms}ms",
                file=sys.stderr,
                flush=True,
            )
        results.append({
            "module": mod,
            "tier": mod_tier,
            "tests": tests_run,
            "ok": ok,
            "failures": fail_cnt,
            "errors": err_cnt,
            "skipped": skip_cnt,
            "elapsed_ms": elapsed_ms,
            "failure_output": fail_out,
        })

    return {
        "tier": tier,
        "ok": total_failures == 0 and total_errors == 0 and total_tests > 0,
        "total_modules": len(modules),
        "total_tests": total_tests,
        "total_failures": total_failures,
        "total_errors": total_errors,
        "total_skipped": total_skipped,
        "elapsed_ms": round((time.perf_counter() - t_start) * 1000.0, 1),
        "slow_warnings": slow_warnings,
        "modules": results,
    }


def _format_text(summary: Dict[str, Any]) -> str:
    lines = [
        f"WRITSEAL TEST TIER [{summary['tier']}] | "
        f"modules={summary['total_modules']} tests={summary['total_tests']} "
        f"skipped={summary['total_skipped']} ok={summary['ok']} total={summary['elapsed_ms']}ms"
    ]
    for item in summary["modules"]:
        status = "OK" if item["ok"] else "FAIL"
        lines.append(
            f"  [{item['tier']:9s}] {item['module']:36s} "
            f"tests={item['tests']:3d} skip={item['skipped']:2d} {status:4s} {item['elapsed_ms']:7.1f}ms"
        )
        if item["failure_output"]:
            lines.append(item["failure_output"].rstrip())
    if summary.get("slow_warnings"):
        lines.append("SLOW MODULE WARNINGS: " + "; ".join(summary["slow_warnings"]))
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="WRITSEAL tiered unittest runner (fast / skills / packaging / slow / all)"
    )
    parser.add_argument("--tier", choices=list(TIER_CHOICES), default="all")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON timing report")
    parser.add_argument("-v", "--verbose", action="store_true", help="Stream unittest verbose output")
    parser.add_argument("--progress", action="store_true", help="Stream per-module start/finish progress to stderr")
    parser.add_argument(
        "--timeout-warn",
        type=float,
        default=30.0,
        help="Warn if any single test module exceeds this many seconds (default: 30.0; 0 disables)",
    )
    args = parser.parse_args(argv)

    summary = run_tier(
        tier=args.tier,
        verbose=args.verbose,
        progress=args.progress,
        timeout_warn_sec=args.timeout_warn,
    )
    if args.as_json:
        clean = dict(summary)
        clean["modules"] = [{k: v for k, v in m.items() if k != "failure_output" or not m["ok"]} for m in summary["modules"]]
        print(json.dumps(clean, ensure_ascii=False, indent=2))
    else:
        print(_format_text(summary))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
