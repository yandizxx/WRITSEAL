#!/usr/bin/env python3
"""WRITSEAL v3.0 Unified Novel State Core (`ai_fixed/novel_state_core.py`).

Single canonical entry point unifying WRITSEAL's 6 memory, state, semantic, and brief
modules (`novel_memory`, `narrative_state`, `narrative_state_v2`, `semantic_memory`,
`semantic_v3`, `brief_compiler`) behind one consistent interface without breaking
backward-compatible module imports.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import (
        brief_compiler,
        chapter_discovery,
        narrative_state,
        narrative_state_v2,
        novel_memory,
        semantic_memory,
        semantic_v3,
    )
    from .config_loader import get_package_version
else:
    import brief_compiler  # type: ignore[no-redef]
    import chapter_discovery  # type: ignore[no-redef]
    import narrative_state  # type: ignore[no-redef]
    import narrative_state_v2  # type: ignore[no-redef]
    import novel_memory  # type: ignore[no-redef]
    import semantic_memory  # type: ignore[no-redef]
    import semantic_v3  # type: ignore[no-redef]
    from config_loader import get_package_version  # type: ignore[no-redef]


def load_chapters_sequence(chapters_dir: str | Path) -> List[Tuple[str, str]]:
    """Discover and read chapters in deterministic chapter order."""
    files = chapter_discovery.discover_chapters(str(chapters_dir))
    return [(os.path.basename(p), chapter_discovery.read_chapter_text(p)) for p in files]


def audit_chapters_unified(
    chapters_data: Sequence[Tuple[str, str]],
    *,
    strict_ledgers: bool = False,
    include_v1_state: bool = False,
) -> Dict[str, Any]:
    """Run unified continuity, timeline, state-interval, and semantic-conflict audit."""
    data = list(chapters_data)
    mem = novel_memory.extract_memory(".", chapters_data=data)
    nm_rep = novel_memory.check_consistency(mem, strict_ledgers=strict_ledgers)
    ns2 = narrative_state_v2.analyze_narrative_state_v2(data)
    sem3 = semantic_v3.analyze_semantic_v3(data)

    nm_issues = list(nm_rep.get("issues", []))
    ns2_adv = list(ns2.get("advisories", []))
    sem_conflicts = list(sem3.get("semantic_conflicts", []))

    detected_types = sorted(
        {str(x.get("type")) for x in nm_issues + ns2_adv if x.get("type")}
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
        "narrative_state_v2": {
            "advisory_count": len(ns2_adv),
            "advisories": ns2_adv,
            "foreshadowing": ns2.get("foreshadowing", {}),
        },
        "semantic_v3": {
            "known_character_count": int(sem3.get("known_character_count", 0)),
            "conflict_count": len(sem_conflicts),
            "conflicts": sem_conflicts,
        },
        "detected_types": detected_types,
        "total_continuity_alerts": len(nm_issues) + len(ns2_adv) + len(sem_conflicts),
    }
    if include_v1_state:
        sem_graph = semantic_memory.build_semantic_memory(".", chapters_data=data)
        ns1 = narrative_state.build_narrative_state(data, sem_graph)
        out["legacy_state_summary"] = {
            "semantic_entity_count": len(sem_graph.get("entities", {})),
            "narrative_state_advisory_count": len(ns1.get("advisories", [])),
        }
    return out


def compile_state_brief(
    chapters_dir: str | Path,
    *,
    chapter_target: Optional[str] = None,
    style: Optional[str] = None,
    budget_chars: int = 1800,
) -> Dict[str, Any]:
    """Compile a bounded next-chapter writing brief through the unified state core."""
    return brief_compiler.compile_brief(
        str(chapters_dir),
        chapter_target=chapter_target,
        style=style,
        budget_chars=budget_chars,
    )
