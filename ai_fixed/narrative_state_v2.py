#!/usr/bin/env python3
"""WRITSEAL Narrative State 2.0 (v2.12.1): zero-future-leakage chapter snapshots,
cross-chapter causal chain audit, dialogue-safe age/timeline math, and paragraph-scoped
foreshadowing tracker.

Zero external runtime dependencies; all outputs are non-blocking advisories.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from .semantic_v3 import is_figurative_expression
else:
    from semantic_v3 import is_figurative_expression  # type: ignore

NARRATIVE_V2_SCHEMA_VERSION = "2.0"

_CN_NUM_MAP = {
    "零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}

_DIALOGUE_STRIP_RE = re.compile(r"[“「『\"][^”」』\"\n]{0,300}[”」』\"]")
_FLASHBACK_LINE_RE = re.compile(r"回想|回忆|想起|从前|往昔|小时候|幼时|(?:\d+|[一二两三四五六七八九十]+)年前")
_LEADING_ADVERB_RE = re.compile(r"^(?:那年|当年|彼时|其实|后来|当时|此时|如今|那时|从此|自此|于是|结果|突然|忽然|却见|只见|原来)")

AGE_MENTION_RE = re.compile(
    r"(?P<actor>[\u4e00-\u9fff]{2,4})(?:今年|年方|时年|刚满|已经|已满)(?P<age>\d{1,3}|[一二两三四五六七八九十]{1,3})岁"
)
ELAPSED_YEARS_RE = re.compile(
    r"(?P<years>\d{1,2}|[一二两三四五六七八九十]{1,2})年(?:后|之后|过去了|转眼过去|眨眼过去)"
    r"|(?P<next_year>次年|翌年|第二年)"
)

REL_FLIP_TO_ENEMY_RE = re.compile(
    r"(?P<a>[\u4e00-\u9fff]{2,4})与(?P<b>[\u4e00-\u9fff]{2,4})(?:反目成仇|彻底决裂|形同陌路|拔刀相向|视如仇敌)"
)
REL_FLIP_TO_ALLY_RE = re.compile(
    r"(?P<a>[\u4e00-\u9fff]{2,4})与(?P<b>[\u4e00-\u9fff]{2,4})(?:冰释前嫌|重归于好|握手言和|并肩作战|结为生死之交)"
)
CAUSAL_EVIDENCE_RE = re.compile(
    r"因为|由于|得知|发现|目睹|揭穿|背叛|出卖|救了|舍命|道歉|坦白|解释|误会解开|真相大白|血海深仇|杀害"
)

FORESHADOW_SETUP_RE = re.compile(
    r"(?:暗暗记下|留作后手|埋下(?:了)?伏笔|终有一天会派上用场|悄悄藏起|约定[^，。！？\n]{1,10}(?:后再见|重逢|清算))"
    r"[^。！？\n]{0,20}"
)
FORESHADOW_ANCHOR_RE = re.compile(
    r"(?:那[枚把封张块件只个本条]|这[枚把封张块件只个本条]|(?:藏起|收起|埋下|留下)(?:了)?)(?P<anchor>[\u4e00-\u9fff]{2,6})"
)
FORESHADOW_PAYOFF_CUE_RE = re.compile(
    r"终于派上用场|兑现了|应验了|派上了用场|取出|拿出|掏出|揭开|揭晓|真相大白|如约|赴约"
)


def _clean_actor_name(raw: str) -> str:
    cleaned = _LEADING_ADVERB_RE.sub("", (raw or "").strip())
    return cleaned if len(cleaned) >= 2 else (raw or "").strip()


def _parse_cn_or_int(token: str) -> Optional[int]:
    token = (token or "").strip()
    if not token:
        return None
    if token.isdigit():
        return int(token)
    if token == "十":
        return 10
    if "十" in token:
        parts = token.split("十", 1)
        tens = _CN_NUM_MAP.get(parts[0], 1) if parts[0] else 1
        ones = _CN_NUM_MAP.get(parts[1], 0) if parts[1] else 0
        return tens * 10 + ones
    if len(token) == 1 and token in _CN_NUM_MAP:
        return _CN_NUM_MAP[token]
    return None


def audit_age_timeline_consistency(
    chapters_data: Sequence[Tuple[str, str]],
) -> List[Dict[str, Any]]:
    """Track explicit narrative ages & elapsed years (ignoring dialogue/flashback clocks)."""
    first_age: Dict[str, Tuple[int, int, str]] = {}
    cumulative_years = 0
    advisories: List[Dict[str, Any]] = []

    for ch_idx, (ch_name, text) in enumerate(chapters_data, 1):
        for line_no, raw_line in enumerate((text or "").splitlines(), 1):
            line = raw_line.strip()
            if not line or is_figurative_expression(line):
                continue
            narration_only = _DIALOGUE_STRIP_RE.sub("", line)
            is_flashback = bool(_FLASHBACK_LINE_RE.search(narration_only))
            if not is_flashback:
                for em in ELAPSED_YEARS_RE.finditer(narration_only):
                    if em.group("next_year"):
                        cumulative_years += 1
                    else:
                        yrs = _parse_cn_or_int(em.group("years") or "")
                        if yrs and 0 < yrs <= 80:
                            cumulative_years += yrs
            for am in AGE_MENTION_RE.finditer(narration_only):
                actor = _clean_actor_name(am.group("actor"))
                age = _parse_cn_or_int(am.group("age") or "")
                if age is None or age <= 0 or age > 150 or is_flashback:
                    continue
                if actor not in first_age:
                    first_age[actor] = (age, cumulative_years, f"第{ch_idx}章:{line[:40]}")
                else:
                    base_age, base_yr, base_ev = first_age[actor]
                    expected = base_age + (cumulative_years - base_yr)
                    if abs(age - expected) >= 2:
                        advisories.append({
                            "type": "age_timeline_contradiction",
                            "severity": "advisory",
                            "entity": actor,
                            "chapter": ch_idx,
                            "chapter_name": ch_name,
                            "line_no": line_no,
                            "expected_age": expected,
                            "observed_age": age,
                            "elapsed_years": cumulative_years - base_yr,
                            "evidence": [base_ev, f"第{ch_idx}章L{line_no}:{line[:40]}"],
                            "message": (
                                f"年龄推演冲突：角色「{actor}」基准 {base_age} 岁，"
                                f"历经 {cumulative_years - base_yr} 年预期约 {expected} 岁，但第{ch_idx}章写作 {age} 岁"
                            ),
                        })
    return advisories


def audit_causal_chains(
    chapters_data: Sequence[Tuple[str, str]],
) -> List[Dict[str, Any]]:
    """Flag abrupt relationship flips lacking causal events across a cross-chapter window."""
    rel_state: Dict[Tuple[str, str], Tuple[str, int]] = {}
    advisories: List[Dict[str, Any]] = []
    prev_tail_lines: List[str] = []

    for ch_idx, (ch_name, text) in enumerate(chapters_data, 1):
        lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
        for idx, line in enumerate(lines):
            if is_figurative_expression(line):
                continue
            prefix_ctx = prev_tail_lines if idx < 2 else []
            window = " ".join(prefix_ctx + lines[max(0, idx - 2) : min(len(lines), idx + 2)])
            for target_state, pat in (("hostile", REL_FLIP_TO_ENEMY_RE), ("ally", REL_FLIP_TO_ALLY_RE)):
                for m in pat.finditer(line):
                    a = _clean_actor_name(m.group("a"))
                    b = _clean_actor_name(m.group("b"))
                    pair = tuple(sorted((a, b)))
                    prev = rel_state.get(pair)
                    if prev is not None and prev[0] != target_state:
                        if not CAUSAL_EVIDENCE_RE.search(window):
                            advisories.append({
                                "type": "uncaused_relationship_flip",
                                "severity": "advisory",
                                "entities": list(pair),
                                "from_state": prev[0],
                                "to_state": target_state,
                                "chapter": ch_idx,
                                "chapter_name": ch_name,
                                "quote": line[:60],
                                "message": (
                                    f"关系突变缺少因果事件依据：「{pair[0]}」与「{pair[1]}」"
                                    f"由 {prev[0]} 突变为 {target_state}，上下文未见明确触发事件"
                                ),
                            })
                    rel_state[pair] = (target_state, ch_idx)
        prev_tail_lines = lines[-3:]
    return advisories


def track_foreshadowing_payoffs(
    chapters_data: Sequence[Tuple[str, str]],
) -> Dict[str, Any]:
    """Track anchored foreshadowing setups and paragraph-local payoffs; skip unanchored noise."""
    setups: List[Dict[str, Any]] = []
    for ch_idx, (ch_name, text) in enumerate(chapters_data, 1):
        for line_no, raw in enumerate((text or "").splitlines(), 1):
            line = raw.strip()
            if not line or not FORESHADOW_SETUP_RE.search(line):
                continue
            am = FORESHADOW_ANCHOR_RE.search(line)
            anchor = am.group("anchor") if am else ""
            if not anchor:
                continue
            setups.append({
                "setup_chapter": ch_idx,
                "chapter_name": ch_name,
                "line_no": line_no,
                "anchor": anchor,
                "quote": line[:60],
                "paid_off": False,
                "payoff_chapter": None,
            })

    for s in setups:
        for ch_idx, (_, text) in enumerate(chapters_data, 1):
            if ch_idx <= s["setup_chapter"]:
                continue
            for para in (text or "").splitlines():
                if s["anchor"] in para and FORESHADOW_PAYOFF_CUE_RE.search(para):
                    s["paid_off"] = True
                    s["payoff_chapter"] = ch_idx
                    break
            if s["paid_off"]:
                break

    dangling = [
        {
            "type": "dangling_foreshadowing",
            "severity": "advisory",
            "setup_chapter": s["setup_chapter"],
            "anchor": s["anchor"],
            "quote": s["quote"],
            "message": f"第{s['setup_chapter']}章埋下的伏笔「{s['anchor']}」在后续章节尚未回收",
        }
        for s in setups
        if not s["paid_off"] and len(chapters_data) > s["setup_chapter"]
    ]
    return {"setups": setups, "dangling_advisories": dangling}


def _entity_status_at_chapter(info: Dict[str, Any], ch_idx: int) -> Optional[str]:
    """Return entity state as of ch_idx without leaking future transitions, or None if unseen."""
    transitions = [
        t for t in (info.get("transitions") or [])
        if isinstance(t, dict) and isinstance(t.get("chapter"), int)
    ]
    if transitions:
        eligible = [t for t in transitions if int(t["chapter"]) <= ch_idx]
        if not eligible:
            return None
        return str(eligible[-1].get("state") or "active")
    since = info.get("since_chapter")
    if isinstance(since, int) and since <= ch_idx:
        return str(info.get("vital_status") or info.get("current_state") or info.get("status") or "active")
    return None


def build_chapter_snapshots(
    chapters_data: Sequence[Tuple[str, str]],
    state_result: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Build per-chapter immutable state snapshots with zero future-chapter leakage."""
    char_states = state_result.get("character_states") or {}
    item_states = state_result.get("item_states") or {}
    advisories = state_result.get("advisories") or []
    snapshots: List[Dict[str, Any]] = []
    seen_prefix = ""

    for ch_idx, (ch_name, text) in enumerate(chapters_data, 1):
        seen_prefix += "\n" + (text or "")
        char_snap: Dict[str, str] = {}
        for name, info in sorted(char_states.items()):
            if isinstance(info, dict):
                st = _entity_status_at_chapter(info, ch_idx)
                if st is None and name in seen_prefix:
                    st = "alive"
                if st is not None:
                    char_snap[name] = st
        item_snap: Dict[str, str] = {}
        for name, info in sorted(item_states.items()):
            if isinstance(info, dict):
                st = _entity_status_at_chapter(info, ch_idx)
                if st is None and name in seen_prefix:
                    st = "intact"
                if st is not None:
                    item_snap[name] = st
        ch_advs = [a for a in advisories if int(a.get("chapter") or 0) == ch_idx]
        snapshots.append({
            "chapter": ch_idx,
            "chapter_name": ch_name,
            "char_count": len(text),
            "tracked_characters": sorted(char_snap.keys()),
            "character_statuses": char_snap,
            "tracked_items": sorted(item_snap.keys()),
            "item_statuses": item_snap,
            "advisory_count": len(ch_advs),
        })
    return snapshots


def analyze_narrative_state_v2(
    chapters_data: Sequence[Tuple[str, str]],
    state_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Narrative State 2.0 entrypoint (zero-leak snapshots, causal audit, age math, foreshadowing)."""
    age_advs = audit_age_timeline_consistency(chapters_data)
    causal_advs = audit_causal_chains(chapters_data)
    foreshadow = track_foreshadowing_payoffs(chapters_data)
    snapshots = build_chapter_snapshots(chapters_data, state_result or {})
    all_v2_advisories = age_advs + causal_advs + foreshadow["dangling_advisories"]

    return {
        "schema_version": NARRATIVE_V2_SCHEMA_VERSION,
        "chapter_snapshots": snapshots,
        "age_timeline_advisories": age_advs,
        "causal_chain_advisories": causal_advs,
        "foreshadowing": foreshadow,
        "advisories": all_v2_advisories,
    }
