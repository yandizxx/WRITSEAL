#!/usr/bin/env python3
"""WRITSEAL 6D Statistical Style Fingerprint Library & Distance Router (P2/P3).

Zero external dependencies, pure Python >= 3.10 standard library.
- Stores ONLY pure numerical 6D statistical vectors (`source_text_stored: false`,
  `copyright_safe: true`); never scrapes, caches, or reproduces copyrighted text.
- Loads calibrated public-domain Chinese baselines (recomputing real non-zero
  `avg_sentence_len` / `sentence_length_cv` from in-repo PD corpus when legacy
  entries have `0.0`), plus any user-local calibrated fingerprints (e.g., 老舍 /
  张爱玲 / 加缪 built locally via `writseal fingerprint-build`).
- Explicitly marks all uncalibrated authors as `calibration_tier: "technique_only"`.
- Provides 6D normalized Euclidean distance routing (`writseal style-route`) and
  draft-vs-fingerprint drift feedback for `draft_loop`.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import chapter_discovery, style_profile
else:
    import chapter_discovery  # type: ignore[no-redef]
    import style_profile  # type: ignore[no-redef]

FINGERPRINT_DIMS: Tuple[Tuple[str, float, float], ...] = (
    # (key, scale_for_normalization, weight)
    ("avg_sentence_len", 12.0, 1.2),
    ("sentence_length_cv", 0.25, 1.2),
    ("dialogue_ratio", 0.25, 1.3),
    ("sensory_density", 0.15, 1.0),
    ("narrator_explanation_ratio", 0.08, 1.0),
    ("lexical_diversity", 0.12, 0.8),
)

_DIM_LABELS_ZH: Dict[str, str] = {
    "avg_sentence_len": "句均字长",
    "sentence_length_cv": "句长变异系数(CV)",
    "dialogue_ratio": "对白占比",
    "sensory_density": "感官词密度",
    "narrator_explanation_ratio": "旁白解释率",
    "lexical_diversity": "词汇多样性(TTR)",
}

_PD_CORPUS_DIRS: Dict[str, str] = {
    "鲁迅": "corpus/10_lu_xun",
    "曹雪芹": "corpus/21_cao_xueqin",
    "萧红": "corpus/32_xiao_hong",
}


def extract_fingerprint_6d(texts: Sequence[str]) -> Dict[str, float]:
    """Compute pure numerical 6D statistical vector from one or more texts (0 source text stored)."""
    valid = [str(t) for t in texts if isinstance(t, str) and t.strip()]
    if not valid:
        raise ValueError("至少需要一段非空文本才能提取 6D 文风指纹")
    prof = style_profile.extract_style_profile(valid)
    return {
        "avg_sentence_len": round(float(prof.get("avg_sentence_len") or 0.0), 4),
        "sentence_length_cv": round(float(prof.get("sentence_length_cv") or 0.0), 4),
        "dialogue_ratio": round(float(prof.get("dialogue_ratio") or 0.0), 4),
        "sensory_density": round(float(prof.get("sensory_density") or 0.0), 4),
        "narrator_explanation_ratio": round(float(prof.get("narrator_explanation_ratio") or 0.0), 4),
        "lexical_diversity": round(float(prof.get("lexical_diversity") or 0.0), 4),
    }


def build_local_fingerprint(
    author: str,
    source_dir: Path,
    out_path: Path,
) -> Dict[str, Any]:
    """Build a copyright-safe pure-numeric fingerprint JSON from user's local directory."""
    chapter_discovery.ensure_no_symlink_in_path(Path(source_dir))
    paths = chapter_discovery.discover_chapters(str(source_dir), require_non_empty=True)
    texts = [chapter_discovery.read_chapter_text(str(p)) for p in paths]
    vector = extract_fingerprint_6d(texts)
    total_chars = sum(len(t) for t in texts)
    payload: Dict[str, Any] = {
        "schema_version": "writseal.style_fingerprint.v1",
        "author": str(author).strip(),
        "calibration_tier": "calibrated_local",
        "source_text_stored": False,
        "copyright_safe": True,
        "sample_files": len(texts),
        "total_chars": total_chars,
        "vector_6d": vector,
    }
    chapter_discovery.ensure_no_symlink_in_path(Path(out_path))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def _load_pd_vector_for_author(author: str, entry: Dict[str, Any], repo_root: Path) -> Optional[Dict[str, float]]:
    sp = entry.get("style_profile_6d") if isinstance(entry.get("style_profile_6d"), dict) else {}
    avg_len = float(sp.get("avg_sentence_len") or 0.0)
    cv = float(sp.get("sentence_length_cv") or 0.0)
    if avg_len > 0.0 and cv > 0.0:
        return {k: round(float(sp.get(k) or 0.0), 4) for k, _, _ in FINGERPRINT_DIMS}
    rel_dir = _PD_CORPUS_DIRS.get(author)
    if rel_dir:
        cdir = repo_root / rel_dir
        if cdir.is_dir():
            txts = [p.read_text(encoding="utf-8", errors="ignore") for p in sorted(cdir.glob("*.txt"))]
            if txts:
                return extract_fingerprint_6d(txts)
    return None


def load_fingerprint_registry(extra_dir: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Load calibrated PD + optional user-local fingerprints, marking all others `technique_only`."""
    repo_root = Path(__file__).resolve().parent.parent
    pd_path = Path(__file__).resolve().parent / "data" / "pd_author_style_baselines.json"
    registry: Dict[str, Dict[str, Any]] = {}

    if pd_path.is_file():
        pd_data = json.loads(pd_path.read_text(encoding="utf-8"))
        for author, entry in (pd_data.get("chinese_pd_authors") or {}).items():
            if author not in _PD_CORPUS_DIRS:
                continue
            vec = _load_pd_vector_for_author(author, entry, repo_root)
            if vec is not None:
                registry[author] = {
                    "author": author,
                    "calibration_tier": "calibrated_pd",
                    "source_text_stored": False,
                    "vector_6d": vec,
                }

    if extra_dir is not None and extra_dir.is_dir():
        for jf in sorted(extra_dir.glob("*.json")):
            try:
                obj = json.loads(jf.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(obj, dict) and isinstance(obj.get("vector_6d"), dict) and obj.get("author"):
                name = str(obj["author"]).strip()
                registry[name] = {
                    "author": name,
                    "calibration_tier": str(obj.get("calibration_tier") or "calibrated_local"),
                    "source_text_stored": False,
                    "vector_6d": {k: float(obj["vector_6d"].get(k) or 0.0) for k, _, _ in FINGERPRINT_DIMS},
                }

    # Explicitly tag all remaining registered authors as technique_only (no fabricated baselines)
    ac_path = Path(__file__).resolve().parent / "data" / "authors_config.json"
    if ac_path.is_file():
        ac = json.loads(ac_path.read_text(encoding="utf-8"))
        authors_map = ac.get("author_profiles") or ac.get("authors") or {}
        if isinstance(authors_map, dict):
            for name in authors_map.keys():
                if name not in registry:
                    registry[name] = {
                        "author": name,
                        "calibration_tier": "technique_only",
                        "note": "技法参考，无实测统计指纹（可本地运行 writseal fingerprint-build 校准）",
                        "vector_6d": None,
                    }
    return registry


def compute_fingerprint_distance(
    text_fp: Dict[str, float],
    ref_fp: Dict[str, float],
) -> Dict[str, Any]:
    """Compute weighted normalized Euclidean distance & actionable drift feedback between 6D vectors."""
    sq_sum = 0.0
    w_sum = 0.0
    deltas: Dict[str, Dict[str, float]] = {}
    drifts: List[Tuple[float, str, float, float]] = []
    for key, scale, weight in FINGERPRINT_DIMS:
        t_val = float(text_fp.get(key) or 0.0)
        r_val = float(ref_fp.get(key) or 0.0)
        diff = t_val - r_val
        norm_err = abs(diff) / scale
        sq_sum += weight * (norm_err ** 2)
        w_sum += weight
        deltas[key] = {"actual": round(t_val, 4), "target": round(r_val, 4), "delta": round(diff, 4)}
        if norm_err >= 0.65:
            drifts.append((norm_err, key, t_val, r_val))
    dist = round(math.sqrt(sq_sum / w_sum), 4) if w_sum > 0 else 0.0
    similarity = round(max(0.0, 100.0 * math.exp(-0.7 * dist)), 1)
    drifts.sort(key=lambda x: x[0], reverse=True)
    feedback_items: List[str] = []
    for _, key, actual, target in drifts[:3]:
        direction = "偏高，请压低" if actual > target else "偏低，请提高"
        feedback_items.append(f"{_DIM_LABELS_ZH[key]}当前 {actual:.3f}（目标 {target:.3f}，{direction}）")
    return {
        "distance": dist,
        "similarity_0_100": similarity,
        "per_dim_delta": deltas,
        "drift_count": len(drifts),
        "style_feedback": "；".join(feedback_items),
    }


def route_by_fingerprint(
    text: str,
    *,
    extra_dir: Optional[Path] = None,
    top_n: int = 3,
    mode: str = "auto",
    custom_contracts: Optional[Sequence[str]] = None,
    allow_override: bool = False,
) -> Dict[str, Any]:
    """Route a draft via 16D contract distance (default across all 36 masters) or 6D calibrated fingerprints."""
    use_6d = (mode == "fingerprint6") or (mode == "auto" and extra_dir is not None)
    if not use_6d:
        if __package__:
            from . import style_contract as _sc
        else:
            import style_contract as _sc  # type: ignore
        res = _sc.attribute_author_blind(text, custom_contracts=custom_contracts, allow_override=allow_override)
        contracts = _sc.load_style_contracts(custom_contracts, allow_override=allow_override)
        matches = [
            {
                "author": r["author"],
                "evidence_tier": (contracts.get(r["author"]) or {}).get("evidence_tier", "B"),
                "distance_16d": r["distance_16d"],
                "compliance_rate": r["compliance_rate"],
                "score": r["score"],
            }
            for r in res["rankings"][: max(1, int(top_n))]
        ]
        return {
            "schema_version": "writseal.style_route.v2",
            "method": "contract_16d_distance_and_compliance",
            "candidate_pool_size": len(res["rankings"]),
            "text_vector_16d": res["vector_16d"],
            "top_matches": matches,
        }
    text_fp = extract_fingerprint_6d([text])
    registry = load_fingerprint_registry(extra_dir=extra_dir)
    ranked: List[Dict[str, Any]] = []
    uncalibrated: List[str] = []
    for author, rec in registry.items():
        vec = rec.get("vector_6d")
        if not isinstance(vec, dict):
            uncalibrated.append(author)
            continue
        d = compute_fingerprint_distance(text_fp, vec)
        ranked.append({
            "author": author,
            "calibration_tier": rec["calibration_tier"],
            "similarity_0_100": d["similarity_0_100"],
            "distance": d["distance"],
            "style_feedback": d["style_feedback"],
        })
    ranked.sort(key=lambda x: x["distance"])
    return {
        "schema_version": "writseal.style_route.v1",
        "method": "fingerprint_6d_euclidean",
        "text_vector_6d": text_fp,
        "calibrated_count": len(ranked),
        "technique_only_count": len(uncalibrated),
        "top_matches": ranked[: max(1, int(top_n))],
        "technique_only_authors": sorted(uncalibrated),
    }


def add_fingerprint_subparsers(subparsers: Any) -> None:
    """Register `writseal fingerprint-build` and `writseal style-route` subcommands."""
    p_bld = subparsers.add_parser(
        "fingerprint-build",
        help="Build a copyright-safe pure-numeric 6D style fingerprint JSON from a local author corpus directory.",
    )
    p_bld.add_argument("--author", required=True, help="Author name (e.g., 老舍, 张爱玲, 加缪).")
    p_bld.add_argument("--dir", required=True, help="Local directory of .txt/.md texts for statistical extraction.")
    p_bld.add_argument("--out", required=True, help="Output fingerprint JSON path (stores zero source text).")
    p_bld.set_defaults(func=cmd_fingerprint_build)

    p_rt = subparsers.add_parser(
        "style-route",
        help="Match a draft text via 16D contract distance across 36 masters (default) or 6D fingerprints.",
    )
    p_rt.add_argument("--file", required=True, help="Path to draft .txt/.md file.")
    p_rt.add_argument("--fingerprint-dir", default=None, help="Optional directory containing local calibrated *.json fingerprints.")
    p_rt.add_argument("--top-n", type=int, default=3, help="Number of closest authors to return.")
    p_rt.add_argument("--mode", choices=["auto", "contract16", "fingerprint6"], default="auto", help="Routing mode: contract16 (default across all 36 masters) or fingerprint6.")
    p_rt.add_argument("--custom-contract", action="append", default=[], help="Optional compiled custom 16D style contract JSON path (repeatable).")
    p_rt.add_argument("--allow-override-builtin", action="store_true", help="Allow --custom-contract to override a built-in author.")
    p_rt.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_rt.set_defaults(func=cmd_style_route)


def cmd_fingerprint_build(args: argparse.Namespace) -> int:
    chapter_discovery.configure_utf8_stdio()
    try:
        res = build_local_fingerprint(args.author, Path(args.dir), Path(args.out))
    except (FileNotFoundError, ValueError, UnicodeDecodeError, OSError) as exc:
        print(f"指纹构建错误：{exc}", file=sys.stderr)
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_style_route(args: argparse.Namespace) -> int:
    chapter_discovery.configure_utf8_stdio()
    try:
        fp = Path(args.file)
        chapter_discovery.ensure_no_symlink_in_path(str(fp))
        txt = chapter_discovery.read_chapter_text(str(fp))
        extra = Path(args.fingerprint_dir) if args.fingerprint_dir else None
        res = route_by_fingerprint(txt, extra_dir=extra, top_n=args.top_n, mode=getattr(args, 'mode', 'auto'), custom_contracts=getattr(args, 'custom_contract', None) or None, allow_override=bool(getattr(args, 'allow_override_builtin', False)))
    except (FileNotFoundError, ValueError, UnicodeDecodeError, OSError) as exc:
        print(f"指纹路由错误：{exc}", file=sys.stderr)
        return 2
    if getattr(args, "json", False):
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif res.get("schema_version") == "writseal.style_route.v2":
        print(f"=== WRITSEAL 16D CONTRACT ROUTE (候选池={res['candidate_pool_size']}位大师) ===")
        for idx, m in enumerate(res["top_matches"], 1):
            print(f"{idx}. {m['author']} [{m.get('evidence_tier', 'B')}级] 契约达标={m['compliance_rate']:.0%} | 距离={m['distance_16d']} | 综合分={m['score']}")
    else:
        print(f"=== WRITSEAL 6D STYLE ROUTE (已校准={res['calibrated_count']} | 技法参考={res['technique_only_count']}) ===")
        for idx, m in enumerate(res["top_matches"], 1):
            print(f"{idx}. {m['author']} [{m['calibration_tier']}] 相似度={m['similarity_0_100']} (距离={m['distance']})")
            if m["style_feedback"]:
                print(f"   偏差提示：{m['style_feedback']}")
    return 0
