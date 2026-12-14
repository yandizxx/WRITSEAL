#!/usr/bin/env python3
"""Reproducible v3.0.0 200+ Dual-Blind Annotation Pool Builder for WRITSEAL.

Slices the 15 public-domain works (470 chapters, 1.83M chars) listed in
`benchmarks/corpus_calibration_manifest.json` into >=200 zero-contamination
2-chapter blind annotation tasks (`dev_set >= 120`, `sealed_holdout >= 80`)
with strict author-level & work-level split isolation, zero model predictions,
and honest `human_verified=false` status.

Usage:
  python3 -B benchmarks/semantic_v2/build_v3_blind_pool.py \
      --corpus-dir <path/to/chapters_dir> \
      --out-pool <path/to/v3_blind_pool.jsonl> \
      [--dispatch-dir <path/to/packets_dir>] \
      [--write-manifest benchmarks/semantic_v2/v3_pool_manifest.json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_fixed import annotation_pipeline, config_loader  # noqa: E402

DEFAULT_CORPUS_MANIFEST = ROOT / "benchmarks" / "corpus_calibration_manifest.json"
DEFAULT_POOL_MANIFEST = Path(__file__).resolve().parent / "v3_pool_manifest.json"
OUT_OF_SCOPE_ZH_HANT = {"xinshitouji_wujianren", "maochengji_laoshe"}

# Deterministic author-isolated split assignment (no author appears in both dev_set and sealed_holdout)
WORK_SPLIT_MAP: Dict[str, Tuple[str, str]] = {
    "nahan_luxun": ("dev_set", "luxun"),
    "laocan_liue": ("dev_set", "liue"),
    "rulin_wujingzi": ("dev_set", "wujingzi"),
    "guanchang_liboyuan": ("sealed_holdout", "liboyuan"),
    "sanguo_luoguanzhong": ("dev_set", "luoguanzhong"),
    "dongzhou_fengmenglong": ("dev_set", "fengmenglong"),
    "suitang_churenhu": ("sealed_holdout", "churenhu"),
    "fengshen_luxixing": ("dev_set", "xuzhonglin"),
    "xiyou_wuchengen": ("dev_set", "wuchengen"),
    "jinghuayuan_liruzhen": ("sealed_holdout", "liruzhen"),
    "jiuming_wujianren": ("dev_set", "wujianren"),
    "penggongan_tanmeng": ("sealed_holdout", "tanmengdaoren"),
    "xinshitouji_wujianren": ("dev_set", "wujianren"),
    "yuejielvxing_luxun": ("dev_set", "luxun"),
    "maochengji_laoshe": ("sealed_holdout", "laoshe"),
}


def build_pool(
    corpus_dir: Path,
    out_pool: Path,
    corpus_manifest_path: Path = DEFAULT_CORPUS_MANIFEST,
    dispatch_dir: Optional[Path] = None,
    write_manifest: Optional[Path] = None,
) -> Dict[str, Any]:
    """Slice all manifest works into a >=200-task blind pool with strict author/work isolation."""
    manifest = json.loads(corpus_manifest_path.read_text(encoding="utf-8"))
    works = manifest.get("works") or []
    if out_pool.exists():
        out_pool.unlink()

    ingested_summary: List[Dict[str, Any]] = []
    excluded_zh_hant: List[str] = []
    for w in works:
        wid = str(w["work_id"])
        if wid in OUT_OF_SCOPE_ZH_HANT:
            excluded_zh_hant.append(wid)
            continue
        wdir = corpus_dir / wid
        if not wdir.is_dir():
            raise FileNotFoundError(f"语料作品目录不存在: {wdir}")
        if wid not in WORK_SPLIT_MAP:
            raise KeyError(f"作品未在 WORK_SPLIT_MAP 中声明作者隔离切分: {wid}")
        split, author_id = WORK_SPLIT_MAP[wid]
        res = annotation_pipeline.ingest_chapters(
            input_dir=str(wdir),
            out_path=str(out_pool),
            work_id=wid,
            author_id=author_id,
            genre=str(w["genre"]),
            split=split,
            origin="public_domain_classic",
            license_name=str(w.get("license", "Public Domain")),
            window_size=2,
            stride=2,
            min_chars=200,
            source_model="human",
        )
        ingested_summary.append(res)

    tasks = [json.loads(ln) for ln in out_pool.read_text(encoding="utf-8").splitlines() if ln.strip()]
    splits = Counter(t["split"] for t in tasks)
    genres = Counter(t["genre"] for t in tasks)
    models = Counter((t.get("provenance") or {}).get("source_model", "human") for t in tasks)
    human_verified = sum(1 for t in tasks if (t.get("provenance") or {}).get("human_verified") is True)
    pool_sha = hashlib.sha256(out_pool.read_bytes()).hexdigest()

    dispatch_info: Optional[Dict[str, Any]] = None
    if dispatch_dir is not None:
        dispatch_info = annotation_pipeline.dispatch_blind_packets(
            str(out_pool), str(dispatch_dir), annotator_a="annotator_a", annotator_b="annotator_b"
        )

    summary: Dict[str, Any] = {
        "schema_version": "2.0",
        "engine_version": config_loader.get_package_version(),
        "total_tasks": len(tasks),
        "split_counts": dict(sorted(splits.items())),
        "genre_counts": dict(sorted(genres.items())),
        "source_model_counts": dict(sorted(models.items())),
        "human_verified": human_verified,
        "v3_quota_targets": {
            "total_cases": 200,
            "dev_set": 120,
            "sealed_holdout": 80,
            "per_genre_min": 30,
            "per_tag_min": 20,
            "cohens_kappa_min": 0.80,
        },
        "remaining_cross_model_slots": [
            "gpt-4o",
            "claude-3.7-sonnet",
            "gemini-2.5-pro",
            "deepseek-r1",
            "qwen-2.5",
        ],
        "pool_sha256": pool_sha,
        "status": "human_only_seed_pool_awaiting_cross_model_ai_ingest",
        "works_ingested": len(ingested_summary),
        "excluded_out_of_scope_zh_hant": excluded_zh_hant,
    }
    if dispatch_info is not None:
        summary["dispatch"] = dispatch_info
    if write_manifest is not None:
        write_manifest.parent.mkdir(parents=True, exist_ok=True)
        write_manifest.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Build WRITSEAL v3.0.0 >=200-task dual-blind annotation pool.")
    parser.add_argument("--corpus-dir", type=Path, required=True, help="Local 15-work public-domain chapters directory.")
    parser.add_argument("--out-pool", type=Path, required=True, help="Output JSONL path for blind task pool.")
    parser.add_argument("--corpus-manifest", type=Path, default=DEFAULT_CORPUS_MANIFEST)
    parser.add_argument("--dispatch-dir", type=Path, default=None, help="Optional dir to emit blind ann_a/ann_b packets.")
    parser.add_argument("--write-manifest", type=Path, default=None, help="Optional path to write v3_pool_manifest.json.")
    args = parser.parse_args(argv)
    res = build_pool(
        corpus_dir=args.corpus_dir,
        out_pool=args.out_pool,
        corpus_manifest_path=args.corpus_manifest,
        dispatch_dir=args.dispatch_dir,
        write_manifest=args.write_manifest,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
