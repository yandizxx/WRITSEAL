#!/usr/bin/env python3
"""First-class density metering, three-state verdict (D1=B, D2=3-state), hit-line display & schema v2.0."""

from __future__ import annotations

from typing import Any, Dict, List

SCHEMA_VERSION = "2.0"

STATE_INSUFFICIENT = "insufficient_sample"
STATE_CLEAN = "clean"
STATE_REVIEW = "review_recommended"

STATE_LABELS = {
    STATE_INSUFFICIENT: "暂不判分",
    STATE_CLEAN: "未见明显套话",
    STATE_REVIEW: "建议人工复核",
}


def summarize_hit_sentences(hits: List[Dict[str, object]]) -> tuple:
    sent_hit_counts: Dict[tuple, int] = {}
    for h in hits:
        skey = (h.get("line", 0), str(h.get("sentence", "")))
        sent_hit_counts[skey] = sent_hit_counts.get(skey, 0) + 1
    return len(sent_hit_counts), sum(1 for c in sent_hit_counts.values() if c >= 2)


def evaluate_meter(
    total_chars: int,
    hits: List[Dict[str, object]],
    reference_score: float,
    *,
    min_score_chars: int = 200,
    short_min_hits: int = 2,
    attention_density_per_1k: float = 1.5,
    rework_density_per_1k: float = 3.0,
    rework_score_threshold: float = 30.0,
) -> Dict[str, Any]:
    """Compute density-first three-state judgment:
    - < min_score_chars: no 0-100 score or density judgment; hit_count >= short_min_hits -> 建议人工复核, else 暂不判分.
    - >= min_score_chars: hit_count >= short_min_hits and density >= rework_density_per_1k -> 建议人工复核, else 未见明显套话 (reference_score is auxiliary-only).
    """
    hit_count = len(hits)
    distinct_sentences, rule_overlap = summarize_hit_sentences(hits)
    raw_density = round((hit_count / total_chars) * 1000.0, 2) if total_chars > 0 else 0.0
    th_info = {
        "min_score_chars": min_score_chars,
        "short_min_hits": short_min_hits,
        "attention_density_per_1k": attention_density_per_1k,
        "rework_density_per_1k": rework_density_per_1k,
        "rework_score_threshold": rework_score_threshold,
    }

    if total_chars < min_score_chars:
        if hit_count >= short_min_hits:
            return {
                "schema_version": SCHEMA_VERSION,
                "state": STATE_REVIEW,
                "state_label": STATE_LABELS[STATE_REVIEW],
                "score_applicable": False,
                "total_chars": total_chars,
                "hit_count": hit_count,
        "distinct_sentences": distinct_sentences,
        "rule_overlap": rule_overlap,
            "distinct_sentences": distinct_sentences,
            "rule_overlap": rule_overlap,
                "distinct_sentences": distinct_sentences,
                "rule_overlap": rule_overlap,
                "density_per_1k": None,
                "raw_density_per_1k": raw_density,
                "reference_score": None,
                "attention_flagged": False,
                "reason": f"短文本（{total_chars} 字 < {min_score_chars} 字）触发绝对命中线（命中 {hit_count} >= {short_min_hits} 处），不做 0-100 判分",
                "thresholds": th_info,
            }
        return {
            "schema_version": SCHEMA_VERSION,
            "state": STATE_INSUFFICIENT,
            "state_label": STATE_LABELS[STATE_INSUFFICIENT],
            "score_applicable": False,
            "total_chars": total_chars,
            "hit_count": hit_count,
        "distinct_sentences": distinct_sentences,
        "rule_overlap": rule_overlap,
            "distinct_sentences": distinct_sentences,
            "rule_overlap": rule_overlap,
            "density_per_1k": None,
            "raw_density_per_1k": raw_density,
            "reference_score": None,
            "attention_flagged": False,
            "reason": "空文件（0 字），无正文可检" if total_chars == 0 else f"样本过短（{total_chars} 字 < {min_score_chars} 字）且命中 {hit_count} < {short_min_hits} 处，不做 0-100 判分",
            "thresholds": th_info,
        }

    needs_review = (hit_count >= short_min_hits) and (raw_density >= rework_density_per_1k)
    attention_flagged = (not needs_review) and (raw_density >= attention_density_per_1k)
    if needs_review:
        state = STATE_REVIEW
        reason = f"每千字命中密度 {raw_density:.2f} >= 返工线 {rework_density_per_1k:.1f} 处/千字（命中 {hit_count} >= {short_min_hits} 处）"
    else:
        state = STATE_CLEAN
        if raw_density >= rework_density_per_1k and hit_count < short_min_hits:
            reason = f"密度 {raw_density:.2f} 处/千字，但仅命中 {hit_count} 处（低于复核最少命中数 {short_min_hits} 处），暂不判返工"
        elif attention_flagged:
            reason = f"密度 {raw_density:.2f} 处/千字（未超返工线 {rework_density_per_1k:.1f}，可顺手抽查命中行）"
        else:
            reason = f"密度 {raw_density:.2f} 处/千字（低于返工线 {rework_density_per_1k:.1f}）"

    return {
        "schema_version": SCHEMA_VERSION,
        "state": state,
        "state_label": STATE_LABELS[state],
        "score_applicable": True,
        "total_chars": total_chars,
        "hit_count": hit_count,
        "distinct_sentences": distinct_sentences,
        "rule_overlap": rule_overlap,
        "density_per_1k": raw_density,
        "raw_density_per_1k": raw_density,
        "reference_score": round(reference_score, 1),
        "attention_flagged": attention_flagged,
        "reason": reason,
        "thresholds": th_info,
    }


def render_score_report(
    source_label: str,
    sc: Dict[str, Any],
    hits: List[Dict[str, object]],
    *,
    max_hits: int = 10,
    heuristic_note: str = "",
) -> List[str]:
    """Render density-first three-state score report with concrete hit line/col details."""
    m = sc["meter"]
    d = sc["dimensions"]
    lines: List[str] = []
    lines.append(f"=== SEPIA LINT // 投稿前套话定位与密度自检 ({source_label}) ===")
    ds = m.get("distinct_sentences", 0)
    hit_desc = f"命中 {m['hit_count']} 处（涉及 {ds} 句）" if m["hit_count"] > 0 else "命中 0 处"
    if m["total_chars"] == 0:
        lines.append(f"空文件（0 字）· 命中 0 处 | 判定: [{m['state_label']}] ({m['reason']})")
        lines.append("参考分: 不适用（空文件，无正文可检）")
    elif m["score_applicable"]:
        lines.append(
            f"样本 {m['total_chars']} 字 · {hit_desc} · 密度 {m['density_per_1k']:.2f} 处/千字 "
            f"| 判定: [{m['state_label']}] ({m['reason']})"
        )
        lines.append(
            f"AI味参考(越低越自然): {sc['total']:.1f} / 100  |  四维工艺分(越高越完整): {sc['overall_craft']:.1f} / 100"
        )
    else:
        lines.append(
            f"样本 {m['total_chars']} 字 · {hit_desc} · 密度 不适用（<{m['thresholds']['min_score_chars']}字） "
            f"| 判定: [{m['state_label']}] ({m['reason']})"
        )
        lines.append("参考分: 不适用（样本过短，不做 0-100 判分）")

    if m["score_applicable"]:
        lines.append(f"  1. 语言 (AI味参考): {d['language']['score']:.1f}/100  | 建议: {'; '.join(d['language']['suggestions'])}")
        lines.append(f"  2. 人物 (越高越立体): {d['character']['score']:.1f}/100  | 建议: {'; '.join(d['character']['suggestions'])}")
        lines.append(f"  3. 情节 (越高越推进): {d['plot']['score']:.1f}/100  | 建议: {'; '.join(d['plot']['suggestions'])}")
        lines.append(f"  4. 叙事 (越高越稳定): {d['narrative']['score']:.1f}/100  | 建议: {'; '.join(d['narrative']['suggestions'])}")

    if hits and max_hits > 0:
        shown = hits[:max_hits]
        lines.append(f"命中明细（显示 {len(shown)} / {len(hits)} 处）：")
        for h in shown:
            lines.append(f"  L{h['line']}:C{h['col']} [{h['category_cn']}] {h['label']}「{h['matched']}」")
            lines.append(f"    原句: {h['sentence']}")
            lines.append(f"    改法: {h['suggestion']}")
        if len(hits) > max_hits:
            lines.append(f"  ... 其余 {len(hits) - max_hits} 处已省略（可传 --max-hits {len(hits)} 或运行 scan 查看全部）")
    elif not hits:
        lines.append("命中明细: 0 处（未命中规则库内明显套话）")

    if heuristic_note:
        lines.append(f"注: {heuristic_note}")
    return lines


def parse_non_neg_int(val: str) -> int:
    import argparse
    try:
        n = int(val)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f'无效整数: {val!r}') from exc
    if n < 0:
        raise argparse.ArgumentTypeError('--max-hits 必须为 >= 0 的整数')
    return n
