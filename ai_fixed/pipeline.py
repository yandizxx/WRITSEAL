#!/usr/bin/env python3
"""Unified WRITSEAL pipeline CLI (Core -> Memory -> Optional Evaluator).

Zero external dependencies. Single-command quality gate for long-form manuscripts:
  writseal check --dir <chapters_dir> [--style <author|subtraction|structural>] [--config <path>] [--strict] [--strict-zero-hits] [--strict-ledgers] [--json] [--evaluate-dry-run]
"""

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

if __package__:
    from . import evaluator
    from . import novel_memory
    from . import sepia_lint
    from .chapter_discovery import count_visible_chars, discover_chapters
    from .config_loader import ConfigValidationError, get_package_version
else:
    import evaluator  # type: ignore
    import novel_memory  # type: ignore
    import sepia_lint  # type: ignore
    from chapter_discovery import count_visible_chars, discover_chapters  # type: ignore
    from config_loader import ConfigValidationError, get_package_version  # type: ignore

APP_VERSION: str = f"v{get_package_version()}"
PIPELINE_SCHEMA_VERSION: str = "3.0"


def _scan_chapters(
    chapter_paths: List[str], chapters_dir: str, config: Any = None
) -> Tuple[List[Dict[str, Any]], int, int, int, str, str]:
    core_files: List[Dict[str, Any]] = []
    total_hits = 0
    core_review_files = 0
    advisory_triggered = 0
    total_non_ws_chars = 0
    last_text, last_label = "", ""
    for path in chapter_paths:
        try:
            text = sepia_lint.read_text(path)
        except UnicodeDecodeError as exc:
            raise UnicodeDecodeError(exc.encoding, exc.object, exc.start, exc.end, f"{path}: {exc.reason}") from exc
        total_non_ws_chars += count_visible_chars(text)
        score_res = sepia_lint.compute_score(text, config=config)
        hits = list(score_res.get("hits", []))
        meter = score_res.get("meter") or {}
        advisory = {"brand_density": sepia_lint.scan_lifestyle_brand_advisory(text, config=config)}
        total_hits += len(hits)
        if meter.get("state") == "review_recommended":
            core_review_files += 1
        if advisory["brand_density"]["triggered"]:
            advisory_triggered += 1
        core_files.append({
            "file": os.path.basename(path),
            "hit_count": len(hits),
            "meter": meter,
            "hits": hits,
            "advisory": advisory,
        })
        last_text, last_label = text, os.path.basename(path)
    if total_non_ws_chars == 0:
        raise ValueError(f"章节目录所有文件均为空白（0 字）: {chapters_dir}")
    return core_files, total_hits, core_review_files, advisory_triggered, last_text, last_label


def run_pipeline_check(
    chapters_dir: str,
    style: Optional[str] = None,
    config_override: Optional[str] = None,
    evaluate_dry_run: bool = False,
    strict_ledgers: bool = False,
    strict_zero_hits: bool = False,
) -> Dict[str, Any]:
    """Run Core + Memory (+ optional offline Evaluator bundle) over a chapters directory."""
    chapter_paths = discover_chapters(chapters_dir, require_non_empty=True)
    cfg = sepia_lint.load_runtime_config(config_override)
    style_guidance = sepia_lint.resolve_style_guidance(style, config=cfg)
    core_files, total_hits, core_review_files, advisory_triggered, last_text, last_label = _scan_chapters(
        chapter_paths, chapters_dir, config=cfg
    )
    mem = novel_memory.extract_memory(chapters_dir)
    mem_report = novel_memory.check_consistency(mem, strict_ledgers=strict_ledgers)

    core_failed = (total_hits > 0) if strict_zero_hits else (core_review_files > 0)
    strict_failed = bool(core_failed or int(mem_report["error_count"]) > 0)
    payload: Dict[str, Any] = {
        "version": APP_VERSION,
        "schema_version": PIPELINE_SCHEMA_VERSION,
        "source_dir": os.path.basename(os.path.abspath(chapters_dir)),
        "summary": {
            "chapter_count": len(chapter_paths),
            "core_total_hits": total_hits,
            "core_review_files": core_review_files,
            "core_brand_advisories": advisory_triggered,
            "memory_error_count": int(mem_report["error_count"]),
            "memory_warning_count": int(mem_report["warning_count"]),
            "strict_mode": "zero_hits" if strict_zero_hits else "density",
            "strict_failed": strict_failed,
        },
        "core": {
            "file_count": len(core_files),
            "total_hits": total_hits,
            "review_files": [f["file"] for f in core_files if (f.get("meter") or {}).get("state") == "review_recommended"],
            "failed_files": [f["file"] for f in core_files if f["hit_count"] > 0],
            "files": core_files,
        },
        "memory": mem_report,
    }
    if style_guidance is not None:
        payload["style_guidance"] = style_guidance
    if evaluate_dry_run:
        preflight = {
            "core_hit_count": core_files[-1]["hit_count"] if core_files else 0,
            "advisory": core_files[-1]["advisory"] if core_files else {},
            "memory_issues": sorted(mem_report.get("issues", []), key=lambda x: 0 if x.get("severity") == "error" else 1),
        }
        payload["evaluator"] = {
            "mode": "dry_run",
            "target_file": last_label,
            "review_prompt": evaluator.build_review_prompt(last_text, preflight, style_guidance=style_guidance) if last_text else "",
        }
    return payload


def _print_text_report(report: Dict[str, Any]) -> None:
    s = report["summary"]
    print(f"=== WRITSEAL // UNIFIED PIPELINE ({APP_VERSION}, schema {PIPELINE_SCHEMA_VERSION}) ===")
    print(
        f"目录: {report['source_dir']} | 章节: {s['chapter_count']} | "
        f"核心套话: {s['core_total_hits']}（复核章 {s['core_review_files']}） | "
        f"品牌提醒: {s['core_brand_advisories']} | "
        f"台账错误: {s['memory_error_count']} | 台账警告: {s['memory_warning_count']}"
    )
    if report.get("style_guidance"):
        sg = report["style_guidance"]
        print(f"文风轨道: {sg['requested']} -> {sg['label']} | {sg['focus']}")
    for f in report["core"].get("files", []):
        for h in f.get("hits", []):
            print(f"  [CORE] {f['file']}:L{h['line']} [{h['label']}] 「{h['matched']}」 -> {h['suggestion']}")
    for idx, issue in enumerate(report["memory"].get("issues", []), 1):
        print(f"  [MEM-{idx}] [{issue['severity'].upper()}] {issue['type']}: {issue['detail']}")
    if report.get("evaluator") and report["evaluator"].get("review_prompt"):
        print(f"\n--- 零上下文离线审校包 ({report['evaluator']['target_file']}) ---\n")
        print(report["evaluator"]["review_prompt"])


def cmd_check(args: argparse.Namespace) -> int:
    try:
        report = run_pipeline_check(
            chapters_dir=args.dir,
            style=getattr(args, "style", None),
            config_override=getattr(args, "config", None),
            evaluate_dry_run=bool(getattr(args, "evaluate_dry_run", False)),
            strict_ledgers=bool(getattr(args, "strict_ledgers", False)),
            strict_zero_hits=bool(getattr(args, "strict_zero_hits", False)),
        )
    except (FileNotFoundError, ValueError, ConfigValidationError, OSError, UnicodeDecodeError) as exc:
        print(f"流水线错误：{exc}", file=sys.stderr)
        return 2

    strict = bool(getattr(args, "strict", False))
    exit_code = 1 if (strict and report["summary"]["strict_failed"]) else 0
    if getattr(args, "json", False):
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return exit_code
    _print_text_report(report)
    return exit_code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="writseal",
        description=f"WRITSEAL unified deterministic fiction quality pipeline ({APP_VERSION}).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {APP_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_chk = sub.add_parser("check", help="Run Core + Memory (+ optional Evaluator dry-run) over a chapters directory.")
    p_chk.add_argument("--dir", required=True, help="Directory containing .txt/.md chapter files.")
    p_chk.add_argument("--style", help="Optional style track or author name (subtraction|structural|<author>).")
    p_chk.add_argument("--config", help="Optional path to custom lint_config.json override.")
    p_chk.add_argument("--evaluate-dry-run", action="store_true", help="Attach offline zero-context Evaluator prompt for the latest chapter.")
    p_chk.add_argument("--strict-ledgers", action="store_true", help="Promote heuristic memory ledger warnings to blocking errors.")
    p_chk.add_argument("--strict-zero-hits", action="store_true", help="Under --strict, fail on any Core hit (>0) instead of three-state density gate.")
    p_chk.add_argument("--strict", action="store_true", help="Exit 1 when any chapter hits review_recommended density (or any hit with --strict-zero-hits) or memory.error_count > 0.")
    p_chk.add_argument("--json", action="store_true", help="Emit unified schema 3.0 JSON output.")
    p_chk.set_defaults(func=cmd_check)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
