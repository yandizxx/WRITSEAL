#!/usr/bin/env python3
"""WRITSEAL v3.0 Unified Quality Report (`writseal quality-report`).

Consolidates WRITSEAL's multi-layer evaluation into a single structured report schema:
  1. deterministic_errors — Layer 1 `sepia_lint` structural/de-AI findings
  2. continuity_issues    — Layer 2 `novel_state_core` cross-chapter consistency findings
  3. style_deviations     — Style Engine (`sepia_lint` style guidance & exemption check)
  4. ai_risk_advisory     — Layer 1.5 `ai_detector` statistical probe (`advisory_only=True`)
  5. review_adjudication  — Optional external review/blind-eval summary slot
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

if __package__:
    from . import ai_detector, chapter_discovery, novel_state_core, sepia_lint
    from .config_loader import get_package_version
else:
    import ai_detector  # type: ignore[no-redef]
    import chapter_discovery  # type: ignore[no-redef]
    import novel_state_core  # type: ignore[no-redef]
    import sepia_lint  # type: ignore[no-redef]
    from config_loader import get_package_version  # type: ignore[no-redef]


def build_unified_quality_report(
    *,
    text: Optional[str] = None,
    chapters_dir: Optional[Path] = None,
    style: Optional[str] = None,
    adjudication: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run Layer 1, Style Engine, Layer 1.5 (advisory), and Layer 2 into one unified report."""
    if text is None and chapters_dir is None:
        raise ValueError("Provide either `text` or `chapters_dir`")

    chapters_data: List[Tuple[str, str]] = []
    if chapters_dir is not None:
        chapters_data = novel_state_core.load_chapters_sequence(chapters_dir)
        combined_text = "\n\n".join(body for _, body in chapters_data)
    else:
        combined_text = str(text or "")
        chapters_data = [("draft.txt", combined_text)]

    # 1. Layer 1 deterministic structural lint + Style Engine
    lint_res = sepia_lint.compute_score(combined_text)
    polish_res = sepia_lint.build_polish_plan(combined_text, style=style)
    lint_hits = list(lint_res.get("hits", [])) if isinstance(lint_res.get("hits"), list) else []
    style_guidance = polish_res.get("style_guidance")
    style_warnings = list(polish_res.get("advisory", [])) if isinstance(polish_res.get("advisory"), list) else []

    # 2. Layer 2 Novel State Core (continuity across chapters)
    state_res = novel_state_core.audit_chapters_unified(chapters_data)

    # 3. Layer 1.5 Statistical AI-risk probe (strictly non-blocking advisory_only=True)
    ai_probe = ai_detector.detect_ai_prose(combined_text)

    det_score = float(lint_res.get("score", 0.0) or 0.0)
    det_verdict = str(lint_res.get("verdict", "PASS"))
    cont_err_count = int(state_res["novel_memory"]["error_count"])
    gate_passed = (det_verdict != "FAIL") and (cont_err_count == 0)

    return {
        "schema_version": "writseal.quality_report.v3",
        "version": get_package_version(),
        "gate_passed": gate_passed,
        "chapter_count": len(chapters_data),
        "style": style,
        "deterministic_errors": {
            "score": det_score,
            "verdict": det_verdict,
            "hit_count": len(lint_hits),
            "hits": lint_hits,
        },
        "continuity_issues": {
            "error_count": cont_err_count,
            "warning_count": int(state_res["novel_memory"]["warning_count"]),
            "total_alerts": int(state_res["total_continuity_alerts"]),
            "detected_types": state_res["detected_types"],
            "novel_memory_issues": state_res["novel_memory"]["issues"],
            "narrative_state_v2_advisories": state_res["narrative_state_v2"]["advisories"],
            "semantic_v3_conflicts": state_res["semantic_v3"]["conflicts"],
        },
        "style_deviations": {
            "style": style,
            "style_guidance": style_guidance,
            "advisory_count": len(style_warnings),
            "advisories": style_warnings,
        },
        "ai_risk_advisory": {
            "advisory_only": True,
            "blocking": False,
            "ai_risk_score": ai_probe.get("ai_risk_score"),
            "verdict": ai_probe.get("verdict"),
            "verdict_label_zh": ai_probe.get("verdict_label_zh"),
        },
        "review_adjudication": adjudication,
    }


def add_quality_report_subparser(subparsers: Any) -> None:
    """Register `writseal quality-report` CLI subcommand."""
    p = subparsers.add_parser(
        "quality-report",
        help="Run unified v3.0 quality report (Layer 1 + Style + Layer 1.5 advisory + Novel State Core).",
    )
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--input", help="Path to a single draft text file.")
    src.add_argument("--chapters-dir", help="Path to multi-chapter directory.")
    p.add_argument("--style", help="Optional author style name from authors_config.json.")
    p.add_argument("--out-json", help="Optional output JSON report path.")
    p.set_defaults(func=cmd_quality_report)


def cmd_quality_report(args: argparse.Namespace) -> int:
    chapter_discovery.configure_utf8_stdio()
    if getattr(args, "chapters_dir", None):
        rep = build_unified_quality_report(chapters_dir=Path(args.chapters_dir), style=args.style)
    else:
        txt = Path(args.input).read_text(encoding="utf-8")
        rep = build_unified_quality_report(text=txt, style=args.style)
    rendered = json.dumps(rep, ensure_ascii=False, indent=2)
    if getattr(args, "out_json", None):
        out_p = Path(args.out_json)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if rep["gate_passed"] else 1
