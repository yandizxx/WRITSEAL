#!/usr/bin/env python3
"""WRITSEAL Canonical State & Evidence Protocol (`ai_fixed/state_schema.py`).

Provides deterministic `EntityRef`, `ChapterSnapshot`, `EventTime`, `EvidenceSpan`,
canonical conflict-type normalization, shared chapter line indexing, and `UnifiedFinding`
schemas across `novel_memory`, `narrative_state`, `narrative_state_v2`, and `semantic_v3`.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

_CHAPTER_REF_RE = re.compile(r"第\[?(\d+)\]?章")
_BRACKET_ENTITY_RE = re.compile(r"「([^」]{2,12})」")
_ISO_DATE_RE = re.compile(r"(20\d{2}|19\d{2})[-年/.](\d{1,2})[-月/.](\d{1,2})日?")

CANONICAL_CONFLICT_TYPES: Dict[str, str] = {
    "name_variant": "name_variant",
    "timeline_conflict": "timeline_conflict",
    "store_ledger_regression": "store_ledger_regression",
    "store_status_conflict": "store_status_conflict",
    "deceased_character_active": "deceased_character_active",
    "dead_character_reappearance": "deceased_character_active",
    "simultaneous_dual_location": "simultaneous_dual_location",
    "dual_location_conflict": "simultaneous_dual_location",
    "contradictory_event_version": "contradictory_event_version",
    "age_timeline_conflict": "age_timeline_conflict",
    "age_timeline_contradiction": "age_timeline_conflict",
    "age_conflict": "age_timeline_conflict",
    "causal_chain_gap": "causal_chain_gap",
    "uncaused_relationship_flip": "causal_chain_gap",
    "relationship_flip_unmotivated": "causal_chain_gap",
    "unresolved_foreshadowing": "unresolved_foreshadowing",
    "dangling_foreshadowing": "unresolved_foreshadowing",
    "item_ownership_conflict": "item_ownership_conflict",
    "knowledge_boundary_leak": "knowledge_boundary_leak",
}


def _safe_int(val: Any, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def normalize_conflict_type(raw_type: str) -> str:
    """Map legacy or module-specific conflict names to canonical WRITSEAL conflict types."""
    key = str(raw_type or "continuity_issue").strip().lower()
    return CANONICAL_CONFLICT_TYPES.get(key, key or "continuity_issue")


def build_chapter_corpus(chapters_data: Sequence[Tuple[str, str]]) -> List[Dict[str, Any]]:
    """Pre-split chapter text once for shared consumption across state analyzers."""
    corpus: List[Dict[str, Any]] = []
    for idx, (fname, body) in enumerate(chapters_data, 1):
        text = body or ""
        lines = [(ln_no, ln.strip()) for ln_no, ln in enumerate(text.splitlines(), 1) if ln.strip()]
        corpus.append({
            "chapter_index": idx,
            "file": str(fname or f"ch_{idx:02d}.txt"),
            "char_count": len(text),
            "text": text,
            "lines": lines,
        })
    return corpus


def make_event_time(
    *,
    raw_text: str = "",
    iso_date: str = "",
    chapter_index: int = 0,
) -> Dict[str, Any]:
    """Canonical event time representation extracted from explicit dates or chapter order."""
    resolved_iso = str(iso_date or "").strip()
    if not resolved_iso and raw_text:
        m = _ISO_DATE_RE.search(raw_text)
        if m:
            resolved_iso = f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return {
        "chapter_index": max(0, _safe_int(chapter_index, 0)),
        "iso_date": resolved_iso,
        "raw_anchor": str(raw_text or "")[:64],
    }


def make_chapter_snapshot(
    *,
    chapter_index: int,
    file_name: str,
    char_count: int,
    tracked_characters: Sequence[str],
    character_statuses: Dict[str, str],
    tracked_items: Sequence[str],
    item_statuses: Dict[str, str],
    advisory_count: int = 0,
) -> Dict[str, Any]:
    """Canonical zero-future-leakage per-chapter state snapshot."""
    return {
        "chapter": max(0, _safe_int(chapter_index, 0)),
        "chapter_name": str(file_name or ""),
        "char_count": max(0, _safe_int(char_count, 0)),
        "tracked_characters": sorted({str(c).strip() for c in tracked_characters if c is not None and str(c).strip()}),
        "character_statuses": dict(character_statuses),
        "tracked_items": sorted({str(i).strip() for i in tracked_items if i is not None and str(i).strip()}),
        "item_statuses": dict(item_statuses),
        "advisory_count": max(0, _safe_int(advisory_count, 0)),
    }


def make_entity_id(
    canonical_name: str,
    entity_type: str = "character",
    *,
    alias_map: Optional[Dict[str, str]] = None,
) -> str:
    name = ("" if canonical_name is None else str(canonical_name)).strip()
    if alias_map and name in alias_map and alias_map[name] is not None:
        name = str(alias_map[name]).strip() or name
    etype = ("" if entity_type is None else str(entity_type)).strip().lower()
    raw = f"{etype}::{name}".encode("utf-8")
    return "ent_" + hashlib.sha256(raw).hexdigest()[:10]


def make_entity_ref(
    canonical_name: str,
    *,
    entity_type: str = "character",
    aliases: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    canon = ("" if canonical_name is None else str(canonical_name)).strip()
    alias_list = sorted(
        {str(a).strip() for a in (aliases or []) if a is not None and str(a).strip() and str(a).strip() != canon}
    )
    return {
        "entity_id": make_entity_id(canon, entity_type),
        "canonical_name": canon,
        "entity_type": entity_type,
        "aliases": alias_list,
    }


def make_evidence_span(
    chapter_index: int,
    file_name: str,
    *,
    line: int = 0,
    quote: str = "",
) -> Dict[str, Any]:
    return {
        "chapter_index": max(0, _safe_int(chapter_index, 0)),
        "file": str(file_name or ""),
        "line": max(0, _safe_int(line, 0)),
        "quote": str(quote or "")[:160],
    }


def make_finding_id(
    conflict_type: str,
    file_name: str,
    message: str,
    *,
    chapter_index: int = 0,
    line: int = 0,
) -> str:
    ctype = normalize_conflict_type(conflict_type)
    raw = f"{ctype}::{chapter_index}::{file_name}::{line}::{message}".encode("utf-8")
    return "fnd_" + hashlib.sha256(raw).hexdigest()[:12]


def _parse_str_evidence(ev_text: str, line: int, quote: str) -> Tuple[int, str]:
    cleaned = ev_text.strip()
    m_struct = _STRUCTURED_EVIDENCE_RE.match(cleaned)
    if m_struct:
        if line == 0 and m_struct.group(1):
            line = _safe_int(m_struct.group(1), 0)
        if not quote:
            quote = (m_struct.group(2) or "").strip() or cleaned
    elif not quote:
        quote = cleaned
    return line, quote


def _resolve_evidence(chapters_data: Sequence[Tuple[str, str]], item: Dict[str, Any], msg: str) -> Dict[str, Any]:
    ev_raw = item.get("evidence")
    ev_raw_last = ev_raw[-1] if isinstance(ev_raw, list) and ev_raw else (ev_raw if isinstance(ev_raw, str) else None)
    ev_last = ev_raw_last if isinstance(ev_raw_last, dict) else {}

    ch_idx = item.get("chapter_index") or item.get("chapter") or item.get("setup_chapter") or ev_last.get("chapter") or 0
    idx = _safe_int(ch_idx, 0)
    if idx == 0 and msg:
        m_ch = _CHAPTER_REF_RE.search(msg)
        if m_ch:
            idx = _safe_int(m_ch.group(1), 0)

    fname = str(item.get("file") or ev_last.get("file") or "")
    if not fname and 1 <= idx <= len(chapters_data):
        fname = chapters_data[idx - 1][0]

    raw_line = item.get("line") if item.get("line") is not None else (item.get("line_no") or ev_last.get("line_no") or ev_last.get("line"))
    line = _safe_int(raw_line, 0)
    quote = str(item.get("quote") or ev_last.get("quote") or "")
    if isinstance(ev_raw_last, str) and ev_raw_last:
        line, quote = _parse_str_evidence(ev_raw_last, line, quote)
    return make_evidence_span(idx, fname, line=line, quote=quote)


def _infer_entity_type(conflict_type: str) -> str:
    ct = conflict_type.lower()
    if "store" in ct:
        return "store"
    if "location" in ct:
        return "location"
    if "item" in ct or "foreshadow" in ct:
        return "item"
    return "character"


def make_unified_finding(
    *,
    conflict_type: str,
    severity: str,
    entity_names: Sequence[str],
    evidence: Dict[str, Any],
    message: str,
    source_module: str,
    entity_type: Optional[str] = None,
    event_time: Optional[Dict[str, Any]] = None,
    alias_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    ctype = normalize_conflict_type(conflict_type)
    sev = severity if severity in ("error", "warning", "advisory") else "warning"
    etype = entity_type or _infer_entity_type(ctype)
    ent_ids = sorted(
        {make_entity_id(str(n).strip(), etype, alias_map=alias_map) for n in entity_names if n is not None and str(n).strip()}
    )
    ch_idx = _safe_int(evidence.get("chapter_index", 0), 0)
    etime = event_time or make_event_time(raw_text=message, chapter_index=ch_idx)
    fid = make_finding_id(
        ctype,
        str(evidence.get("file", "")),
        message,
        chapter_index=ch_idx,
        line=_safe_int(evidence.get("line", 0), 0),
    )
    return {
        "finding_id": fid,
        "conflict_type": ctype,
        "severity": sev,
        "source_module": source_module,
        "entity_ids": ent_ids,
        "evidence": evidence,
        "event_time": etime,
        "message": message,
    }


_STRUCTURED_EVIDENCE_RE = re.compile(
    r"^(?:(?:[^\s:：]{1,80}:)?L(\d+)|(?:[^\s:：]{1,80}\.(?:txt|md)))\s*:\s*(.*)$"
)
_SEVERITY_RANK: Dict[str, int] = {"error": 3, "warning": 2, "advisory": 1}
_CROSS_MODULE_DEDUP_TYPES = frozenset({"unresolved_foreshadowing", "deceased_character_active", "timeline_conflict"})
_QUOTED_ANCHOR_RE = re.compile(r"「([^」]{2,24})」")


def _messages_share_anchor(msg_a: str, msg_b: str) -> bool:
    for m in _QUOTED_ANCHOR_RE.finditer(msg_a):
        if m.group(1) in msg_b:
            return True
    for m in _QUOTED_ANCHOR_RE.finditer(msg_b):
        if m.group(1) in msg_a:
            return True
    return False


def _insert_unified_finding(out: List[Dict[str, Any]], seen_ids: set, f: Dict[str, Any]) -> None:
    fid = f["finding_id"]
    if fid in seen_ids:
        return
    ev = f["evidence"]
    ctype = f["conflict_type"]
    source = f["source_module"]
    if ev["chapter_index"] > 0 and ctype in _CROSS_MODULE_DEDUP_TYPES:
        ckey = (ctype, ev["chapter_index"], ev["file"])
        cur_ents = set(f.get("entity_ids") or ())
        for idx_o, prev in enumerate(out):
            pev = prev["evidence"]
            prev_ents = set(prev.get("entity_ids") or ())
            if cur_ents and prev_ents:
                ent_match = bool(cur_ents & prev_ents)
            elif not cur_ents and not prev_ents:
                ent_match = True
            else:
                ent_match = _messages_share_anchor(str(f.get("message", "")), str(prev.get("message", "")))
            if (
                prev["source_module"] != source
                and (prev["conflict_type"], pev["chapter_index"], pev["file"]) == ckey
                and ent_match
            ):
                cur_rank = _SEVERITY_RANK.get(f["severity"], 0)
                prev_rank = _SEVERITY_RANK.get(prev["severity"], 0)
                best_sev = f["severity"] if cur_rank >= prev_rank else prev["severity"]
                if (ev["line"] > 0 and pev["line"] == 0) or (ev["quote"] and not pev["quote"]):
                    seen_ids.discard(prev["finding_id"])
                    seen_ids.add(fid)
                    out[idx_o] = {**f, "severity": best_sev}
                elif cur_rank > prev_rank:
                    out[idx_o] = {**prev, "severity": best_sev}
                return
    seen_ids.add(fid)
    out.append(f)


def normalize_legacy_findings(
    chapters_data: Sequence[Tuple[str, str]],
    nm_issues: Sequence[Dict[str, Any]],
    ns2_advisories: Sequence[Dict[str, Any]],
    sem3_conflicts: Sequence[Dict[str, Any]],
    ns1_advisories: Sequence[Dict[str, Any]] = (),
    alias_map: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    """Normalize findings from state analyzers into one deduplicated canonical list."""
    out: List[Dict[str, Any]] = []
    seen_ids = set()

    def _push(item: Dict[str, Any], source: str, default_sev: str) -> None:
        raw_ctype = str(item.get("type") or item.get("conflict_type") or "continuity_issue")
        ctype = normalize_conflict_type(raw_ctype)
        raw_sev = str(item.get("severity") or default_sev).lower()
        sev = {"high": "error", "medium": "warning", "low": "advisory"}.get(raw_sev, raw_sev)
        msg = str(item.get("message") or item.get("detail") or ctype)
        ev = _resolve_evidence(chapters_data, item, msg)

        entities: List[str] = []
        if isinstance(item.get("entities"), list):
            entities.extend(str(e).strip() for e in item["entities"] if str(e).strip())
        for k in ("character", "actor", "name", "entity"):
            if item.get(k):
                val = str(item[k]).strip()
                if val and val not in entities:
                    entities.append(val)
        if not entities and msg:
            for m in _BRACKET_ENTITY_RE.findall(msg):
                if m not in entities:
                    entities.append(m)

        etype = "character" if (item.get("actor") or item.get("character")) else None
        f = make_unified_finding(
            conflict_type=ctype,
            severity=sev,
            entity_names=entities,
            evidence=ev,
            message=msg,
            source_module=source,
            entity_type=etype,
            alias_map=alias_map,
        )
        _insert_unified_finding(out, seen_ids, f)

    for it in nm_issues:
        _push(it, "novel_memory", "error")
    for it in ns1_advisories:
        _push(it, "narrative_state", "advisory")
    for it in ns2_advisories:
        _push(it, "narrative_state_v2", "advisory")
    for it in sem3_conflicts:
        _push(it, "semantic_v3", "advisory")

    sev_rank = {"error": 0, "warning": 1, "advisory": 2}
    return sorted(
        out,
        key=lambda x: (sev_rank.get(x["severity"], 3), x["evidence"]["chapter_index"], x["finding_id"]),
    )


# --- Canonical shared parsing & entity primitives (single source for v1/v2/v3) ---
FIGURATIVE_EXPR_RE = re.compile(
    r"(?:像|好像|仿佛|宛如|犹如|好似|如同|似已|简直像|差点|几乎要)"
    r"[^，。！？；\n]{0,12}"
    r"(?:死了一样|死了似的|死去|死人|断气|丧命|身亡|毁了|碎了|丢了魂|置身|沉入|杀死|杀掉)"
    r"|心如死灰|万念俱灰|生不如死|死灰复燃|魂飞魄散|把心丢在|丢了魂|气死了|累死了|笑死了|急死了|吓死了|冻死了|热死了|疼死了"
    r"|(?:寒光|眼神|目光|寂静|沉默|恐惧|羞愧|疲惫)[^，。！？；\n]{0,6}(?:杀死|杀掉|扼死|冻死)"
)

_CN_NUM_MAP: Dict[str, int] = {
    "零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}


def is_figurative_expression(clause: str) -> bool:
    """Return True if a clause uses simile/metaphor/hyperbole rather than literal state change."""
    return bool(FIGURATIVE_EXPR_RE.search(clause or ""))


def split_nonempty_lines(text: str) -> List[Tuple[int, str]]:
    """Split text into 1-indexed (line_no, stripped_line) pairs, skipping blank lines."""
    return [(idx, ln.strip()) for idx, ln in enumerate((text or "").splitlines(), 1) if ln.strip()]


def parse_cn_or_int(token: str) -> Optional[int]:
    """Parse ASCII Arabic digits or valid Chinese numerals up to 99."""
    tok = (token or "").strip()
    if not tok:
        return None
    if tok.isascii() and tok.isdigit():
        return int(tok)
    if tok == "十":
        return 10
    if tok.count("十") == 1:
        left, right = tok.split("十", 1)
        tens = 1 if left == "" else _CN_NUM_MAP.get(left)
        ones = 0 if right == "" else _CN_NUM_MAP.get(right)
        if tens is None or ones is None or tens == 10 or ones == 10:
            return None
        return tens * 10 + ones
    if len(tok) == 1 and tok in _CN_NUM_MAP:
        return _CN_NUM_MAP[tok]
    return None


def _append_unique(items: List[str], seen: set, value: str) -> None:
    if value and value not in seen:
        seen.add(value)
        items.append(value)


def _node_visible_at_chapter(node: Dict[str, Any], anchor_ch: Optional[int]) -> bool:
    if anchor_ch is None:
        return True
    return any(int(c) <= anchor_ch for c in (node.get("chapters") or []))


def extract_known_entities(
    semantic_mem: Optional[Dict[str, Any]],
    anchor_ch: Optional[int] = None,
) -> Tuple[List[str], List[str], List[str], Dict[str, str]]:
    """Extract canonical (characters, items, locations, alias_map) from semantic_memory output."""
    if not isinstance(semantic_mem, dict):
        return [], [], [], {}
    sg = semantic_mem.get("semantic_graph")
    sg_dict = sg if isinstance(sg, dict) else {}
    alias_map = extract_alias_map(semantic_mem)
    buckets: Dict[str, Tuple[List[str], set]] = {
        "character": ([], set()),
        "item": ([], set()),
        "location": ([], set()),
    }

    for node in sg_dict.get("nodes") or []:
        if not isinstance(node, dict) or not _node_visible_at_chapter(node, anchor_ch):
            continue
        nid = str(node.get("id") or node.get("name") or "").strip()
        target = buckets.get(str(node.get("entity_type", "character")))
        if target is not None:
            _append_unique(target[0], target[1], nid)

    if anchor_ch is None and isinstance(semantic_mem.get("entities"), dict):
        chars, seen_c = buckets["character"]
        for entry in semantic_mem["entities"].get("characters") or []:
            raw = entry.get("name") if isinstance(entry, dict) else entry
            _append_unique(chars, seen_c, str(raw or "").strip())

    return buckets["character"][0], buckets["item"][0], buckets["location"][0], alias_map


def extract_known_characters(semantic_mem: Optional[Dict[str, Any]]) -> List[str]:
    """Extract canonical character names from semantic_memory output."""
    return extract_known_entities(semantic_mem, anchor_ch=None)[0]


def extract_alias_map(semantic_mem: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """Extract canonical alias_map from semantic_memory output (nested or top-level)."""
    if not isinstance(semantic_mem, dict):
        return {}
    out: Dict[str, str] = {}
    sg = semantic_mem.get("semantic_graph")
    if isinstance(sg, dict) and isinstance(sg.get("alias_map"), dict):
        out.update({str(k): str(v) for k, v in sg["alias_map"].items() if k and v})
    top = semantic_mem.get("alias_map")
    if isinstance(top, dict):
        out.update({str(k): str(v) for k, v in top.items() if k and v})
    return out
