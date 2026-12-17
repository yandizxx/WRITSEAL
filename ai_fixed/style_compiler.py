#!/usr/bin/env python3
"""WRITSEAL Custom 16D Style Contract Compiler (`writseal style-compile`).

Zero external dependencies, pure Python >= 3.10 standard library.
Compiles 2+ local UTF-8 sample chapters (>= 600 CJK chars) into an executable
16D `A_user_calibrated` style contract JSON (`writseal.custom_style_contract.v1`)
that plugs directly into `style-contract`, `style-blend`, `brief`, `draft-diff`,
and `draft-loop` via `--custom-contract <path>`.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import stat
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

if __package__:
    from . import chapter_discovery, style_contract
else:
    import chapter_discovery  # type: ignore[no-redef]
    import style_contract  # type: ignore[no-redef]

SCHEMA_VERSION = "writseal.custom_style_contract.v1"
DEFAULT_MIN_SAMPLES = 2
DEFAULT_MIN_TOTAL_CJK = 600
MAX_CONTRACT_FILE_BYTES = 10 * 1024 * 1024

# 11 high-signal mechanism targets spanning Bone (4), Flesh (3), and Flavor (4)
# so every custom contract can play any role in `style-blend` with native coverage.
_COMPILED_METRIC_SPECS: Tuple[Tuple[str, str, float, float, float], ...] = (
    # (metric_key, cn_label, min_floor_margin, lower_clamp, upper_clamp)
    ("avg_sentence_len", "均句长", 3.5, 4.0, 65.0),
    ("sentence_length_cv", "句长变异系数", 0.14, 0.05, 2.0),
    ("short_burst_ratio", "短句爆发比", 0.12, 0.0, 1.0),
    ("action_tail_para_ratio", "动作收尾段比", 0.15, 0.0, 1.0),
    ("dialogue_ratio", "对话占比", 0.10, 0.0, 0.95),
    ("sensory_density", "感官密度", 0.5, 0.0, 40.0),
    ("material_color_anchor_per_1k", "器物色彩锚点", 2.0, 0.0, 80.0),
    ("narrator_explanation_ratio", "旁白解释比", 0.06, 0.0, 0.80),
    ("lexical_diversity", "词汇多样性", 0.08, 0.10, 1.0),
    ("emotion_label_per_1k", "情绪直说密度", 1.2, 0.0, 30.0),
    ("metaphor_simile_per_1k", "比喻密度", 1.2, 0.0, 40.0),
)


def read_safe_utf8(path: str, max_bytes: int = MAX_CONTRACT_FILE_BYTES) -> str:
    """Safely read a regular UTF-8 file (no symlinks, non-blocking FIFO guard, size cap)."""
    chapter_discovery.ensure_no_symlink_in_path(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"目标路径不是普通文件：{path}")
        if st.st_size > max_bytes:
            raise ValueError(f"文件体积超过上限（{st.st_size} > {max_bytes} 字节）：{path}")
        buf = bytearray()
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise ValueError(f"文件体积超过上限（>{max_bytes} 字节）：{path}")
    finally:
        os.close(fd)
    return bytes(buf).decode("utf-8")


def _discover_sample_files(samples_dir: str) -> List[Path]:
    chapter_discovery.ensure_no_symlink_in_path(samples_dir)
    root = Path(samples_dir)
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"样稿目录不存在或非目录：{samples_dir}")
    files = [
        p for p in root.iterdir()
        if p.is_file() and not p.is_symlink() and p.suffix.lower() in (".txt", ".md")
    ]
    files.sort(key=lambda p: chapter_discovery.natural_path_key(str(p)))
    return files


def _mean_and_std(vals: Sequence[float]) -> Tuple[float, float]:
    n = len(vals)
    if n == 0:
        return 0.0, 0.0
    mu = sum(vals) / n
    var = sum((v - mu) ** 2 for v in vals) / n
    return mu, math.sqrt(var)


def _build_mechanism_targets(
    vectors: Sequence[Dict[str, float]], std_factor: float
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, float]]:
    centroid: Dict[str, float] = {}
    for k in style_contract.MECHANISM_16D_KEYS:
        mu, _ = _mean_and_std([float(v.get(k, 0.0)) for v in vectors])
        centroid[k] = round(mu, 4)

    targets: Dict[str, Dict[str, Any]] = {}
    for key, label, floor_m, lo_clamp, hi_clamp in _COMPILED_METRIC_SPECS:
        vals = [float(v.get(key, 0.0)) for v in vectors]
        mu, sd = _mean_and_std(vals)
        margin = max(sd * std_factor, floor_m)
        lo = round(max(lo_clamp, mu - margin), 3)
        hi = round(min(hi_clamp, mu + margin), 3)
        if lo > hi:
            lo = hi
        entry: Dict[str, Any] = {"label": label}
        if lo > lo_clamp or key in ("avg_sentence_len", "sentence_length_cv", "lexical_diversity"):
            entry["min"] = lo
        entry["max"] = hi
        targets[key] = entry
    return targets, centroid


def compile_custom_contract(
    samples_dir: str,
    name: str,
    *,
    tag: str = "",
    min_samples: int = DEFAULT_MIN_SAMPLES,
    min_total_cjk: int = DEFAULT_MIN_TOTAL_CJK,
    std_factor: float = 1.5,
    anti_style_traps: Sequence[str] = (),
) -> Dict[str, Any]:
    """Compile local sample chapters into an executable 16D `A_user_calibrated` contract."""
    clean_name = str(name or "").strip()
    if not clean_name:
        raise ValueError("自定义文风名称不能为空（--name）。")
    if min_samples < 1:
        raise ValueError("min_samples 必须 >= 1。")
    if std_factor <= 0:
        raise ValueError("std_factor 必须 > 0。")

    files = _discover_sample_files(samples_dir)
    vectors: List[Dict[str, float]] = []
    used_files: List[str] = []
    total_cjk = 0
    for fpath in files:
        txt = read_safe_utf8(str(fpath))
        ext = style_contract.extract_mechanism_12d(txt)
        cjk = int(ext.get("cjk_chars", 0))
        if cjk <= 0:
            continue
        vectors.append(ext["vector_16d"])
        used_files.append(fpath.name)
        total_cjk += cjk

    if len(vectors) < min_samples:
        raise ValueError(
            f"有效样稿数量不足：发现 {len(vectors)} 篇（至少需要 {min_samples} 篇含中文字符的 .txt/.md 文件）。"
        )
    if total_cjk < min_total_cjk:
        raise ValueError(
            f"样稿总中文字数不足：当前 {total_cjk} 字（至少需要 {min_total_cjk} 字以防过拟合）。"
        )

    targets, centroid = _build_mechanism_targets(vectors, std_factor=std_factor)
    traps = list(dict.fromkeys(str(t).strip() for t in anti_style_traps if str(t).strip()))
    clean_tag = str(tag or "").strip() or f"自定义本地16D实测契约（{len(vectors)}篇 / {total_cjk}字）"
    must_do = [
        (
            f"对齐本地实测基线：均句长约 {centroid['avg_sentence_len']:.1f} 字、"
            f"对话占比约 {centroid['dialogue_ratio']:.2f}、感官密度约 {centroid['sensory_density']:.1f}/百字、"
            f"旁白解释比 <= {targets['narrator_explanation_ratio']['max']:.2f}。"
        ),
        "保持实测器物锚点与动作收尾习惯，禁止用抽象心理宣判替代具体动作。",
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "author": clean_name,
        "tag": clean_tag,
        "evidence_tier": "A",
        "evidence_subtier": "A_user_calibrated",
        "sample_count": len(vectors),
        "total_cjk_chars": total_cjk,
        "sample_files": used_files,
        "std_factor": round(float(std_factor), 3),
        "centroid_16d": centroid,
        "mechanism_targets": targets,
        "anti_style_traps": traps,
        "confusable_neighbors": [],
        "differentiation_rule": "",
        "prompt_rules": {"must_do": must_do, "must_avoid": traps[:6]},
        "directive_templates": {},
    }


def _validate_custom_contract_obj(obj: Any, source_path: str) -> Tuple[str, Dict[str, Any]]:
    if not isinstance(obj, dict):
        raise ValueError(f"自定义契约 JSON 根节点必须是对象：{source_path}")
    author = str(obj.get("author") or "").strip()
    if not author:
        raise ValueError(f"自定义契约缺少非空 `author` 字段：{source_path}")
    targets = obj.get("mechanism_targets")
    if not isinstance(targets, dict) or not targets:
        raise ValueError(f"自定义契约缺少非空 `mechanism_targets` 对象：{source_path}")
    valid_keys = set(style_contract.MECHANISM_16D_KEYS)
    for k, bounds in targets.items():
        if k not in valid_keys:
            raise ValueError(f"自定义契约包含未知 16D 维度 `{k}`：{source_path}")
        if not isinstance(bounds, dict):
            raise ValueError(f"维度 `{k}` 靶子必须是对象：{source_path}")
        lo, hi = bounds.get("min"), bounds.get("max")
        if lo is None and hi is None:
            raise ValueError(f"维度 `{k}` 至少需定义 min 或 max：{source_path}")
        if lo is not None and hi is not None and float(lo) > float(hi):
            raise ValueError(f"维度 `{k}` 下界大于上界（{lo} > {hi}）：{source_path}")
    normalized = dict(obj)
    normalized["author"] = author
    normalized.setdefault("tag", f"自定义16D契约（{author}）")
    normalized.setdefault("evidence_tier", "A")
    normalized.setdefault("evidence_subtier", "A_user_calibrated")
    normalized.setdefault("anti_style_traps", [])
    normalized.setdefault("confusable_neighbors", [])
    normalized.setdefault("differentiation_rule", "")
    normalized.setdefault("prompt_rules", {"must_do": [], "must_avoid": []})
    normalized.setdefault("directive_templates", {})
    return author, normalized


def load_custom_contracts(
    paths: Sequence[str],
    *,
    builtin_names: Optional[Set[str]] = None,
    allow_override: bool = False,
) -> Dict[str, Dict[str, Any]]:
    """Safely load and validate one or more custom 16D style contract JSON files."""
    loaded: Dict[str, Dict[str, Any]] = {}
    for raw_p in paths:
        p_str = str(raw_p or "").strip()
        if not p_str:
            raise ValueError("--custom-contract 路径不能为空。")
        raw_txt = read_safe_utf8(p_str)
        try:
            obj = json.loads(raw_txt)
        except json.JSONDecodeError as exc:
            raise ValueError(f"自定义契约 JSON 解析失败（{p_str}）：{exc}") from exc
        author, contract = _validate_custom_contract_obj(obj, p_str)
        if builtin_names and author in builtin_names and not allow_override:
            raise ValueError(
                f"自定义文风「{author}」与内置作家重名，默认禁止覆盖（如需显式覆盖请加 --allow-override-builtin）。"
            )
        if author in loaded:
            raise ValueError(f"多个 --custom-contract 文件包含重复文风名「{author}」。")
        loaded[author] = contract
    return loaded


def cmd_style_compile(args: argparse.Namespace) -> int:
    chapter_discovery.configure_utf8_stdio()
    try:
        traps = [t.strip() for t in (getattr(args, "trap", None) or []) if t and t.strip()]
        contract = compile_custom_contract(
            args.dir,
            args.name,
            tag=getattr(args, "tag", "") or "",
            min_samples=int(getattr(args, "min_samples", DEFAULT_MIN_SAMPLES)),
            min_total_cjk=int(getattr(args, "min_cjk", DEFAULT_MIN_TOTAL_CJK)),
            std_factor=float(getattr(args, "std_factor", 1.5)),
            anti_style_traps=traps,
        )
        if getattr(args, "out", None):
            out_path = Path(args.out)
            chapter_discovery.write_safe_utf8(out_path, json.dumps(contract, ensure_ascii=False, indent=2) + "\n")
    except (ValueError, FileNotFoundError, UnicodeDecodeError, OSError) as exc:
        print(f"自定义文风编译失败：{exc}", file=sys.stderr)
        return 2
    if getattr(args, "json", False) or not getattr(args, "out", None):
        print(json.dumps(contract, ensure_ascii=False, indent=2))
    else:
        print(
            f"已编译自定义 16D 文风契约：{contract['author']}（{contract['sample_count']} 篇 / "
            f"{contract['total_cjk_chars']} 字，{len(contract['mechanism_targets'])} 维靶子）-> {args.out}"
        )
    return 0


def add_compile_subparser(sub: Any) -> None:
    p = sub.add_parser(
        "style-compile",
        help="Compile 2+ local UTF-8 sample chapters (>=600 CJK chars) into an executable 16D custom style contract JSON.",
    )
    p.add_argument("--dir", required=True, help="Directory of local UTF-8 .txt/.md sample chapters (no symlinks).")
    p.add_argument("--name", required=True, help="Custom style name (used later in --author / --bone / --flesh / --flavor).")
    p.add_argument("--tag", default="", help="Optional short style description tag.")
    p.add_argument("--out", default=None, help="Optional output JSON path for the compiled custom contract.")
    p.add_argument("--min-samples", type=int, default=DEFAULT_MIN_SAMPLES, help=f"Minimum valid sample files (default: {DEFAULT_MIN_SAMPLES}).")
    p.add_argument("--min-cjk", type=int, default=DEFAULT_MIN_TOTAL_CJK, help=f"Minimum total CJK characters (default: {DEFAULT_MIN_TOTAL_CJK}).")
    p.add_argument("--std-factor", type=float, default=1.5, help="Std multiplier for target bounds (default: 1.5).")
    p.add_argument("--trap", action="append", default=[], help="Optional anti-style cliché phrase to forbid (repeatable).")
    p.add_argument("--json", action="store_true", help="Print compiled contract JSON to stdout even when --out is set.")
    p.set_defaults(func=cmd_style_compile)
