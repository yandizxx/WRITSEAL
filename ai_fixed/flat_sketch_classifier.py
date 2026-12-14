#!/usr/bin/env python3
"""Layer 1.5 v3.3 Lightweight Explainable Statistical & Sparse Char-Ngram Classifier (WRITSEAL v2.22.0).

Architecture Transparency (v3.0):
  - When `ngram_model` is present with `stylo_blend == 0.0` (bundled default), the final
    risk score is driven by the L2-regularized sparse char 2/3-gram logistic model plus
    a bounded literary cliché prior (`psych_wrap_boost`); the 19 stylometric features are
    computed strictly for transparent human-readable diagnostics and do NOT enter the
    final probability (see `benchmarks/ablation_v219_report.json` for the empirical reason:
    adding 19 features to the probability raised sealed literary human FPR from 2.61% to 9.57%).

Pure Python >= 3.10 standard library, zero external dependencies, 100% offline.
Combines:
  1. 19 transparent stylometric, discourse-cadence, concrete-texture, and
     information-theoretic (`zlib` compression ratio + bigram hapax) features;
  2. Optional L2-regularized sparse Chinese char 2/3-gram logistic model trained on
     open-licensed multi-model Chinese AI-vs-Human corpora (`>= 15M` CJK chars,
     strictly zero `blindtest/` leakage).

All outputs are strictly non-blocking (`advisory_only=True`) and expose exact
per-feature standardized z-scores, additive log-odds contributions, top AI n-gram
cues, and paragraph-level hotspot localization for long chapters.
"""

from __future__ import annotations

import json
import math
import re
import zlib
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

if __package__:
    from . import style_profile
    from .chapter_discovery import ensure_no_symlink_in_path
    from .config_loader import get_package_version
else:
    import style_profile  # type: ignore
    from chapter_discovery import ensure_no_symlink_in_path  # type: ignore
    from config_loader import get_package_version  # type: ignore

CLASSIFIER_SCHEMA_VERSION: str = "2.0"
DEFAULT_MIN_CHARS: int = 80
DEFAULT_MODEL_PATH: Path = Path(__file__).resolve().parent / "data" / "flat_sketch_model.json"

_ZH_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_SENT_SPLIT_RE = re.compile(r"[。！？!?\n]+")
_CLAUSE_SPLIT_RE = re.compile(r"[，,；;。！？!?\n]+")
_FUNC_WORD_RE = re.compile(
    r"虽然|但是|然而|因此|所以|不仅|而且|同时|此外|总之|其实|或许|仿佛|似乎|"
    r"某种|一种|不禁|不由得|显然|逐渐|依然|甚至|不过|只是|终于|竟然|居然"
)
_AI_PSYCH_WRAP_RE = re.compile(
    r"心中涌起|眼底闪过|不易察觉|空气仿佛|时间仿佛|在这一刻|难以言说|难以言喻|莫名的|"
    r"深吸一口气|揉了揉|眉心|嘴角勾起|眉头紧锁|微微一怔|下意识地|目光坚定|无声地|"
    r"仿佛在诉说|笼罩在|弥漫着|缓缓|悄然|骤然|不禁|不由得|一阵|一股"
)
_TIME_ROUTINE_RE = re.compile(
    r"周[一二三四五六日末]|星期[一二三四五六日天]|上午|下午|早晨|傍晚|凌晨|深夜|"
    r"[零一二三四五六七八九十两半\d]+[点时分]半?|准备[做参去回]|每隔|大约[一二三四五六七八九十\d]+"
)
_PRONOUN_OPENER_RE = re.compile(r"^(?:他|她|它|他们|她们|我|我们|这|那)")
_CONCRETE_TEXTURE_RE = re.compile(
    r"漆|锈|渍|屑|缝|痕|茬|沫|灰|泥|霜|雾|炭|木纹|砖|瓦|铁皮|铝|塑料|麻布|棉|瓷|铜|石阶|门槛|灶|锅|碗|勺"
)
_MODIFIER_DE_RE = re.compile(r"[\u4e00-\u9fff]{2,}的[\u4e00-\u9fff]{2,}")
_DIGIT_LATIN_RE = re.compile(r"[0-9A-Za-z%]+")

FEATURE_SPEC: Tuple[Tuple[str, str], ...] = (
    ("sentence_length_cv", "句长变异系数(CV)"),
    ("sentence_length_entropy", "句长信息熵"),
    ("dialogue_ratio", "对白占比"),
    ("sensory_density", "感官锚点密度"),
    ("narrator_explanation_ratio", "叙述解释比"),
    ("lexical_diversity", "词汇多样性(TTR)"),
    ("function_word_density", "虚词/逻辑连接词密度"),
    ("opener_bigram_entropy", "句首二字结构熵"),
    ("clause_length_cv", "分句长度变异系数"),
    ("psych_wrap_density", "心理总结/套式描写密度"),
    ("time_routine_density", "时间流水账锚点密度"),
    ("concrete_texture_density", "具象物理质感密度"),
    ("modifier_de_density", "长定语(XX的XX)密度"),
    ("zlib_compress_ratio", "zlib 信息压缩比(困惑度代理)"),
    ("pronoun_opener_ratio", "代词句首占比"),
    ("mean_clauses_per_sent", "平均单句分句数"),
    ("hapax_bigram_ratio", "二字词独现率(Hapax)"),
    ("comma_period_ratio", "逗号/句末标点比"),
    ("digit_latin_density", "数字/拉丁符号密度"),
)
FEATURE_NAMES: Tuple[str, ...] = tuple(k for k, _ in FEATURE_SPEC)
FEATURE_LABELS: Dict[str, str] = dict(FEATURE_SPEC)

_CACHED_MODEL: Optional[Dict[str, Any]] = None


def _shannon_entropy(counts: Sequence[int]) -> float:
    total = sum(counts)
    if total <= 0:
        return 0.0
    ent = 0.0
    for c in counts:
        if c > 0:
            p = c / float(total)
            ent -= p * math.log2(p)
    return ent


def _coeff_var(vals: Sequence[int]) -> float:
    if len(vals) < 2:
        return 0.0
    mean = sum(vals) / float(len(vals))
    if mean <= 0.0:
        return 0.0
    var = sum((v - mean) ** 2 for v in vals) / float(len(vals))
    return math.sqrt(var) / mean


_PARA_SPLIT_RE = re.compile(r"\n\s*\n|\n")


def extract_char_ngrams(text: str) -> Set[str]:
    """Extract unique Chinese character 2-grams and 3-grams (zero external dependencies)."""
    zh = "".join(_ZH_CHAR_RE.findall(text or ""))
    n = len(zh)
    if n < 2:
        return set()
    ngs = {zh[i:i + 2] for i in range(n - 1)}
    if n >= 3:
        ngs.update(zh[i:i + 3] for i in range(n - 2))
    return ngs


def _score_ngram_model(text: str, ngram_model: Dict[str, Any]) -> Tuple[float, List[Tuple[str, float]]]:
    """Evaluate L2-normalized sparse char 2/3-gram logistic model and return (logit, top_ai_cues)."""
    weights = ngram_model.get("weights") or {}
    bias = float(ngram_model.get("bias", 0.0))
    ngs = extract_char_ngrams(text)
    matched: List[Tuple[str, float]] = []
    for ng in ngs:
        w = weights.get(ng)
        if w is not None:
            matched.append((ng, float(w)))
    if not matched:
        return bias, []
    denom = float(max(len(matched), min(len(ngs), 20)))
    logit = bias + sum(w for _, w in matched) / math.sqrt(denom)
    pos_cues = sorted(((ng, round(w, 3)) for ng, w in matched if w > 0.0), key=lambda x: x[1], reverse=True)
    return logit, pos_cues[:8]


def _extract_discourse_and_entropy_features(
    raw: str,
    sents: Sequence[str],
    inv_100: float,
) -> Dict[str, float]:
    utf8 = raw.encode("utf-8")
    zlib_ratio = len(zlib.compress(utf8, level=6)) / float(max(len(utf8), 1))
    pron_ratio = (
        sum(1 for s in sents if _PRONOUN_OPENER_RE.match(s)) / float(len(sents))
        if sents else 0.0
    )
    clauses_per_sent = [
        len([c for c in _CLAUSE_SPLIT_RE.split(s) if len(_ZH_CHAR_RE.findall(c)) >= 2])
        for s in sents
    ]
    mean_clauses = (sum(clauses_per_sent) / float(len(clauses_per_sent))) if clauses_per_sent else 0.0

    zh_only = "".join(_ZH_CHAR_RE.findall(raw))
    bigrams = [zh_only[i:i + 2] for i in range(max(0, len(zh_only) - 1))]
    bg_counts = Counter(bigrams)
    hapax_ratio = (sum(1 for c in bg_counts.values() if c == 1) / float(len(bigrams))) if bigrams else 0.0

    n_comma = raw.count("，") + raw.count(",")
    n_period = max(1, raw.count("。") + raw.count("！") + raw.count("？"))
    return {
        "psych_wrap_density": round(len(_AI_PSYCH_WRAP_RE.findall(raw)) * inv_100, 4),
        "time_routine_density": round(len(_TIME_ROUTINE_RE.findall(raw)) * inv_100, 4),
        "concrete_texture_density": round(len(_CONCRETE_TEXTURE_RE.findall(raw)) * inv_100, 4),
        "modifier_de_density": round(len(_MODIFIER_DE_RE.findall(raw)) * inv_100, 4),
        "zlib_compress_ratio": round(zlib_ratio, 4),
        "pronoun_opener_ratio": round(pron_ratio, 4),
        "mean_clauses_per_sent": round(mean_clauses, 4),
        "hapax_bigram_ratio": round(hapax_ratio, 4),
        "comma_period_ratio": round(n_comma / float(n_period), 4),
        "digit_latin_density": round(len(_DIGIT_LATIN_RE.findall(raw)) * inv_100, 4),
    }


def extract_statistical_features(text: str) -> Tuple[int, Dict[str, float]]:
    """Extract 19 transparent statistical & information-theoretic features from Chinese prose."""
    raw = text or ""
    cjk_chars = len(_ZH_CHAR_RE.findall(raw))
    inv_100 = 100.0 / float(max(cjk_chars, 1)) if cjk_chars > 0 else 0.0
    prof = style_profile.extract_style_profile([raw])

    func_density = len(_FUNC_WORD_RE.findall(raw)) * inv_100
    sents = [s.strip() for s in _SENT_SPLIT_RE.split(raw) if len(_ZH_CHAR_RE.findall(s)) >= 2]
    openers = ["".join(_ZH_CHAR_RE.findall(s))[:2] for s in sents if len(_ZH_CHAR_RE.findall(s)) >= 2]
    opener_ent = _shannon_entropy(list(Counter(openers).values()))
    max_ent = math.log2(len(openers)) if len(openers) > 1 else 1.0
    norm_opener_ent = opener_ent / max_ent if max_ent > 0 else 0.0

    clause_lens = [n for n in (len(_ZH_CHAR_RE.findall(c)) for c in _CLAUSE_SPLIT_RE.split(raw)) if n >= 2]
    feats = {
        "sentence_length_cv": round(float(prof.get("sentence_length_cv", 0.0)), 4),
        "sentence_length_entropy": round(float(prof.get("sentence_length_entropy", 0.0)), 4),
        "dialogue_ratio": round(float(prof.get("dialogue_ratio", 0.0)), 4),
        "sensory_density": round(float(prof.get("sensory_density", 0.0)), 4),
        "narrator_explanation_ratio": round(float(prof.get("narrator_explanation_ratio", 0.0)), 4),
        "lexical_diversity": round(float(prof.get("lexical_diversity", 0.0)), 4),
        "function_word_density": round(func_density, 4),
        "opener_bigram_entropy": round(norm_opener_ent, 4),
        "clause_length_cv": round(_coeff_var(clause_lens), 4),
    }
    feats.update(_extract_discourse_and_entropy_features(raw, sents, inv_100))
    return cjk_chars, feats


def _sigmoid(z: float) -> float:
    if z >= 30.0:
        return 1.0
    if z <= -30.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


def fit_logistic_model(
    samples: Sequence[Tuple[Dict[str, float], int]],
    l2: float = 2.0,
    lr: float = 0.12,
    epochs: int = 900,
    pos_weight: Optional[float] = None,
) -> Dict[str, Any]:
    """Fit standardized L2-regularized logistic regression in pure Python (deterministic)."""
    if not samples:
        raise ValueError("训练样本不能为空。")
    n = len(samples)
    means: Dict[str, float] = {}
    stds: Dict[str, float] = {}
    for fname in FEATURE_NAMES:
        vals = [float(x[0].get(fname, 0.0)) for x in samples]
        mu = sum(vals) / float(n)
        var = sum((v - mu) ** 2 for v in vals) / float(n)
        means[fname] = round(mu, 6)
        stds[fname] = round(max(math.sqrt(var), 1e-4), 6)

    x_std = [
        [(float(feats.get(f, 0.0)) - means[f]) / stds[f] for f in FEATURE_NAMES]
        for feats, _ in samples
    ]
    ys = [int(y) for _, y in samples]
    n_pos = sum(1 for y in ys if y == 1)
    n_neg = n - n_pos
    eff_pos_w = float(pos_weight) if pos_weight is not None else round(max(1.0, min(4.0, n_neg / float(max(1, n_pos)))), 2)
    d = len(FEATURE_NAMES)
    w = [0.0] * d
    b = 0.0

    for _ in range(epochs):
        gw = [0.0] * d
        gb = 0.0
        for row, y in zip(x_std, ys):
            p = _sigmoid(sum(wi * xi for wi, xi in zip(w, row)) + b)
            sw = eff_pos_w if y == 1 else 1.0
            err = (p - y) * sw
            gb += err
            for j in range(d):
                gw[j] += err * row[j]
        inv_n = 1.0 / float(n)
        step_b = lr * gb * inv_n
        b -= step_b
        max_step = abs(step_b)
        for j in range(d):
            step_w = lr * (gw[j] * inv_n + l2 * w[j] * inv_n)
            w[j] -= step_w
            if abs(step_w) > max_step:
                max_step = abs(step_w)
        if max_step < 1e-6:
            break

    return {
        "schema_version": CLASSIFIER_SCHEMA_VERSION,
        "model_version": get_package_version(),
        "min_chars": DEFAULT_MIN_CHARS,
        "threshold": 0.60,
        "elevated_threshold": 0.42,
        "feature_names": list(FEATURE_NAMES),
        "feature_means": means,
        "feature_stds": stds,
        "weights": {f: round(w[j], 6) for j, f in enumerate(FEATURE_NAMES)},
        "bias": round(b, 6),
    }


def _reject_non_finite_json(constant: str) -> Any:
    raise ValueError(f"Layer 1.5 模型 JSON 包含非法浮点常量: {constant}")


def _freeze_model_nested(data: Dict[str, Any]) -> Dict[str, Any]:
    """Return a top-level dict whose nested weight mappings and feature_names are immutable."""
    frozen: Dict[str, Any] = dict(data)
    if isinstance(frozen.get("feature_names"), list):
        frozen["feature_names"] = tuple(frozen["feature_names"])
    for k in ("feature_means", "feature_stds", "weights"):
        if isinstance(frozen.get(k), dict):
            frozen[k] = MappingProxyType(dict(frozen[k]))
    if isinstance(frozen.get("ngram_model"), dict):
        ng = dict(frozen["ngram_model"])
        if isinstance(ng.get("weights"), dict):
            ng["weights"] = MappingProxyType(dict(ng["weights"]))
        frozen["ngram_model"] = MappingProxyType(ng)
    return frozen


def load_model(model_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load offline-calibrated Layer 1.5 weights from bundled JSON with symlink, finiteness & immutability defense."""
    global _CACHED_MODEL
    if model_path is None and _CACHED_MODEL is not None:
        return dict(_CACHED_MODEL)
    path = Path(model_path) if model_path is not None else DEFAULT_MODEL_PATH
    ensure_no_symlink_in_path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Layer 1.5 统计白描模型文件不存在: {path}")
    data = json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_non_finite_json)
    if not isinstance(data, dict):
        raise ValueError("Layer 1.5 模型 JSON 顶层必须为对象。")
    for req in ("feature_names", "feature_means", "feature_stds", "weights", "bias", "threshold"):
        if req not in data:
            raise ValueError(f"Layer 1.5 模型缺少必要字段: {req}")
    fnames = data["feature_names"]
    if not isinstance(fnames, list):
        raise ValueError("Layer 1.5 模型 feature_names 必须为列表。")
    for k in ("feature_means", "feature_stds", "weights"):
        if not isinstance(data[k], dict) or any(fn not in data[k] for fn in fnames):
            raise ValueError(f"Layer 1.5 模型 {k} 缺少 feature_names 对应键。")
    frozen = _freeze_model_nested(data)
    if model_path is None:
        _CACHED_MODEL = frozen
    return dict(frozen)


def _compute_stylo_logit(
    feats: Dict[str, float],
    mdl: Dict[str, Any],
) -> Tuple[float, List[Dict[str, Any]]]:
    means, stds, weights = mdl["feature_means"], mdl["feature_stds"], mdl["weights"]
    logit = float(mdl["bias"])
    contribs: List[Dict[str, Any]] = []
    for fname in mdl["feature_names"]:
        val = float(feats.get(fname, 0.0))
        mu = float(means[fname])
        sd = max(float(stds[fname]), 1e-4)
        w = float(weights[fname])
        z = (val - mu) / sd
        c = w * z
        logit += c
        contribs.append({
            "feature": fname,
            "label_zh": FEATURE_LABELS.get(fname, fname),
            "value": round(val, 4),
            "z_score": round(z, 3),
            "weight": round(w, 4),
            "contribution": round(c, 4),
            "direction": "ai_risk" if c > 0 else "human_craft",
        })
    return logit, contribs


def _format_drivers_zh(
    contribs: Sequence[Dict[str, Any]],
    top_ng_cues: Sequence[Tuple[str, float]],
    stylo_included: bool = True,
) -> str:
    parts: List[str] = []
    if top_ng_cues:
        ng_str = "、".join(f"「{ng}」(+{w:.2f})" for ng, w in top_ng_cues[:4])
        parts.append(f"高频 AI 语篇特征词：{ng_str}")
    if stylo_included:
        pos_drivers = sorted((c for c in contribs if c["contribution"] > 0), key=lambda x: x["contribution"], reverse=True)
        if pos_drivers:
            top_str = "；".join(
                f"{d['label_zh']}={d['value']} (z={d['z_score']:+.2f}, +{d['contribution']:.2f})"
                for d in pos_drivers[:3]
            )
            parts.append(top_str)
    if parts:
        return "Layer 1.5 主要 AI 倾向驱动：" + " | ".join(parts)
    return "Layer 1.5 语篇特征分布偏向真人写作（19 维统计特征仅作辅助诊断）。"


def score_flat_sketch(
    text: str,
    model: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Score Chinese prose with Layer 1.5 v3.3 explainable statistical + sparse n-gram model (advisory-only)."""
    mdl = model if model is not None else load_model()
    min_chars = int(mdl.get("min_chars", DEFAULT_MIN_CHARS))
    cjk_chars, feats = extract_statistical_features(text)
    thr = float(mdl["threshold"])
    elev = float(mdl.get("elevated_threshold", max(thr - 0.18, 0.35)))
    ngram_mdl = mdl.get("ngram_model")
    using_ngram = isinstance(ngram_mdl, Mapping) and bool(ngram_mdl.get("weights"))
    stylo_blend = float(ngram_mdl.get("stylo_blend", 0.0)) if using_ngram else 1.0
    psych_boost_cfg = float(ngram_mdl.get("psych_wrap_boost", 0.0)) if using_ngram else 0.0
    scoring_arch = {
        "probability_driver": (
            "sparse_char_2_3_gram_l2_logistic"
            if (using_ngram and psych_boost_cfg == 0.0 and stylo_blend == 0.0)
            else ("sparse_char_2_3_gram_l2_logistic+bounded_psych_wrap_prior" if using_ngram else "stylo_19_l2_logistic")
        ),
        "stylo_19_included_in_probability": (not using_ngram) or (stylo_blend != 0.0),
        "stylo_19_role": "diagnostic_and_explanation_only" if (using_ngram and stylo_blend == 0.0) else "direct_probability_feature",
        "psych_wrap_boost": psych_boost_cfg,
    }
    if cjk_chars < min_chars:
        return {
            "schema_version": CLASSIFIER_SCHEMA_VERSION,
            "advisory_only": True,
            "cjk_chars": cjk_chars,
            "min_chars": min_chars,
            "probability": None,
            "threshold": thr,
            "elevated_threshold": elev,
            "band": "insufficient_length",
            "triggered": False,
            "feature_values": feats,
            "feature_contributions": [],
            "top_ai_ngrams": [],
            "scoring_architecture": scoring_arch,
            "top_drivers_zh": f"正文字数 {cjk_chars} < {min_chars}，Layer 1.5 模型暂不判分。",
        }

    stylo_logit, contribs = _compute_stylo_logit(feats, mdl)
    top_ng_cues: List[Tuple[str, float]] = []
    boost_term = 0.0
    if using_ngram:
        ng_logit, top_ng_cues = _score_ngram_model(text, ngram_mdl)
        psych_val = float(feats.get("psych_wrap_density", 0.0))
        boost_term = min(2.5, psych_boost_cfg * psych_val) if (psych_boost_cfg > 0.0 and psych_val >= 2.0) else 0.0
        final_logit = ng_logit + stylo_blend * stylo_logit + boost_term
    else:
        final_logit = stylo_logit
    scoring_arch["psych_wrap_boost_applied"] = round(boost_term, 4)

    prob = round(_sigmoid(final_logit), 4)
    if prob >= thr:
        band, triggered = "flat_ai_risk", True
    elif prob >= elev:
        band, triggered = "elevated_watch", False
    else:
        band, triggered = "human_like", False

    return {
        "schema_version": CLASSIFIER_SCHEMA_VERSION,
        "advisory_only": True,
        "cjk_chars": cjk_chars,
        "min_chars": min_chars,
        "probability": prob,
        "threshold": thr,
        "elevated_threshold": elev,
        "band": band,
        "triggered": triggered,
        "feature_values": feats,
        "feature_contributions": sorted(contribs, key=lambda x: abs(x["contribution"]), reverse=True),
        "top_ai_ngrams": [{"ngram": ng, "weight": w} for ng, w in top_ng_cues[:6]],
        "scoring_architecture": scoring_arch,
        "top_drivers_zh": _format_drivers_zh(contribs, top_ng_cues, stylo_included=bool(scoring_arch["stylo_19_included_in_probability"])),
    }


def scan_paragraph_hotspots(
    text: str,
    model: Optional[Dict[str, Any]] = None,
    min_para_chars: int = 80,
    max_hotspots: int = 5,
) -> List[Dict[str, Any]]:
    """Pinpoint high-AI-risk paragraphs/windows inside long chapters for surgical revision."""
    if max_hotspots <= 0:
        return []
    mdl = model if model is not None else load_model()
    min_chars = int(mdl.get("min_chars", DEFAULT_MIN_CHARS))
    eff_min_para = max(int(min_para_chars), min_chars)
    raw_paras = [p.strip() for p in _PARA_SPLIT_RE.split(text or "") if p.strip()]
    windows: List[Tuple[int, str, int]] = []
    buf: List[str] = []
    buf_cjk = 0
    start_idx = 1
    for idx, para in enumerate(raw_paras, 1):
        if not buf:
            start_idx = idx
        buf.append(para)
        buf_cjk += len(_ZH_CHAR_RE.findall(para))
        if buf_cjk >= eff_min_para:
            windows.append((start_idx, "\n".join(buf), buf_cjk))
            buf = []
            buf_cjk = 0
    if buf:
        if windows:
            prev_idx, prev_chunk, prev_cjk = windows[-1]
            windows[-1] = (prev_idx, prev_chunk + "\n" + "\n".join(buf), prev_cjk + buf_cjk)
        elif buf_cjk >= min_chars:
            windows.append((start_idx, "\n".join(buf), buf_cjk))

    thr = float(mdl.get("threshold", 0.60))
    elev = float(mdl.get("elevated_threshold", max(thr - 0.18, 0.35)))
    ng_mdl = mdl.get("ngram_model")
    pure_ngram = (
        isinstance(ng_mdl, Mapping)
        and bool(ng_mdl.get("weights"))
        and float(ng_mdl.get("stylo_blend", 0.0)) == 0.0
        and float(ng_mdl.get("psych_wrap_boost", 0.0)) == 0.0
    )

    hotspots: List[Dict[str, Any]] = []
    for p_idx, chunk, cjk_n in windows:
        if pure_ngram:
            if cjk_n < min_chars:
                continue
            ng_logit, top_ng_cues = _score_ngram_model(chunk, ng_mdl)
            prob = round(_sigmoid(ng_logit), 4)
            if prob < elev:
                continue
            triggered = prob >= thr
            band = "flat_ai_risk" if triggered else "elevated_watch"
            drivers = _format_drivers_zh((), top_ng_cues, stylo_included=False)
            hotspots.append({
                "paragraph_index": p_idx,
                "cjk_chars": cjk_n,
                "probability": prob,
                "band": band,
                "triggered": triggered,
                "top_drivers_zh": drivers,
                "excerpt": chunk[:90] + ("……" if len(chunk) > 90 else ""),
            })
        else:
            res = score_flat_sketch(chunk, model=mdl)
            prob = res.get("probability")
            if prob is not None and prob >= elev:
                hotspots.append({
                    "paragraph_index": p_idx,
                    "cjk_chars": res["cjk_chars"],
                    "probability": prob,
                    "band": res["band"],
                    "triggered": res["triggered"],
                    "top_drivers_zh": res["top_drivers_zh"],
                    "excerpt": chunk[:90] + ("……" if len(chunk) > 90 else ""),
                })
    hotspots.sort(key=lambda x: x["probability"], reverse=True)
    return hotspots[:max_hotspots]


def summarize_book_flat_sketch(
    chapters_data: Sequence[Tuple[str, str]],
    model: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run Layer 1.5 v3.3 advisory scoring across all chapters of a manuscript."""
    mdl = model if model is not None else load_model()
    per_chapter: List[Dict[str, Any]] = []
    triggered_chapters: List[str] = []
    for fname, text in chapters_data:
        res = score_flat_sketch(text, model=mdl)
        per_chapter.append({
            "file": fname,
            "cjk_chars": res["cjk_chars"],
            "probability": res["probability"],
            "band": res["band"],
            "triggered": res["triggered"],
            "top_drivers_zh": res["top_drivers_zh"],
        })
        if res["triggered"]:
            triggered_chapters.append(fname)
    probs = [c["probability"] for c in per_chapter if c["probability"] is not None]
    return {
        "schema_version": CLASSIFIER_SCHEMA_VERSION,
        "advisory_only": True,
        "chapter_count": len(per_chapter),
        "scored_chapters": len(probs),
        "triggered_count": len(triggered_chapters),
        "flagged_count": len(triggered_chapters),
        "triggered_chapters": triggered_chapters,
        "max_probability": round(max(probs), 4) if probs else None,
        "mean_probability": round(sum(probs) / float(len(probs)), 4) if probs else None,
        "chapters": per_chapter,
    }


score_chapters_flat_sketch = summarize_book_flat_sketch
