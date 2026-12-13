#!/usr/bin/env python3
"""Zero-dependency Map-Reduce semantic memory, SHA-256 cache & Top-K entity retriever (v8.9.0).

Pure Python >= 3.10 standard library, offline-first by default.
Provides:
  1. Map stage: deterministic extractive chapter summarization (or pluggable summarizer hook).
  2. Incremental SHA-256 cache: unchanged chapters hit cache across runs; atomic disk persistence.
  3. Reduce stage: bounded book-level entity index and chronological timeline aggregation.
  4. Top-K active entity retrieval: recency + frequency + query-overlap ranking without future leakage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

if __package__:
    from .chapter_discovery import count_visible_chars, discover_chapters
    from .config_loader import get_package_version
    from . import novel_memory
else:
    from chapter_discovery import count_visible_chars, discover_chapters  # type: ignore
    from config_loader import get_package_version  # type: ignore
    import novel_memory  # type: ignore

APP_VERSION: str = f"v{get_package_version()}"
SEMANTIC_SCHEMA_VERSION: str = "1.0"
DEFAULT_TOP_K: int = 8
MAX_EVENTS_PER_CHAPTER: int = 3
MAX_EVENT_CHARS: int = 120
MAX_CACHE_ENTRIES: int = 5000

SENTENCE_SPLIT_RE = re.compile(r"[\n。！？!?]+")
NUMERIC_EVENT_RE = re.compile(r"\d+(?:\.\d+)?(?:万|亿|元|家|岁|年|月|日|天|次|层|米)")

SummarizerFn = Callable[[int, str, str], Dict[str, Any]]


def compute_chapter_digest(text: str) -> str:
    """Return deterministic SHA-256 hex digest of UTF-8 chapter text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_cache_key(
    sha256: str,
    summary_mode: str = "extractive",
    schema_version: str = SEMANTIC_SCHEMA_VERSION,
    max_events: int = MAX_EVENTS_PER_CHAPTER,
) -> str:
    """Build a versioned cache key that invalidates on content, mode, or max_events changes."""
    return f"{schema_version}:{summary_mode}:e{max_events}:{sha256}"


def _read_text(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


class SemanticCache:
    """Incremental SHA-256 disk/in-memory cache with atomic persistence and corruption recovery."""

    def __init__(self, cache_path: Optional[str] = None) -> None:
        self.cache_path: Optional[Path] = Path(cache_path) if cache_path else None
        self.entries: Dict[str, Dict[str, Any]] = {}
        self.dirty: bool = False
        self.corrupt_reset: bool = False
        if self.cache_path is not None:
            self._load()

    def _load(self) -> None:
        assert self.cache_path is not None
        if os.path.islink(str(self.cache_path)):
            raise ValueError(f"Refusing to read symlink cache path: {self.cache_path}")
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
            if isinstance(k, str) and isinstance(v, dict):
                clean[k] = v
        self.entries = clean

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
        if os.path.islink(str(self.cache_path)):
            raise ValueError(f"Refusing to write symlink cache path: {self.cache_path}")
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


ENTITY_VERB_TAILS = novel_memory.NAME_VERB_TAILS | set("拿提拎扛放合开关带")


def _normalize_entity_name(raw: str) -> str:
    name = raw.strip()
    if len(name) == 3 and name[-1] in ENTITY_VERB_TAILS:
        name = name[:-1]
    return name


def _extract_entities(text: str) -> Dict[str, int]:
    """Extract deterministic character & tracked-item mention counts for a chapter."""
    counts: Dict[str, int] = {}
    for rx in (novel_memory.NAME_WITH_ACTION_RE, novel_memory.TITLE_NAME_RE, novel_memory.VOCATIVE_RE):
        for m in rx.finditer(text):
            name = _normalize_entity_name(m.group(1))
            if len(name) < 2 or name in novel_memory.STOP_NAMES:
                continue
            counts[name] = counts.get(name, 0) + 1
    for item in novel_memory.TRACKED_ITEMS:
        occ = text.count(item)
        if occ > 0:
            counts[item] = counts.get(item, 0) + occ
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def _extract_time_anchors(text: str) -> List[str]:
    seen: List[str] = []
    for m in novel_memory.TIME_ANCHOR_RE.finditer(text):
        tok = m.group(1).strip()
        if tok and tok not in seen:
            seen.append(tok)
    return seen


def _extract_key_events(
    text: str,
    entities: Dict[str, int],
    time_anchors: List[str],
    max_events: int = MAX_EVENTS_PER_CHAPTER,
) -> List[str]:
    """Select up to `max_events` high-signal sentences in narrative order."""
    if max_events <= 0:
        return []
    raw_sents = [s.strip() for s in SENTENCE_SPLIT_RE.split(text) if s.strip()]
    if not raw_sents:
        return []
    scored: List[Tuple[float, int, str]] = []
    entity_names = list(entities.keys())
    for idx, sent in enumerate(raw_sents):
        if len(sent) < 8:
            continue
        ent_hits = sum(1 for name in entity_names if name in sent)
        time_hits = sum(1 for anc in time_anchors if anc in sent)
        num_hits = len(NUMERIC_EVENT_RE.findall(sent))
        len_bonus = 0.5 if 15 <= len(sent) <= MAX_EVENT_CHARS else 0.0
        score = 2.0 * ent_hits + 2.0 * time_hits + 1.5 * num_hits + len_bonus
        if idx == 0:
            score += 0.25
        scored.append((score, idx, sent))
    if not scored:
        fallback = raw_sents[0]
        return [fallback[:MAX_EVENT_CHARS]]
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = sorted(scored[:max_events], key=lambda item: item[1])
    events: List[str] = []
    for _, _, sent in chosen:
        clipped = sent if len(sent) <= MAX_EVENT_CHARS else sent[: MAX_EVENT_CHARS - 1] + "…"
        events.append(clipped)
    return events


def _apply_custom_summarizer(
    summarizer: SummarizerFn,
    chapter_index: int,
    file_name: str,
    text: str,
    base_entities: Dict[str, int],
    base_anchors: List[str],
    max_events: int,
) -> Tuple[Dict[str, int], List[str], List[str]]:
    res = summarizer(chapter_index, file_name, text)
    if not isinstance(res, dict):
        raise ValueError("Custom summarizer must return a dict.")
    events_raw = res.get("key_events", [])
    if not isinstance(events_raw, list) or not all(isinstance(x, str) for x in events_raw):
        raise ValueError("Custom summarizer `key_events` must be a list of strings.")
    events = [x.strip()[:MAX_EVENT_CHARS] for x in events_raw if x.strip()][: max(1, max_events)]
    entities = dict(base_entities)
    extra_ents = res.get("entities")
    if isinstance(extra_ents, dict):
        for k, v in extra_ents.items():
            if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v > 0:
                entities[k] = max(entities.get(k, 0), v)
    anchors = list(base_anchors)
    extra_anchors = res.get("time_anchors")
    if isinstance(extra_anchors, list):
        for a in extra_anchors:
            if isinstance(a, str) and a.strip() and a.strip() not in anchors:
                anchors.append(a.strip())
    return dict(sorted(entities.items(), key=lambda kv: (-kv[1], kv[0]))), anchors, events


def map_chapter(
    chapter_index: int,
    file_name: str,
    text: str,
    max_events: int = MAX_EVENTS_PER_CHAPTER,
    summarizer: Optional[SummarizerFn] = None,
) -> Dict[str, Any]:
    """Map a single chapter into a compact, deterministic semantic summary record."""
    digest = compute_chapter_digest(text)
    entities = _extract_entities(text)
    time_anchors = _extract_time_anchors(text)
    if summarizer is not None:
        entities, time_anchors, key_events = _apply_custom_summarizer(
            summarizer, chapter_index, file_name, text, entities, time_anchors, max_events
        )
        mode = "custom"
    else:
        key_events = _extract_key_events(text, entities, time_anchors, max_events=max_events)
        mode = "extractive"
    return {
        "chapter": chapter_index,
        "file": file_name,
        "sha256": digest,
        "char_count": count_visible_chars(text),
        "summary_mode": mode,
        "entities": entities,
        "time_anchors": time_anchors,
        "key_events": key_events,
    }


def reduce_book_memory(
    mapped_chapters: List[Dict[str, Any]],
    source_dir: str,
    cache_stats: Dict[str, Any],
) -> Dict[str, Any]:
    """Reduce per-chapter map records into a unified book semantic memory index."""
    entity_acc: Dict[str, Dict[str, Any]] = {}
    timeline: List[Dict[str, Any]] = []
    total_chars = 0

    for rec in mapped_chapters:
        ch_idx = int(rec["chapter"])
        total_chars += int(rec["char_count"])
        anchors = rec.get("time_anchors") or []
        if anchors:
            timeline.append({"chapter": ch_idx, "file": rec["file"], "anchors": list(anchors)})
        for name, cnt in (rec.get("entities") or {}).items():
            entry = entity_acc.setdefault(
                name,
                {
                    "name": name,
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

    entity_index: Dict[str, Dict[str, Any]] = {}
    for name in sorted(entity_acc.keys()):
        ent = entity_acc[name]
        ent["chapters"] = sorted(ent["chapters"])
        ent["chapter_count"] = len(ent["chapters"])
        entity_index[name] = ent

    return {
        "schema_version": SEMANTIC_SCHEMA_VERSION,
        "version": APP_VERSION,
        "source_dir": source_dir,
        "chapter_count": len(mapped_chapters),
        "total_chars": total_chars,
        "cache_stats": cache_stats,
        "chapters": mapped_chapters,
        "entity_index": entity_index,
        "timeline": timeline,
    }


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
    entity_index = book_memory.get("entity_index") or {}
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
        in_query = bool(query_text and name in query_text)
        query_boost = 2.0 if in_query else 0.0
        score = round(recency * (1.0 + freq) + query_boost, 4)
        ranked.append(
            {
                "name": name,
                "score": score,
                "last_seen_chapter": last_seen,
                "total_mentions": mentions,
                "chapters": past_chapters,
                "in_query": in_query,
            }
        )

    ranked.sort(key=lambda item: (-item["score"], -item["last_seen_chapter"], -item["total_mentions"], item["name"]))
    return ranked[:top_k]


def build_context_window(
    book_memory: Dict[str, Any],
    target_chapter: Optional[int] = None,
    top_k: int = DEFAULT_TOP_K,
    query_text: str = "",
    recent_chapters: int = 3,
) -> Dict[str, Any]:
    """Assemble a token-bounded context window for `target_chapter` (Top-K entities + recent summaries)."""
    ch_count = int(book_memory.get("chapter_count", 0))
    anchor_ch = ch_count if target_chapter is None else max(1, min(int(target_chapter), ch_count))
    active_entities = select_top_k_entities(
        book_memory, target_chapter=anchor_ch, top_k=top_k, query_text=query_text
    )
    past = [c for c in (book_memory.get("chapters") or []) if int(c["chapter"]) <= anchor_ch]
    window = past[-max(1, recent_chapters) :] if past else []
    return {
        "target_chapter": anchor_ch,
        "top_k": top_k,
        "active_entities": active_entities,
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


def build_semantic_memory(
    chapters_dir: str,
    cache_path: Optional[str] = None,
    top_k: int = DEFAULT_TOP_K,
    target_chapter: Optional[int] = None,
    query_text: str = "",
    max_events: int = MAX_EVENTS_PER_CHAPTER,
    summarizer: Optional[SummarizerFn] = None,
) -> Dict[str, Any]:
    """Run full Map-Reduce semantic memory build with SHA-256 incremental caching."""
    files = discover_chapters(chapters_dir, require_non_empty=True)
    cache = SemanticCache(cache_path=cache_path)
    summary_mode = (
        f"custom:{getattr(summarizer, '__qualname__', type(summarizer).__name__)}"
        if summarizer is not None
        else "extractive"
    )

    mapped: List[Dict[str, Any]] = []
    hits = 0
    misses = 0
    total_visible = 0

    for ch_idx, fpath in enumerate(files, 1):
        fname = os.path.basename(fpath)
        text = _read_text(fpath)
        total_visible += count_visible_chars(text)
        digest = compute_chapter_digest(text)
        key = make_cache_key(digest, summary_mode=summary_mode, max_events=max_events)
        cached = cache.get(key)
        if cached is not None:
            cached["chapter"] = ch_idx
            cached["file"] = fname
            mapped.append(cached)
            hits += 1
        else:
            rec = map_chapter(ch_idx, fname, text, max_events=max_events, summarizer=summarizer)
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
        description="WRITSEAL Map-Reduce semantic memory builder with SHA-256 cache & Top-K entity retrieval.",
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
    args = build_parser().parse_args(argv)
    try:
        report = build_semantic_memory(
            chapters_dir=args.dir,
            cache_path=args.cache,
            top_k=args.top_k,
            target_chapter=args.target_chapter,
            query_text=args.query,
        )
    except (OSError, ValueError) as exc:
        print(f"semantic-memory error: {exc}", file=sys.stderr)
        return 2

    if args.out:
        out_p = Path(args.out)
        if os.path.islink(str(out_p)):
            print(f"semantic-memory error: Refusing to write symlink output path: {out_p}", file=sys.stderr)
            return 2
        out_p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_out = tempfile.mkstemp(dir=str(out_p.parent), prefix=".writseal_sem_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
            os.replace(tmp_out, out_p)
        except OSError as exc:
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
        names = ", ".join(e["name"] for e in cw["active_entities"]) or "(none)"
        print(f"=== WRITSEAL SEMANTIC MEMORY ({report['version']}) ===")
        print(
            f"Chapters: {report['chapter_count']} | Chars: {report['total_chars']} | "
            f"Cache: {cs['hits']} hits / {cs['misses']} misses ({cs['hit_rate']:.0%})"
        )
        print(f"Top-{cw['top_k']} Active Entities (<= Ch.{cw['target_chapter']}): {names}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
