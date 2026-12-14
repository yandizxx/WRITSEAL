#!/usr/bin/env python3
"""30-Chapter Cross-Chapter Conflict-Injection Benchmark (`writseal longform-bench`).

Regression lock for WRITSEAL's long-form memory & continuity layers (`novel_memory`,
`narrative_state_v2`, `semantic_v3`) before `v3.0` Novel State Core consolidation:
  1. Clean 30-chapter control (`clean_30ch`): verifies 0 false-positive conflict alerts.
  2. Cross-chapter conflict-injected 30-chapter suite (`injected_30ch`): plants 4 distinct
     long-range conflicts across Ch01-Ch29 and measures full-book WRITSEAL recall vs. a
     naive sliding-window baseline (`--window-size`, default 5 chapters).
  3. Optional `--chapters-dir`: audits any external multi-chapter directory across all 3 layers.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import chapter_discovery, novel_state_core
    from .config_loader import get_package_version
else:
    import chapter_discovery  # type: ignore[no-redef]
    import novel_state_core  # type: ignore[no-redef]
    from config_loader import get_package_version  # type: ignore[no-redef]


def build_clean_30ch_corpus() -> List[Tuple[str, str]]:
    """Generate a clean 30-chapter chronological control corpus with zero planted conflicts."""
    chapters: List[Tuple[str, str]] = []
    for i in range(1, 31):
        txt = (
            f"第{i}章：2024年5月{i}日，沈砚在城南老巷整理旧书铺。"
            f"上午他清点书架与账本，午后街坊张伯路过打了个招呼，两人聊起下月初一的旧书展筹备进度。"
            f"窗外槐树影子斜斜落在青石阶上，傍晚他锁好木门步行回家。"
        )
        chapters.append((f"ch_{i:02d}.txt", txt))
    return chapters


def build_injected_30ch_corpus() -> Tuple[List[Tuple[str, str]], List[str]]:
    """Generate a 30-chapter corpus with 4 cross-chapter conflicts planted across Ch01-Ch29."""
    chapters = build_clean_30ch_corpus()
    chapters[0] = (
        "ch_01.txt",
        "第1章：2024年5月1日，连锁面馆品牌青禾面坊的第6家直营店刚刚挂牌营业。"
        "沈砚在城南老巷整理旧书铺，林疏影把一枚缺角铜钥匙锁进铁皮盒，叮嘱他务必保管好。",
    )
    chapters[24] = (
        "ch_25.txt",
        "第25章：2024年5月10日，总部盘点季度台账时，公告里却写着原本4家门店维持运营。",
    )
    chapters[26] = (
        "ch_27.txt",
        "第27章：2024年5月27日，林舒影在柜台前翻看账本，屋外槐花落了一地。",
    )
    chapters[28] = (
        "ch_29.txt",
        "第29章：2024年5月29日，青禾面坊的第8家直营店仍在筹备中、尚未开业，同一份简报却写着8家直营店在营运转。",
    )
    expected_types = [
        "name_variant",
        "store_ledger_regression",
        "store_status_conflict",
        "timeline_conflict",
    ]
    return chapters, expected_types


def _audit_chapters(chapters_data: Sequence[Tuple[str, str]]) -> Dict[str, Any]:
    """Delegate continuity/state audit to the unified v3.0 Novel State Core."""
    u = novel_state_core.audit_chapters_unified(chapters_data)
    return {
        "chapter_count": u["chapter_count"],
        "novel_memory_issue_count": u["novel_memory"]["issue_count"],
        "narrative_state_v2_advisory_count": u["narrative_state_v2"]["advisory_count"],
        "semantic_v3_conflict_count": u["semantic_v3"]["conflict_count"],
        "detected_types": u["detected_types"],
    }


def run_30ch_benchmark(
    *,
    window_size: int = 5,
    chapters_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run the 30-chapter clean control + conflict-injection + sliding-window comparison."""
    if window_size < 1:
        raise ValueError(f"window_size must be >= 1, got {window_size}")
    t0 = time.perf_counter()

    clean_corpus = build_clean_30ch_corpus()
    clean_res = _audit_chapters(clean_corpus)
    clean_total_alerts = (
        clean_res["novel_memory_issue_count"] + clean_res["narrative_state_v2_advisory_count"]
    )
    clean_fpr = round(clean_total_alerts / float(len(clean_corpus)), 4)

    inj_corpus, expected_types = build_injected_30ch_corpus()
    writseal_res = _audit_chapters(inj_corpus)
    expected_set = set(expected_types)
    ws_hits = sorted(expected_set & set(writseal_res["detected_types"]))
    ws_recall = round(len(ws_hits) / float(len(expected_set)), 4)

    win_res = _audit_chapters(inj_corpus[-window_size:])
    win_hits = sorted(expected_set & set(win_res["detected_types"]))
    win_recall = round(len(win_hits) / float(len(expected_set)), 4)

    external_audit: Optional[Dict[str, Any]] = None
    if chapters_dir is not None:
        files = chapter_discovery.discover_chapters(str(chapters_dir))
        ext_data = [(os.path.basename(p), chapter_discovery.read_chapter_text(p)) for p in files]
        external_audit = _audit_chapters(ext_data)

    gate_ok = (clean_total_alerts == 0) and (ws_recall == 1.0) and (ws_recall > win_recall)
    return {
        "schema_version": "1.0",
        "version": get_package_version(),
        "ok": gate_ok,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "clean_30ch": {
            **clean_res,
            "total_alerts": clean_total_alerts,
            "fpr_per_chapter": clean_fpr,
        },
        "injected_30ch": {
            "expected_types": expected_types,
            "writseal_full_book": {
                **writseal_res,
                "matched_types": ws_hits,
                "recall": ws_recall,
            },
            "sliding_window_baseline": {
                "window_size": window_size,
                **win_res,
                "matched_types": win_hits,
                "recall": win_recall,
            },
            "recall_advantage": round(ws_recall - win_recall, 4),
        },
        "external_chapters_audit": external_audit,
    }


def add_longform_bench_subparser(subparsers: Any) -> None:
    """Register `writseal longform-bench` CLI subcommand."""
    p = subparsers.add_parser(
        "longform-bench",
        help="Run the 30-chapter cross-chapter conflict-injection benchmark & sliding-window baseline comparison.",
    )
    p.add_argument("--window-size", type=int, default=5, help="Sliding-window baseline chapter count (default: 5).")
    p.add_argument("--chapters-dir", help="Optional external multi-chapter directory to audit.")
    p.add_argument("--check-gate", action="store_true", help="Exit non-zero if 30ch benchmark gate fails.")
    p.add_argument("--out-json", help="Optional output JSON report path.")
    p.set_defaults(func=cmd_longform_bench)


def cmd_longform_bench(args: argparse.Namespace) -> int:
    chapter_discovery.configure_utf8_stdio()
    ext_dir = Path(args.chapters_dir) if getattr(args, "chapters_dir", None) else None
    rep = run_30ch_benchmark(window_size=int(args.window_size), chapters_dir=ext_dir)
    rendered = json.dumps(rep, ensure_ascii=False, indent=2)
    if getattr(args, "out_json", None):
        out_p = Path(args.out_json)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    if getattr(args, "check_gate", False) and not rep["ok"]:
        return 1
    return 0
