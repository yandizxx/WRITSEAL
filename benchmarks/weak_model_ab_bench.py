#!/usr/bin/env python3
"""WRITSEAL Weak-Model A/B Benchmark Harness (P0).

Evaluates Bare Weak Model vs Weak Model + WRITSEAL Closed Loop across 3 chapters
on identical outline specs, measuring:
- Exact CJK character count & target compliance (>=4,500)
- Deterministic ledger conflicts (room_no / department / canonical facts)
- Missing outline beats
- Character independent decision counts
- Ending tail hook presence
- Layer 1 `sepia_lint` hits & Layer 4 remind-only probes (CV, adverb, sensory var, round-money)

Dual mode:
1. `--eval-bare-dir <dir> --eval-loop-dir <dir>`: Offline deterministic diff table on existing chapter dirs.
2. `--run-live --provider deepseek --model deepseek-chat --out-dir <dir>`: Live BYOK 3-chapter A/B run.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_fixed import chapter_discovery, draft_loop, ledger_auto, llm_client

DEFAULT_OUTLINE_PATH = REPO_ROOT / "benchmarks" / "fixtures" / "weak_model_ab_outline.json"


def _load_outline(path: Path) -> Dict[str, Any]:
    chapter_discovery.ensure_no_symlink_in_path(str(path))
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("chapters"), list):
        raise ValueError(f"Invalid outline JSON (missing 'chapters' list): {path}")
    return data


def _merge_spec(outline: Dict[str, Any], ch: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(ch)
    base_facts = dict(outline.get("canonical_facts") or {})
    if isinstance(ch.get("canonical_facts"), dict):
        base_facts.update(ch["canonical_facts"])
    if base_facts:
        merged["canonical_facts"] = base_facts
    return merged


def evaluate_ab_directories(
    outline: Dict[str, Any],
    bare_dir: Path,
    loop_dir: Path,
) -> Dict[str, Any]:
    """Deterministically compare bare vs WRITSEAL-loop chapter directories on an outline."""
    rows: List[Dict[str, Any]] = []
    ledger_bare: Optional[Dict[str, Any]] = None
    ledger_loop: Optional[Dict[str, Any]] = None
    for ch in outline["chapters"]:
        spec = _merge_spec(outline, ch)
        cid = str(spec["chapter_id"])
        bare_txt = (bare_dir / f"{cid}.txt").read_text(encoding="utf-8")
        loop_txt = (loop_dir / f"{cid}.txt").read_text(encoding="utf-8")
        a_bare = draft_loop.audit_draft_against_spec(bare_txt, spec, ledger=ledger_bare)
        a_loop = draft_loop.audit_draft_against_spec(loop_txt, spec, ledger=ledger_loop)
        ledger_bare = ledger_auto.extract_chapter_ledger(
            bare_txt, chapter_label=cid, prev_ledger=ledger_bare, canonical_facts=spec.get("canonical_facts")
        )
        ledger_loop = ledger_auto.extract_chapter_ledger(
            loop_txt, chapter_label=cid, prev_ledger=ledger_loop, canonical_facts=spec.get("canonical_facts")
        )
        mb, ml = a_bare["metrics"], a_loop["metrics"]
        rows.append({
            "chapter_id": cid,
            "title": str(spec.get("title") or ""),
            "bare": {
                "passed": a_bare["passed"],
                "cjk_chars": mb["cjk_chars"],
                "ledger_conflicts": mb["ledger_conflict_count"],
                "missing_beats": mb["missing_beat_count"],
                "hook_present": mb["hook_present"],
                "decisions": mb["total_character_decisions"],
                "sepia_lint_hits": mb["sepia_lint_hits"],
                "sentence_length_cv": mb["sentence_length_cv"],
            },
            "writseal_loop": {
                "passed": a_loop["passed"],
                "cjk_chars": ml["cjk_chars"],
                "ledger_conflicts": ml["ledger_conflict_count"],
                "missing_beats": ml["missing_beat_count"],
                "hook_present": ml["hook_present"],
                "decisions": ml["total_character_decisions"],
                "sepia_lint_hits": ml["sepia_lint_hits"],
                "sentence_length_cv": ml["sentence_length_cv"],
            },
            "delta": {
                "cjk_chars": ml["cjk_chars"] - mb["cjk_chars"],
                "ledger_conflicts": ml["ledger_conflict_count"] - mb["ledger_conflict_count"],
                "missing_beats": ml["missing_beat_count"] - mb["missing_beat_count"],
                "decisions": ml["total_character_decisions"] - mb["total_character_decisions"],
            },
        })
    return {
        "schema_version": "writseal.weak_model_ab.v1",
        "benchmark_name": str(outline.get("benchmark_name") or "custom"),
        "chapter_count": len(rows),
        "bare_pass_count": sum(1 for r in rows if r["bare"]["passed"]),
        "loop_pass_count": sum(1 for r in rows if r["writseal_loop"]["passed"]),
        "total_bare_cjk": sum(r["bare"]["cjk_chars"] for r in rows),
        "total_loop_cjk": sum(r["writseal_loop"]["cjk_chars"] for r in rows),
        "total_bare_conflicts": sum(r["bare"]["ledger_conflicts"] for r in rows),
        "total_loop_conflicts": sum(r["writseal_loop"]["ledger_conflicts"] for r in rows),
        "chapters": rows,
    }


def format_ab_markdown(report: Dict[str, Any]) -> str:
    """Render side-by-side Markdown diff table for release regression & public evidence."""
    lines = [
        f"# WRITSEAL Weak-Model A/B Diff Report (`{report['benchmark_name']}`)",
        "",
        "| 章节 | 条件 | 汉字数 | 账本冲突 | 缺节拍 | 独立决策 | 章末钩子 | sepia-lint | 句长CV | 门禁 |",
        "|---|---|---:|---:|---:|---:|:---:|---:|---:|:---:|",
    ]
    for r in report["chapters"]:
        cid = r["chapter_id"]
        for label, key in (("Bare 裸跑", "bare"), ("WRITSEAL 闭环", "writseal_loop")):
            d = r[key]
            cv_s = f"{d['sentence_length_cv']:.3f}" if isinstance(d["sentence_length_cv"], (int, float)) else "-"
            lines.append(
                f"| {cid} | {label} | {d['cjk_chars']} | {d['ledger_conflicts']} | {d['missing_beats']} | "
                f"{d['decisions']} | {'有' if d['hook_present'] else '无'} | {d['sepia_lint_hits']} | {cv_s} | "
                f"{'PASS' if d['passed'] else 'FAIL'} |"
            )
    lines.extend([
        "",
        f"- **总汉字**：Bare `{report['total_bare_cjk']}` vs WRITSEAL 闭环 `{report['total_loop_cjk']}`（差值 `{report['total_loop_cjk'] - report['total_bare_cjk']:+d}`）",
        f"- **总账本冲突**：Bare `{report['total_bare_conflicts']}` vs WRITSEAL 闭环 `{report['total_loop_conflicts']}`",
        f"- **门禁通过章数**：Bare `{report['bare_pass_count']}/{report['chapter_count']}` vs WRITSEAL 闭环 `{report['loop_pass_count']}/{report['chapter_count']}`",
        "- **注**：人工逻辑洞标注需由真人审读后补充，本表仅统计本地可复现的确定性指标。",
    ])
    return "\n".join(lines) + "\n"


def run_live_ab(
    outline: Dict[str, Any],
    out_dir: Path,
    *,
    provider: str,
    model: str,
    base_url: Optional[str] = None,
    max_rounds: int = 3,
    allow_proxy: bool = False,
    bare_gen_fn: Optional[Callable[[str], str]] = None,
    loop_gen_fn: Optional[Callable[[str, int], str]] = None,
) -> Dict[str, Any]:
    """Run 3-chapter Bare vs WRITSEAL-loop A/B live (or with injected generators for tests)."""
    bare_dir = out_dir / "bare"
    loop_dir = out_dir / "writseal_loop"
    bare_dir.mkdir(parents=True, exist_ok=True)
    loop_dir.mkdir(parents=True, exist_ok=True)
    ledger_loop: Optional[Dict[str, Any]] = None

    for ch in outline["chapters"]:
        spec = _merge_spec(outline, ch)
        cid = str(spec["chapter_id"])
        bare_prompt = f"请根据以下大纲写一章小说《{spec.get('title', '')}》：\n{spec.get('outline', '')}"
        if bare_gen_fn is not None:
            bare_txt = bare_gen_fn(bare_prompt)
        else:
            bare_txt, _ = llm_client.call_chat_completion(
                provider=provider,
                model=model,
                user_prompt=bare_prompt,
                base_url=base_url,
                temperature=0.7,
                max_tokens=8192,
                timeout=180,
                allow_proxy=allow_proxy,
            )
        (bare_dir / f"{cid}.txt").write_text(bare_txt, encoding="utf-8")

        loop_res = draft_loop.run_draft_loop(
            spec,
            ledger=ledger_loop,
            provider=provider if loop_gen_fn is None else None,
            model=model if loop_gen_fn is None else None,
            base_url=base_url,
            max_rounds=max_rounds,
            allow_proxy=allow_proxy,
            generator_fn=loop_gen_fn,
        )
        (loop_dir / f"{cid}.txt").write_text(loop_res["final_draft"], encoding="utf-8")
        ledger_loop = loop_res["updated_ledger"]
        (loop_dir / f"{cid}.ledger.json").write_text(
            json.dumps(ledger_loop, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    report = evaluate_ab_directories(outline, bare_dir, loop_dir)
    md = format_ab_markdown(report)
    (out_dir / "ab_diff_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "ab_diff_report.md").write_text(md, encoding="utf-8")
    return report




def run_stability_trials(
    outline: Dict[str, Any],
    out_dir: Path,
    *,
    chapter_id: Optional[str] = None,
    trials: int = 10,
    provider: str = "deepseek",
    model: str = "deepseek-chat",
    base_url: Optional[str] = None,
    max_rounds: int = 3,
    allow_proxy: bool = False,
    lint_clean: bool = False,
    loop_gen_fn: Optional[Callable[[str, int], str]] = None,
) -> Dict[str, Any]:
    """Run N repeated trials on one chapter spec to measure closed-loop pass-rate & stability."""
    ch = next((c for c in outline["chapters"] if str(c.get("chapter_id")) == chapter_id), outline["chapters"][0])
    spec = _merge_spec(outline, ch)
    out_dir.mkdir(parents=True, exist_ok=True)
    records: List[Dict[str, Any]] = []
    for idx in range(1, max(1, int(trials)) + 1):
        res = draft_loop.run_draft_loop(
            spec,
            provider=provider if loop_gen_fn is None else None,
            model=model if loop_gen_fn is None else None,
            base_url=base_url,
            max_rounds=max_rounds,
            allow_proxy=allow_proxy,
            lint_clean=lint_clean,
            generator_fn=loop_gen_fn,
        )
        m = res["final_audit"]["metrics"]
        records.append({
            "trial": idx,
            "passed": res["passed"],
            "rounds_executed": res["rounds_executed"],
            "cjk_chars": m["cjk_chars"],
            "char_overflow": m["char_overflow"],
            "system_leakage_count": m["system_leakage_count"],
            "ledger_conflict_count": m["ledger_conflict_count"],
            "gap_codes": [g["code"] for g in res["final_audit"]["blocking_gaps"]],
        })
    passed_n = sum(1 for r in records if r["passed"])
    report = {
        "schema_version": "writseal.stability_trials.v1",
        "chapter_id": str(spec["chapter_id"]),
        "trials": len(records),
        "passed_trials": passed_n,
        "pass_rate": round(passed_n / len(records), 4) if records else 0.0,
        "min_cjk": min(r["cjk_chars"] for r in records) if records else 0,
        "max_cjk": max(r["cjk_chars"] for r in records) if records else 0,
        "overflow_trials": sum(1 for r in records if r["char_overflow"] > 0),
        "leakage_trials": sum(1 for r in records if r["system_leakage_count"] > 0),
        "records": records,
    }
    (out_dir / "stability_trials_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main(argv: Optional[Sequence[str]] = None) -> int:
    chapter_discovery.configure_utf8_stdio()
    ap = argparse.ArgumentParser(description="WRITSEAL Weak-Model A/B Benchmark Harness (Bare vs Closed Loop).")
    ap.add_argument("--outline", default=str(DEFAULT_OUTLINE_PATH), help="Path to 3-chapter outline JSON.")
    ap.add_argument("--eval-bare-dir", default=None, help="Directory with pre-generated bare chapters (ch01.txt..).")
    ap.add_argument("--eval-loop-dir", default=None, help="Directory with pre-generated WRITSEAL-loop chapters (ch01.txt..).")
    ap.add_argument("--run-live", action="store_true", help="Run live BYOK 3-chapter A/B generation.")
    ap.add_argument("--trials", type=int, default=0, help="Run N repeated stability trials (e.g. 10) on one chapter and report pass rate.")
    ap.add_argument("--chapter-id", default=None, help="Chapter ID for --trials mode (default: first chapter).")
    ap.add_argument("--lint-clean", action="store_true", help="Require 0 Layer 1 sepia-lint hits in closed loop.")
    ap.add_argument("--provider", default="deepseek", help="BYOK provider for --run-live (default: deepseek).")
    ap.add_argument("--model", default="deepseek-chat", help="Model name for --run-live (default: deepseek-chat).")
    ap.add_argument("--base-url", default=None, help="Optional custom API base URL.")
    ap.add_argument("--max-rounds", type=int, default=3, help="Max rounds for WRITSEAL closed loop.")
    ap.add_argument("--out-dir", default=None, help="Output directory for --run-live or report files.")
    ap.add_argument("--out-md", default=None, help="Optional path to write Markdown diff table.")
    ap.add_argument("--out-json", default=None, help="Optional path to write JSON diff report.")
    ap.add_argument("--allow-proxy", action="store_true", help="Allow system HTTP proxy in BYOK calls.")
    args = ap.parse_args(argv)

    outline = _load_outline(Path(args.outline))
    if args.trials > 0:
        if not args.out_dir:
            print('错误：--trials 必须指定 --out-dir', file=sys.stderr)
            return 2
        rep = run_stability_trials(
            outline, Path(args.out_dir), chapter_id=args.chapter_id, trials=args.trials,
            provider=args.provider, model=args.model, base_url=args.base_url,
            max_rounds=args.max_rounds, allow_proxy=bool(args.allow_proxy), lint_clean=bool(args.lint_clean),
        )
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0
    if args.run_live:
        if not args.out_dir:
            print("错误：--run-live 必须指定 --out-dir", file=sys.stderr)
            return 2
        report = run_live_ab(
            outline,
            Path(args.out_dir),
            provider=args.provider,
            model=args.model,
            base_url=args.base_url,
            max_rounds=args.max_rounds,
            allow_proxy=bool(args.allow_proxy),
        )
    elif args.eval_bare_dir and args.eval_loop_dir:
        report = evaluate_ab_directories(outline, Path(args.eval_bare_dir), Path(args.eval_loop_dir))
    else:
        print("错误：请指定 --eval-bare-dir 与 --eval-loop-dir，或使用 --run-live --out-dir", file=sys.stderr)
        return 2

    md = format_ab_markdown(report)
    if args.out_md:
        Path(args.out_md).write_text(md, encoding="utf-8")
    if args.out_json:
        Path(args.out_json).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
