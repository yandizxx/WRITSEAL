#!/usr/bin/env python3
"""Unified WRITSEAL pipeline CLI (Core -> Memory -> Optional Semantic Graph & Evaluator).

Zero external dependencies. Single-command quality gate for long-form manuscripts:
  writseal check --dir <chapters_dir> [--style <author|subtraction|structural>] [--config <path>]
                 [--strict] [--strict-zero-hits] [--strict-ledgers] [--json]
                 [--semantic-dry-run] [--semantic-cache <path>] [--top-k <int>]
                 [--state-check] [--author-profile <path>] [--evaluate-dry-run]
  writseal profile --dir <works_dir> [--out <author_profile.json>] [--json]
  writseal arbitrate --ledger <path> (--issue-id <id> --decision <accept|dismiss|intentional> | --stats)
  writseal reliability (--input <runs.json|jsonl> | --manifests <file|dir> --arbitration-ledger <path>) [--pricing <path>] [--json]
  writseal benchmark-v2 --dataset <cases.jsonl> [--check-schema] [--check-v3-gate] [--json]
  writseal brief --dir <chapters_dir> [--style <name> | --blend-preset <id> | --bone <A> --flesh <B> --flavor <C>]
  writseal draft-diff / draft-loop / ledger-sync / style-contract / style-route / style-blend / quality-report / detect / local-ml
"""

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import ai_detector, annotation_pipeline, author_registry_check, blind_eval, brief_compiler, longform_conflict_bench, novel_state_core, draft_loop, ledger_auto, quality_report, style_blend, style_compiler, style_contract, style_fingerprint
    from . import benchmark_v2
    from . import evaluator
    from . import model_reliability
    from . import narrative_state
    from . import review_ledger
    from . import semantic_memory
    from . import sepia_lint
    from . import flat_sketch_classifier, style_profile
    from .chapter_discovery import count_visible_chars, discover_chapters, read_chapter_text
    from .config_loader import ConfigValidationError, get_package_version
else:
    import annotation_pipeline, author_registry_check, blind_eval, longform_conflict_bench, novel_state_core, quality_report  # type: ignore
    import draft_loop  # type: ignore
    import ledger_auto  # type: ignore
    import style_blend  # type: ignore
    import style_compiler  # type: ignore
    import style_contract  # type: ignore
    import style_fingerprint  # type: ignore
    import ai_detector  # type: ignore
    import brief_compiler  # type: ignore
    import benchmark_v2  # type: ignore
    import evaluator  # type: ignore
    import model_reliability  # type: ignore
    import narrative_state  # type: ignore
    import review_ledger  # type: ignore
    import semantic_memory  # type: ignore
    import sepia_lint  # type: ignore
    import flat_sketch_classifier, style_profile  # type: ignore
    from chapter_discovery import count_visible_chars, discover_chapters, read_chapter_text  # type: ignore
    from config_loader import ConfigValidationError, get_package_version  # type: ignore

APP_VERSION: str = f"v{get_package_version()}"
PIPELINE_SCHEMA_VERSION: str = "3.5"


def _scan_chapters(
    chapter_paths: List[str], chapters_dir: str, config: Any = None
) -> Tuple[List[Dict[str, Any]], int, int, int, str, str, List[Tuple[str, str]]]:
    core_files: List[Dict[str, Any]] = []
    chapters_data: List[Tuple[str, str]] = []
    total_hits = 0
    core_review_files = 0
    advisory_triggered = 0
    total_non_ws_chars = 0
    last_text, last_label = "", ""
    for path in chapter_paths:
        try:
            text = read_chapter_text(path)
        except UnicodeDecodeError as exc:
            raise UnicodeDecodeError(exc.encoding, exc.object, exc.start, exc.end, f"{path}: {exc.reason}") from exc
        fname = os.path.basename(path)
        chapters_data.append((fname, text))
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
            "file": fname,
            "hit_count": len(hits),
            "meter": meter,
            "hits": hits,
            "advisory": advisory,
        })
        last_text, last_label = text, fname
    if total_non_ws_chars == 0:
        raise ValueError(f"章节目录所有文件均为空白（0 字）: {chapters_dir}")
    return core_files, total_hits, core_review_files, advisory_triggered, last_text, last_label, chapters_data


def _build_style_profile_block(
    chapters_data: List[Tuple[str, str]], last_text: str, author_profile: Optional[str]
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    baseline_prof = style_profile.load_style_profile(author_profile) if author_profile else None
    draft_style_prof = style_profile.extract_style_profile([t for _, t in chapters_data])
    flagged_chapters: List[Dict[str, Any]] = []
    last_adv: Optional[Dict[str, Any]] = None
    for idx_c, (fname, ctext) in enumerate(chapters_data):
        adv = style_profile.detect_flat_sketch_advisory(ctext, baseline_profile=baseline_prof)
        if idx_c == len(chapters_data) - 1:
            last_adv = adv
        if adv["triggered"]:
            flagged_chapters.append({"file": fname, **adv})
    if last_adv is None:
        last_adv = style_profile.detect_flat_sketch_advisory(last_text, baseline_profile=baseline_prof)
    if flagged_chapters and not last_adv["triggered"]:
        lead = flagged_chapters[0]
        agg_adv = {k: v for k, v in lead.items() if k != "file"}
        agg_adv["message"] = (
            f"多章窗口化白描节奏提示（仅作参考）：共 {len(flagged_chapters)}/{len(chapters_data)} 章触发"
            f"（{', '.join(c['file'] for c in flagged_chapters[:3])}）。"
        )
    else:
        agg_adv = dict(last_adv)
    agg_adv["flagged_chapters"] = [c["file"] for c in flagged_chapters]
    block: Dict[str, Any] = {
        "draft_profile": draft_style_prof,
        "flat_sketch_advisory": agg_adv,
        "chapter_flat_sketch": flagged_chapters,
    }
    intentional_chapters = [
        fname for fname, ctext in chapters_data if style_profile.INTENTIONAL_SHIFT_RE.search(ctext)
    ]
    block["intentional_shift_chapters"] = intentional_chapters
    if baseline_prof is not None:
        all_intentional = bool(chapters_data) and len(intentional_chapters) == len(chapters_data)
        if all_intentional:
            joined_text = "\n".join(t for _, t in chapters_data)
        else:
            intentional_set = set(intentional_chapters)
            joined_text = "\n".join(t for fname, t in chapters_data if fname not in intentional_set)
        bc = style_profile.compare_against_author_baseline(
            joined_text, baseline_prof, intentional_shift=all_intentional
        )
        bc["intentional_shift_chapters"] = intentional_chapters
        block["baseline_comparison"] = bc
    return block, baseline_prof


def _attach_v212_insights(
    payload: Dict[str, Any],
    chapters_data: Sequence[Tuple[str, str]],
    sem_report: Optional[Dict[str, Any]],
    state_report: Optional[Dict[str, Any]],
    baseline_prof: Optional[Dict[str, Any]],
    state_core_res: Optional[Dict[str, Any]] = None,
) -> None:
    """Attach additive advisories (voice_preservation always; semantic_v3 & narrative_state_v2 when opted in)."""
    if not chapters_data:
        return
    voice_vp = style_profile.detect_chapter_voice_drift(chapters_data, baseline_profile=baseline_prof)
    payload["voice_preservation"] = voice_vp
    payload["summary"]["voice_drift_advisory_count"] = len(voice_vp["drift_advisories"])
    fs15 = flat_sketch_classifier.score_chapters_flat_sketch(chapters_data)
    payload["flat_sketch_v15"] = fs15
    payload["summary"]["flat_sketch_v15_flagged_count"] = int(fs15["flagged_count"])
    if sem_report is not None or state_report is not None:
        sem_v3 = (state_core_res or {}).get("_v3_semantic")
        ns_v2 = (state_core_res or {}).get("_v2_narrative_state")
        if sem_v3 is not None:
            payload["semantic_v3"] = sem_v3
            payload["summary"]["semantic_v3_conflict_count"] = len(sem_v3["semantic_conflicts"])
        if ns_v2 is not None:
            payload["narrative_state_v2"] = ns_v2
            payload["summary"]["narrative_v2_advisory_count"] = len(ns_v2["advisories"])


def _build_evaluator_dry_run_block(
    core_files: List[Dict[str, Any]],
    mem_report: Dict[str, Any],
    last_label: str,
    last_text: str,
    semantic_context_text: str,
    state_advisories_text: str,
    style_guidance: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    preflight: Dict[str, Any] = {
        "core_hit_count": core_files[-1]["hit_count"] if core_files else 0,
        "advisory": core_files[-1]["advisory"] if core_files else {},
        "memory_issues": sorted(mem_report.get("issues", []), key=lambda x: 0 if x.get("severity") == "error" else 1),
    }
    if semantic_context_text:
        preflight["semantic_context"] = semantic_context_text
    if state_advisories_text:
        preflight["narrative_state_advisories"] = state_advisories_text
    return {
        "mode": "dry_run",
        "target_file": last_label,
        "review_prompt": evaluator.build_review_prompt(last_text, preflight, style_guidance=style_guidance) if last_text else "",
    }


def run_pipeline_check(
    chapters_dir: str,
    style: Optional[str] = None,
    config_override: Optional[str] = None,
    evaluate_dry_run: bool = False,
    strict_ledgers: bool = False,
    strict_zero_hits: bool = False,
    semantic_dry_run: bool = False,
    semantic_cache: Optional[str] = None,
    top_k: int = semantic_memory.DEFAULT_TOP_K,
    state_check: bool = False,
    author_profile: Optional[str] = None,
    unreliable_chapters: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """Run Core + Memory (+ optional Semantic Graph & offline Evaluator bundle) over a chapters directory."""
    if top_k < 1:
        raise ValueError(f"--top-k 必须为正整数（>= 1），实际为: {top_k}")
    chapter_paths = discover_chapters(chapters_dir, require_non_empty=True)
    cfg = sepia_lint.load_runtime_config(config_override)
    style_guidance = sepia_lint.resolve_style_guidance(style, config=cfg)
    (
        core_files, total_hits, core_review_files, advisory_triggered,
        last_text, last_label, chapters_data,
    ) = _scan_chapters(chapter_paths, chapters_dir, config=cfg)
    need_v1 = bool(semantic_dry_run or state_check)
    state_core_res = novel_state_core.audit_chapters_unified(
        chapters_data,
        strict_ledgers=strict_ledgers,
        include_v1_state=need_v1,
        enable_deep_state=need_v1,
        chapters_dir=chapters_dir,
        semantic_cache=(semantic_cache if semantic_dry_run else None),
        top_k=top_k,
        query_text=last_text[:400],
        unreliable_chapters=unreliable_chapters,
    )
    mem_report = state_core_res["novel_memory"]
    if need_v1:
        sem_report = state_core_res.get("_v1_semantic_graph")
        state_report = state_core_res.get("_v1_narrative_state")
        semantic_context_text = (
            semantic_memory.format_semantic_context(sem_report["context_window"])
            if (semantic_dry_run and sem_report is not None)
            else ""
        )
        state_advisories_text = (
            narrative_state.format_narrative_state_advisories(state_report, max_items=5)
            if state_report is not None
            else ""
        )
    else:
        sem_report, semantic_context_text, state_report, state_advisories_text = None, "", None, "" 
    style_prof_block, baseline_prof = _build_style_profile_block(chapters_data, last_text, author_profile)

    core_failed = (total_hits > 0) if strict_zero_hits else (core_review_files > 0)
    summary: Dict[str, Any] = {
        "chapter_count": len(chapter_paths),
        "core_total_hits": total_hits,
        "core_review_files": core_review_files,
        "core_brand_advisories": advisory_triggered,
        "memory_error_count": int(mem_report["error_count"]),
        "memory_warning_count": int(mem_report["warning_count"]),
        "unified_finding_count": int(state_core_res.get("unified_finding_count", 0)),
        "strict_mode": "zero_hits" if strict_zero_hits else "density",
        "strict_failed": bool(core_failed or int(mem_report["error_count"]) > 0),
    }
    if sem_report is not None and semantic_dry_run:
        sg = sem_report["semantic_graph"]
        summary["semantic_node_count"] = int(sg["node_count"])
        summary["semantic_edge_count"] = int(sg["edge_count"])
        summary["semantic_cache_hit_rate"] = float(sem_report["cache_stats"]["hit_rate"])
    if state_report is not None:
        summary["narrative_advisory_count"] = int(state_report["advisory_count"])

    payload: Dict[str, Any] = {
        "version": APP_VERSION,
        "schema_version": PIPELINE_SCHEMA_VERSION,
        "source_dir": os.path.basename(os.path.abspath(chapters_dir)),
        "summary": summary,
        "core": {
            "file_count": len(core_files),
            "total_hits": total_hits,
            "review_files": [f["file"] for f in core_files if (f.get("meter") or {}).get("state") == "review_recommended"],
            "failed_files": [f["file"] for f in core_files if f["hit_count"] > 0],
            "files": core_files,
        },
        "memory": mem_report,
        "continuity": {
            "unified_finding_count": int(state_core_res.get("unified_finding_count", 0)),
            "unified_findings": list(state_core_res.get("unified_findings", [])),
            "detected_types": list(state_core_res.get("detected_types", [])),
        },
        "style_profile": style_prof_block,
    }
    if style_guidance is not None:
        payload["style_guidance"] = style_guidance
    if sem_report is not None and semantic_dry_run:
        payload["semantic"] = {
            "mode": "dry_run",
            "schema_version": sem_report["schema_version"],
            "cache_stats": sem_report["cache_stats"],
            "semantic_graph": sem_report["semantic_graph"],
            "context_window": sem_report["context_window"],
            "formatted_context": semantic_context_text,
        }
    if state_report is not None:
        payload["narrative_state"] = state_report
    _attach_v212_insights(payload, chapters_data, sem_report, state_report, baseline_prof, state_core_res=state_core_res)
    if evaluate_dry_run:
        payload["evaluator"] = _build_evaluator_dry_run_block(
            core_files, mem_report, last_label, last_text, semantic_context_text, state_advisories_text, style_guidance
        )
    return payload


def _print_style_profile_text(sp: Dict[str, Any]) -> None:
    dp = sp.get("draft_profile") or {}
    fsa = sp.get("flat_sketch_advisory") or {}
    print(
        f"文风基线画像: 句长CV={dp.get('sentence_length_cv')} | 对白比={dp.get('dialogue_ratio')} | "
        f"感官密度={dp.get('sensory_density')} | 白描提示={'触发' if fsa.get('triggered') else '正常'}"
    )
    if fsa.get("triggered") and fsa.get("message"):
        print(f"  [STYLE] {fsa['message']}")
    bc = sp.get("baseline_comparison")
    if bc:
        drifted = ", ".join(bc.get("drifted_metrics") or []) or "无"
        ex_tag = " [刻意变奏豁免]" if bc.get("intentional_shift_exempted") else ""
        print(
            f"  [BASELINE] 漂移评分={bc.get('style_drift_score')} | "
            f"漂移状态={'偏离基线' if bc.get('style_drift_flagged') else '贴合基线'}{ex_tag} | 偏离项: {drifted}"
        )
        dha = bc.get("dialogue_homogeneity_advisory") or {}
        if dha.get("triggered") and dha.get("message"):
            print(f"  [DIALOGUE] {dha['message']}")


def _print_v212_insights_text(report: Dict[str, Any]) -> None:
    sv3 = report.get("semantic_v3")
    if sv3:
        print(
            f"语义引擎 3.0 (advisory): 冲突 {len(sv3.get('semantic_conflicts') or [])} 条 | "
            f"隐喻保护 {sv3.get('figurative_expressions_protected', 0)} 处 | "
            f"别名映射 {len((sv3.get('coreference') or {}).get('alias_map') or {})} 个"
        )
        for c in (sv3.get("semantic_conflicts") or [])[:3]:
            print(f"  [SEM3] {c.get('type')} ({c.get('entity')}): {c.get('message')}")
    ns2 = report.get("narrative_state_v2")
    if ns2:
        fs = ns2.get("foreshadowing") or {}
        print(
            f"叙事状态 2.0 (advisory): 扩展提示 {len(ns2.get('advisories') or [])} 条 | "
            f"章节快照 {len(ns2.get('chapter_snapshots') or [])} 章 | "
            f"待回收伏笔 {len(fs.get('dangling_advisories') or [])} 条"
        )
        for a in (ns2.get("advisories") or [])[:3]:
            print(f"  [NS2] {a.get('type')}: {a.get('message')}")
    vp = report.get("voice_preservation")
    if vp:
        advs = vp.get("drift_advisories") or []
        print(f"作者文风保护 (advisory): 跨章漂移提示 {len(advs)} 条 | 基线校准={'已启用' if vp.get('baseline_applied') else '未启用'}")
        for a in advs[:3]:
            print(f"  [VOICE] {a.get('type')}: {a.get('message')}")
    fs15 = report.get("flat_sketch_v15")
    if fs15:
        print(
            f"Layer 1.5 统计白描 (advisory): 提示 {fs15.get('flagged_count', 0)}/{fs15.get('chapter_count', 0)} 章 | "
            f"最高倾向={fs15.get('max_probability')}"
        )
        for ch in (fs15.get("chapters") or []):
            if ch.get("triggered"):
                print(f"  [L1.5] {ch.get('file')}: {ch.get('top_drivers_zh')}")


def _print_text_report(report: Dict[str, Any]) -> None:
    s = report["summary"]
    print(f"=== WRITSEAL // UNIFIED PIPELINE ({APP_VERSION}, schema {PIPELINE_SCHEMA_VERSION}) ===")
    print(
        f"目录: {report['source_dir']} | 章节: {s['chapter_count']} | "
        f"核心套话: {s['core_total_hits']}（复核章 {s['core_review_files']}） | "
        f"品牌提醒: {s['core_brand_advisories']} | "
        f"台账错误: {s['memory_error_count']} | 台账警告: {s['memory_warning_count']}"
    )
    if report.get("semantic"):
        sem = report["semantic"]
        cs = sem["cache_stats"]
        sg = sem["semantic_graph"]
        print(
            f"语义图谱 (dry-run): 节点 {sg['node_count']} | 关系边 {sg['edge_count']} | "
            f"缓存命中 {cs['hits']}/{cs['hits'] + cs['misses']} ({cs['hit_rate']:.0%})"
        )
        if sem.get("formatted_context"):
            for ln in sem["formatted_context"].splitlines():
                print(f"  [SEM] {ln}")
    if report.get("narrative_state"):
        ns = report["narrative_state"]
        ex_cnt = int(ns.get("exempted_advisory_count", 0))
        ex_part = f"（不可靠叙述者豁免 {ex_cnt} 条）" if ex_cnt else ""
        print(f"叙事状态机 (advisory): 潜在矛盾提示 {ns['advisory_count']} 条{ex_part} | 因果事件 {len(ns['event_timeline'])} 条")
        active_advs = [a for a in ns.get("advisories", []) if not (a.get("exempted") or a.get("exempted_reason"))]
        for idx, adv in enumerate(active_advs[:5], 1):
            print(f"  [STATE-{idx}] [{adv['confidence'].upper()}] {adv['type']} ({adv['entity']}): {adv['detail']}")
    if report.get("style_guidance"):
        sg = report["style_guidance"]
        print(f"文风轨道: {sg['requested']} -> {sg['label']} | {sg['focus']}")
    if report.get("style_profile"):
        _print_style_profile_text(report["style_profile"])
    _print_v212_insights_text(report)
    for f in report["core"].get("files", []):
        for h in f.get("hits", []):
            print(f"  [CORE] {f['file']}:L{h['line']} [{h['label']}] 「{h['matched']}」 -> {h['suggestion']}")
    for idx, issue in enumerate(report["memory"].get("issues", []), 1):
        print(f"  [MEM-{idx}] [{issue['severity'].upper()}] {issue['type']}: {issue['detail']}")
    if report.get("evaluator") and report["evaluator"].get("review_prompt"):
        print(f"\n--- 零上下文离线审校包 ({report['evaluator']['target_file']}) ---\n")
        print(report["evaluator"]["review_prompt"])


def _parse_chapter_list(raw: Optional[str]) -> Optional[List[int]]:
    if not raw or not str(raw).strip():
        return None
    out: List[int] = []
    for tok in str(raw).split(","):
        tok = tok.strip()
        if not tok:
            continue
        val = int(tok)
        if val < 1:
            raise ValueError(f"--unreliable-chapters 章节号必须 >= 1: {tok!r}")
        out.append(val)
    return out or None


def cmd_check(args: argparse.Namespace) -> int:
    try:
        unreliable = _parse_chapter_list(getattr(args, "unreliable_chapters", None))
        report = run_pipeline_check(
            chapters_dir=args.dir,
            style=getattr(args, "style", None),
            config_override=getattr(args, "config", None),
            evaluate_dry_run=bool(getattr(args, "evaluate_dry_run", False)),
            strict_ledgers=bool(getattr(args, "strict_ledgers", False)),
            strict_zero_hits=bool(getattr(args, "strict_zero_hits", False)),
            semantic_dry_run=bool(getattr(args, "semantic_dry_run", False)),
            semantic_cache=getattr(args, "semantic_cache", None),
            top_k=int(getattr(args, "top_k", semantic_memory.DEFAULT_TOP_K)),
            state_check=bool(getattr(args, "state_check", False)),
            author_profile=getattr(args, "author_profile", None),
            unreliable_chapters=unreliable,
        )
    except (FileNotFoundError, ValueError, ConfigValidationError, OSError, UnicodeDecodeError) as exc:
        print(f"流水线错误：{exc}", file=sys.stderr)
        return 2

    strict = bool(getattr(args, "strict", False))
    exit_code = 1 if (strict and report["summary"]["strict_failed"]) else 0
    if getattr(args, "json", False):
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        return exit_code
    _print_text_report(report)
    return exit_code




def cmd_profile(args: argparse.Namespace) -> int:
    try:
        prof = style_profile.build_profile_from_dir(args.dir)
        if getattr(args, "out", None):
            style_profile.save_style_profile(prof, args.out)
    except (FileNotFoundError, ValueError, OSError, UnicodeDecodeError) as exc:
        print(f"文风基线构建错误：{exc}", file=sys.stderr)
        return 2
    if getattr(args, "json", False) or not getattr(args, "out", None):
        print(json.dumps(prof, ensure_ascii=False, indent=2))
    else:
        print(
            f"已写入作者文风基线: {args.out} | 样本={prof['sample_count']} | 字数={prof['total_chars']} | "
            f"句长CV={prof['sentence_length_cv']} | 对白比={prof['dialogue_ratio']} | 感官密度={prof['sensory_density']}"
        )
    return 0


def cmd_arbitrate(args: argparse.Namespace) -> int:
    try:
        if getattr(args, "stats", False):
            ledger = review_ledger.load_arbitration_ledger(args.ledger)
            stats = review_ledger.compute_calibration_stats(ledger)
            print(json.dumps(stats, ensure_ascii=False, indent=2))
            return 0
        if not getattr(args, "issue_id", None) or not getattr(args, "decision", None):
            raise ValueError("记录仲裁决定时必须同时提供 --issue-id 与 --decision（或使用 --stats 查看校准统计）。")
        ledger = review_ledger.record_arbitration(
            ledger_path=args.ledger,
            issue_id=args.issue_id,
            decision=args.decision,
            category=getattr(args, "category", "") or "",
            quote=getattr(args, "quote", "") or "",
            reason=getattr(args, "reason", "") or "",
        )
        stats = review_ledger.compute_calibration_stats(ledger)
        if getattr(args, "json", False):
            print(json.dumps({"recorded": args.issue_id.strip().lower(), "stats": stats}, ensure_ascii=False, indent=2))
        else:
            print(f"已记录人工仲裁: {args.issue_id.strip().lower()} -> {args.decision} | 累计={stats['total_arbitrated']} | 估算精确率={stats['precision_estimate']}")
        return 0
    except (FileNotFoundError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"仲裁台账错误：{exc}", file=sys.stderr)
        return 2


def cmd_reliability(args: argparse.Namespace) -> int:
    return model_reliability.run_reliability_cli(
        input_path=getattr(args, "input", None),
        manifests_path=getattr(args, "manifests", None),
        arbitration_ledger_path=getattr(args, "arbitration_ledger", None),
        pricing_path=getattr(args, "pricing", None),
        as_json=bool(getattr(args, "json", False)),
    )


def cmd_benchmark_v2(args: argparse.Namespace) -> int:
    return benchmark_v2.run_benchmark_v2_cli(
        dataset_path=args.dataset,
        check_schema=bool(getattr(args, "check_schema", False)),
        check_v3_gate=bool(getattr(args, "check_v3_gate", False)),
        as_json=bool(getattr(args, "json", False)),
    )


def cmd_mcp(args: argparse.Namespace) -> int:
    if __package__:
        from . import mcp_server
    else:
        import mcp_server  # type: ignore
    if getattr(args, "info", False):
        print(json.dumps(mcp_server.get_mcp_client_config(), ensure_ascii=False, indent=2))
        return 0
    return mcp_server.serve_stdio()


def cmd_local_ml(args: argparse.Namespace) -> int:
    if __package__:
        from . import local_ml_perplexity
    else:
        import local_ml_perplexity  # type: ignore
    return local_ml_perplexity.run_local_ml_cli(
        file_path=getattr(args, "file", None),
        text=getattr(args, "text", None),
        logprobs_json=getattr(args, "logprobs_json", None),
        base_url=getattr(args, "url", local_ml_perplexity.DEFAULT_OLLAMA_URL),
        model=getattr(args, "model", local_ml_perplexity.DEFAULT_MODEL),
        backend=getattr(args, "backend", "auto"),
        as_json=bool(getattr(args, "json", False)),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="writseal",
        description=f"WRITSEAL unified deterministic fiction quality pipeline ({APP_VERSION}).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {APP_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_chk = sub.add_parser("check", help="Run Core + Memory (+ optional Semantic Graph & Evaluator dry-run) over a chapters directory.")
    p_chk.add_argument("--dir", required=True, help="Directory containing .txt/.md chapter files.")
    p_chk.add_argument("--style", help="Optional style track or author name (subtraction|structural|<author>).")
    p_chk.add_argument("--config", help="Optional path to custom lint_config.json override.")
    p_chk.add_argument("--semantic-dry-run", action="store_true", help="Build offline minimal semantic graph & Top-K active subgraph (schema 3.5).")
    p_chk.add_argument("--semantic-cache", default=None, help="Optional SHA-256 incremental cache JSON path for --semantic-dry-run.")
    p_chk.add_argument("--top-k", type=int, default=semantic_memory.DEFAULT_TOP_K, help="Max active entities for --semantic-dry-run (default: 8).")
    p_chk.add_argument("--state-check", action="store_true", help="Run evidence-backed cross-chapter Narrative State Engine (schema 3.5; implied by --semantic-dry-run).")
    p_chk.add_argument("--unreliable-chapters", default=None, help="Comma-separated 1-based chapter numbers marked as unreliable narrator for non-destructive advisory exemption (e.g. 2,4).")
    p_chk.add_argument("--author-profile", default=None, help="Optional path to author style profile JSON (from `writseal profile`) for non-blocking drift & flat-sketch calibration.")
    p_chk.add_argument("--evaluate-dry-run", action="store_true", help="Attach offline zero-context Evaluator prompt for the latest chapter.")
    p_chk.add_argument("--strict-ledgers", action="store_true", help="Promote heuristic memory ledger warnings to blocking errors.")
    p_chk.add_argument("--strict-zero-hits", action="store_true", help="Under --strict, fail on any Core hit (>0) instead of three-state density gate.")
    p_chk.add_argument("--strict", action="store_true", help="Exit 1 when any chapter hits review_recommended density (or any hit with --strict-zero-hits) or memory.error_count > 0.")
    p_chk.add_argument("--json", action="store_true", help="Emit unified schema 3.5 JSON output.")
    p_chk.set_defaults(func=cmd_check)

    p_prof = sub.add_parser("profile", help="Extract a 6-dimensional Author Style Profile JSON from reference chapters.")
    p_prof.add_argument("--dir", required=True, help="Directory containing author reference .txt/.md chapters.")
    p_prof.add_argument("--out", default=None, help="Optional output path to save author_profile.json.")
    p_prof.add_argument("--json", action="store_true", help="Emit profile JSON to stdout.")
    p_prof.set_defaults(func=cmd_profile)

    p_arb = sub.add_parser("arbitrate", help="Record human arbitration decisions (accept|dismiss|intentional) or view ledger calibration stats.")
    p_arb.add_argument("--ledger", required=True, help="Path to human arbitration ledger JSON.")
    p_arb.add_argument("--issue-id", default=None, help="12-hex-char issue_id from review manifest.")
    p_arb.add_argument("--decision", choices=["accept", "dismiss", "intentional"], default=None, help="Human arbitration decision.")
    p_arb.add_argument("--category", default="", help="Optional issue category label.")
    p_arb.add_argument("--quote", default="", help="Optional verbatim issue quote.")
    p_arb.add_argument("--reason", default="", help="Optional rationale for the decision.")
    p_arb.add_argument("--stats", action="store_true", help="Print ledger calibration statistics JSON.")
    p_arb.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_arb.set_defaults(func=cmd_arbitrate)

    p_rel = sub.add_parser("reliability", help="Offline Multi-Model Reliability analyzer (error correlation, N_eff independence, cost-accuracy Pareto frontier).")
    grp_rel = p_rel.add_mutually_exclusive_group(required=True)
    grp_rel.add_argument("--input", default=None, help="Path to JSON/JSONL multi-model evaluation records.")
    grp_rel.add_argument("--manifests", default=None, help="Path to a saved review manifest JSON file or directory of manifests.")
    p_rel.add_argument("--arbitration-ledger", default=None, help="Path to human arbitration ledger JSON (required with --manifests).")
    p_rel.add_argument("--pricing", default=None, help="Optional JSON pricing table {model_id: {input_per_1m, output_per_1m}}.")
    p_rel.add_argument("--json", action="store_true", help="Emit JSON reliability report.")
    p_rel.set_defaults(func=cmd_reliability)

    p_b2 = sub.add_parser("benchmark-v2", help="Semantic Benchmark 2.0 schema validator, anti-contamination checker & cross-genre evaluator.")
    p_b2.add_argument("--dataset", required=True, help="Path to Semantic Benchmark 2.0 JSONL or JSON dataset.")
    p_b2.add_argument("--check-schema", action="store_true", help="Exit 1 if schema/contamination validation fails.")
    p_b2.add_argument("--check-v3-gate", action="store_true", help="Strict v3.0.0 gate (>=200 human-verified cases, kappa>=0.80, holdout F1>=0.80).")
    p_b2.add_argument("--json", action="store_true", help="Emit JSON report.")
    p_b2.set_defaults(func=cmd_benchmark_v2)

    p_mcp = sub.add_parser("mcp", help="Run local zero-dependency MCP (Model Context Protocol) JSON-RPC 2.0 stdio server.")
    p_mcp.add_argument("--info", action="store_true", help="Print copy-pasteable mcpServers JSON config for Claude Code / Cursor.")
    p_mcp.set_defaults(func=cmd_mcp)

    p_lml = sub.add_parser("local-ml", help="Optional local-only Ollama/llama.cpp perplexity & burstiness analyzer (loopback firewall).")
    grp_lml = p_lml.add_mutually_exclusive_group(required=True)
    grp_lml.add_argument("--file", default=None, help="Path to a local chapter .txt/.md file.")
    grp_lml.add_argument("--text", default=None, help="Inline text to analyze.")
    grp_lml.add_argument("--logprobs-json", default=None, help="Saved token-logprobs JSON for offline deterministic replay.")
    p_lml.add_argument("--url", default="http://127.0.0.1:11434", help="Loopback-only Ollama/llama.cpp base URL.")
    p_lml.add_argument("--model", default="qwen2.5:7b", help="Local Ollama/llama.cpp model name.")
    p_lml.add_argument("--backend", choices=["auto", "openai_compat", "ollama"], default="auto")
    p_lml.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_lml.set_defaults(func=cmd_local_ml)

    annotation_pipeline.add_annotate_subparser(sub)
    brief_compiler.add_brief_subparser(sub)
    ai_detector.add_detect_subparser(sub)
    author_registry_check.add_author_check_subparser(sub)
    blind_eval.add_blind_eval_subparsers(sub)
    longform_conflict_bench.add_longform_bench_subparser(sub)
    quality_report.add_quality_report_subparser(sub)
    draft_loop.add_draft_loop_subparsers(sub)
    ledger_auto.add_ledger_sync_subparser(sub)
    style_fingerprint.add_fingerprint_subparsers(sub)
    style_contract.add_contract_subparsers(sub)
    style_blend.add_blend_subparsers(sub)
    style_compiler.add_compile_subparser(sub)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    if __package__:
        from .chapter_discovery import configure_utf8_stdio as _cfg_utf8
    else:
        from chapter_discovery import configure_utf8_stdio as _cfg_utf8
    _cfg_utf8()
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
