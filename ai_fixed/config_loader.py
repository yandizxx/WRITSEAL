#!/usr/bin/env python3
"""Zero-dependency config loader and strict validator for sepia_lint (v8.2.4).

Loads default parameters from config/lint_config.json and config/authors_config.json,
supports partial user override via --config <path>, and raises ConfigValidationError
with human-readable messages on any malformed or out-of-range configuration.
"""

from __future__ import annotations

import copy
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Tuple

def _resolve_default_config_dir() -> Path:
    pkg_data = Path(__file__).resolve().parent / "data"
    if (pkg_data / "lint_config.json").is_file():
        return pkg_data
    repo_cfg = Path(__file__).resolve().parent.parent / "config"
    if (repo_cfg / "lint_config.json").is_file():
        return repo_cfg
    return pkg_data


CONFIG_DIR = _resolve_default_config_dir()
DEFAULT_LINT_CONFIG_PATH = CONFIG_DIR / "lint_config.json"
DEFAULT_AUTHORS_CONFIG_PATH = CONFIG_DIR / "authors_config.json"


def get_package_version() -> str:
    """Read single-source version from default lint_config.json without crashing on broken config."""
    try:
        data = _read_json_dict(DEFAULT_LINT_CONFIG_PATH, "默认检测配置")
        ver = str(data.get("_schema_version", "")).strip()
        if ver.startswith("v"):
            ver = ver[1:]
        if ver:
            return ver
    except Exception:
        pass
    return "0.0.0-invalid-config"

REQUIRED_SCORE_WEIGHT_KEYS = (
    "cliche",
    "emotion_label",
    "metaphor_abuse",
    "ending_sublimation",
    "parallelism_pileup",
    "rhythm_uniformity",
)
REQUIRED_FOUR_DIM_KEYS = ("language_clean", "character", "plot", "narrative")
REQUIRED_CATEGORY_KEYS = (
    "cliche",
    "emotion_label",
    "metaphor_abuse",
    "ending_sublimation",
    "parallelism_pileup",
    "sentence_structure",
)
REQUIRED_THRESHOLD_KEYS = (
    "rework_threshold",
    "aphorism_cap_per_1k",
    "short_slop_max_chars",
    "short_slop_min_density",
    "four_layer_min_long_chars",
    "flat_sketch_max_score",
    "flat_sketch_stacked_max_score",
)
OPTIONAL_THRESHOLD_KEYS = {
    "min_score_chars": 200.0,
    "short_min_hits": 2.0,
    "attention_density_per_1k": 1.5,
    "rework_density_per_1k": 3.0,
}
ALLOWED_LINT_TOP_KEYS = {
    "_schema_version",
    "_comment",
    "score_weights",
    "four_dim_weights",
    "category_labels",
    "thresholds",
    "rule_patterns",
    "extra_rule_patterns",
    "author_prompt_tier",
    "advisory_rules",
}


class ConfigValidationError(ValueError):
    """Raised when a default or user-supplied config file fails loading or validation."""


def _read_json_dict(path: Path, label: str) -> Dict[str, Any]:
    if not path.exists():
        raise ConfigValidationError(f"{label}文件不存在: {path}")
    if not path.is_file():
        raise ConfigValidationError(f"{label}路径不是有效文件: {path}")
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ConfigValidationError(f"无法读取{label}文件 ({path}): {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigValidationError(
            f"{label} JSON 语法错误 ({path}, 第{exc.lineno}行第{exc.colno}列): {exc.msg}"
        ) from exc
    if not isinstance(data, dict):
        raise ConfigValidationError(f"{label}根节点必须是 JSON 对象 (dict)，当前为 {type(data).__name__}")
    return data


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def _validate_weight_dict(
    mapping: Any,
    section: str,
    required_keys: Tuple[str, ...],
) -> Dict[str, float]:
    if not isinstance(mapping, dict):
        raise ConfigValidationError(f"`{section}` 必须是 JSON 对象 (dict)")
    unknown = set(mapping.keys()) - set(required_keys)
    if unknown:
        raise ConfigValidationError(f"`{section}` 包含未知字段: {sorted(unknown)}")
    missing = set(required_keys) - set(mapping.keys())
    if missing:
        raise ConfigValidationError(f"`{section}` 缺少必填字段: {sorted(missing)}")
    out: Dict[str, float] = {}
    for k in required_keys:
        v = mapping[k]
        if not _is_number(v) or float(v) < 0.0:
            raise ConfigValidationError(f"`{section}.{k}` 必须是非负数字，当前值: {v!r}")
        out[k] = float(v)
    if sum(out.values()) <= 0.0:
        raise ConfigValidationError(f"`{section}` 权重总和必须大于 0")
    return out


def _validate_thresholds(mapping: Any) -> Dict[str, float]:
    if not isinstance(mapping, dict):
        raise ConfigValidationError("`thresholds` 必须是 JSON 对象 (dict)")
    unknown = set(mapping.keys()) - (set(REQUIRED_THRESHOLD_KEYS) | set(OPTIONAL_THRESHOLD_KEYS.keys()))
    if unknown:
        raise ConfigValidationError(f"`thresholds` 包含未知字段: {sorted(unknown)}")
    missing = set(REQUIRED_THRESHOLD_KEYS) - set(mapping.keys())
    if missing:
        raise ConfigValidationError(f"`thresholds` 缺少必填字段: {sorted(missing)}")

    out: Dict[str, float] = {}
    for k in REQUIRED_THRESHOLD_KEYS:
        v = mapping[k]
        if not _is_number(v):
            raise ConfigValidationError(f"`thresholds.{k}` 必须是数字，当前值: {v!r}")
        fv = float(v)
        if k in ("rework_threshold", "flat_sketch_max_score", "flat_sketch_stacked_max_score") and not (0.0 <= fv <= 100.0):
            raise ConfigValidationError(f"`thresholds.{k}` 必须在 0~100 之间，当前值: {fv}")
        if k in ("aphorism_cap_per_1k", "short_slop_min_density") and fv < 0.0:
            raise ConfigValidationError(f"`thresholds.{k}` 不能为负数，当前值: {fv}")
        if k in ("short_slop_max_chars", "four_layer_min_long_chars") and fv < 1.0:
            raise ConfigValidationError(f"`thresholds.{k}` 必须 >= 1，当前值: {fv}")
        out[k] = fv
    if out["flat_sketch_stacked_max_score"] < out["flat_sketch_max_score"]:
        raise ConfigValidationError(
            f"`thresholds.flat_sketch_stacked_max_score` ({out['flat_sketch_stacked_max_score']}) "
            f"不能小于 `thresholds.flat_sketch_max_score` ({out['flat_sketch_max_score']})"
        )
    for k, default_v in OPTIONAL_THRESHOLD_KEYS.items():
        v = mapping.get(k, default_v)
        if not _is_number(v):
            raise ConfigValidationError(f"`thresholds.{k}` 必须是有效数字，当前值: {v!r}")
        fv = float(v)
        if k in ("min_score_chars", "short_min_hits"):
            if fv < 1.0 or not fv.is_integer():
                raise ConfigValidationError(f"`thresholds.{k}` 必须是 >= 1 的整数，当前值: {v!r}")
        elif fv < 0.0:
            raise ConfigValidationError(f"`thresholds.{k}` 不能为负数，当前值: {v!r}")
        out[k] = fv
    if out["attention_density_per_1k"] > out["rework_density_per_1k"]:
        raise ConfigValidationError("`thresholds.attention_density_per_1k` 不能大于 `rework_density_per_1k`")
    return out


def _compile_rule_list(
    raw_rules: Any,
    section: str,
    valid_categories: Tuple[str, ...],
) -> List[Tuple[str, str, re.Pattern, str]]:
    if not isinstance(raw_rules, list):
        raise ConfigValidationError(f"`{section}` 必须是列表 (list)")
    compiled: List[Tuple[str, str, re.Pattern, str]] = []
    for idx, item in enumerate(raw_rules):
        if not isinstance(item, dict):
            raise ConfigValidationError(f"`{section}[{idx}]` 必须是对象 (dict)")
        for req in ("category", "label", "pattern", "suggestion"):
            if req not in item or not isinstance(item[req], str) or not item[req].strip():
                raise ConfigValidationError(f"`{section}[{idx}].{req}` 必须是非空字符串")
        cat = item["category"]
        if cat not in valid_categories:
            raise ConfigValidationError(
                f"`{section}[{idx}].category` 非法: {cat!r}，可选值: {list(valid_categories)}"
            )
        try:
            rx = re.compile(item["pattern"])
        except re.error as exc:
            raise ConfigValidationError(
                f"`{section}[{idx}]` ({item['label']}) 正则表达式语法错误: {exc}"
            ) from exc
        compiled.append((cat, item["label"], rx, item["suggestion"]))
    return compiled


def _compile_advisory_rules(advisory_cfg: Any) -> Dict[str, Any]:
    """Compile optional advisory-only rules (e.g., lifestyle brand density)."""
    lb_raw = advisory_cfg.get("lifestyle_brands") if isinstance(advisory_cfg, dict) else None
    if not isinstance(lb_raw, dict):
        return {"lifestyle_brands": {"enabled": False, "scene_window_chars": 600, "scene_unique_threshold": 2, "chapter_repeat_threshold": 3, "patterns": []}}
    enabled = bool(lb_raw.get("enabled", True))
    compiled = [
        (str(e["label"]), re.compile(str(e["pattern"]), re.IGNORECASE))
        for e in lb_raw.get("patterns", [])
        if enabled and isinstance(e, dict) and e.get("label") and e.get("pattern")
    ]
    return {
        "lifestyle_brands": {
            "enabled": enabled,
            "scene_window_chars": int(lb_raw.get("scene_window_chars", 600)),
            "scene_unique_threshold": int(lb_raw.get("scene_unique_threshold", 2)),
            "chapter_repeat_threshold": int(lb_raw.get("chapter_repeat_threshold", 3)),
            "patterns": compiled,
        }
    }


def load_lint_config(override_path: Optional[str] = None) -> Dict[str, Any]:
    """Load default config/lint_config.json, merge optional user override, and validate strictly."""
    base = _read_json_dict(DEFAULT_LINT_CONFIG_PATH, "默认检测配置")
    merged = copy.deepcopy(base)

    if override_path is not None:
        user_cfg = _read_json_dict(Path(override_path), "自定义配置")
        unknown_top = set(user_cfg.keys()) - ALLOWED_LINT_TOP_KEYS
        if unknown_top:
            raise ConfigValidationError(
                f"自定义配置包含未识别顶层字段: {sorted(unknown_top)}（允许字段: {sorted(ALLOWED_LINT_TOP_KEYS)}）"
            )
        for dict_key in ("score_weights", "four_dim_weights", "category_labels", "thresholds"):
            if dict_key in user_cfg:
                if not isinstance(user_cfg[dict_key], dict):
                    raise ConfigValidationError(f"自定义配置 `{dict_key}` 必须是 JSON 对象 (dict)")
                merged[dict_key].update(user_cfg[dict_key])
        if "rule_patterns" in user_cfg:
            merged["rule_patterns"] = user_cfg["rule_patterns"]
        if "extra_rule_patterns" in user_cfg:
            merged["extra_rule_patterns"] = user_cfg["extra_rule_patterns"]
        if "author_prompt_tier" in user_cfg:
            if not isinstance(user_cfg["author_prompt_tier"], dict):
                raise ConfigValidationError("自定义配置 `author_prompt_tier` 必须是 JSON 对象 (dict)")
            merged["author_prompt_tier_override"] = user_cfg["author_prompt_tier"]
        if "advisory_rules" in user_cfg:
            if not isinstance(user_cfg["advisory_rules"], dict):
                raise ConfigValidationError("自定义配置 `advisory_rules` 必须是 JSON 对象 (dict)")
            merged["advisory_rules"] = user_cfg["advisory_rules"]

    score_weights = _validate_weight_dict(merged.get("score_weights"), "score_weights", REQUIRED_SCORE_WEIGHT_KEYS)
    four_dim_weights = _validate_weight_dict(
        merged.get("four_dim_weights"), "four_dim_weights", REQUIRED_FOUR_DIM_KEYS
    )
    thresholds = _validate_thresholds(merged.get("thresholds"))

    cat_labels = merged.get("category_labels")
    if not isinstance(cat_labels, dict):
        raise ConfigValidationError("`category_labels` 必须是 JSON 对象 (dict)")
    for k in REQUIRED_CATEGORY_KEYS:
        if k not in cat_labels or not isinstance(cat_labels[k], str) or not cat_labels[k].strip():
            raise ConfigValidationError(f"`category_labels.{k}` 必须是非空字符串")

    base_rules = _compile_rule_list(merged.get("rule_patterns"), "rule_patterns", REQUIRED_CATEGORY_KEYS)
    extra_rules = _compile_rule_list(
        merged.get("extra_rule_patterns", []), "extra_rule_patterns", REQUIRED_CATEGORY_KEYS
    )
    all_rules = base_rules + extra_rules
    if not any(cat == "emotion_label" for cat, _, _, _ in all_rules):
        raise ConfigValidationError("`rule_patterns` 必须至少包含一条 `emotion_label` 规则")

    advisory_compiled = _compile_advisory_rules(merged.get("advisory_rules"))

    return {
        "score_weights": score_weights,
        "four_dim_weights": four_dim_weights,
        "category_labels": {k: str(cat_labels[k]) for k in REQUIRED_CATEGORY_KEYS},
        "thresholds": thresholds,
        "rule_patterns": all_rules,
        "author_prompt_tier_override": merged.get("author_prompt_tier_override"),
        "advisory_rules": advisory_compiled,
    }


def load_authors_config(override_tiers: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Load and validate config/authors_config.json (20-author tiers, profiles, and recipes)."""
    data = _read_json_dict(DEFAULT_AUTHORS_CONFIG_PATH, "默认作家配置")
    for req in ("author_prompt_tier", "genre_lexicons", "genre_labels", "author_profiles", "recipe_profiles", "author_traits", "author_exemptions", "author_metadata"):
        if req not in data:
            raise ConfigValidationError(f"默认作家配置缺少必填字段 `{req}`")

    tiers = copy.deepcopy(data["author_prompt_tier"])
    if not isinstance(tiers, dict) or not tiers:
        raise ConfigValidationError("`author_prompt_tier` 必须是非空对象")

    if override_tiers is not None:
        for author, info in override_tiers.items():
            if not isinstance(info, dict):
                raise ConfigValidationError(f"`author_prompt_tier.{author}` 必须是对象 (dict)")
            if author in tiers:
                tiers[author].update(info)
            else:
                tiers[author] = dict(info)

    for author, info in tiers.items():
        if not isinstance(info, dict):
            raise ConfigValidationError(f"`author_prompt_tier.{author}` 必须是对象 (dict)")
        for field in ("tier", "prompt_weight", "skill_path"):
            if field not in info or not isinstance(info[field], str) or not info[field].strip():
                raise ConfigValidationError(f"`author_prompt_tier.{author}.{field}` 必须是非空字符串")

    base_authors = set(data["author_profiles"].keys())
    for tbl_name in ("author_traits", "author_exemptions", "author_metadata"):
        tbl = data.get(tbl_name)
        if not isinstance(tbl, dict):
            raise ConfigValidationError(f"`{tbl_name}` 必须是对象 (dict)")
        missing = sorted(base_authors - set(tbl.keys()))
        if missing:
            raise ConfigValidationError(f"`{tbl_name}` 缺少已注册作家条目: {missing}")

    return {
        "author_prompt_tier": tiers,
        "style_tracks": data.get("style_tracks", {}),
        "genre_lexicons": data["genre_lexicons"],
        "genre_labels": data["genre_labels"],
        "author_profiles": data["author_profiles"],
        "recipe_profiles": data["recipe_profiles"],
        "author_traits": data["author_traits"],
        "author_exemptions": data["author_exemptions"],
        "author_metadata": data["author_metadata"],
    }


@dataclass(frozen=True)
class LintConfig:
    """Immutable validated runtime configuration snapshot for WRITSEAL."""

    score_weights: Mapping[str, float]
    four_dim_weights: Mapping[str, float]
    category_labels: Mapping[str, str]
    rule_patterns: Tuple[Tuple[str, str, re.Pattern, str], ...]
    emotion_word_re: re.Pattern
    rework_threshold: float
    min_score_chars: int
    short_min_hits: int
    attention_density_per_1k: float
    rework_density_per_1k: float
    aphorism_cap_per_1k: float
    short_slop_max_chars: int
    short_slop_min_density: float
    four_layer_min_long_chars: int
    flat_sketch_max_score: float
    flat_sketch_stacked_max_score: float
    advisory_rules: Mapping[str, Any]
    author_prompt_tier: Mapping[str, Dict[str, str]]
    genre_lexicons: Mapping[str, List[str]]
    genre_labels: Mapping[str, str]
    author_profiles: Mapping[str, Dict[str, Any]]
    recipe_profiles: Tuple[Dict[str, Any], ...]
    style_tracks: Mapping[str, Dict[str, Any]]


def _deep_freeze(obj: Any) -> Any:
    """Recursively freeze nested dicts/lists/sets into MappingProxyType/tuple/frozenset."""
    if isinstance(obj, dict):
        return MappingProxyType({k: _deep_freeze(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return tuple(_deep_freeze(v) for v in obj)
    if isinstance(obj, tuple):
        return tuple(_deep_freeze(v) for v in obj)
    if isinstance(obj, set):
        return frozenset(_deep_freeze(v) for v in obj)
    return obj


def _deep_thaw(obj: Any) -> Any:
    """Convert deeply frozen config containers back to plain mutable dicts/lists for legacy globals."""
    if isinstance(obj, MappingProxyType):
        return {k: _deep_thaw(v) for k, v in obj.items()}
    if isinstance(obj, tuple):
        return [_deep_thaw(v) for v in obj]
    if isinstance(obj, frozenset):
        return set(obj)
    return obj


def build_lint_config(override_path: Optional[str] = None) -> LintConfig:
    """Load and validate lint + authors config into a deeply immutable LintConfig instance."""
    lint_cfg = load_lint_config(override_path)
    authors_cfg = load_authors_config(lint_cfg.get("author_prompt_tier_override"))
    rules = tuple(lint_cfg["rule_patterns"])
    emotion_re = next(pat for cat, _, pat, _ in rules if cat == "emotion_label")
    th = lint_cfg["thresholds"]
    return LintConfig(
        score_weights=_deep_freeze(lint_cfg["score_weights"]),
        four_dim_weights=_deep_freeze(lint_cfg["four_dim_weights"]),
        category_labels=_deep_freeze(lint_cfg["category_labels"]),
        rule_patterns=rules,
        emotion_word_re=emotion_re,
        rework_threshold=float(th["rework_threshold"]),
        min_score_chars=int(th.get("min_score_chars", 200)),
        short_min_hits=int(th.get("short_min_hits", 2)),
        attention_density_per_1k=float(th.get("attention_density_per_1k", 1.5)),
        rework_density_per_1k=float(th.get("rework_density_per_1k", 3.0)),
        aphorism_cap_per_1k=float(th["aphorism_cap_per_1k"]),
        short_slop_max_chars=int(th["short_slop_max_chars"]),
        short_slop_min_density=float(th["short_slop_min_density"]),
        four_layer_min_long_chars=int(th["four_layer_min_long_chars"]),
        flat_sketch_max_score=float(th["flat_sketch_max_score"]),
        flat_sketch_stacked_max_score=float(th.get("flat_sketch_stacked_max_score", 30.0)),
        advisory_rules=_deep_freeze(lint_cfg.get("advisory_rules", {})),
        author_prompt_tier=_deep_freeze(authors_cfg["author_prompt_tier"]),
        genre_lexicons=_deep_freeze(authors_cfg["genre_lexicons"]),
        genre_labels=_deep_freeze(authors_cfg["genre_labels"]),
        author_profiles=_deep_freeze(authors_cfg["author_profiles"]),
        recipe_profiles=_deep_freeze(authors_cfg["recipe_profiles"]),
        style_tracks=_deep_freeze(authors_cfg.get("style_tracks", {})),
    )
