#!/usr/bin/env python3
"""CLI command handlers and argument parser for WRITSEAL sepia_lint."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Dict, List, Optional

if __package__:
    from .config_loader import ConfigValidationError, LintConfig
else:
    from config_loader import ConfigValidationError, LintConfig  # type: ignore


def _lint():
    if __package__:
        from . import sepia_lint
        return sepia_lint
    import sepia_lint  # type: ignore
    return sepia_lint


def _emit_json(payload: Dict[str, object]) -> int:
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _score_meter():
    if __package__:
        from . import score_meter
        return score_meter
    import score_meter  # type: ignore
    return score_meter


def _style_tools():
    if __package__:
        from . import style_tools
        return style_tools
    import style_tools  # type: ignore
    return style_tools


def _evaluator():
    if __package__:
        from . import evaluator as ev
        return ev
    import evaluator as ev  # type: ignore
    return ev


def cmd_scan(args: argparse.Namespace) -> int:
    cfg = getattr(args, "_runtime_config", None) or _lint().get_active_config()
    try:
        style_guidance = _lint().resolve_style_guidance(getattr(args, "style", None), config=cfg)
    except ValueError as exc:
        print(f"参数错误：{exc}", file=sys.stderr)
        return 2
    items = _lint()._resolve_input_items(args)
    strict = bool(getattr(args, "strict", False))
    results, total_hits, any_hit = [], 0, False
    for text, source_label in items:
        hits = _lint().scan_text(text, config=cfg)
        advisory = {"brand_density": _lint().scan_lifestyle_brand_advisory(text, config=cfg)}
        total_hits += len(hits)
        any_hit = any_hit or bool(hits)
        if args.json:
            by_cat = {k: 0 for k in cfg.category_labels}
            for h in hits:
                by_cat[str(h["category"])] += 1
            ds, ov = _score_meter().summarize_hit_sentences(hits)
            results.append({"schema_version": _score_meter().SCHEMA_VERSION, "file": source_label, "hit_count": len(hits), "distinct_sentences": ds, "rule_overlap": ov, "category_counts": by_cat, "hits": hits, "advisory": advisory})
            continue
        print(f"=== SEPIA LINT // SCAN ({source_label}) ===")
        print(f"命中总数: {len(hits)}")
        if not hits:
            print("未检出规则库内 AI 废话特征。")
        else:
            for idx, h in enumerate(hits, 1):
                print(
                    f"[{idx}] 类别: {h['category_cn']}({h['category']}) | 规则: {h['label']} "
                    f"| 命中: 「{h['matched']}」 | 位置: 第{h['line']}行第{h['col']}列 (偏移 {h['start']})"
                )
                print(f"    所在句: {h['sentence']}")
                print(f"    建议改法: {h['suggestion']}")
        if advisory["brand_density"]["triggered"]:
            print(f"[提示·不拦截] 消费品牌密度: {advisory['brand_density']['message']}")
    if args.json:
        failed_scan = [r["file"] for r in results if r["hit_count"] > 0]
        payload = {"schema_version": _score_meter().SCHEMA_VERSION, "file_count": len(results), "total_hits": total_hits, "failed_files": failed_scan, "files": results}
        if style_guidance is not None:
            payload["style_guidance"] = style_guidance
        _emit_json(payload)
    else:
        if style_guidance is not None:
            print(f"=== 文风轨道引导 ({style_guidance['requested']} -> {style_guidance['label']}) ===")
            print(f"  重点: {style_guidance['focus']}")
        if len(items) > 1:
            print(f"=== 批量扫描汇总: 共 {len(items)} 个文件，命中总数 {total_hits} ===")
    return 1 if (strict and any_hit) else 0


def cmd_stats(args: argparse.Namespace) -> int:
    cfg = getattr(args, "_runtime_config", None) or _lint().get_active_config()
    text, source_label = _lint()._resolve_input_text(args)
    st = _lint().compute_stats(text, config=cfg)
    if args.json:
        return _emit_json({"file": source_label, **st})

    print(f"=== SEPIA LINT // STATS ({source_label}) ===")
    print(f"总字数: {st['total_chars']}")
    print(f"句数: {st['sentence_count']}")
    print(f"句长分布: 均值: {st['mean_len']:.2f} 字 | 方差: {st['variance']:.2f} | 最长句: {st['max_len']} 字")
    print(f"对话占比: {st['dialogue_ratio']:.1f}% ({st['dialogue_chars']} 字)")
    words_str = "、".join(st["emotion_words"]) if st["emotion_words"] else "无"
    print(f"抽象情绪词密度: {st['emotion_density_per_1k']:.2f} 次/千字 (命中 {st['emotion_count']} 次: {words_str})")
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    cfg = getattr(args, "_runtime_config", None) or _lint().get_active_config()
    items = _lint()._resolve_input_items(args)
    strict = bool(getattr(args, "strict", False))
    max_hits = int(getattr(args, "max_hits", 10))
    sm = _score_meter()
    results, failed_files = [], []
    for text, source_label in items:
        sc = _lint().compute_score(text, config=cfg)
        m = sc["meter"]
        if m["state"] == sm.STATE_REVIEW:
            failed_files.append(source_label)
        if args.json:
            results.append({"schema_version": sm.SCHEMA_VERSION, "file": source_label, **sc})
            continue
        for line in sm.render_score_report(source_label, sc, sc.get("hits", []), max_hits=max_hits, heuristic_note=_lint().HEURISTIC_NOTE):
            print(line)
    if args.json:
        _emit_json({
            "schema_version": sm.SCHEMA_VERSION,
            "file_count": len(results),
            "review_recommended_count": len(failed_files),
            "failed_files": failed_files,
            "files": results,
        })
    elif len(items) > 1:
        print(f"=== 批量评估汇总: 共 {len(items)} 个文件，建议人工复核 {len(failed_files)} 个 ===")
    return 1 if (strict and len(failed_files) > 0) else 0

def cmd_compare(args: argparse.Namespace) -> int:
    cfg = getattr(args, "_runtime_config", None) or _lint().get_active_config()
    before_text = _lint().read_text(args.before)
    after_text = _lint().read_text(args.after)
    b = _lint().compute_score(before_text, config=cfg)
    a = _lint().compute_score(after_text, config=cfg)
    bs, as_ = b["stats"], a["stats"]
    bd, ad = b["dimensions"], a["dimensions"]

    delta = {
        "total_hits": a["total_hits"] - b["total_hits"],
        "cliche_hits": a["category_counts"]["cliche"] - b["category_counts"]["cliche"],
        "mean_len": round(as_["mean_len"] - bs["mean_len"], 2),
        "variance": round(as_["variance"] - bs["variance"], 2),
        "emotion_density_per_1k": round(as_["emotion_density_per_1k"] - bs["emotion_density_per_1k"], 2),
        "score": round(a["total"] - b["total"], 1),
        "character": round(ad["character"]["score"] - bd["character"]["score"], 1),
        "plot": round(ad["plot"]["score"] - bd["plot"]["score"], 1),
        "narrative": round(ad["narrative"]["score"] - bd["narrative"]["score"], 1),
    }

    if args.json:
        return _emit_json({"before_file": args.before, "after_file": args.after, "before": b, "after": a, "delta": delta})

    rows = [
        ("套话命中 (次)", f"{b['category_counts']['cliche']}", f"{a['category_counts']['cliche']}", f"{delta['cliche_hits']:+d}"),
        ("平均句长 (字)", f"{bs['mean_len']:.2f}", f"{as_['mean_len']:.2f}", f"{delta['mean_len']:+.2f}"),
        ("情绪词密度 (/千字)", f"{bs['emotion_density_per_1k']:.2f}", f"{as_['emotion_density_per_1k']:.2f}", f"{delta['emotion_density_per_1k']:+.2f}"),
        ("AI 味综合分 (语言)", f"{b['total']:.1f}", f"{a['total']:.1f}", f"{delta['score']:+.1f}"),
        ("人物维 (/100)", f"{bd['character']['score']:.1f}", f"{ad['character']['score']:.1f}", f"{delta['character']:+.1f}"),
        ("情节维 (/100)", f"{bd['plot']['score']:.1f}", f"{ad['plot']['score']:.1f}", f"{delta['plot']:+.1f}"),
        ("叙事维 (/100)", f"{bd['narrative']['score']:.1f}", f"{ad['narrative']['score']:.1f}", f"{delta['narrative']:+.1f}"),
    ]

    print("=== SEPIA LINT // AI 套话定位对比 ===")
    print(f"改前: {args.before}  ->  改后: {args.after}")
    print("| 指标 | 改前 | 改后 | 变化 |")
    print("| --- | ---: | ---: | ---: |")
    for name, bv, av, dv in rows:
        print(f"| {name} | {bv} | {av} | {dv} |")
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    return _evaluator().cmd_evaluate(args)

def route_text(text: str, config: Optional[LintConfig] = None) -> Dict[str, object]:
    return _style_tools().route_text(text, config=config)


def cmd_route(args: argparse.Namespace) -> int:
    return _style_tools().cmd_route(args)


def cmd_outline(args: argparse.Namespace) -> int:
    return _style_tools().cmd_outline(args)


def build_polish_plan(text: str, source_label: str = "<inline-text>", style: Optional[str] = None, config: Optional[LintConfig] = None) -> Dict[str, object]:
    return _style_tools().build_polish_plan(text, source_label=source_label, style=style, config=config)


def cmd_polish(args: argparse.Namespace) -> int:
    return _style_tools().cmd_polish(args)


def compare_near_kin_style(text: str, pair: str = "camus_vs_chekhov", config: Optional[LintConfig] = None) -> Dict[str, object]:
    return _style_tools().compare_near_kin_style(text, pair=pair, config=config)


def cmd_style_check(args: argparse.Namespace) -> int:
    return _style_tools().cmd_style_check(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sepia-lint",
        description=f"中文小说套话定位器（零依赖规则扫描 + 作家技法包辅助，默认只提醒不拦截，{_lint().APP_VERSION}）.",
        epilog="退出码约定：0 = 正常完成（默认提醒模式即使有命中也返回 0）；1 = 显式加 --strict 且有命中或超阈值（CI 阻断）；2 = 参数错误、文件不存在或配置校验失败。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {_lint().APP_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, fn, help_txt in (
        ("scan", cmd_scan, "Scan manuscript for cliche & structural patterns (remind-only by default; use --strict to exit 1 on hits)."),
        ("stats", cmd_stats, "Compute prose rhythm & emotion statistics."),
        ("score", cmd_score, "Compute reference score (remind-only by default; use --strict to exit 1 above threshold)."),
    ):
        p = sub.add_parser(name, help=help_txt)
        grp_in = p.add_mutually_exclusive_group(required=True)
        if name in ("scan", "score"):
            grp_in.add_argument("--file", action="extend", nargs="+", help="Path(s), directory, or glob pattern to UTF-8/GBK text file(s) (repeatable).")
        else:
            grp_in.add_argument("--file", help="Path to UTF-8 text file.")
        grp_in.add_argument("--text", help="Inline UTF-8 text string.")
        p.add_argument("--config", help="Optional path to custom JSON config override.")
        p.add_argument("--json", action="store_true", help="Emit JSON output.")
        if name in ("scan", "score"):
            p.add_argument("--strict", action="store_true", help="Exit with code 1 on hits/review-recommended (default: remind-only exit 0).")
        if name == "scan":
            p.add_argument("--style", help="Optional style track or author name (subtraction|structural|<author>) for advisory guidance only.")
        if name == "score":
            p.add_argument("--max-hits", type=_score_meter().parse_non_neg_int, default=10, help="Max hit details to print in score output (default: 10).")
        p.set_defaults(func=fn)

    p_route = sub.add_parser("route", help="Route manuscript to top-3 authors + 1 hybrid recipe.")
    grp_r = p_route.add_mutually_exclusive_group(required=True)
    grp_r.add_argument("--file", help="Path to UTF-8 text file.")
    grp_r.add_argument("--text", help="Inline UTF-8 text string.")
    p_route.add_argument("--config", help="Optional path to custom JSON config override.")
    p_route.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_route.set_defaults(func=cmd_route)

    p_st = sub.add_parser("style-check", help="Computable 6-dim near-kin style distinction (camus_vs_chekhov / shen_vs_wang).")
    grp_st = p_st.add_mutually_exclusive_group(required=True)
    grp_st.add_argument("--file", help="Path to UTF-8 text file.")
    grp_st.add_argument("--text", help="Inline UTF-8 text string.")
    p_st.add_argument("--pair", choices=["camus_vs_chekhov", "shen_vs_wang"], default="camus_vs_chekhov")
    p_st.add_argument("--config", help="Optional path to custom JSON config override.")
    p_st.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_st.set_defaults(func=cmd_style_check)

    p_cmp = sub.add_parser("compare", help="Compare before vs after across 4 dimensions.")
    p_cmp.add_argument("--before", required=True, help="Path to original draft.")
    p_cmp.add_argument("--after", required=True, help="Path to revised draft.")
    p_cmp.add_argument("--config", help="Optional path to custom JSON config override.")
    p_cmp.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_cmp.set_defaults(func=cmd_compare)

    p_out = sub.add_parser("outline", help="Analyze novel outline across 5 dimensions and recommend complementary style combos.")
    grp = p_out.add_mutually_exclusive_group(required=True)
    grp.add_argument("--file", help="Path to UTF-8 outline text file.")
    grp.add_argument("--text", help="Inline outline text string.")
    p_out.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_out.set_defaults(func=cmd_outline)

    p_pol = sub.add_parser("polish", help="One-stop polish plan: detect -> recommend combo & prompt weight -> copyable rewrite prompt.")
    grp_p = p_pol.add_mutually_exclusive_group(required=True)
    grp_p.add_argument("--file", help="Path to UTF-8 draft file.")
    grp_p.add_argument("--text", help="Inline draft text string.")
    p_pol.add_argument("--config", help="Optional path to custom JSON config override.")
    p_pol.add_argument("--style", help="Optional style track or author name (subtraction|structural|<author>) for track-specific guidance.")
    p_pol.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_pol.set_defaults(func=cmd_polish)

    _evaluator().register_evaluate_subparser(sub, cmd_evaluate)
    return parser


def _print_config_error(exc: Exception) -> int:
    print(f"配置错误：{exc}", file=sys.stderr)
    print("请检查 config/lint_config.json 或 --config 指定文件的 JSON 语法与字段范围（退出码 2）。", file=sys.stderr)
    return 2


def main(argv: Optional[List[str]] = None) -> int:
    if __package__:
        from .chapter_discovery import configure_utf8_stdio as _cfg_utf8
    else:
        from chapter_discovery import configure_utf8_stdio as _cfg_utf8
    _cfg_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    custom_cfg = getattr(args, "config", None)
    if not custom_cfg and _lint()._INIT_CONFIG_ERROR is not None:
        return _print_config_error(_lint()._INIT_CONFIG_ERROR)
    try:
        args._runtime_config = _lint().load_runtime_config(custom_cfg)
        return args.func(args)
    except ConfigValidationError as exc:
        return _print_config_error(exc)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"文件读取错误：{exc}", file=sys.stderr)
        print("请确认目标文件路径存在且为 UTF-8/GBK 编码文本（退出码 2）。", file=sys.stderr)
        return 2


