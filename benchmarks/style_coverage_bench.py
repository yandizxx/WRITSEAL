#!/usr/bin/env python3
"""WRITSEAL Style Coverage Benchmark (same outline across anchor authors).

Measures actual stylistic transfer beyond pure discipline:
  1. Per-author contract compliance rate (mechanism checks passed / total).
  2. Cross-style separability (mean pairwise 12D standardized Euclidean distance
     between drafts generated from the SAME outline under different anchor authors).
  3. Blind attribution Top-1 accuracy (can the 12D contract router identify which
     anchor author generated each untitled draft?).

Supports both:
  - Offline evaluation of existing per-author draft files (`--eval-dir`).
  - Live BYOK closed-loop generation (`--provider deepseek --model deepseek-chat`).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_fixed import draft_loop, style_contract  # noqa: E402

DEFAULT_ANCHOR_AUTHORS: List[str] = ["老舍", "张爱玲", "契诃夫", "鲁迅"]


def _pairwise_separability(vectors: Dict[str, Dict[str, float]]) -> Dict[str, Any]:
    names = sorted(vectors.keys())
    matrix: Dict[str, Dict[str, float]] = {n: {} for n in names}
    dists: List[float] = []
    for i, a in enumerate(names):
        for j, b in enumerate(names):
            if i == j:
                matrix[a][b] = 0.0
            else:
                d = style_contract.compute_12d_distance(vectors[a], vectors[b])
                matrix[a][b] = d
                if i < j:
                    dists.append(d)
    mean_d = round(sum(dists) / len(dists), 4) if dists else 0.0
    min_d = round(min(dists), 4) if dists else 0.0
    return {
        "mean_pairwise_12d_distance": mean_d,
        "min_pairwise_12d_distance": min_d,
        "distance_matrix": matrix,
    }


def evaluate_style_coverage(
    drafts_by_author: Dict[str, str],
    chapter_spec: Dict[str, Any],
    *,
    enforce_style: bool = True,
    style_pressure: str = "high",
) -> Dict[str, Any]:
    """Evaluate contract compliance, cross-style separability, and blind attribution."""
    authors = [a for a in drafts_by_author.keys() if a != "bare"]
    per_author: Dict[str, Dict[str, Any]] = {}
    vectors: Dict[str, Dict[str, float]] = {}
    blind_hits = 0

    for author, text in drafts_by_author.items():
        audit = draft_loop.audit_draft_against_spec(
            text, chapter_spec, author=(None if author == "bare" else author), style_pressure=style_pressure, enforce_style=enforce_style
        )
        c_rep = audit.get("style_contract_report")
        ext = style_contract.extract_mechanism_12d(text)
        vec = ext["vector_12d"]
        blind = style_contract.attribute_author_blind(text, candidate_authors=authors) if authors else {"predicted_author": None}
        if author != "bare":
            vectors[author] = vec
            if blind.get("predicted_author") == author:
                blind_hits += 1
        per_author[author] = {
            "cjk_chars": audit["metrics"]["cjk_chars"],
            "discipline_passed": audit["metrics"]["ledger_conflict_count"] == 0 and audit["metrics"]["char_deficit"] == 0,
            "full_loop_passed": audit["passed"],
            "compliance_rate": c_rep["compliance_rate"] if c_rep else None,
            "violation_codes": [v["code"] for v in (c_rep.get("violations") or [])] if c_rep else [],
            "blind_predicted_author": blind.get("predicted_author"),
            "vector_12d": vec,
        }

    sep = _pairwise_separability(vectors)
    rates = [per_author[a]["compliance_rate"] for a in authors if per_author[a]["compliance_rate"] is not None]
    mean_compliance = round(sum(rates) / len(rates), 4) if rates else 0.0
    blind_top1 = round(blind_hits / len(authors), 4) if authors else 0.0
    return {
        "schema_version": "writseal.style_coverage_bench.v1",
        "chapter_id": str(chapter_spec.get("chapter_id") or "ch01"),
        "authors": authors,
        "mean_compliance_rate": mean_compliance,
        "blind_attribution_top1": blind_top1,
        "blind_hits": blind_hits,
        "cross_style_separability": sep,
        "per_author": per_author,
    }


def _render_markdown(report: Dict[str, Any]) -> str:
    lines = [
        f"# WRITSEAL 文风覆盖基准报告（{report['chapter_id']}）",
        "",
        f"- 平均契约达标率：**{report['mean_compliance_rate']:.0%}**",
        f"- 跨文风 12D 平均分离距离：**{report['cross_style_separability']['mean_pairwise_12d_distance']}**（最小两两距离 `{report['cross_style_separability']['min_pairwise_12d_distance']}`）",
        f"- 同大纲盲判 Top-1 命中率：**{report['blind_attribution_top1']:.0%}**（{report['blind_hits']}/{len(report['authors'])}）",
        "",
        "| 作者契约 | 汉字 | 纪律通过 | 契约达标率 | 盲判归属 | 未达标项 |",
        "|---|---:|:---:|---:|---|---|",
    ]
    for author, row in report["per_author"].items():
        cr = f"{row['compliance_rate']:.0%}" if row["compliance_rate"] is not None else "—"
        vc = ", ".join(row["violation_codes"]) if row["violation_codes"] else "无"
        lines.append(
            f"| {author} | {row['cjk_chars']} | {'✓' if row['discipline_passed'] else '✗'} | {cr} | {row['blind_predicted_author'] or '—'} | {vc} |"
        )
    return "\n".join(lines) + "\n"


def run_style_coverage_bench(
    outline: Dict[str, Any],
    out_dir: Path,
    *,
    chapter_id: Optional[str] = None,
    authors: Sequence[str] = DEFAULT_ANCHOR_AUTHORS,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    max_rounds: int = 3,
    allow_proxy: bool = False,
    style_pressure: str = "high",
    generator_fn_factory: Optional[Callable[[str], Callable[[str, int], str]]] = None,
) -> Dict[str, Any]:
    """Run closed-loop generation for each anchor author on the same outline and evaluate coverage."""
    chapters = outline.get("chapters") or []
    target = next((c for c in chapters if str(c.get("chapter_id")) == chapter_id), chapters[0])
    spec = dict(target)
    if outline.get("canonical_facts") and "canonical_facts" not in spec:
        spec["canonical_facts"] = outline["canonical_facts"]

    out_dir.mkdir(parents=True, exist_ok=True)
    drafts: Dict[str, str] = {}
    for author in authors:
        gen_fn = generator_fn_factory(author) if generator_fn_factory is not None else None
        res = draft_loop.run_draft_loop(
            spec,
            provider=provider,
            model=model,
            base_url=base_url,
            max_rounds=max_rounds,
            allow_proxy=allow_proxy,
            author=author,
            style_pressure=style_pressure,
            enforce_style=True,
            generator_fn=gen_fn,
        )
        drafts[author] = res["final_draft"]
        (out_dir / f"{author}.txt").write_text(res["final_draft"], encoding="utf-8")

    report = evaluate_style_coverage(drafts, spec, enforce_style=True, style_pressure=style_pressure)
    (out_dir / "style_coverage_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "style_coverage_report.md").write_text(_render_markdown(report), encoding="utf-8")
    return report


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description="WRITSEAL Style Coverage Benchmark (same outline across anchor authors).")
    p.add_argument("--outline", default=str(ROOT / "benchmarks" / "fixtures" / "weak_model_ab_outline.json"))
    p.add_argument("--chapter-id", default="ch01")
    p.add_argument("--authors", default=",".join(DEFAULT_ANCHOR_AUTHORS), help="Comma-separated anchor authors.")
    p.add_argument("--eval-dir", default=None, help="Evaluate existing <author>.txt drafts offline without API calls.")
    p.add_argument("--out-dir", required=True, help="Output directory for drafts and reports.")
    p.add_argument("--provider", default=None)
    p.add_argument("--model", default=None)
    p.add_argument("--base-url", default=None)
    p.add_argument("--max-rounds", type=int, default=3)
    p.add_argument("--style-pressure", choices=["normal", "high"], default="high")
    p.add_argument("--allow-proxy", action="store_true")
    args = p.parse_args(argv)

    outline = json.loads(Path(args.outline).read_text(encoding="utf-8"))
    authors = [a.strip() for a in args.authors.split(",") if a.strip()]
    out_dir = Path(args.out_dir)

    if args.eval_dir:
        eval_d = Path(args.eval_dir)
        chapters = outline.get("chapters") or []
        target = next((c for c in chapters if str(c.get("chapter_id")) == args.chapter_id), chapters[0])
        spec = dict(target)
        if outline.get("canonical_facts") and "canonical_facts" not in spec:
            spec["canonical_facts"] = outline["canonical_facts"]
        drafts = {a: (eval_d / f"{a}.txt").read_text(encoding="utf-8") for a in authors if (eval_d / f"{a}.txt").is_file()}
        out_dir.mkdir(parents=True, exist_ok=True)
        report = evaluate_style_coverage(drafts, spec, enforce_style=True, style_pressure=style_pressure)
        (out_dir / "style_coverage_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (out_dir / "style_coverage_report.md").write_text(_render_markdown(report), encoding="utf-8")
    else:
        report = run_style_coverage_bench(
            outline,
            out_dir,
            chapter_id=args.chapter_id,
            authors=authors,
            provider=args.provider,
            model=args.model,
            base_url=args.base_url,
            max_rounds=args.max_rounds,
            allow_proxy=bool(args.allow_proxy),
            style_pressure=args.style_pressure,
        )
    print(json.dumps({
        "mean_compliance_rate": report["mean_compliance_rate"],
        "blind_attribution_top1": report["blind_attribution_top1"],
        "mean_pairwise_12d_distance": report["cross_style_separability"]["mean_pairwise_12d_distance"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
