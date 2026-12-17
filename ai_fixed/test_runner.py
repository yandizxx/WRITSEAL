#!/usr/bin/env python3
"""Tiered zero-dependency unittest runner for WRITSEAL with real subprocess timeout & failure classification."""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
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

_ENV_FAILURE_MARKERS = (
    "ModuleNotFoundError",
    "No module named ",
    "PermissionError",
    "venv creation failed",
    "pip install failed",
    "ensurepip",
    "ConnectionError",
    "URLError",
    "OSError: [Errno 28]",
)

_SUBPROCESS_HARNESS = """
import io, json, sys, unittest
mod = sys.argv[1]
buf = io.StringIO()
loader = unittest.defaultTestLoader
suite = loader.loadTestsFromName(mod)
res = unittest.TextTestRunner(stream=buf, verbosity=1).run(suite)
print("__WRITSEAL_TR_JSON__" + json.dumps({
    "tests": res.testsRun,
    "failures": len(res.failures),
    "errors": len(res.errors),
    "skipped": len(res.skipped),
    "ok": res.wasSuccessful(),
    "output": "" if res.wasSuccessful() else buf.getvalue(),
}, ensure_ascii=False))
sys.exit(0 if res.wasSuccessful() else 1)
""".strip()


def _module_tier(stem: str) -> str:
    if stem in PACKAGING_MODULES:
        return "packaging"
    if stem in SKILLS_MODULES:
        return "skills"
    return "fast"


def classify_failure(failure_output: str, timed_out: bool = False) -> str:
    """Distinguish timeout, environment/dependency gaps, and code/assertion failures."""
    if timed_out:
        return "timeout"
    if not failure_output:
        return "none"
    if any(marker in failure_output for marker in _ENV_FAILURE_MARKERS):
        return "env_failure"
    return "code_failure"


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


def _run_module_isolated(mod: str, module_timeout_sec: float) -> Dict[str, Any]:
    t0 = time.perf_counter()
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    repo_root = str(Path(__file__).resolve().parent.parent)
    timeout_arg = module_timeout_sec if module_timeout_sec > 0 else None
    try:
        warn_flags = [arg for opt in sys.warnoptions for arg in ("-W", opt)]
        proc = subprocess.run(
            [sys.executable, "-B", *warn_flags, "-c", _SUBPROCESS_HARNESS, mod],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=timeout_arg,
        )
    except subprocess.TimeoutExpired as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        out = f"Module timed out after {module_timeout_sec}s: {mod}\n{exc.stderr or ''}".strip()
        return {"tests": 0, "failures": 0, "errors": 1, "skipped": 0, "ok": False, "timed_out": True, "elapsed_ms": elapsed_ms, "failure_output": out}
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith("__WRITSEAL_TR_JSON__"):
            payload = json.loads(line[len("__WRITSEAL_TR_JSON__"):])
            return {
                "tests": int(payload["tests"]),
                "failures": int(payload["failures"]),
                "errors": int(payload["errors"]),
                "skipped": int(payload["skipped"]),
                "ok": bool(payload["ok"]) and proc.returncode == 0,
                "timed_out": False,
                "elapsed_ms": elapsed_ms,
                "failure_output": str(payload.get("output") or ""),
            }
    combined = "\n".join(part for part in (proc.stdout.strip(), proc.stderr.strip()) if part)
    return {"tests": 0, "failures": 0, "errors": 1, "skipped": 0, "ok": False, "timed_out": False, "elapsed_ms": elapsed_ms, "failure_output": combined}


def _run_module_inprocess(mod: str, verbose: bool) -> Dict[str, Any]:
    t0 = time.perf_counter()
    buf = io.StringIO()
    try:
        suite = unittest.defaultTestLoader.loadTestsFromName(mod)
        res = unittest.TextTestRunner(stream=sys.stderr if verbose else buf, verbosity=2 if verbose else 1).run(suite)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        ok = res.wasSuccessful()
        return {
            "tests": res.testsRun, "failures": len(res.failures), "errors": len(res.errors),
            "skipped": len(res.skipped), "ok": ok, "timed_out": False,
            "elapsed_ms": elapsed_ms, "failure_output": "" if (ok or verbose) else buf.getvalue(),
        }
    except Exception:
        return {
            "tests": 0, "failures": 0, "errors": 1, "skipped": 0, "ok": False, "timed_out": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1), "failure_output": traceback.format_exc(),
        }


def run_tier(
    tier: str = "all",
    verbose: bool = False,
    progress: bool = False,
    timeout_warn_sec: float = 30.0,
    module_timeout_sec: float = 120.0,
    isolate: bool = True,
) -> Dict[str, Any]:
    """Execute selected test modules with optional subprocess timeout isolation and failure classification."""
    modules = discover_test_modules(tier=tier)
    results: List[Dict[str, Any]] = []
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "env": 0, "code": 0, "timeout": 0}
    slow_warnings: List[str] = []
    t_start = time.perf_counter()

    for mod in modules:
        stem = mod.rsplit(".", 1)[-1]
        mod_tier = _module_tier(stem)
        if progress:
            print(f"[RUN ] [{mod_tier:9s}] {mod} ...", file=sys.stderr, flush=True)
        r = _run_module_isolated(mod, module_timeout_sec) if (isolate and not verbose) else _run_module_inprocess(mod, verbose)
        f_kind = "none" if r["ok"] else classify_failure(r["failure_output"], timed_out=r["timed_out"])
        totals["tests"] += r["tests"]
        totals["failures"] += r["failures"]
        totals["errors"] += r["errors"]
        totals["skipped"] += r["skipped"]
        if f_kind == "env_failure":
            totals["env"] += 1
        elif f_kind == "code_failure":
            totals["code"] += 1
        elif f_kind == "timeout":
            totals["timeout"] += 1
        if timeout_warn_sec > 0 and r["elapsed_ms"] > timeout_warn_sec * 1000.0:
            slow_warnings.append(f"{mod} ({r['elapsed_ms']}ms > {timeout_warn_sec * 1000.0:.0f}ms)")
        if progress:
            tag = "OK  " if r["ok"] else ("TIME" if r["timed_out"] else "FAIL")
            print(f"[{tag}] [{mod_tier:9s}] {mod} tests={r['tests']} elapsed={r['elapsed_ms']}ms", file=sys.stderr, flush=True)
        results.append({
            "module": mod, "tier": mod_tier, "tests": r["tests"], "ok": r["ok"],
            "failures": r["failures"], "errors": r["errors"], "skipped": r["skipped"],
            "timed_out": r["timed_out"], "failure_kind": f_kind,
            "elapsed_ms": r["elapsed_ms"], "failure_output": r["failure_output"],
        })

    return {
        "tier": tier,
        "ok": totals["failures"] == 0 and totals["errors"] == 0 and totals["tests"] > 0,
        "total_modules": len(modules),
        "total_tests": totals["tests"],
        "total_failures": totals["failures"],
        "total_errors": totals["errors"],
        "total_skipped": totals["skipped"],
        "total_env_failures": totals["env"],
        "total_code_failures": totals["code"],
        "total_timeouts": totals["timeout"],
        "elapsed_ms": round((time.perf_counter() - t_start) * 1000.0, 1),
        "slow_warnings": slow_warnings,
        "modules": results,
    }


def _format_text(summary: Dict[str, Any]) -> str:
    lines = [
        f"WRITSEAL TEST TIER [{summary['tier']}] | "
        f"modules={summary['total_modules']} tests={summary['total_tests']} "
        f"skipped={summary['total_skipped']} env_fail={summary['total_env_failures']} "
        f"code_fail={summary['total_code_failures']} timeout={summary['total_timeouts']} "
        f"ok={summary['ok']} total={summary['elapsed_ms']}ms"
    ]
    for item in summary["modules"]:
        status = "OK" if item["ok"] else ("TIMEOUT" if item.get("timed_out") else f"FAIL:{item.get('failure_kind', 'code')}")
        lines.append(
            f"  [{item['tier']:9s}] {item['module']:36s} "
            f"tests={item['tests']:3d} skip={item['skipped']:2d} {status:12s} {item['elapsed_ms']:7.1f}ms"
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
    parser.add_argument("-v", "--verbose", action="store_true", help="Stream unittest verbose output (disables subprocess isolation)")
    parser.add_argument("--progress", action="store_true", help="Stream per-module start/finish progress to stderr")
    parser.add_argument("--in-process", action="store_true", help="Run modules in-process without subprocess timeout isolation")
    parser.add_argument(
        "--timeout-warn",
        type=float,
        default=30.0,
        help="Warn if any single test module exceeds this many seconds (default: 30.0; 0 disables)",
    )
    parser.add_argument(
        "--module-timeout",
        type=float,
        default=120.0,
        help="Hard subprocess timeout per module in seconds (default: 120.0; 0 disables)",
    )
    args = parser.parse_args(argv)

    summary = run_tier(
        tier=args.tier,
        verbose=args.verbose,
        progress=args.progress,
        timeout_warn_sec=args.timeout_warn,
        module_timeout_sec=args.module_timeout,
        isolate=not args.in_process,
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
