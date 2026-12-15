#!/usr/bin/env python3
"""Zero-dependency Map-Reduce semantic memory, minimal semantic graph & Top-K retriever (v8.9.2).

Pure Python >= 3.10 standard library, offline-first by default.
Provides:
  1. Map stage: deterministic extractive chapter summarization, typed entity extraction
     (character / item / location), and sentence-level relation extraction (co_occurs / dialogue_with / transferred_to / possesses / located_at).
  2. Incremental SHA-256 cache: unchanged chapters hit cache across runs; symlink-safe atomic persistence.
  3. Reduce stage: unambiguous surname-title alias normalization, bounded semantic graph
     (typed nodes + weighted edges), and chronological timeline aggregation.
  4. Top-K active subgraph retrieval: recency + frequency + query-overlap ranking without future leakage.
"""

from __future__ import annotations

import argparse
import hashlib  # noqa: F401 (kept for backward compatibility)
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

if __package__:
    from .chapter_discovery import (
        configure_utf8_stdio,
        count_visible_chars,
        discover_chapters,
        ensure_no_symlink_in_path,
        read_chapter_text,
    )
    from .config_loader import get_package_version
    from . import novel_memory
    from .semantic_extract import (
        ALLOWED_ENTITY_TYPES,
        CLAUSE_SPLIT_RE,
        DIALOGUE_CUE_RE,
        LOCATED_VERB_RE,
        LOCATION_PREFIX_FORBIDDEN,
        LOCATION_RE,
        LOCATION_STOP_PREFIXES,
        LOCATION_SUFFIX_ALT,
        LOCATION_SUFFIXES,
        MAX_EVENT_CHARS,
        MAX_EVENTS_PER_CHAPTER,
        NUMERIC_EVENT_RE,
        POSSESS_VERB_RE,
        SENTENCE_SPLIT_RE,
        TRANSFER_NEGATION_RE,
        TRANSFER_VERB_RE,
        SummarizerFn,
        compute_chapter_digest,
    )
else:
    from chapter_discovery import (  # type: ignore
        configure_utf8_stdio,
        count_visible_chars,
        discover_chapters,
        ensure_no_symlink_in_path,
        read_chapter_text,
    )
    from config_loader import get_package_version  # type: ignore
    import novel_memory  # type: ignore
    from semantic_extract import (  # type: ignore
        ALLOWED_ENTITY_TYPES,
        CLAUSE_SPLIT_RE,
        DIALOGUE_CUE_RE,
        LOCATED_VERB_RE,
        LOCATION_PREFIX_FORBIDDEN,
        LOCATION_RE,
        LOCATION_STOP_PREFIXES,
        LOCATION_SUFFIX_ALT,
        LOCATION_SUFFIXES,
        MAX_EVENT_CHARS,
        MAX_EVENTS_PER_CHAPTER,
        NUMERIC_EVENT_RE,
        POSSESS_VERB_RE,
        SENTENCE_SPLIT_RE,
        TRANSFER_NEGATION_RE,
        TRANSFER_VERB_RE,
        SummarizerFn,
        compute_chapter_digest,
    )

APP_VERSION: str = f"v{get_package_version()}"
SEMANTIC_SCHEMA_VERSION: str = "1.1"
DEFAULT_TOP_K: int = 8
MAX_CACHE_ENTRIES: int = 5000
MAX_ACTIVE_EDGES: int = 10

TITLE_SUFFIXES = (
    "主任", "医生", "老师", "先生", "女士", "小姐", "经理", "教授",
    "局长", "院长", "处长", "科长", "部长", "队长", "警官", "律师",
    "师傅", "老板", "阿姨", "叔叔", "总",
)
TITLE_SUFFIX_RE = re.compile(rf"^([\u4e00-\u9fff])({'|'.join(TITLE_SUFFIXES)})$")
PREFIX_ALIAS_RE = re.compile(r"^[老小]([\u4e00-\u9fff])$")


def make_cache_key(
    sha256: str,
    summary_mode: str = "extractive",
    schema_version: str = SEMANTIC_SCHEMA_VERSION,
    max_events: int = MAX_EVENTS_PER_CHAPTER,
) -> str:
    """Build a versioned cache key that invalidates on content, mode, or max_events changes."""
    return f"{schema_version}:{summary_mode}:e{max_events}:{sha256}"


class SemanticCache:
    """Incremental SHA-256 disk/in-memory cache with symlink-safe atomic persistence and corruption recovery."""

    def __init__(self, cache_path: Optional[str] = None) -> None:
        self.cache_path: Optional[Path] = Path(cache_path) if cache_path else None
        self.entries: Dict[str, Dict[str, Any]] = {}
        self.dirty: bool = False
        self.corrupt_reset: bool = False
        if self.cache_path is not None:
            self._load()

    def _load(self) -> None:
        assert self.cache_path is not None
        ensure_no_symlink_in_path(self.cache_path)
        if not self.cache_path.exists():
            return
        try:
            payload = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            self.corrupt_reset = True
            self.entries = {}
            return
        if (
            not isinstance(payload, dict)
            or payload.get("schema_version") != SEMANTIC_SCHEMA_VERSION
            or not isinstance(payload.get("entries"), dict)
        ):
            self.corrupt_reset = True
            self.entries = {}
            return
        clean: Dict[str, Dict[str, Any]] = {}
        for k, v in payload["entries"].items():
            if isinstance(k, str) and self._is_valid_entry(v):
                clean[k] = v
            else:
                self.corrupt_reset = True
        self.entries = clean

    @staticmethod
    def _is_valid_entry(v: Any) -> bool:
        if not isinstance(v, dict):
            return False
        cc = v.get("char_count")
        if not isinstance(cc, int) or isinstance(cc, bool) or cc < 0:
            return False
        ents = v.get("entities")
        etypes = v.get("entity_types")
        rels = v.get("relations")
        return (
            isinstance(ents, dict)
            and all(isinstance(k, str) and isinstance(cnt, int) and not isinstance(cnt, bool) for k, cnt in ents.items())
            and isinstance(etypes, dict)
            and all(isinstance(k, str) and isinstance(val, str) for k, val in etypes.items())
            and isinstance(rels, list)
            and all(
                isinstance(r, dict)
                and isinstance(r.get("source"), str) and bool(r.get("source"))
                and isinstance(r.get("target"), str) and bool(r.get("target"))
                and isinstance(r.get("relation"), str) and bool(r.get("relation"))
                for r in rels
            )
            and isinstance(v.get("time_anchors"), list)
            and isinstance(v.get("key_events"), list)
        )

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        val = self.entries.get(key)
        if val is None:
            return None
        return json.loads(json.dumps(val, ensure_ascii=False))

    def put(self, key: str, record: Dict[str, Any]) -> None:
        self.entries[key] = json.loads(json.dumps(record, ensure_ascii=False))
        while len(self.entries) > MAX_CACHE_ENTRIES:
            oldest_key = next(iter(self.entries))
            del self.entries[oldest_key]
        self.dirty = True

    def save(self) -> None:
        if not self.dirty or self.cache_path is None:
            return
        ensure_no_symlink_in_path(self.cache_path)
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": SEMANTIC_SCHEMA_VERSION,
            "version": APP_VERSION,
            "entries": self.entries,
        }
        raw = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.cache_path.parent), prefix=".writseal_cache_", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(raw)
            os.replace(tmp_name, self.cache_path)
            self.dirty = False
        except OSError:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise



if __package__:
    from .semantic_extract import (
        CHAR_RECIPIENT_RE,
        ENTITY_VERB_TAILS,
        EXTRA_CHAR_ACTION_RE,
        EXTRA_TRACKED_ITEMS,
        NON_PERSON_BIGRAMS,
        PAIRED_CHAR_RE,
        ROLE_PREFIX_CHAR_RE,
        _apply_custom_summarizer,
        _bump_chapter_edge,
        _extract_chapter_relations,
        _extract_entities,
        _extract_key_events,
        _extract_sentence_transfers,
        _extract_time_anchors,
        _extract_typed_entities,
        _iter_character_spans,
        _merge_custom_entities,
        _normalize_entity_name,
        _record_clause_possesses_and_locations,
        _record_sentence_relations,
        _select_transfer_items,
        map_chapter,
    )
else:
    from semantic_extract import (  # type: ignore
        CHAR_RECIPIENT_RE,
        ENTITY_VERB_TAILS,
        EXTRA_CHAR_ACTION_RE,
        EXTRA_TRACKED_ITEMS,
        NON_PERSON_BIGRAMS,
        PAIRED_CHAR_RE,
        ROLE_PREFIX_CHAR_RE,
        _apply_custom_summarizer,
        _bump_chapter_edge,
        _extract_chapter_relations,
        _extract_entities,
        _extract_key_events,
        _extract_sentence_transfers,
        _extract_time_anchors,
        _extract_typed_entities,
        _iter_character_spans,
        _merge_custom_entities,
        _normalize_entity_name,
        _record_clause_possesses_and_locations,
        _record_sentence_relations,
        _select_transfer_items,
        map_chapter,
    )

def _is_alias_form(name: str) -> Optional[str]:
    """If `name` is a surname+title or 老/小+surname alias, return the surname char; else None."""
    m_title = TITLE_SUFFIX_RE.match(name)
    if m_title:
        return m_title.group(1)
    m_pref = PREFIX_ALIAS_RE.match(name)
    if m_pref:
        return m_pref.group(1)
    return None


def _build_unambiguous_alias_map(character_names: Set[str]) -> Dict[str, str]:
    """Map surname-title / 老X / 小X aliases to a full character name ONLY when unambiguous."""
    full_by_surname: Dict[str, List[str]] = {}
    alias_candidates: List[Tuple[str, str]] = []
    for name in sorted(character_names):
        surname = _is_alias_form(name)
        if surname is not None:
            alias_candidates.append((name, surname))
        elif 2 <= len(name) <= 3:
            full_by_surname.setdefault(name[0], []).append(name)

    alias_map: Dict[str, str] = {}
    for alias, surname in alias_candidates:
        matches = full_by_surname.get(surname, [])
        if len(matches) == 1:
            alias_map[alias] = matches[0]
    return alias_map


def _accumulate_chapter_edges(
    edge_acc: Dict[Tuple[str, str, str], Dict[str, Any]],
    relations: List[Dict[str, Any]],
    alias_map: Dict[str, str],
    ch_idx: int,
) -> None:
    for rel in relations:
        src = alias_map.get(str(rel["source"]), str(rel["source"]))
        tgt = alias_map.get(str(rel["target"]), str(rel["target"]))
        rtype = str(rel["relation"])
        if src == tgt:
            continue
        if rtype in {"co_occurs", "dialogue_with"} and src > tgt:
            src, tgt = tgt, src
        e_rec = edge_acc.setdefault(
            (src, rtype, tgt),
            {
                "source": src,
                "relation": rtype,
                "target": tgt,
                "weight": 0,
                "confidence": str(rel.get("confidence", "medium")),
                "first_chapter": ch_idx,
                "last_chapter": ch_idx,
                "chapters": [],
                "chapter_weights": {},
            },
        )
        w_val = int(rel.get("weight", 1))
        e_rec["weight"] += w_val
        e_rec["chapter_weights"][str(ch_idx)] = int(e_rec["chapter_weights"].get(str(ch_idx), 0)) + w_val
        e_rec["first_chapter"] = min(e_rec["first_chapter"], ch_idx)
        e_rec["last_chapter"] = max(e_rec["last_chapter"], ch_idx)
        if ch_idx not in e_rec["chapters"]:
            e_rec["chapters"].append(ch_idx)
        if rel.get("items"):
            its = e_rec.setdefault("items", [])
            ch_its = e_rec.setdefault("chapter_items", {}).setdefault(str(ch_idx), [])
            for it in rel["items"]:
                if it not in its:
                    its.append(it)
                if it not in ch_its:
                    ch_its.append(it)
        if rel.get("evidence") and not e_rec.get("evidence"):
            e_rec["evidence"] = str(rel["evidence"])


def reduce_book_memory(
    mapped_chapters: List[Dict[str, Any]],
    source_dir: str,
    cache_stats: Dict[str, Any],
) -> Dict[str, Any]:
    """Reduce per-chapter map records into a unified book semantic memory & minimal semantic graph."""
    all_char_names: Set[str] = set()
    global_types: Dict[str, str] = {}
    for rec in mapped_chapters:
        etypes = rec.get("entity_types") or {}
        for name in (rec.get("entities") or {}).keys():
            et = etypes.get(name, "item" if name in novel_memory.TRACKED_ITEMS else "character")
            global_types.setdefault(name, et)
            if et == "character":
                all_char_names.add(name)

    alias_map = _build_unambiguous_alias_map(all_char_names)
    canonical_aliases: Dict[str, Set[str]] = {}
    for alias, canon in alias_map.items():
        canonical_aliases.setdefault(canon, set()).add(alias)

    entity_acc: Dict[str, Dict[str, Any]] = {}
    edge_acc: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    timeline: List[Dict[str, Any]] = []
    total_chars = 0

    for rec in mapped_chapters:
        ch_idx = int(rec["chapter"])
        total_chars += int(rec["char_count"])
        anchors = rec.get("time_anchors") or []
        if anchors:
            timeline.append({"chapter": ch_idx, "file": rec["file"], "anchors": list(anchors)})

        for raw_name, cnt in (rec.get("entities") or {}).items():
            canon = alias_map.get(raw_name, raw_name)
            et = global_types.get(canon, global_types.get(raw_name, "character"))
            entry = entity_acc.setdefault(
                canon,
                {
                    "name": canon,
                    "entity_type": et,
                    "aliases": sorted(canonical_aliases.get(canon, set())),
                    "total_mentions": 0,
                    "first_chapter": ch_idx,
                    "last_chapter": ch_idx,
                    "chapters": [],
                    "chapter_mentions": {},
                },
            )
            c_val = int(cnt)
            entry["total_mentions"] += c_val
            entry["chapter_mentions"][str(ch_idx)] = int(entry["chapter_mentions"].get(str(ch_idx), 0)) + c_val
            entry["first_chapter"] = min(entry["first_chapter"], ch_idx)
            entry["last_chapter"] = max(entry["last_chapter"], ch_idx)
            if ch_idx not in entry["chapters"]:
                entry["chapters"].append(ch_idx)

        _accumulate_chapter_edges(edge_acc, rec.get("relations") or [], alias_map, ch_idx)

    entity_index: Dict[str, Dict[str, Any]] = {}
    graph_nodes: List[Dict[str, Any]] = []
    for name in sorted(entity_acc.keys()):
        ent = entity_acc[name]
        ent["chapters"] = sorted(ent["chapters"])
        ent["chapter_count"] = len(ent["chapters"])
        entity_index[name] = ent
        graph_nodes.append({
            "id": name,
            "entity_type": ent["entity_type"],
            "aliases": ent["aliases"],
            "total_mentions": ent["total_mentions"],
            "first_chapter": ent["first_chapter"],
            "last_chapter": ent["last_chapter"],
            "chapters": ent["chapters"],
        })
    graph_nodes.sort(key=lambda n: (-n["total_mentions"], n["id"]))

    graph_edges: List[Dict[str, Any]] = []
    for e_rec in edge_acc.values():
        e_rec["chapters"] = sorted(e_rec["chapters"])
        graph_edges.append(e_rec)
    graph_edges.sort(key=lambda e: (-e["weight"], -e["last_chapter"], e["relation"], e["source"], e["target"]))

    return {
        "schema_version": SEMANTIC_SCHEMA_VERSION,
        "version": APP_VERSION,
        "source_dir": source_dir,
        "chapter_count": len(mapped_chapters),
        "total_chars": total_chars,
        "cache_stats": cache_stats,
        "chapters": mapped_chapters,
        "entity_index": entity_index,
        "semantic_graph": {
            "node_count": len(graph_nodes),
            "edge_count": len(graph_edges),
            "alias_map": alias_map,
            "nodes": graph_nodes,
            "edges": graph_edges,
        },
        "timeline": timeline,
    }


def slice_book_memory_up_to(book_memory: Dict[str, Any], anchor_ch: int) -> Dict[str, Any]:
    """Re-reduce book memory strictly from chapters <= anchor_ch to guarantee zero future alias/item leakage."""
    ch_count = int(book_memory.get("chapter_count", 0))
    chapters = book_memory.get("chapters") or []
    if anchor_ch >= ch_count or not chapters:
        return book_memory
    past = [c for c in chapters if int(c.get("chapter", 0)) <= anchor_ch]
    if not past or len(past) == len(chapters):
        return book_memory
    return reduce_book_memory(
        past,
        source_dir=str(book_memory.get("source_dir", "")),
        cache_stats=dict(book_memory.get("cache_stats") or {}),
    )


def select_top_k_entities(
    book_memory: Dict[str, Any],
    target_chapter: Optional[int] = None,
    top_k: int = DEFAULT_TOP_K,
    query_text: str = "",
) -> List[Dict[str, Any]]:
    """Rank and return Top-K active entities up to `target_chapter` (zero future leakage)."""
    if top_k <= 0:
        return []
    ch_count = int(book_memory.get("chapter_count", 0))
    if ch_count <= 0:
        return []
    anchor_ch = ch_count if target_chapter is None else max(1, min(int(target_chapter), ch_count))
    scoped_mem = slice_book_memory_up_to(book_memory, anchor_ch)
    entity_index = scoped_mem.get("entity_index") or {}
    ranked: List[Dict[str, Any]] = []

    for name, info in entity_index.items():
        past_chapters = [int(c) for c in info.get("chapters", []) if int(c) <= anchor_ch]
        if not past_chapters:
            continue
        last_seen = max(past_chapters)
        distance = max(0, anchor_ch - last_seen)
        recency = 1.0 / (1.0 + 0.35 * distance)
        ch_map = info.get("chapter_mentions")
        if isinstance(ch_map, dict):
            mentions = sum(int(v) for k, v in ch_map.items() if int(k) <= anchor_ch)
        else:
            mentions = int(info.get("total_mentions", 1))
        freq = math.log1p(mentions)
        aliases = list(info.get("aliases") or [])
        in_query = bool(query_text and (name in query_text or any(a in query_text for a in aliases)))
        query_boost = 2.0 if in_query else 0.0
        score = round(recency * (1.0 + freq) + query_boost, 4)
        ranked.append(
            {
                "name": name,
                "entity_type": info.get("entity_type", "character"),
                "aliases": list(info.get("aliases") or []),
                "score": score,
                "last_seen_chapter": last_seen,
                "total_mentions": mentions,
                "chapters": past_chapters,
                "in_query": in_query,
            }
        )

    ranked.sort(key=lambda item: (-item["score"], -item["last_seen_chapter"], -item["total_mentions"], item["name"]))
    return ranked[:top_k]


def _select_active_edges(
    book_memory: Dict[str, Any],
    active_names: Set[str],
    anchor_ch: int,
    max_edges: int = MAX_ACTIVE_EDGES,
) -> List[Dict[str, Any]]:
    """Select bounded active subgraph edges strictly <= anchor_ch (zero future leakage)."""
    edges = (book_memory.get("semantic_graph") or {}).get("edges") or []
    selected: List[Dict[str, Any]] = []
    for e in edges:
        rtype = e.get("relation")
        if rtype in {"possesses", "located_at"}:
            if e["source"] not in active_names:
                continue
        elif rtype == "transferred_to":
            if e["source"] not in active_names and e["target"] not in active_names:
                continue
        elif e["source"] not in active_names or e["target"] not in active_names:
            continue
        past_ch = [int(c) for c in e.get("chapters", []) if int(c) <= anchor_ch]
        if not past_ch:
            continue
        cw = e.get("chapter_weights")
        if isinstance(cw, dict):
            w = sum(int(v) for k, v in cw.items() if int(k) <= anchor_ch)
        else:
            w = int(e.get("weight", 1))
        item_rec: Dict[str, Any] = {
            "source": e["source"],
            "relation": e["relation"],
            "target": e["target"],
            "weight": w,
            "confidence": e.get("confidence", "medium"),
            "last_seen_chapter": max(past_ch),
            "chapters": past_ch,
        }
        ch_items_map = e.get("chapter_items")
        if isinstance(ch_items_map, dict):
            scoped_items: List[str] = []
            for ck, ilist in sorted(ch_items_map.items(), key=lambda kv: int(kv[0])):
                if int(ck) <= anchor_ch:
                    for it in ilist:
                        if it not in scoped_items:
                            scoped_items.append(it)
            if scoped_items:
                item_rec["items"] = scoped_items
        elif e.get("items"):
            item_rec["items"] = list(e["items"])
        if e.get("evidence"):
            item_rec["evidence"] = e["evidence"]
        selected.append(item_rec)
    selected.sort(key=lambda x: (-x["last_seen_chapter"], -x["weight"], x["relation"], x["source"], x["target"]))
    return selected[:max_edges]


def build_context_window(
    book_memory: Dict[str, Any],
    target_chapter: Optional[int] = None,
    top_k: int = DEFAULT_TOP_K,
    query_text: str = "",
    recent_chapters: int = 3,
) -> Dict[str, Any]:
    """Assemble a token-bounded context window for `target_chapter` (Top-K entities + subgraph edges + recent summaries)."""
    ch_count = int(book_memory.get("chapter_count", 0))
    anchor_ch = ch_count if target_chapter is None else max(1, min(int(target_chapter), ch_count))
    scoped_mem = slice_book_memory_up_to(book_memory, anchor_ch)
    active_entities = select_top_k_entities(
        scoped_mem, target_chapter=anchor_ch, top_k=top_k, query_text=query_text
    )
    active_names = {e["name"] for e in active_entities}
    active_edges = _select_active_edges(scoped_mem, active_names, anchor_ch)
    past = [c for c in (book_memory.get("chapters") or []) if int(c["chapter"]) <= anchor_ch]
    window = past[-max(1, recent_chapters) :] if past else []
    return {
        "target_chapter": anchor_ch,
        "top_k": top_k,
        "active_entities": active_entities,
        "active_edges": active_edges,
        "recent_chapters": [
            {
                "chapter": c["chapter"],
                "file": c["file"],
                "time_anchors": c["time_anchors"],
                "key_events": c["key_events"],
            }
            for c in window
        ],
    }


def format_semantic_context(context_window: Dict[str, Any], max_chars: int = 800) -> str:
    """Format a bounded, human/LLM-readable semantic graph summary for Evaluator preflight."""
    lines: List[str] = []
    ents = context_window.get("active_entities") or []
    if ents:
        ent_bits = []
        for e in ents:
            tag = e.get("entity_type", "character")[0].upper()
            alias_s = f"(别名:{'/'.join(e['aliases'])})" if e.get("aliases") else ""
            ent_bits.append(f"[{tag}]{e['name']}{alias_s}×{e['total_mentions']}")
        lines.append("活跃实体: " + "、".join(ent_bits))

    edges = context_window.get("active_edges") or []
    if edges:
        rel_labels = {"co_occurs": "同框", "dialogue_with": "对话", "possesses": "持有", "located_at": "位于", "transferred_to": "转交"}
        edge_bits = []
        for e in edges[:6]:
            r_lbl = rel_labels.get(e["relation"], e["relation"])
            if e["relation"] == "transferred_to" and e.get("items"):
                r_lbl = f"转交[{','.join(e['items'])}]"
            edge_bits.append(f"{e['source']}-{r_lbl}->{e['target']}(×{e['weight']})")
        lines.append("核心关系: " + "；".join(edge_bits))

    recent = context_window.get("recent_chapters") or []
    for ch in recent[-2:]:
        ev = " / ".join((ch.get("key_events") or [])[:2])
        if ev:
            lines.append(f"Ch.{ch['chapter']}({ch['file']}): {ev}")

    out = "\n".join(lines).strip()
    if len(out) > max_chars:
        out = out[: max_chars - 1] + "…"
    return out


def build_semantic_memory(
    chapters_dir: str,
    cache_path: Optional[str] = None,
    top_k: int = DEFAULT_TOP_K,
    target_chapter: Optional[int] = None,
    query_text: str = "",
    max_events: int = MAX_EVENTS_PER_CHAPTER,
    summarizer: Optional[SummarizerFn] = None,
    summary_mode: Optional[str] = None,
    chapters_data: Optional[List[Tuple[str, str]]] = None,
    extra_locations: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Run full Map-Reduce semantic memory & minimal graph build with SHA-256 incremental caching."""
    if top_k < 1:
        raise ValueError(f"--top-k 必须为正整数（>= 1），实际为: {top_k}")
    if chapters_data is None:
        files = discover_chapters(chapters_dir, require_non_empty=True)
        loaded: List[Tuple[str, str]] = [(os.path.basename(fp), read_chapter_text(fp)) for fp in files]
    else:
        if not chapters_data:
            raise FileNotFoundError(f"目录内未找到有效章节文件: {chapters_dir}")
        loaded = list(chapters_data)

    cache = SemanticCache(cache_path=cache_path)
    bypass_cache = False
    if summarizer is not None:
        if summary_mode:
            eff_mode = f"custom:{summary_mode}"
        else:
            eff_mode = f"custom:{getattr(summarizer, '__qualname__', type(summarizer).__name__)}"
            bypass_cache = True
    else:
        eff_mode = summary_mode or "extractive"
    if extra_locations:
        loc_sig = hashlib.sha256("|".join(sorted(str(x).strip() for x in extra_locations)).encode("utf-8")).hexdigest()[:8]
        eff_mode = f"{eff_mode}:loc-{loc_sig}"

    mapped: List[Dict[str, Any]] = []
    hits = 0
    misses = 0
    total_visible = 0

    for ch_idx, (fname, text) in enumerate(loaded, 1):
        total_visible += count_visible_chars(text)
        digest = compute_chapter_digest(text)
        key = make_cache_key(digest, summary_mode=eff_mode, max_events=max_events)
        cached = None if bypass_cache else cache.get(key)
        if cached is not None:
            cached["chapter"] = ch_idx
            cached["file"] = fname
            mapped.append(cached)
            hits += 1
        else:
            rec = map_chapter(ch_idx, fname, text, max_events=max_events, summarizer=summarizer, extra_locations=extra_locations)
            if not bypass_cache:
                cache.put(key, rec)
            mapped.append(rec)
            misses += 1

    if total_visible == 0:
        raise ValueError(f"章节目录所有文件均为空白（0 字）: {chapters_dir}")

    cache.save()
    total_ops = hits + misses
    cache_stats = {
        "cache_path": str(cache.cache_path) if cache.cache_path else None,
        "hits": hits,
        "misses": misses,
        "hit_rate": round(hits / total_ops, 4) if total_ops else 0.0,
        "corrupt_reset": cache.corrupt_reset,
    }
    book_mem = reduce_book_memory(mapped, os.path.basename(os.path.abspath(chapters_dir)), cache_stats)
    book_mem["context_window"] = build_context_window(
        book_mem, target_chapter=target_chapter, top_k=top_k, query_text=query_text
    )
    return book_mem


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="semantic-memory",
        description="WRITSEAL Map-Reduce semantic memory & minimal semantic graph builder with SHA-256 cache.",
    )
    p.add_argument("--dir", required=True, help="Directory containing chapter .txt/.md files.")
    p.add_argument("--cache", default=None, help="Optional JSON path for incremental SHA-256 chapter cache.")
    p.add_argument("--top-k", type=int, default=DEFAULT_TOP_K, help="Max active entities to retrieve (default: 8).")
    p.add_argument("--target-chapter", type=int, default=None, help="Anchor chapter index for Top-K retrieval.")
    p.add_argument("--query", default="", help="Optional query text to boost matching active entities.")
    p.add_argument("--json", action="store_true", help="Emit structured JSON output.")
    p.add_argument("--out", default=None, help="Optional output file path for JSON report.")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    configure_utf8_stdio()
    args = build_parser().parse_args(argv)
    try:
        report = build_semantic_memory(
            chapters_dir=args.dir,
            cache_path=args.cache,
            top_k=args.top_k,
            target_chapter=args.target_chapter,
            query_text=args.query,
        )
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"semantic-memory error: {exc}", file=sys.stderr)
        return 2

    if args.out:
        out_p = Path(args.out)
        tmp_out: Optional[str] = None
        try:
            ensure_no_symlink_in_path(out_p)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_out = tempfile.mkstemp(dir=str(out_p.parent), prefix=".writseal_sem_", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
            os.replace(tmp_out, out_p)
        except (ValueError, OSError) as exc:
            if tmp_out:
                try:
                    os.unlink(tmp_out)
                except OSError:
                    pass
            print(f"semantic-memory error: {exc}", file=sys.stderr)
            return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        cs = report["cache_stats"]
        cw = report["context_window"]
        sg = report["semantic_graph"]
        names = ", ".join(e["name"] for e in cw["active_entities"]) or "(none)"
        print(f"=== WRITSEAL SEMANTIC MEMORY ({report['version']}, schema {report['schema_version']}) ===")
        print(
            f"Chapters: {report['chapter_count']} | Chars: {report['total_chars']} | "
            f"Graph: {sg['node_count']} nodes / {sg['edge_count']} edges | "
            f"Cache: {cs['hits']} hits / {cs['misses']} misses ({cs['hit_rate']:.0%})"
        )
        print(f"Top-{cw['top_k']} Active Entities (<= Ch.{cw['target_chapter']}): {names}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
