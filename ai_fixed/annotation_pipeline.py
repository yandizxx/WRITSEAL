#!/usr/bin/env python3
"""Crowdsourcing & Semi-Automated Blind Annotation Pipeline for WRITSEAL Semantic Benchmark 2.0 (v2.8.0).

Pure Python >= 3.10 standard library, offline-first, zero external dependencies.
Implements a 4-stage zero-contamination, strictly blind dual-annotator workflow:
  1. `ingest`     : Slice licensed raw chapters into 2-5 chapter blind task windows with
                    author/work split isolation & SHA-256 anti-duplication (zero model predictions).
  2. `dispatch`   : Emit strictly blind independent annotator packets (`ann_a`, `ann_b`) with
                    routing hints stripped to eliminate confirmation bias.
  3. `adjudicate` : Merge dual-blind packets (+ optional third-editor arbitration), compute
                    Cohen's kappa, enforce `human_verified=True` only on verified consensus or
                    distinct third-editor arbitration, and emit Schema 2.0 JSONL.
  4. `progress`   : Report exact remaining quotas across splits, 5 genres, 8 difficulty tags,
                    hard-negative ratio, human verification, and kappa toward v3.0.0 (>=200).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

if __package__:
    from . import benchmark_v2
    from .chapter_discovery import discover_chapters, ensure_no_symlink_in_path
    from .config_loader import get_package_version
else:
    import benchmark_v2  # type: ignore
    from chapter_discovery import discover_chapters, ensure_no_symlink_in_path  # type: ignore
    from config_loader import get_package_version  # type: ignore

APP_VERSION: str = f"v{get_package_version()}"
REAL_ORIGINS = frozenset({"public_domain_classic", "cc_licensed", "author_contributed"})

# Lightweight lexical routing cues ONLY for workload triage during ingest; NEVER leaked to blind packets.
_TRIAGE_CUES: Tuple[Tuple[str, re.Pattern], ...] = (
    ("multi_timeline_flashback", re.compile(r"(?:回忆|想起|当年|从前|梦里|旧照片|三年前|十年前)")),
    ("relationship_reversal", re.compile(r"(?:结盟|并肩|反目|决裂|背叛|出卖|和解|冰释)")),
    ("knowledge_boundary_leak", re.compile(r"(?:隐瞒|瞒着|不知情|毫不知情|从未听说)")),
    ("unreliable_narrator", re.compile(r"(?:不可靠叙述|撒谎|编造|假话|伪造记忆)")),
    ("multi_thread_interleave", re.compile(r"(?:另一边|与此同时|同一时间|而在另一处)")),
    ("alias_homonym_trap", re.compile(r"(?:绰号|人称|别名|外号|化名|老[林陈周王李张赵])")),
)


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".writseal_ann_", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp_name, path)
    except OSError:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    ensure_no_symlink_in_path(path)
    if not path.is_file():
        return []
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def _write_jsonl(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    lines = [json.dumps(r, ensure_ascii=False, allow_nan=False) for r in rows]
    _atomic_write_text(path, ("\n".join(lines) + "\n") if lines else "")


def _triage_suggested_tags(chapters: Sequence[Dict[str, str]]) -> List[str]:
    joined = "\n".join(ch["text"] for ch in chapters)
    tags = [tag for tag, rx in _TRIAGE_CUES if rx.search(joined)]
    return tags[:3] if tags else ["multi_character_coref"]


def _check_split_isolation(
    existing: Sequence[Dict[str, Any]],
    work_id: str,
    author_id: str,
    split: str,
) -> Tuple[Set[str], Set[str]]:
    seen_ids: Set[str] = set()
    seen_hashes: Set[str] = set()
    for row in existing:
        seen_ids.add(str(row.get("case_id", "")))
        row_split = str(row.get("split", ""))
        prov = row.get("provenance") or {}
        if row_split and row_split != split:
            if author_id and prov.get("author_id") == author_id:
                raise ValueError(
                    f"跨切分污染拦截：author_id={author_id!r} 已存在于 {row_split}，禁止同时进入 {split}。"
                )
            if work_id and prov.get("work_id") == work_id:
                raise ValueError(
                    f"跨切分污染拦截：work_id={work_id!r} 已存在于 {row_split}，禁止同时进入 {split}。"
                )
        for ch in row.get("chapters") or []:
            if isinstance(ch, dict) and isinstance(ch.get("text"), str):
                seen_hashes.add(benchmark_v2._chapter_hash(ch["text"]))
    return seen_ids, seen_hashes


def ingest_chapters(
    input_dir: str,
    out_path: str,
    work_id: str,
    author_id: str,
    genre: str,
    split: str,
    origin: str,
    license_name: str,
    window_size: int = 2,
    stride: int = 2,
    min_chars: int = 200,
    source_model: str = "human",
) -> Dict[str, Any]:
    """Slice licensed chapters into blind 2-5 chapter task windows with strict anti-contamination."""
    if genre not in benchmark_v2.VALID_GENRES:
        raise ValueError(f"不支持的题材 genre={genre!r}，允许值: {sorted(benchmark_v2.VALID_GENRES)}")
    if split not in benchmark_v2.VALID_SPLITS:
        raise ValueError(f"不支持的切分 split={split!r}，允许值: {sorted(benchmark_v2.VALID_SPLITS)}")
    if origin not in REAL_ORIGINS:
        raise ValueError(f"真实语料仅允许 provenance.origin in {sorted(REAL_ORIGINS)}，拒绝 {origin!r}")
    if not (2 <= window_size <= 5):
        raise ValueError(f"window_size 必须在 2..5 之间，实际为 {window_size}")
    if stride < 1:
        raise ValueError(f"stride 必须 >= 1，实际为 {stride}")
    if not work_id.strip() or not author_id.strip() or not license_name.strip():
        raise ValueError("work_id、author_id 与 license 均不可为空。")

    in_dir = Path(input_dir)
    ensure_no_symlink_in_path(in_dir)
    out_file = Path(out_path)
    ensure_no_symlink_in_path(out_file)

    existing = _load_jsonl(out_file)
    seen_ids, seen_hashes = _check_split_isolation(existing, work_id.strip(), author_id.strip(), split)
    files = discover_chapters(str(in_dir), require_non_empty=True)
    loaded: List[Tuple[str, str]] = []
    for fp in files:
        txt = Path(fp).read_text(encoding="utf-8").strip()
        if len("".join(txt.split())) >= min_chars:
            loaded.append((Path(fp).name, txt))

    if len(loaded) < window_size:
        raise ValueError(f"有效章节数 ({len(loaded)}) 少于 window_size ({window_size})，无法切分案例。")

    added: List[Dict[str, Any]] = []
    skipped_dup = 0
    idx = 0
    seq = 1
    while idx + window_size <= len(loaded):
        chunk = loaded[idx : idx + window_size]
        hashes = [benchmark_v2._chapter_hash(t) for _, t in chunk]
        if any(h in seen_hashes for h in hashes) or len(set(hashes)) < len(hashes):
            skipped_dup += 1
            idx += stride
            continue
        cid = f"v2_{genre}_{work_id.strip()}_{seq:03d}"
        while cid in seen_ids:
            seq += 1
            cid = f"v2_{genre}_{work_id.strip()}_{seq:03d}"
        chapters_obj = [{"file": f"ch{i + 1:02d}.txt", "text": t, "source_file": fn} for i, (fn, t) in enumerate(chunk)]
        task = {
            "schema_version": benchmark_v2.BENCHMARK_V2_SCHEMA,
            "case_id": cid,
            "status": "unlabeled_blind",
            "split": split,
            "genre": genre,
            "suggested_tags": _triage_suggested_tags(chapters_obj),
            "provenance": {
                "origin": origin,
                "license": license_name.strip(),
                "work_id": work_id.strip(),
                "author_id": author_id.strip(),
                "source_model": (source_model or "human").strip(),
                "human_verified": False,
                "annotators": [],
            },
            "chapters": [{"file": c["file"], "text": c["text"]} for c in chapters_obj],
        }
        seen_ids.add(cid)
        seen_hashes.update(hashes)
        added.append(task)
        seq += 1
        idx += stride

    merged = list(existing) + added
    _write_jsonl(out_file, merged)
    return {
        "out_path": str(out_file),
        "ingested_cases": len(added),
        "skipped_duplicate_windows": skipped_dup,
        "total_tasks": len(merged),
        "split": split,
        "genre": genre,
        "work_id": work_id.strip(),
    }


def dispatch_blind_packets(
    tasks_path: str,
    out_dir: str,
    annotator_a: str,
    annotator_b: str,
) -> Dict[str, Any]:
    """Emit strictly blind independent annotator packets with all routing hints stripped."""
    ann_a = annotator_a.strip()
    ann_b = annotator_b.strip()
    if not ann_a or not ann_b or ann_a == ann_b:
        raise ValueError("双盲分发要求两位独立且不同的标注员 ID（annotator_a != annotator_b）。")

    src = Path(tasks_path)
    tasks = _load_jsonl(src)
    if not tasks:
        raise ValueError(f"任务池为空或不存在: {tasks_path}")

    dest = Path(out_dir)
    ensure_no_symlink_in_path(dest)
    dest.mkdir(parents=True, exist_ok=True)

    def _make_packet(ann_id: str) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for t in tasks:
            rows.append({
                "case_id": t["case_id"],
                "annotator_id": ann_id,
                "genre": t["genre"],
                "chapters": t["chapters"],
                "difficulty_tags": [],
                "unreliable_chapters": [],
                "expected_entities": [],
                "forbidden_entities": [],
                "expected_advisory_types": [],
                "forbidden_advisory_types": [],
                "positive": None,
                "notes": "",
            })
        return rows

    p_a = dest / f"packet_{ann_a}.jsonl"
    p_b = dest / f"packet_{ann_b}.jsonl"
    _write_jsonl(p_a, _make_packet(ann_a))
    _write_jsonl(p_b, _make_packet(ann_b))

    guide = (
        f"# WRITSEAL 双盲人工标注工作包（{len(tasks)} 条案例）\n\n"
        f"- 标注员 A：`{p_a.name}`（ID: `{ann_a}`）\n"
        f"- 标注员 B：`{p_b.name}`（ID: `{ann_b}`）\n"
        "- **铁律**：严禁查看 WRITSEAL 或另一位标注员的输出；逐条填写 `difficulty_tags`、`expected_entities`、"
        "`forbidden_entities`、`expected_advisory_types`、`forbidden_advisory_types` 与布尔值 `positive`（是否存在跨章真实叙事矛盾）。\n"
        "- 完成后运行 `writseal annotate adjudicate` 自动计算 Cohen's kappa 并筛出需第三位编辑仲裁的分歧案例。\n"
    )
    _atomic_write_text(dest / "REVIEW_GUIDE.md", guide)
    return {
        "tasks_count": len(tasks),
        "packet_a": str(p_a),
        "packet_b": str(p_b),
        "guide": str(dest / "REVIEW_GUIDE.md"),
    }


def _norm_entities(items: Any) -> Tuple[Tuple[str, str], ...]:
    if not isinstance(items, list):
        return ()
    out = []
    for it in items:
        if isinstance(it, dict) and isinstance(it.get("id"), str) and isinstance(it.get("type"), str):
            out.append((it["id"].strip(), it["type"].strip()))
    return tuple(sorted(set(out)))


def _norm_str_set(items: Any) -> Tuple[str, ...]:
    if not isinstance(items, list):
        return ()
    return tuple(sorted({str(x).strip() for x in items if str(x).strip()}))


def _resolve_case_annotation(
    task: Dict[str, Any],
    ra: Dict[str, Any],
    rb: Dict[str, Any],
    adj: Optional[Dict[str, Any]],
) -> Tuple[Dict[str, Any], bool, Optional[Dict[str, Any]]]:
    """Return (schema_v2_case, agreed_without_adj, disagreement_record_if_unresolved)."""
    ann_a_id = str(ra.get("annotator_id", "")).strip()
    ann_b_id = str(rb.get("annotator_id", "")).strip()
    if not ann_a_id or not ann_b_id or ann_a_id == ann_b_id:
        raise ValueError(f"{task['case_id']}: 必须由两位不同的标注员独立完成标注。")
    if not isinstance(ra.get("positive"), bool) or not isinstance(rb.get("positive"), bool):
        raise ValueError(f"{task['case_id']}: 两位标注员均须填写布尔值 positive (true/false)。")

    ent_a, ent_b = _norm_entities(ra.get("expected_entities")), _norm_entities(rb.get("expected_entities"))
    adv_a, adv_b = _norm_str_set(ra.get("expected_advisory_types")), _norm_str_set(rb.get("expected_advisory_types"))
    agreed = (ra["positive"] == rb["positive"]) and (ent_a == ent_b) and (adv_a == adv_b)

    src_choice: Dict[str, Any] = ra
    annotators = [ann_a_id, ann_b_id]
    human_verified = False
    disagreement: Optional[Dict[str, Any]] = None

    if agreed:
        human_verified = True
    elif adj is not None:
        adj_id = str(adj.get("adjudicator_id", "")).strip()
        if not adj_id or adj_id in {ann_a_id, ann_b_id}:
            raise ValueError(f"{task['case_id']}: 仲裁编辑 ID ({adj_id!r}) 必须独立于两位初标员。")
        src_choice = adj
        annotators.append(adj_id)
        human_verified = True
    else:
        disagreement = {
            "case_id": task["case_id"],
            "genre": task["genre"],
            "annotator_a": {k: ra.get(k) for k in ("annotator_id", "positive", "expected_entities", "expected_advisory_types", "difficulty_tags", "notes")},
            "annotator_b": {k: rb.get(k) for k in ("annotator_id", "positive", "expected_entities", "expected_advisory_types", "difficulty_tags", "notes")},
            "adjudicator_id": "",
            "expected_entities": [],
            "forbidden_entities": sorted(set(_norm_str_set(ra.get("forbidden_entities")) + _norm_str_set(rb.get("forbidden_entities")))),
            "expected_advisory_types": [],
            "forbidden_advisory_types": sorted(set(_norm_str_set(ra.get("forbidden_advisory_types")) + _norm_str_set(rb.get("forbidden_advisory_types")))),
            "difficulty_tags": sorted(set(_norm_str_set(ra.get("difficulty_tags")) + _norm_str_set(rb.get("difficulty_tags")))),
            "unreliable_chapters": [],
            "notes": "",
        }

    tags = sorted(set(_norm_str_set(src_choice.get("difficulty_tags")) or _norm_str_set(ra.get("difficulty_tags")) or _norm_str_set(rb.get("difficulty_tags"))))
    if not tags:
        tags = ["hard_negative_clean"] if not ra["positive"] else ["multi_character_coref"]

    prov = dict(task.get("provenance") or {})
    prov["human_verified"] = human_verified
    prov["annotators"] = annotators

    case_obj = {
        "schema_version": benchmark_v2.BENCHMARK_V2_SCHEMA,
        "case_id": task["case_id"],
        "split": task["split"],
        "genre": task["genre"],
        "difficulty_tags": tags,
        "provenance": prov,
        "unreliable_chapters": list(src_choice.get("unreliable_chapters") or []),
        "chapters": task["chapters"],
        "annotations": {
            "expected_entities": [{"id": eid, "type": etype} for eid, etype in _norm_entities(src_choice.get("expected_entities"))],
            "forbidden_entities": sorted(set(_norm_str_set(src_choice.get("forbidden_entities")) + _norm_str_set(ra.get("forbidden_entities")) + _norm_str_set(rb.get("forbidden_entities")))),
            "expected_advisory_types": list(_norm_str_set(src_choice.get("expected_advisory_types"))),
            "forbidden_advisory_types": sorted(set(_norm_str_set(src_choice.get("forbidden_advisory_types")) + _norm_str_set(ra.get("forbidden_advisory_types")) + _norm_str_set(rb.get("forbidden_advisory_types")))),
            "annotator_a_positive": bool(ra["positive"]),
            "annotator_b_positive": bool(rb["positive"]),
        },
    }
    return case_obj, agreed, disagreement


def adjudicate_packets(
    tasks_path: str,
    ann_a_path: str,
    ann_b_path: str,
    out_path: str,
    disagreements_out: Optional[str] = None,
    adjudications_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Merge dual-blind packets (+ optional third-editor arbitration) into Schema 2.0 JSONL."""
    tasks = _load_jsonl(Path(tasks_path))
    if not tasks:
        raise ValueError(f"任务池为空或不存在: {tasks_path}")
    map_a = {r["case_id"]: r for r in _load_jsonl(Path(ann_a_path))}
    map_b = {r["case_id"]: r for r in _load_jsonl(Path(ann_b_path))}
    map_adj = {r["case_id"]: r for r in _load_jsonl(Path(adjudications_path))} if adjudications_path else {}

    merged_cases: List[Dict[str, Any]] = []
    disagreements: List[Dict[str, Any]] = []
    kappa_pairs: List[Tuple[bool, bool]] = []
    agreed_count = 0
    adjudicated_count = 0

    for task in tasks:
        cid = task["case_id"]
        if cid not in map_a or cid not in map_b:
            raise ValueError(f"缺少双盲标注记录: case_id={cid}")
        ra, rb = map_a[cid], map_b[cid]
        case_obj, agreed, dis = _resolve_case_annotation(task, ra, rb, map_adj.get(cid))
        merged_cases.append(case_obj)
        kappa_pairs.append((bool(ra["positive"]), bool(rb["positive"])))
        if agreed:
            agreed_count += 1
        elif dis is None:
            adjudicated_count += 1
        else:
            disagreements.append(dis)

    out_file = Path(out_path)
    ensure_no_symlink_in_path(out_file)
    _write_jsonl(out_file, merged_cases)
    if disagreements_out:
        dis_file = Path(disagreements_out)
        ensure_no_symlink_in_path(dis_file)
        _write_jsonl(dis_file, disagreements)

    val = benchmark_v2.validate_dataset(merged_cases)
    return {
        "out_path": str(out_file),
        "total_cases": len(merged_cases),
        "agreed_cases": agreed_count,
        "adjudicated_cases": adjudicated_count,
        "unresolved_disagreements": len(disagreements),
        "human_verified_cases": val["human_verified_real_cases"],
        "cohens_kappa": benchmark_v2.compute_cohens_kappa(kappa_pairs),
        "schema_ok": val["schema_ok"],
        "schema_errors": val["errors"],
    }


def compute_quota_progress(dataset_path: str) -> Dict[str, Any]:
    """Compute exact progress and remaining gaps toward the 200+ v3.0.0 real-corpus gate."""
    cases = benchmark_v2.load_dataset(dataset_path)
    val = benchmark_v2.validate_dataset(cases)
    total = val["total_cases"]
    splits = val["split_counts"]
    genres = val["genre_counts"]
    tags = val["tag_counts"]

    genre_gaps = {g: max(0, benchmark_v2.V3_MIN_GENRE_CASES - genres.get(g, 0)) for g in sorted(benchmark_v2.VALID_GENRES)}
    tag_gaps = {t: max(0, benchmark_v2.V3_MIN_TAG_CASES - tags.get(t, 0)) for t in sorted(benchmark_v2.VALID_DIFFICULTY_TAGS)}
    priority_genre = max(genre_gaps.items(), key=lambda kv: (kv[1], kv[0]))[0]
    priority_split = "sealed_holdout" if splits.get("sealed_holdout", 0) < benchmark_v2.V3_MIN_HOLDOUT_CASES and (
        benchmark_v2.V3_MIN_HOLDOUT_CASES - splits.get("sealed_holdout", 0)
    ) >= (benchmark_v2.V3_MIN_DEV_CASES - splits.get("dev_set", 0)) else "dev_set"

    return {
        "dataset": dataset_path,
        "schema_ok": val["schema_ok"],
        "total": {"done": total, "target": benchmark_v2.V3_MIN_TOTAL_CASES, "remaining": max(0, benchmark_v2.V3_MIN_TOTAL_CASES - total)},
        "dev_set": {"done": splits.get("dev_set", 0), "target": benchmark_v2.V3_MIN_DEV_CASES, "remaining": max(0, benchmark_v2.V3_MIN_DEV_CASES - splits.get("dev_set", 0))},
        "sealed_holdout": {"done": splits.get("sealed_holdout", 0), "target": benchmark_v2.V3_MIN_HOLDOUT_CASES, "remaining": max(0, benchmark_v2.V3_MIN_HOLDOUT_CASES - splits.get("sealed_holdout", 0))},
        "human_verified_real": {"done": val["human_verified_real_cases"], "target": benchmark_v2.V3_MIN_TOTAL_CASES, "remaining": max(0, benchmark_v2.V3_MIN_TOTAL_CASES - val["human_verified_real_cases"])},
        "hard_negative_ratio": round(val.get("hard_negative_cases", 0) / float(total), 4) if total else 0.0,
        "cohens_kappa": val["cohens_kappa"],
        "genre_gaps": genre_gaps,
        "tag_gaps": tag_gaps,
        "next_recommended_batch": {"split": priority_split, "genre": priority_genre},
        "v3_quota_ready": len(val["v3_quota_blockers"]) == 0,
        "v3_quota_blockers": val["v3_quota_blockers"],
    }


def format_progress_text(rep: Dict[str, Any]) -> str:
    lines = [
        f"=== WRITSEAL 200+ ANNOTATION PIPELINE PROGRESS ({APP_VERSION}) ===",
        f"Dataset: {rep['dataset']} | SchemaOK={rep['schema_ok']} | v3 Quota Ready={rep['v3_quota_ready']}",
        f"Total: {rep['total']['done']}/{rep['total']['target']} (remaining={rep['total']['remaining']}) | "
        f"Dev: {rep['dev_set']['done']}/{rep['dev_set']['target']} | Holdout: {rep['sealed_holdout']['done']}/{rep['sealed_holdout']['target']}",
        f"HumanVerifiedReal: {rep['human_verified_real']['done']}/{rep['human_verified_real']['target']} | "
        f"HardNegRatio={rep['hard_negative_ratio']} (>=0.35) | Kappa={rep['cohens_kappa']} (>=0.80)",
        "Genre Remaining (>=30 each): " + ", ".join(f"{k}:-{v}" for k, v in rep["genre_gaps"].items()),
        "Tag Remaining   (>=20 each): " + ", ".join(f"{k}:-{v}" for k, v in rep["tag_gaps"].items()),
        f"Next Recommended Batch: split={rep['next_recommended_batch']['split']} genre={rep['next_recommended_batch']['genre']}",
    ]
    return "\n".join(lines)


def add_annotate_subparser(subparsers: argparse._SubParsersAction) -> None:
    p_ann = subparsers.add_parser("annotate", help="200+ cross-genre blind crowdsourcing & semi-automated annotation pipeline.")
    ann_sub = p_ann.add_subparsers(dest="annotate_cmd", required=True)

    p_ing = ann_sub.add_parser("ingest", help="Slice licensed raw chapters into blind 2-5 chapter tasks with anti-contamination.")
    p_ing.add_argument("--input-dir", required=True, help="Directory of licensed .txt/.md chapters.")
    p_ing.add_argument("--out", required=True, help="Output blind_tasks.jsonl path (created or appended).")
    p_ing.add_argument("--work-id", required=True, help="Unique work slug for split-isolation tracking.")
    p_ing.add_argument("--author-id", required=True, help="Unique author slug (forbidden from appearing in both splits).")
    p_ing.add_argument("--genre", required=True, choices=sorted(benchmark_v2.VALID_GENRES), help="Target genre.")
    p_ing.add_argument("--split", required=True, choices=sorted(benchmark_v2.VALID_SPLITS), help="Target split.")
    p_ing.add_argument("--origin", required=True, choices=sorted(REAL_ORIGINS), help="Licensed provenance origin.")
    p_ing.add_argument("--license", required=True, help="License identifier (e.g. CC-BY-4.0, Public-Domain).")
    p_ing.add_argument("--window-size", type=int, default=2, help="Chapters per case (2..5, default 2).")
    p_ing.add_argument("--stride", type=int, default=2, help="Sliding window stride (default 2).")
    p_ing.add_argument("--min-chars", type=int, default=200, help="Min non-whitespace chars per chapter (default 200).")
    p_ing.add_argument("--json", action="store_true", help="Emit JSON output.")

    p_dis = ann_sub.add_parser("dispatch", help="Emit strictly blind independent annotator packets (ann_a & ann_b).")
    p_dis.add_argument("--tasks", required=True, help="Path to blind_tasks.jsonl from `ingest`.")
    p_dis.add_argument("--out-dir", required=True, help="Output directory for blind packets & REVIEW_GUIDE.md.")
    p_dis.add_argument("--annotator-a", required=True, help="Unique ID of annotator A.")
    p_dis.add_argument("--annotator-b", required=True, help="Unique ID of annotator B (must differ from A).")
    p_dis.add_argument("--json", action="store_true", help="Emit JSON output.")

    p_adj = ann_sub.add_parser("adjudicate", help="Merge dual-blind packets (+ optional third-editor arbitration) & compute kappa.")
    p_adj.add_argument("--tasks", required=True, help="Path to blind_tasks.jsonl.")
    p_adj.add_argument("--ann-a", required=True, help="Completed packet JSONL from annotator A.")
    p_adj.add_argument("--ann-b", required=True, help="Completed packet JSONL from annotator B.")
    p_adj.add_argument("--out", required=True, help="Output Schema 2.0 dataset JSONL path.")
    p_adj.add_argument("--disagreements-out", default=None, help="Optional output JSONL for unresolved disagreements.")
    p_adj.add_argument("--adjudications", default=None, help="Optional third-editor arbitration JSONL.")
    p_adj.add_argument("--json", action="store_true", help="Emit JSON output.")

    p_prg = ann_sub.add_parser("progress", help="Show exact remaining quotas toward the 200+ v3.0.0 real-corpus gate.")
    p_prg.add_argument("--dataset", required=True, help="Path to Schema 2.0 dataset JSONL/JSON.")
    p_prg.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_ann.set_defaults(func=run_annotate_cli)


def run_annotate_cli(args: argparse.Namespace) -> int:
    try:
        cmd = args.annotate_cmd
        if cmd == "ingest":
            res = ingest_chapters(
                input_dir=args.input_dir, out_path=args.out, work_id=args.work_id,
                author_id=args.author_id, genre=args.genre, split=args.split,
                origin=args.origin, license_name=args.license,
                window_size=args.window_size, stride=args.stride, min_chars=args.min_chars,
            )
        elif cmd == "dispatch":
            res = dispatch_blind_packets(
                tasks_path=args.tasks, out_dir=args.out_dir,
                annotator_a=args.annotator_a, annotator_b=args.annotator_b,
            )
        elif cmd == "adjudicate":
            res = adjudicate_packets(
                tasks_path=args.tasks, ann_a_path=args.ann_a, ann_b_path=args.ann_b,
                out_path=args.out, disagreements_out=args.disagreements_out,
                adjudications_path=args.adjudications,
            )
        elif cmd == "progress":
            res = compute_quota_progress(args.dataset)
            if not getattr(args, "json", False):
                print(format_progress_text(res))
                return 0
        else:
            print(f"未知 annotate 子命令: {cmd}", file=sys.stderr)
            return 2

        if getattr(args, "json", False):
            print(json.dumps(res, ensure_ascii=False, indent=2, allow_nan=False))
        else:
            print(json.dumps(res, ensure_ascii=False))
        return 0
    except (FileNotFoundError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"标注流水线错误：{exc}", file=sys.stderr)
        return 2


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="writseal-annotate")
    sub = parser.add_subparsers(dest="command", required=True)
    add_annotate_subparser(sub)
    args = parser.parse_args(["annotate", *(argv if argv is not None else sys.argv[1:])])
    return run_annotate_cli(args)


if __name__ == "__main__":
    sys.exit(main())
