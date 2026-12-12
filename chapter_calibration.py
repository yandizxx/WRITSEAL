#!/usr/bin/env python3
"""Reproducible chapter-length (~3,000 chars) human density calibration script.

Measures hits_per_1k percentiles (p50/p90/p95/p99/max) and triggered rule breakdown
across 20 continuous public-domain Chinese literary chapters (~59,300 chars total).
Honest scope note: covers classical vernacular, late-Qing vernacular, and Republican-era
modern baihua; contemporary web-fiction chapters are not yet included.
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "ai_fixed"))
import sepia_lint  # noqa: E402


def percentile(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    k = (len(s) - 1) * (p / 100.0)
    f, c = math.floor(k), math.ceil(k)
    return s[int(k)] if f == c else s[f] + (k - f) * (s[c] - s[f])


def run_calibration() -> dict:
    ch_dir = ROOT / "blindtest" / "human_chapters_20"
    manifest = json.loads((ch_dir / "manifest.json").read_text(encoding="utf-8"))
    rows = []
    rule_counts: Counter = Counter()

    for item in manifest:
        text = (ch_dir / f"{item['id']}.txt").read_text(encoding="utf-8")
        sc = sepia_lint.compute_score(text)
        m = sc["meter"]
        hits = sc.get("hits", [])
        for h in hits:
            rule_counts[f"{h['category']}:{h['label']}"] += 1
        rows.append({
            "id": item["id"],
            "title": item["title"],
            "stratum": item["stratum"],
            "chars": m["total_chars"],
            "hits": m["hit_count"],
            "density_per_1k": m["density_per_1k"],
            "state": m["state"],
            "state_label": m["state_label"],
            "reference_score": m["reference_score"],
        })

    strata = {}
    for label, subset in [
        ("all_20", rows),
        ("古典白话", [r for r in rows if r["stratum"] == "古典白话"]),
        ("晚清白话", [r for r in rows if r["stratum"] == "晚清白话"]),
        ("民国现代白话", [r for r in rows if r["stratum"] == "民国现代白话"]),
    ]:
        ds = [float(r["density_per_1k"]) for r in subset]
        strata[label] = {
            "count": len(subset),
            "mean": round(sum(ds) / len(ds), 2),
            "p50": round(percentile(ds, 50), 2),
            "p90": round(percentile(ds, 90), 2),
            "p95": round(percentile(ds, 95), 2),
            "p99": round(percentile(ds, 99), 2),
            "max": round(max(ds), 2),
            "review_flagged": sum(1 for r in subset if r["state"] == "review_recommended"),
        }

    return {
        "scope_note": "20 段 ~3,000 字公版中文长篇连续节选（古典白话 10 + 晚清白话 5 + 民国现代白话 5，共约 59,300 字）；现代网文长篇尚未纳入，不代表现代网文全域误报上界。",
        "calibrated_thresholds": {
            "min_score_chars": sepia_lint.MIN_SCORE_CHARS,
            "attention_density_per_1k": sepia_lint.ATTENTION_DENSITY_PER_1K,
            "rework_density_per_1k": sepia_lint.REWORK_DENSITY_PER_1K,
        },
        "total_chars": sum(r["chars"] for r in rows),
        "total_hits": sum(r["hits"] for r in rows),
        "strata_percentiles": strata,
        "triggered_rules": dict(rule_counts.most_common()),
        "chapters": rows,
    }


def main() -> int:
    report = run_calibration()
    out_json = ROOT / "chapter_calibration.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    all_s = report["strata_percentiles"]["all_20"]
    print(f"=== 20 章公版人类长篇密度标定（共 {report['total_chars']} 字，总命中 {report['total_hits']} 处） ===")
    for k, v in report["strata_percentiles"].items():
        print(
            f"  {k:10s} (n={v['count']:2d}) | mean={v['mean']:.2f} | p50={v['p50']:.2f} | "
            f"p90={v['p90']:.2f} | p95={v['p95']:.2f} | p99={v['p99']:.2f} | max={v['max']:.2f} | 复核误报={v['review_flagged']}/{v['count']}"
        )
    print(f"  触发规则明细: {report['triggered_rules']}")
    print(f"  当前标定阈值: attention={sepia_lint.ATTENTION_DENSITY_PER_1K}/1k, rework={sepia_lint.REWORK_DENSITY_PER_1K}/1k, min_chars={sepia_lint.MIN_SCORE_CHARS}")
    return 0 if all_s["review_flagged"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
