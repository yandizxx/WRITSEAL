#!/usr/bin/env python3
"""WRITSEAL Unified Novel State Core (`ai_fixed/novel_state_core.py`).

Single canonical entry point unifying WRITSEAL's memory, state, semantic, and brief
modules (`novel_memory`, `narrative_state`, `narrative_state_v2`, `semantic_memory`,
`semantic_v3`, `brief_compiler`, and `state_schema`) behind one consistent interface
without breaking backward-compatible module imports.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import (
        chapter_discovery,
        narrative_state,
        narrative_state_v2,
        novel_memory,
        semantic_memory,
        semantic_v3,
        state_schema,
    )
    from .config_loader import get_package_version
else:
    import chapter_discovery  # type: ignore[no-redef]
    import narrative_state  # type: ignore[no-redef]
    import narrative_state_v2  # type: ignore[no-redef]
    import novel_memory  # type: ignore[no-redef]
    import semantic_memory  # type: ignore[no-redef]
    import semantic_v3  # type: ignore[no-redef]
    import state_schema  # type: ignore[no-redef]
    from config_loader import get_package_version  # type: ignore[no-redef]


def load_chapters_sequence(chapters_dir: str | Path) -> List[Tuple[str, str]]:
    """Discover and read chapters in deterministic chapter order."""
    files = chapter_discovery.discover_chapters(str(chapters_dir))
    return [(os.path.basename(p), chapter_discovery.read_chapter_text(p)) for p in files]


def _run_deep_state_analyzers(
    data: List[Tuple[str, str]],
    *,
    chapters_dir: str,
    semantic_cache: Optional[str],
    top_k: int,
    query_text: str,
    unreliable_chapters: Optional[List[int]],
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    sem_graph = semantic_memory.build_semantic_memory(
        chapters_dir=chapters_dir,
        cache_path=semantic_cache,
        top_k=top_k,
        target_chapter=len(data),
        query_text=query_text,
        chapters_data=data,
    )
    ns1 = narrative_state.build_narrative_state(
        data, sem_graph, target_chapter=len(data), unreliable_chapters=unreliable_chapters
    )
    ns2 = narrative_state_v2.analyze_narrative_state_v2(data, state_result=ns1)
    sem3 = semantic_v3.analyze_semantic_v3(data, semantic_mem=sem_graph, state_result=ns1)
    return sem_graph, ns1, ns2, sem3


def audit_chapters_unified(
    chapters_data: Sequence[Tuple[str, str]],
    *,
    strict_ledgers: bool = False,
    include_v1_state: bool = False,
    enable_deep_state: bool = True,
    chapters_dir: str = ".",
    semantic_cache: Optional[str] = None,
    top_k: int = semantic_memory.DEFAULT_TOP_K,
    query_text: str = "",
    unreliable_chapters: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """Run unified continuity, timeline, state-interval, and semantic-conflict audit."""
    data = [(fname, text or "") for fname, text in chapters_data]
    corpus_docs = state_schema.build_chapter_corpus(data)
    has_content = any(bool(text.strip()) for _, text in data)
    mem = novel_memory.extract_memory(chapters_dir, chapters_data=data) if has_content else {}
    nm_rep = novel_memory.check_consistency(mem, strict_ledgers=strict_ledgers) if has_content else {"issues": [], "error_count": 0, "warning_count": 0}

    sem_graph: Dict[str, Any] = {}
    ns1: Dict[str, Any] = {}
    ns2: Dict[str, Any] = {}
    sem3: Dict[str, Any] = {}
    if has_content and (enable_deep_state or include_v1_state):
        sem_graph, ns1, ns2, sem3 = _run_deep_state_analyzers(
            data,
            chapters_dir=chapters_dir,
            semantic_cache=semantic_cache,
            top_k=top_k,
            query_text=query_text,
            unreliable_chapters=unreliable_chapters,
        )

    nm_issues = list(nm_rep.get("issues", []))
    ns1_adv = [a for a in ns1.get("advisories", []) if not a.get("exempted_reason")]
    ns2_adv = list(ns2.get("advisories", []))
    sem_conflicts = list(sem3.get("semantic_conflicts", []))
    alias_map = state_schema.extract_alias_map(sem_graph)
    unified_findings = state_schema.normalize_legacy_findings(
        data, nm_issues, ns2_adv, sem_conflicts, ns1_advisories=ns1_adv, alias_map=alias_map
    )

    detected_types = sorted(
        {str(f["conflict_type"]) for f in unified_findings if f.get("conflict_type")}
    )

    out: Dict[str, Any] = {
        "schema_version": "3.0",
        "version": get_package_version(),
        "chapter_count": len(data),
        "novel_memory": {
            "issue_count": len(nm_issues),
            "error_count": int(nm_rep.get("error_count", 0)),
            "warning_count": int(nm_rep.get("warning_count", 0)),
            "issues": nm_issues,
        },
        "narrative_state": {
            "advisory_count": len(ns1_adv),
            "advisories": ns1_adv,
        },
        "narrative_state_v2": {
            "advisory_count": len(ns2_adv),
            "advisories": ns2_adv,
            "foreshadowing": ns2.get("foreshadowing", {}),
            "chapter_snapshots": ns2.get("chapter_snapshots", []),
        },
        "semantic_v3": {
            "known_character_count": int(sem3.get("known_character_count", 0)),
            "conflict_count": len(sem_conflicts),
            "conflicts": sem_conflicts,
            "entity_state_intervals": sem3.get("entity_state_intervals", {}),
        },
        "chapter_corpus_meta": [{"chapter_index": d["chapter_index"], "file": d["file"], "char_count": d["char_count"], "line_count": len(d["lines"])} for d in corpus_docs],
        "unified_finding_count": len(unified_findings),
        "unified_findings": unified_findings,
        "detected_types": detected_types,
        "total_continuity_alerts": len(nm_issues) + len(ns1_adv) + len(ns2_adv) + len(sem_conflicts),
    }
    if include_v1_state:
        entity_idx = sem_graph.get("entity_index") or sem_graph.get("entities") or {}
        out["legacy_state_summary"] = {
            "semantic_entity_count": len(entity_idx) if isinstance(entity_idx, dict) else 0,
            "narrative_state_advisory_count": len(ns1_adv),
        }
        out["_v1_novel_memory"] = mem
        out["_v1_semantic_graph"] = sem_graph
        out["_v1_narrative_state"] = ns1
        out["_v2_narrative_state"] = ns2
        out["_v3_semantic"] = sem3
    return out


def compile_state_brief(
    chapters_dir: str | Path,
    *,
    next_chapter: Optional[int] = None,
    focus: str = "",
    style: Optional[str] = None,
    top_k: int = 8,
    tail_chars: int = 240,
    author_profile: Optional[str] = None,
    unreliable_chapters: Optional[List[int]] = None,
    scene_mode: Optional[str] = None,
) -> Dict[str, Any]:
    """Compile a bounded next-chapter writing brief through the unified state core."""
    if __package__:
        from . import brief_compiler
    else:
        import brief_compiler  # type: ignore[no-redef]
    return brief_compiler.compile_prewrite_brief(
        str(chapters_dir),
        next_chapter=next_chapter,
        focus=focus,
        top_k=top_k,
        tail_chars=tail_chars,
        author_profile=author_profile,
        style=style,
        unreliable_chapters=unreliable_chapters,
        scene_mode=scene_mode,
    )

# Re-export canonical shared state/parsing primitives from state_schema
is_figurative_expression = state_schema.is_figurative_expression
parse_cn_or_int = state_schema.parse_cn_or_int
split_nonempty_lines = state_schema.split_nonempty_lines
extract_known_entities = state_schema.extract_known_entities
extract_known_characters = state_schema.extract_known_characters
