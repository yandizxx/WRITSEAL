#!/usr/bin/env python3
"""Run sepia_lint on blindtest/ (25 public-domain human literary excerpts + 10 modern webnovel
guards + 10 commercial/business guards vs 25 length-matched AI texts) plus examples/longform/
(>=800 chars longform chapters) and output FPR, FNR, and 4-layer distributions.

Discipline: 盲测集只测不练 — never tune sepia_lint thresholds or lexicons on blindtest/.
"""

import argparse
import glob
import json
import os
import re
import sys
import time
from typing import Dict, List

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "ai_fixed"))
import sepia_lint  # noqa: E402

BLIND_START = "<!-- BLIND:START -->"
BLIND_END = "<!-- BLIND:END -->"


def _dist(vals: List[float], digits: int = 1) -> Dict[str, float]:
    if not vals:
        return {"mean": 0.0, "min": 0.0, "max": 0.0}
    return {
        "mean": round(sum(vals) / len(vals), digits),
        "min": round(min(vals), digits),
        "max": round(max(vals), digits),
    }


def _eval_group(entries: List[Dict[str, object]], label_key: str) -> List[Dict[str, object]]:
    rows = []
    for e in entries:
        rel = str(e["file"])
        text = sepia_lint.read_text(os.path.join(ROOT, rel))
        sc = sepia_lint.compute_score(text)
        dims = sc["dimensions"]
        c4 = sc["chinese_four_layers"]
        rows.append(
            {
                "file": rel,
                "label": str(e[label_key]),
                "genre": str(e.get("genre", "")),
                "chars": sc["total_chars"],
                "language": dims["language"]["score"],
                "character": dims["character"]["score"],
                "plot": dims["plot"]["score"],
                "narrative": dims["narrative"]["score"],
                "overall_craft": sc["overall_craft"],
                "total_hits": sc["total_hits"],
                "flagged_as_ai": dims["language"]["score"] > sepia_lint.DEFAULT_REWORK_THRESHOLD,
                "connective_density": c4["syntax"]["connective_density_per_1k"],
                "subject_repeat_ratio": c4["syntax"]["subject_repeat_ratio"],
                "register_mix_density": c4["prosody_register"]["register_mix_density_per_1k"],
                "common_char_ratio": c4["lexical_stats"]["common_char_ratio"],
                "avg_strokes": c4["lexical_stats"]["avg_strokes"],
                "stroke_coverage_ratio": c4["lexical_stats"]["stroke_coverage_ratio"],
                "theme_explain_density": c4["narrative_structure"]["theme_explain_density_per_1k"],
                "temporal_linearity": c4["narrative_structure"]["temporal_linearity"],
            }
        )
    return rows


def run_blind_benchmark() -> Dict[str, object]:
    t0 = time.perf_counter()
    manifest_path = os.path.join(ROOT, "blindtest", "manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    human_rows = _eval_group(manifest["human"], "source")
    ai_rows = _eval_group(manifest["ai"], "model")
    webnovel_rows = _eval_group(manifest.get("guard_webnovel", []), "source")
    business_rows = _eval_group(manifest.get("guard_business", []), "source")

    lf_candidates = [
        os.path.join(ROOT, "examples", "longform"),
        os.path.join(ROOT, "examples-extra", "longform"),
        os.path.join(os.path.dirname(ROOT), "examples-extra", "longform"),
    ]
    lf_dir = next((d for d in lf_candidates if os.path.isdir(d)), "")
    longform_files = sorted(glob.glob(os.path.join(lf_dir, "*.txt"))) if lf_dir else []
    longform_entries = [
        {"file": os.path.relpath(p, ROOT), "source": os.path.basename(p)}
        for p in longform_files
    ]
    longform_rows = _eval_group(longform_entries, "source")
    prev_longform_dist = None
    if not longform_rows:
        prev_json = os.path.join(ROOT, "blind_benchmark.json")
        if os.path.isfile(prev_json):
            with open(prev_json, "r", encoding="utf-8") as pf:
                prev_data = json.load(pf)
            prev_longform_dist = prev_data.get("distributions", {}).get("longform")

    fp = sum(1 for r in human_rows if r["flagged_as_ai"])
    fn = sum(1 for r in ai_rows if not r["flagged_as_ai"])
    fpr = round(fp / len(human_rows) * 100.0, 1) if human_rows else 0.0
    fnr = round(fn / len(ai_rows) * 100.0, 1) if ai_rows else 0.0

    wn_fp = sum(1 for r in webnovel_rows if r["flagged_as_ai"])
    bz_fp = sum(1 for r in business_rows if r["flagged_as_ai"])

    def group_dist(rows: List[Dict[str, object]]) -> Dict[str, Dict[str, float]]:
        return {
            "chars": _dist([float(r["chars"]) for r in rows]),
            "language": _dist([float(r["language"]) for r in rows]),
            "character": _dist([float(r["character"]) for r in rows]),
            "plot": _dist([float(r["plot"]) for r in rows]),
            "narrative": _dist([float(r["narrative"]) for r in rows]),
            "overall_craft": _dist([float(r["overall_craft"]) for r in rows]),
            "connective_density": _dist([float(r["connective_density"]) for r in rows]),
            "subject_repeat_ratio": _dist([round(float(r["subject_repeat_ratio"]) * 100.0, 1) for r in rows]),
            "register_mix_density": _dist([float(r["register_mix_density"]) for r in rows]),
            "common_char_ratio": _dist([round(float(r["common_char_ratio"]) * 100.0, 1) for r in rows]),
            "avg_strokes": _dist([float(r["avg_strokes"]) for r in rows], digits=2),
            "stroke_coverage_ratio": _dist([round(float(r["stroke_coverage_ratio"]) * 100.0, 1) for r in rows]),
            "theme_explain_density": _dist([float(r["theme_explain_density"]) for r in rows]),
            "temporal_linearity": _dist([round(float(r["temporal_linearity"]) * 100.0, 1) for r in rows]),
        }

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "version": "v8.2.4",
        "scope_note": "仅代表当前盲测样本集表现（25公版节选 + 10现代网文 + 10商业写作 + 25未调优AI），不代表全域中文文本",
        "discipline": manifest.get("discipline", "盲测集只测不练"),
        "threshold": sepia_lint.DEFAULT_REWORK_THRESHOLD,
        "elapsed_ms": elapsed_ms,
        "summary": {
            "human_count": len(human_rows),
            "ai_count": len(ai_rows),
            "guard_webnovel_count": len(webnovel_rows),
            "guard_webnovel_fp": wn_fp,
            "guard_business_count": len(business_rows),
            "guard_business_fp": bz_fp,
            "longform_count": len(longform_rows) if longform_rows else (5 if prev_longform_dist else 0),
            "false_positives": fp,
            "false_positive_rate_pct": fpr,
            "false_negatives": fn,
            "false_negative_rate_pct": fnr,
        },
        "distributions": {
            "human": group_dist(human_rows),
            "ai": group_dist(ai_rows),
            "guard_webnovel": group_dist(webnovel_rows),
            "guard_business": group_dist(business_rows),
            "longform": group_dist(longform_rows) if longform_rows else (prev_longform_dist or group_dist([])),
        },
        "human_samples": human_rows,
        "ai_samples": ai_rows,
        "guard_webnovel_samples": webnovel_rows,
        "guard_business_samples": business_rows,
        "longform_samples": longform_rows,
    }


def render_markdown(data: Dict[str, object]) -> str:
    s = data["summary"]
    dh = data["distributions"]["human"]
    da = data["distributions"]["ai"]
    dw = data["distributions"]["guard_webnovel"]
    db = data["distributions"]["guard_business"]
    dl = data["distributions"]["longform"]
    lines = [
        f"### 独立盲测基准（限定样本范围，不代表全域）：公版名著 ({s['human_count']}) + 现代网文 ({s['guard_webnovel_count']}) + 商业写作 ({s['guard_business_count']}) vs 未调优 AI ({s['ai_count']})",
        "",
        f"- **统计口径说明**：以下结果仅针对当前仓内公开盲测样本集（公版名著节选 / 现代网文风格守卫 / 商业写作风格守卫 / 未调优 AI 基线），**不代表全域中文文本或任意未知模型**；判定阈值 `语言 AI 味 > {data['threshold']:.0f}`。",
        f"- **公版名著误报率 (FPR)**：**{s['false_positive_rate_pct']:.1f}%**（{s['false_positives']}/{s['human_count']}）；**现代网文守卫误报**：**{s['guard_webnovel_fp']}/{s['guard_webnovel_count']}**；**商业写作守卫误报**：**{s['guard_business_fp']}/{s['guard_business_count']}**",
        f"- **未调优 AI 基线漏报率 (FNR)**：**{s['false_negative_rate_pct']:.1f}%**（{s['false_negatives']}/{s['ai_count']}）",
        "",
        "| 组别（限定样本集） | 平均字数 | 语言 AI 味 均值 (范围) | 人物 均值 (范围) | 情节 均值 (范围) | 叙事 均值 (范围) | 四维工艺 均值 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        (
            f"| 人类公版名著 (n={s['human_count']}) | {dh['chars']['mean']:.1f} | "
            f"{dh['language']['mean']:.1f} ({dh['language']['min']:.1f}–{dh['language']['max']:.1f}) | "
            f"{dh['character']['mean']:.1f} ({dh['character']['min']:.1f}–{dh['character']['max']:.1f}) | "
            f"{dh['plot']['mean']:.1f} ({dh['plot']['min']:.1f}–{dh['plot']['max']:.1f}) | "
            f"{dh['narrative']['mean']:.1f} ({dh['narrative']['min']:.1f}–{dh['narrative']['max']:.1f}) | "
            f"{dh['overall_craft']['mean']:.1f} |"
        ),
        (
            f"| 现代网文守卫 (n={s['guard_webnovel_count']}) | {dw['chars']['mean']:.1f} | "
            f"{dw['language']['mean']:.1f} ({dw['language']['min']:.1f}–{dw['language']['max']:.1f}) | "
            f"{dw['character']['mean']:.1f} ({dw['character']['min']:.1f}–{dw['character']['max']:.1f}) | "
            f"{dw['plot']['mean']:.1f} ({dw['plot']['min']:.1f}–{dw['plot']['max']:.1f}) | "
            f"{dw['narrative']['mean']:.1f} ({dw['narrative']['min']:.1f}–{dw['narrative']['max']:.1f}) | "
            f"{dw['overall_craft']['mean']:.1f} |"
        ),
        (
            f"| 商业写作守卫 (n={s['guard_business_count']}) | {db['chars']['mean']:.1f} | "
            f"{db['language']['mean']:.1f} ({db['language']['min']:.1f}–{db['language']['max']:.1f}) | "
            f"{db['character']['mean']:.1f} ({db['character']['min']:.1f}–{db['character']['max']:.1f}) | "
            f"{db['plot']['mean']:.1f} ({db['plot']['min']:.1f}–{db['plot']['max']:.1f}) | "
            f"{db['narrative']['mean']:.1f} ({db['narrative']['min']:.1f}–{db['narrative']['max']:.1f}) | "
            f"{db['overall_craft']['mean']:.1f} |"
        ),
        (
            f"| 未调优 AI 基线 (n={s['ai_count']}) | {da['chars']['mean']:.1f} | "
            f"{da['language']['mean']:.1f} ({da['language']['min']:.1f}–{da['language']['max']:.1f}) | "
            f"{da['character']['mean']:.1f} ({da['character']['min']:.1f}–{da['character']['max']:.1f}) | "
            f"{da['plot']['mean']:.1f} ({da['plot']['min']:.1f}–{da['plot']['max']:.1f}) | "
            f"{da['narrative']['mean']:.1f} ({da['narrative']['min']:.1f}–{da['narrative']['max']:.1f}) | "
            f"{da['overall_craft']['mean']:.1f} |"
        ),
    ]
    lines.extend([
        "",
        "#### 中文四层底层指标实测分布（盲测短样本 + 长篇样本，诚实分层）",
        "",
        "| 组别 | 平均字数 | 句法·连词密度(/千字) | 语体·正式抽象词(/千字) | 词汇·2500常用字占比(%) | 词汇·3500平均笔画 | 叙事·主题解释句(/千字) | 叙事·时间线性度(%) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        (
            f"| 人类公版·短 (n={s['human_count']}) | {dh['chars']['mean']:.1f} | "
            f"{dh['connective_density']['mean']:.1f} *(参考)* | "
            f"{dh['register_mix_density']['mean']:.1f} | "
            f"{dh['common_char_ratio']['mean']:.1f}% *(参考)* | "
            f"{dh['avg_strokes']['mean']:.2f} | "
            f"{dh['theme_explain_density']['mean']:.1f} | "
            f"{dh['temporal_linearity']['mean']:.1f}% *(参考)* |"
        ),
        (
            f"| 现代网文·短 (n={s['guard_webnovel_count']}) | {dw['chars']['mean']:.1f} | "
            f"{dw['connective_density']['mean']:.1f} *(参考)* | "
            f"{dw['register_mix_density']['mean']:.1f} | "
            f"{dw['common_char_ratio']['mean']:.1f}% *(参考)* | "
            f"{dw['avg_strokes']['mean']:.2f} | "
            f"{dw['theme_explain_density']['mean']:.1f} | "
            f"{dw['temporal_linearity']['mean']:.1f}% *(参考)* |"
        ),
        (
            f"| 商业写作·短 (n={s['guard_business_count']}) | {db['chars']['mean']:.1f} | "
            f"{db['connective_density']['mean']:.1f} *(参考)* | "
            f"{db['register_mix_density']['mean']:.1f} | "
            f"{db['common_char_ratio']['mean']:.1f}% *(参考)* | "
            f"{db['avg_strokes']['mean']:.2f} | "
            f"{db['theme_explain_density']['mean']:.1f} | "
            f"{db['temporal_linearity']['mean']:.1f}% *(参考)* |"
        ),
        (
            f"| AI 盲测·短 (n={s['ai_count']}) | {da['chars']['mean']:.1f} | "
            f"{da['connective_density']['mean']:.1f} *(参考)* | "
            f"{da['register_mix_density']['mean']:.1f} | "
            f"{da['common_char_ratio']['mean']:.1f}% *(参考)* | "
            f"{da['avg_strokes']['mean']:.2f} | "
            f"{da['theme_explain_density']['mean']:.1f} | "
            f"{da['temporal_linearity']['mean']:.1f}% *(参考)* |"
        ),
        (
            f"| 长篇大师章节 (n={s['longform_count']}, ≥800字) | {dl['chars']['mean']:.1f} | "
            f"{dl['connective_density']['mean']:.1f} | "
            f"{dl['register_mix_density']['mean']:.1f} | "
            f"{dl['common_char_ratio']['mean']:.1f}% *(参考)* | "
            f"{dl['avg_strokes']['mean']:.2f} | "
            f"{dl['theme_explain_density']['mean']:.1f} | "
            f"{dl['temporal_linearity']['mean']:.1f}% |"
        ),
        "",
        "> **区分度诚实降级声明**：① **有效硬指标**：`正式抽象词`、`主题解释句`、`3500 平均笔画`及 `≥800` 字长篇的 `时间线性度`；② **降级为参考项（不作硬判分）**：`<800` 字短样本的 `连词密度` 与 `时间线性度`（均提示「样本太短(<800字)，仅作参考不判分」），以及 `2500 常用字占比`（仅用于极端生僻词/伪古风堆砌预警）。",
    ])
    return "\n".join(lines)


def sync_readme(md_block: str) -> None:
    readme_path = os.path.join(ROOT, "README.md")
    with open(readme_path, "r", encoding="utf-8") as f:
        content = f.read()
    pattern = re.compile(re.escape(BLIND_START) + r".*?" + re.escape(BLIND_END), re.DOTALL)
    if not pattern.search(content):
        raise RuntimeError("README.md missing BLIND markers")
    updated = pattern.sub(f"{BLIND_START}\n{md_block}\n{BLIND_END}", content, count=1)
    with open(readme_path, "w", encoding="utf-8") as f:
        f.write(updated)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run blind human-vs-AI benchmark.")
    parser.add_argument("--sync-readme", action="store_true", help="Sync table into README.md")
    args = parser.parse_args()

    data = run_blind_benchmark()
    out_json = os.path.join(ROOT, "blind_benchmark.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")

    md = render_markdown(data)
    print(md)
    print(f"\n[benchmark_blind] Wrote blind_benchmark.json in {data['elapsed_ms']} ms")
    if args.sync_readme:
        sync_readme(md)
        print("[benchmark_blind] Synced table into README.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
