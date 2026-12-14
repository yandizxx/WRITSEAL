#!/usr/bin/env python3
"""WRITSEAL Semantic Engine 3.0 (v2.12.1): figurative guard, real-schema state
intervals, cross-chapter coreference, evidence anchors, and semantic conflict detection.

Zero external runtime dependencies; all outputs are non-blocking advisories.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

SEMANTIC_V3_SCHEMA_VERSION = "3.0"

# Figurative / simile / idiom patterns that MUST NOT trigger literal state flips
FIGURATIVE_EXPR_RE = re.compile(
    r"(?:像|好像|仿佛|宛如|犹如|好似|如同|似已|简直像|差点|几乎要)"
    r"[^，。！？；\n]{0,12}"
    r"(?:死了一样|死了似的|死去|死人|断气|丧命|身亡|毁了|碎了|丢了魂|置身|沉入|杀死|杀掉)"
    r"|心如死灰|万念俱灰|生不如死|死灰复燃|魂飞魄散|把心丢在|丢了魂|气死了|累死了|笑死了|急死了|吓死了|冻死了|热死了|疼死了"
    r"|(?:寒光|眼神|目光|寂静|沉默|恐惧|羞愧|疲惫)[^，。！？；\n]{0,6}(?:杀死|杀掉|扼死|冻死)"
)

# Explicit day/session anchor + explicit clock unit (prevents bare-digit & cross-day FP)
TIME_LOC_PRESENCE_RE = re.compile(
    r"(?P<time>(?:当晚|次日|那天|同日|翌日|昨晚|今夜|凌晨|正午|午夜|次日清晨|当夜)[零一二三四五六七八九十\d]{1,2}(?:点半?|时|刻))"
    r"[，,\s]{0,3}(?P<actor>[\u4e00-\u9fff]{2,4})"
    r"(?:正|一直|独自|还在|身处|待在|留在|赶到|现身)?(?:在|于)(?P<loc>[\u4e00-\u9fff]{2,8}?)(?:里|内|外|中|旁|前|后|上|下|等|看|写|喝|谈|坐|站|走|查|找|睡|开会|见面|交谈|等候|喝酒|[，。！？；])"
)

# Destructive affirmation vs intact/never-seen denial (excludes negated affirmations)
EVENT_DESTROY_RE = re.compile(
    r"(?<![没未不])(?P<actor>[\u4e00-\u9fff]{2,3}?)(?:亲手|当场|连夜|悄悄|彻底)?(?P<verb>烧毁了|销毁了|撕毁了|砸碎了)(?:那[本封把张件只个块条]|这[本封把张件只个块条])?(?P<obj>[\u4e00-\u9fff]{2,4})"
)
EVENT_INTACT_OR_DENY_RE = re.compile(
    r"(?P<actor>[\u4e00-\u9fff]{2,3}?)(?:从未见过|从未碰过|从未拿到过|根本没见过|压根没碰过)(?:那[本封把张件只个块条]|这[本封把张件只个块条])?(?P<obj>[\u4e00-\u9fff]{2,4})"
    r"|(?P<obj2>[\u4e00-\u9fff]{2,4}?)(?:一直|始终|从来都)?(?:完好无损|毫发无伤|原封不动)"
)

ALIAS_LINK_RE = re.compile(
    r"(?P<canon>[\u4e00-\u9fff]{2,4})[，,（(]?(?:绰号|外号|人称|别名|代号|江湖人称)[“\"「『]?(?P<alias>[\u4e00-\u9fff]{2,5})[”\"」』]?"
)

_PRONOUN_RE = re.compile(r"(?:他|她)(?=[\u4e00-\u9fff]{1,8})")
_NEG_PREFIX_RE = re.compile(r"(?:并没有|并未|没有|从未|压根没|根本没)$")


def is_figurative_expression(clause: str) -> bool:
    """Return True if a clause uses simile/metaphor/hyperbole rather than literal state change."""
    return bool(FIGURATIVE_EXPR_RE.search(clause or ""))


def _split_lines_with_no(text: str) -> List[Tuple[int, str]]:
    return [(idx, ln.strip()) for idx, ln in enumerate((text or "").splitlines(), 1) if ln.strip()]


def _extract_known_characters(semantic_mem: Optional[Dict[str, Any]]) -> List[str]:
    """Extract canonical character names from real semantic_memory output (and fallback dicts)."""
    if not isinstance(semantic_mem, dict):
        return []
    found: List[str] = []
    seen = set()

    sg = semantic_mem.get("semantic_graph")
    if isinstance(sg, dict):
        for node in sg.get("nodes") or []:
            if isinstance(node, dict) and node.get("entity_type") == "character":
                name = str(node.get("id") or node.get("name") or "").strip()
                if name and name not in seen:
                    seen.add(name)
                    found.append(name)

    ent = semantic_mem.get("entities")
    if isinstance(ent, dict):
        for item in ent.get("characters") or []:
            name = str(item.get("name") if isinstance(item, dict) else item).strip()
            if name and name not in seen:
                seen.add(name)
                found.append(name)
    return found


def resolve_cross_chapter_coref(
    chapters_data: Sequence[Tuple[str, str]],
    known_characters: Sequence[str],
) -> Dict[str, Any]:
    """Resolve alias/nickname links and paragraph-local pronouns across chapters."""
    alias_to_canon: Dict[str, str] = {}
    alias_evidence: List[Dict[str, Any]] = []
    pronoun_resolutions: List[Dict[str, Any]] = []
    char_list = [c for c in known_characters if len(c) >= 2]

    for ch_idx, (ch_name, text) in enumerate(chapters_data, 1):
        last_char: Optional[str] = None
        for line_no, line in _split_lines_with_no(text):
            for m in ALIAS_LINK_RE.finditer(line):
                canon = m.group("canon")
                alias = m.group("alias")
                if canon != alias:
                    alias_to_canon[alias] = canon
                    if canon not in char_list:
                        char_list.append(canon)
                    alias_evidence.append({
                        "alias": alias,
                        "canonical": canon,
                        "chapter": ch_idx,
                        "chapter_name": ch_name,
                        "line_no": line_no,
                        "quote": m.group(0),
                    })
            mentioned = [c for c in char_list if c in line]
            if mentioned:
                last_char = mentioned[-1]
            elif last_char and _PRONOUN_RE.search(line):
                pronoun_resolutions.append({
                    "chapter": ch_idx,
                    "chapter_name": ch_name,
                    "line_no": line_no,
                    "resolved_entity": last_char,
                    "quote": line[:48],
                })

    return {
        "alias_map": alias_to_canon,
        "alias_evidence": alias_evidence,
        "pronoun_resolution_count": len(pronoun_resolutions),
        "pronoun_sample": pronoun_resolutions[:20],
    }


def _interval_from_state_entry(name: str, info: Dict[str, Any], end_ch: int) -> Dict[str, Any]:
    transitions = [t for t in (info.get("transitions") or []) if isinstance(t, dict)]
    status = str(
        info.get("vital_status")
        or info.get("current_state")
        or info.get("status")
        or (transitions[-1].get("state") if transitions else "active")
    )
    ch_nums = [int(t["chapter"]) for t in transitions if isinstance(t.get("chapter"), int)]
    start_ch = min(ch_nums) if ch_nums else int(info.get("since_chapter") or info.get("chapter") or 1)
    ev = ""
    if transitions:
        ev = str(transitions[-1].get("evidence") or transitions[-1].get("quote") or "")
    if not ev:
        ev = str(info.get("evidence") or info.get("quote") or "")
    return {
        "entity": name,
        "status": status,
        "start_chapter": start_ch,
        "end_chapter": end_ch,
        "evidence_quote": ev,
    }


def build_entity_state_intervals(
    state_result: Dict[str, Any],
    total_chapters: int,
) -> Dict[str, List[Dict[str, Any]]]:
    """Build [start_chapter, end_chapter] state intervals from real narrative_state output."""
    intervals: Dict[str, List[Dict[str, Any]]] = {"characters": [], "items": [], "locations": []}
    end_ch = max(int(total_chapters), 1)

    for bucket, key in (("characters", "character_states"), ("items", "item_states"), ("locations", "location_states")):
        mapping = state_result.get(key) or {}
        if not isinstance(mapping, dict):
            continue
        for name, info in sorted(mapping.items()):
            if isinstance(info, dict):
                intervals[bucket].append(_interval_from_state_entry(name, info, end_ch))
    return intervals


def _detect_dual_location_conflicts(
    chapters_data: Sequence[Tuple[str, str]],
    known_chars: set,
    alias_map: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    """Detect impossible simultaneous dual-location presence at the same explicit time anchor."""
    if not known_chars:
        return []
    aliases = alias_map or {}
    seen: Dict[Tuple[str, str], Dict[str, Any]] = {}
    conflicts: List[Dict[str, Any]] = []

    for ch_idx, (ch_name, text) in enumerate(chapters_data, 1):
        for line_no, line in _split_lines_with_no(text):
            if is_figurative_expression(line):
                continue
            for m in TIME_LOC_PRESENCE_RE.finditer(line):
                time_tok = m.group("time").strip()
                raw_actor = m.group("actor").strip()
                actor = aliases.get(raw_actor, raw_actor)
                loc = m.group("loc").strip()
                if len(loc) < 2 or actor not in known_chars:
                    continue
                key = (actor, time_tok)
                prev = seen.get(key)
                if prev is None:
                    seen[key] = {
                        "loc": loc,
                        "chapter": ch_idx,
                        "chapter_name": ch_name,
                        "line_no": line_no,
                        "quote": line[:60],
                    }
                elif prev["loc"] != loc and prev["loc"] not in loc and loc not in prev["loc"]:
                    conflicts.append({
                        "type": "simultaneous_dual_location",
                        "severity": "advisory",
                        "entity": actor,
                        "time_anchor": time_tok,
                        "first_location": prev["loc"],
                        "second_location": loc,
                        "evidence": [
                            {"chapter": prev["chapter"], "line_no": prev["line_no"], "quote": prev["quote"]},
                            {"chapter": ch_idx, "line_no": line_no, "quote": line[:60]},
                        ],
                        "message": f"角色「{actor}」在「{time_tok}」同时出现在「{prev['loc']}」与「{loc}」",
                    })
    return conflicts


def _detect_event_version_conflicts(
    chapters_data: Sequence[Tuple[str, str]],
    alias_map: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    """Detect contradictory event versions (destroyed vs later intact/never-seen)."""
    aliases = alias_map or {}
    affirmed: Dict[str, Dict[str, Any]] = {}
    conflicts: List[Dict[str, Any]] = []

    for ch_idx, (ch_name, text) in enumerate(chapters_data, 1):
        for line_no, line in _split_lines_with_no(text):
            if is_figurative_expression(line):
                continue
            for m in EVENT_DESTROY_RE.finditer(line):
                prefix = line[max(0, m.start() - 4) : m.start()]
                if _NEG_PREFIX_RE.search(prefix) or _NEG_PREFIX_RE.search(m.group("actor")):
                    continue
                obj = m.group("obj").strip()
                actor = aliases.get(m.group("actor").strip(), m.group("actor").strip())
                if obj not in affirmed:
                    affirmed[obj] = {
                        "actor": actor,
                        "verb": m.group("verb").strip(),
                        "chapter": ch_idx,
                        "chapter_name": ch_name,
                        "line_no": line_no,
                        "quote": line[:60],
                    }
            for dm in EVENT_INTACT_OR_DENY_RE.finditer(line):
                obj = (dm.group("obj") or dm.group("obj2") or "").strip()
                prev = affirmed.get(obj)
                if not prev or ch_idx < prev["chapter"]:
                    continue
                raw_deny_actor = (dm.group("actor") or "").strip()
                deny_actor = aliases.get(raw_deny_actor, raw_deny_actor)
                if deny_actor and deny_actor != prev["actor"]:
                    continue
                conflicts.append({
                    "type": "contradictory_event_version",
                    "severity": "advisory",
                    "entity": obj,
                    "actor": prev["actor"],
                    "evidence": [
                        {"chapter": prev["chapter"], "line_no": prev["line_no"], "quote": prev["quote"]},
                        {"chapter": ch_idx, "line_no": line_no, "quote": line[:60]},
                    ],
                    "message": (
                        f"事件版本冲突：第{prev['chapter']}章称「{prev['actor']}{prev['verb']}{obj}」，"
                        f"第{ch_idx}章又出现矛盾陈述"
                    ),
                })
    return conflicts


def detect_semantic_conflicts(
    chapters_data: Sequence[Tuple[str, str]],
    known_characters: Optional[Sequence[str]] = None,
    alias_map: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    """Run all Semantic Engine 3.0 conflict detectors with figurative-expression protection."""
    known_set = set(known_characters or [])
    conflicts: List[Dict[str, Any]] = []
    conflicts.extend(_detect_dual_location_conflicts(chapters_data, known_set, alias_map=alias_map))
    conflicts.extend(_detect_event_version_conflicts(chapters_data, alias_map=alias_map))
    return conflicts


def analyze_semantic_v3(
    chapters_data: Sequence[Tuple[str, str]],
    semantic_mem: Optional[Dict[str, Any]] = None,
    state_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified Semantic Engine 3.0 entrypoint (real schema, alias-linked conflicts, figurative guards)."""
    chars = _extract_known_characters(semantic_mem)
    figurative_protected = 0
    for _, text in chapters_data:
        for _, line in _split_lines_with_no(text):
            if is_figurative_expression(line):
                figurative_protected += 1

    coref = resolve_cross_chapter_coref(chapters_data, chars)
    merged_aliases = dict(coref["alias_map"])
    if isinstance(semantic_mem, dict) and isinstance(semantic_mem.get("alias_map"), dict):
        merged_aliases.update(semantic_mem["alias_map"])
    intervals = build_entity_state_intervals(state_result or {}, len(chapters_data))
    conflicts = detect_semantic_conflicts(chapters_data, chars, alias_map=merged_aliases)

    return {
        "schema_version": SEMANTIC_V3_SCHEMA_VERSION,
        "known_character_count": len(chars),
        "coreference": coref,
        "entity_state_intervals": intervals,
        "semantic_conflicts": conflicts,
        "figurative_expressions_protected": figurative_protected,
    }
