#!/usr/bin/env python3
"""WRITSEAL Unified Quality Report (`writseal quality-report`).

Consolidates WRITSEAL's multi-layer evaluation into a single structured report schema:
  1. deterministic_errors — Layer 1 `sepia_lint` structural/de-AI findings (per-chapter)
  2. continuity_issues    — Layer 2 `novel_state_core` + `state_schema` canonical findings
  3. style_deviations     — Style Engine + cross-chapter voice drift advisories
  4. ai_risk_advisory     — Layer 1.5 `ai_detector` per-chapter statistical probe (`advisory_only=True`)
  5. review_adjudication  — Optional external arbitration-ledger summary & exemption closure
  6. structure_advisory   — Optional Layer 4 deterministic structural proxy (`advisory_only=True`)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

if __package__:
    from . import ai_detector, chapter_discovery, novel_state_core, review_ledger, sepia_lint, structure_probe, style_profile
    from .config_loader import get_package_version
else:
    import ai_detector  # type: ignore[no-redef]
    import chapter_discovery  # type: ignore[no-redef]
    import novel_state_core  # type: ignore[no-redef]
    import review_ledger  # type: ignore[no-redef]
    import sepia_lint  # type: ignore[no-redef]
    import structure_probe  # type: ignore[no-redef]
    import style_profile  # type: ignore[no-redef]
    from config_loader import get_package_version  # type: ignore[no-redef]


def _scan_chapters_deterministically(
    chapters_data: List[Tuple[str, str]],
    exempted_ids: Optional[Set[str]] = None,
) -> Tuple[Optional[float], str, int, List[Dict[str, Any]], int, int]:
    """Run Layer 1 `sepia_lint.compute_score` per chapter with optional arbitration exemptions."""
    exempt_set = exempted_ids or set()
    all_hits: List[Dict[str, Any]] = []
    scored_totals: List[float] = []
    review_files = 0
    exempted_hits = 0
    non_blocking_hits = 0

    for fname, body in chapters_data:
        res = sepia_lint.compute_score(body)
        meter = res.get("meter") if isinstance(res.get("meter"), dict) else {}
        state = str(meter.get("state", "unscored"))
        raw_hits = res.get("hits", []) if isinstance(res.get("hits"), list) else []

        active_ch_hits = 0
        for h in raw_hits:
            item = dict(h) if isinstance(h, dict) else {"matched": str(h)}
            item.setdefault("file", fname)
            iid = review_ledger.compute_issue_id(str(item.get("category") or item.get("rule_id") or ""), str(item.get("matched", "")))
            item["issue_id"] = iid
            if iid in exempt_set:
                item["arbitrated_exempt"] = True
                exempted_hits += 1
            else:
                active_ch_hits += 1
            all_hits.append(item)

        if state == "review_recommended" and active_ch_hits >= 2:
            review_files += 1
        else:
            non_blocking_hits += active_ch_hits
        if state != "unscored":
            scored_totals.append(float(res.get("total", 0.0) or 0.0))

    avg_score = round(sum(scored_totals) / len(scored_totals), 1) if scored_totals else None
    if review_files > 0:
        overall_verdict = "建议人工复核"
    elif scored_totals:
        overall_verdict = "未见明显套话"
    else:
        overall_verdict = "暂不判分"
    return avg_score, overall_verdict, review_files, all_hits, exempted_hits, non_blocking_hits


def _probe_ai_risk_per_chapter(chapters_data: List[Tuple[str, str]]) -> Dict[str, Any]:
    """Run Layer 1.5 `ai_detector` per chapter to avoid diluting local AI chapters."""
    if len(chapters_data) <= 1:
        text = chapters_data[0][1] if chapters_data else ""
        return ai_detector.detect_ai_prose(text)

    best_probe: Optional[Dict[str, Any]] = None
    flagged: List[Dict[str, Any]] = []
    for fname, body in chapters_data:
        probe = ai_detector.detect_ai_prose(body)
        score = float(probe.get("ai_risk_score") or 0.0)
        verdict = str(probe.get("verdict") or "unscored")
        if verdict not in ("", "clean", "low_risk", "unscored"):
            flagged.append({"file": fname, "ai_risk_score": score, "verdict": verdict})
        if best_probe is None or score > float(best_probe.get("ai_risk_score") or -1.0):
            best_probe = dict(probe)
            best_probe["peak_chapter"] = fname
    out = best_probe or {"ai_risk_score": 0.0, "verdict": "unscored", "verdict_label_zh": "字数不足暂不评估"}
    out["flagged_chapters"] = flagged
    return out


def _is_finding_exempted(finding: Dict[str, Any], exempted_ids: Set[str]) -> bool:
    if not exempted_ids:
        return False
    if finding.get("finding_id") in exempted_ids:
        return True
    ev = finding.get("evidence") or {}
    quote = str(ev.get("quote") or finding.get("message") or "")
    return review_ledger.compute_issue_id(str(finding.get("conflict_type") or ""), quote) in exempted_ids


def _build_gate_metadata(
    *,
    det_review_files: int,
    det_verdict: str,
    non_blocking_lint_hits: int,
    unified_findings: List[Dict[str, Any]],
    style_adv_count: int,
    voice_drift_count: int,
    ai_probe: Dict[str, Any],
    exempted_ids: Set[str],
    exempted_hits: int,
    strict: bool,
) -> Dict[str, Any]:
    active_findings = [f for f in unified_findings if not _is_finding_exempted(f, exempted_ids)]
    l2_exempted = len(unified_findings) - len(active_findings)
    total_exempted = exempted_hits + l2_exempted
    cont_err = sum(1 for f in active_findings if f.get("severity") == "error")
    cont_adv = sum(1 for f in active_findings if f.get("severity") != "error")
    ai_elevated = 1 if str(ai_probe.get("verdict", "")) not in ("", "clean", "low_risk", "unscored") else 0

    blocking_cnt = det_review_files + cont_err
    advisory_cnt = non_blocking_lint_hits + cont_adv + style_adv_count + voice_drift_count + ai_elevated
    review_req = blocking_cnt > 0 or det_verdict == "建议人工复核"
    reasons: List[str] = []
    if det_review_files > 0:
        reasons.append(f"Layer 1 有 {det_review_files} 章达到复核阈值")
    if cont_err > 0:
        reasons.append(f"Layer 2 存在 {cont_err} 条跨章硬冲突")
    if total_exempted > 0:
        reasons.append(f"人工仲裁台账已豁免 {total_exempted} 条命中")
    if det_review_files == 0 and cont_err == 0 and advisory_cnt > 0:
        reasons.append(f"存在 {advisory_cnt} 条非阻断提醒（风格/状态/AI 风险探针）")
    if not reasons:
        reasons.append("所有确定性门禁与状态账本均未发现问题")

    return {
        "gate_passed": blocking_cnt == 0,
        "blocking_issue_count": blocking_cnt,
        "advisory_issue_count": advisory_cnt,
        "review_required": review_req,
        "gate_policy": "strict_blocking" if strict else "remind_only_default",
        "gate_reasons": reasons,
    }


def _load_adjudication_summary(ledger_path: Optional[str]) -> Tuple[Optional[Dict[str, Any]], Set[str]]:
    if not ledger_path:
        return None, set()
    chapter_discovery.ensure_no_symlink_in_path(ledger_path)
    ledger = review_ledger.load_arbitration_ledger(ledger_path)
    decisions = ledger.get("decisions") if isinstance(ledger.get("decisions"), dict) else {}
    exempted_ids = {
        str(iid)
        for iid, rec in decisions.items()
        if isinstance(rec, dict) and str(rec.get("decision", "")) in ("intentional", "dismiss")
    }
    return {
        "ledger_file": Path(ledger_path).name,
        "calibration_stats": review_ledger.compute_calibration_stats(ledger),
        "exempted_issue_ids": sorted(exempted_ids),
    }, exempted_ids


def build_unified_quality_report(
    *,
    text: Optional[str] = None,
    chapters_dir: Optional[Path] = None,
    style: Optional[str] = None,
    adjudication: Optional[Dict[str, Any]] = None,
    strict: bool = False,
    enable_structure_probe: bool = False,
) -> Dict[str, Any]:
    """Run Layer 1, Style Engine, Layer 1.5 (advisory), and Layer 2 into one unified report."""
    if text is None and chapters_dir is None:
        raise ValueError("Provide either `text` or `chapters_dir`")

    chapters_data: List[Tuple[str, str]] = (
        novel_state_core.load_chapters_sequence(chapters_dir)
        if chapters_dir is not None
        else [("draft.txt", str(text or ""))]
    )
    exempted_ids = set(adjudication.get("exempted_issue_ids", [])) if isinstance(adjudication, dict) else set()

    det_score, det_verdict, det_review_files, lint_hits, exempted_hits, non_blocking_lint_hits = _scan_chapters_deterministically(
        chapters_data, exempted_ids=exempted_ids
    )
    active_lint_hits = sum(1 for h in lint_hits if not h.get("arbitrated_exempt"))

    combined_text = "\n\n".join(body for _, body in chapters_data)
    polish_res = sepia_lint.build_polish_plan(combined_text, style=style)
    style_warnings = list(polish_res.get("advisory", [])) if isinstance(polish_res.get("advisory"), list) else []
    voice_vp = style_profile.detect_chapter_voice_drift(chapters_data) if len(chapters_data) >= 2 else {"drift_advisories": []}
    drift_list = list(voice_vp.get("drift_advisories", []))

    state_res = novel_state_core.audit_chapters_unified(chapters_data, strict_ledgers=strict)
    unified_findings = list(state_res.get("unified_findings", []))
    ai_probe = _probe_ai_risk_per_chapter(chapters_data)

    gate_meta = _build_gate_metadata(
        det_review_files=det_review_files,
        det_verdict=det_verdict,
        non_blocking_lint_hits=non_blocking_lint_hits,
        unified_findings=unified_findings,
        style_adv_count=len(style_warnings),
        voice_drift_count=len(drift_list),
        ai_probe=ai_probe,
        exempted_ids=exempted_ids,
        exempted_hits=exempted_hits,
        strict=strict,
    )

    adj_out = dict(adjudication) if isinstance(adjudication, dict) else None
    active_l2 = [f for f in unified_findings if not _is_finding_exempted(f, exempted_ids)]
    l2_exempted = len(unified_findings) - len(active_l2)
    if adj_out is not None:
        adj_out["arbitrated_exempted_count"] = exempted_hits + l2_exempted

    return {
        "schema_version": "writseal.quality_report.v3",
        "version": get_package_version(),
        **gate_meta,
        "chapter_count": len(chapters_data),
        "style": style,
        "deterministic_errors": {
            "score": det_score, "verdict": det_verdict, "review_files": det_review_files,
            "hit_count": active_lint_hits, "exempted_hit_count": exempted_hits, "hits": lint_hits,
        },
        "continuity_issues": {
            "error_count": sum(1 for f in active_l2 if f.get("severity") == "error"),
            "warning_count": sum(1 for f in active_l2 if f.get("severity") != "error"),
            "total_alerts": len(active_l2),
            "detected_types": sorted({str(f.get("conflict_type") or "") for f in active_l2 if f.get("conflict_type")}),
            "unified_finding_count": len(active_l2),
            "unified_findings": active_l2,
        },
        "style_deviations": {
            "style": style, "style_guidance": polish_res.get("style_guidance"),
            "advisory_count": len(style_warnings), "advisories": style_warnings,
            "voice_drift_count": len(drift_list), "voice_drift_advisories": drift_list,
        },
        "ai_risk_advisory": {
            "advisory_only": True, "blocking": False,
            "ai_risk_score": ai_probe.get("ai_risk_score"),
            "verdict": ai_probe.get("verdict"), "verdict_label_zh": ai_probe.get("verdict_label_zh"),
            "peak_chapter": ai_probe.get("peak_chapter"),
            "flagged_chapters": ai_probe.get("flagged_chapters", []),
        },
        "review_adjudication": adj_out,
        **(
            {"structure_advisory": structure_probe.analyze_book_structure(chapters_data, state_audit=state_res)}
            if enable_structure_probe
            else {}
        ),
    }


def add_quality_report_subparser(subparsers: Any) -> None:
    """Register `writseal quality-report` CLI subcommand."""
    p = subparsers.add_parser(
        "quality-report",
        help="Run unified quality report (remind-only by default; use --strict to exit 1 on gate failure).",
    )
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--input", help="Path to a single draft text file.")
    src.add_argument("--chapters-dir", help="Path to multi-chapter directory.")
    p.add_argument("--style", help="Optional author style name from authors_config.json.")
    p.add_argument("--arbitration-ledger", help="Optional arbitration ledger JSON for calibration stats & exemptions.")
    p.add_argument("--json", action="store_true", help="Emit JSON output (always JSON; kept for CLI compatibility).")
    p.add_argument("--out-json", help="Optional output JSON report path.")
    p.add_argument("--structure-probe", action="store_true", help="Include optional Layer 4 deterministic structural proxy advisory (always non-blocking).")
    p.add_argument("--strict", action="store_true", help="Exit with code 1 when gate_passed is false.")
    p.set_defaults(func=cmd_quality_report)


def cmd_quality_report(args: argparse.Namespace) -> int:
    chapter_discovery.configure_utf8_stdio()
    strict_mode = bool(getattr(args, "strict", False))
    try:
        adjudication, _ = _load_adjudication_summary(getattr(args, "arbitration_ledger", None))
        if getattr(args, "chapters_dir", None):
            rep = build_unified_quality_report(
                chapters_dir=Path(args.chapters_dir), style=args.style, adjudication=adjudication, strict=strict_mode,
                enable_structure_probe=bool(getattr(args, "structure_probe", False)),
            )
        else:
            in_path = Path(args.input)
            chapter_discovery.ensure_no_symlink_in_path(str(in_path))
            txt = chapter_discovery.read_chapter_text(str(in_path))
            rep = build_unified_quality_report(
                text=txt, style=args.style, adjudication=adjudication, strict=strict_mode,
                enable_structure_probe=bool(getattr(args, "structure_probe", False)),
            )
        rendered = json.dumps(rep, ensure_ascii=False, indent=2, allow_nan=False)
        if getattr(args, "out_json", None):
            out_p = Path(args.out_json)
            chapter_discovery.ensure_no_symlink_in_path(str(out_p))
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(rendered + "\n", encoding="utf-8")
    except (FileNotFoundError, ValueError, UnicodeDecodeError, OSError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    print(rendered)
    return 1 if (strict_mode and not rep["gate_passed"]) else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="writseal quality-report")
    sub = parser.add_subparsers(dest="cmd", required=True)
    add_quality_report_subparser(sub)
    raise SystemExit(cmd_quality_report(parser.parse_args()))
