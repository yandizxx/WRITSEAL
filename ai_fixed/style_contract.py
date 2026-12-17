#!/usr/bin/env python3
"""WRITSEAL Executable 36-Author Style Contracts & 16D Mechanism Probes (zero external deps).

Supports normal and high-pressure ("强压文风") closed-loop style enforcement:
  1. Extracts 16 deterministic Chinese stylistic mechanism features (6 core
     fingerprint metrics + 10 syntactic/register/rhetoric/punctuation probes).
  2. Compiles compact normal or high-pressure quantitative author contracts
     (including rhythm skeleton, hard numeric targets, and anti-style blacklists).
  3. Audits drafts against any of the 36 master contracts, emits paragraph-anchored
     rewrite directives, and in high-pressure mode blocks generic AI collapse
     (`STYLE_GENERIC_COLLAPSE`) when prose stays closer to flat AI than the target.
  4. Computes 16D standardized distances for cross-style separability & blind
     attribution benchmarks.
"""
from __future__ import annotations

import argparse
import functools
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import chapter_discovery, style_fingerprint
else:
    import chapter_discovery  # type: ignore[no-redef]
    import style_fingerprint  # type: ignore

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_SENT_SPLIT_RE = re.compile(r"[。！？!?\n]+")

_CAUSAL_RE = re.compile(
    r"(?:因为|所以|于是|原来|其实|因此|之所以|正因如此|由此可见|换句话说|说到底|归根结底)"
)
_EMOTION_LABEL_RE = re.compile(
    r"(?:愤怒|悲伤|欣慰|感动|委屈|愧疚|恐惧|绝望|焦躁|心酸|失落|惊喜|慌乱|痛苦|喜悦|怨恨|羞耻|无奈|忐忑|焦虑|悲痛)"
)
_COLLOQUIAL_RE = re.compile(
    r"(?:咱|甭|得嘞|敢情|哪儿|这儿|那儿|啥|咋|嘛|呗|咧|哼|嘿|啧|胡同|伙计|掌柜|讲究|体面|糊弄|折腾|犯不着|没辙|横竖|敢是|爷们|大爷|大妈)"
)
def _load_material_anchor_res() -> Tuple[re.Pattern[str], Dict[str, re.Pattern[str]]]:
    p = Path(__file__).resolve().parent / "data" / "material_anchors.json"
    if p.exists():
        raw_doms = json.loads(p.read_text(encoding="utf-8")).get("domains") or {}
        dom_res = {k: re.compile("(?:" + "|".join(re.escape(t) for t in sorted({str(x).strip() for x in lst if str(x).strip()}, key=len, reverse=True)) + ")") for k, lst in raw_doms.items() if lst}
        terms = sorted({str(t).strip() for lst in raw_doms.values() for t in lst if str(t).strip()}, key=len, reverse=True)
        if terms:
            return re.compile("(?:" + "|".join(re.escape(t) for t in terms) + ")"), dom_res
    fb = re.compile(r"(?:旗袍|绸|缎|蓝布|灰布|呢子|绒|绣花|珐琅|瓷|铜|铁皮|玻璃|镜子|月光|霓虹|樟木|藤椅|茶碗|煤油灯|搪瓷)")
    return fb, {}


_MATERIAL_ANCHOR_RE, _MATERIAL_DOMAIN_RES = _load_material_anchor_res()
_SCIFI_AUTHORS = {"阿西莫夫", "雷·布拉德伯里"}
_CLASSICAL_ARCHAIC_RE = re.compile(
    r"(?:未尝|何尝|倒也|罢了|却说|只见|但见|浑然|冷笑|拱手|岂非|岂料|颇有|甚是|遂即|竟自|然则|亦复|之辈|之徒|何必|莫非|料想|方才)"
)
_EXCLAM_Q_RE = re.compile(r"[！？!?]")
_METAPHOR_RE = re.compile(
    r"(?:仿佛|如同|犹如|好似|宛如|活像|好比|譬如|化作|像[^，。！？\n]{1,12}(?:一样|似的|一般))"
)
_ABSTRACT_TAIL_RE = re.compile(
    r"(?:明白|懂得|意识到|或许|也许|命运|人生|意义|代价|真相|永远|一切都|终究|毕竟|道理|感悟|原来如此|心中涌起)"
)

MECHANISM_16D_KEYS: Tuple[str, ...] = (
    "avg_sentence_len",
    "sentence_length_cv",
    "dialogue_ratio",
    "sensory_density",
    "narrator_explanation_ratio",
    "lexical_diversity",
    "short_burst_ratio",
    "long_sentence_ratio",
    "causal_connector_per_1k",
    "emotion_label_per_1k",
    "colloquial_marker_per_1k",
    "material_color_anchor_per_1k",
    "classical_archaic_per_1k",
    "exclam_question_per_1k",
    "metaphor_simile_per_1k",
    "action_tail_para_ratio",
)
# Backward-compatible alias
MECHANISM_12D_KEYS = MECHANISM_16D_KEYS

_NORM_SCALES: Dict[str, float] = {
    "avg_sentence_len": 12.0,
    "sentence_length_cv": 0.25,
    "dialogue_ratio": 0.25,
    "sensory_density": 2.0,
    "narrator_explanation_ratio": 0.12,
    "lexical_diversity": 0.20,
    "short_burst_ratio": 0.25,
    "long_sentence_ratio": 0.20,
    "causal_connector_per_1k": 4.0,
    "emotion_label_per_1k": 3.0,
    "colloquial_marker_per_1k": 5.0,
    "material_color_anchor_per_1k": 5.0,
    "classical_archaic_per_1k": 4.0,
    "exclam_question_per_1k": 6.0,
    "metaphor_simile_per_1k": 4.0,
    "action_tail_para_ratio": 0.25,
}

# Flat generic AI baseline used by high-pressure anti-generic collapse gate
_GENERIC_AI_CENTROID: Dict[str, float] = {
    "avg_sentence_len": 23.0,
    "sentence_length_cv": 0.30,
    "dialogue_ratio": 0.16,
    "sensory_density": 0.10,
    "narrator_explanation_ratio": 0.22,
    "lexical_diversity": 0.55,
    "short_burst_ratio": 0.02,
    "long_sentence_ratio": 0.10,
    "causal_connector_per_1k": 9.5,
    "emotion_label_per_1k": 7.5,
    "colloquial_marker_per_1k": 0.0,
    "material_color_anchor_per_1k": 0.8,
    "classical_archaic_per_1k": 0.0,
    "exclam_question_per_1k": 2.0,
    "metaphor_simile_per_1k": 1.0,
    "action_tail_para_ratio": 0.30,
}


def _cjk_len(text: str) -> int:
    return len(_CJK_RE.findall(text or ""))


def _sentence_cadence_ratios(text: str, short_thresh: int = 14, long_thresh: int = 38) -> Tuple[float, float]:
    sents = [s.strip() for s in _SENT_SPLIT_RE.split(text or "") if _cjk_len(s) >= 2]
    if not sents:
        return 0.0, 0.0
    in_burst = 0
    run_len = 0
    long_cnt = 0
    for s in sents:
        clen = _cjk_len(s)
        if clen >= long_thresh:
            long_cnt += 1
        if clen <= short_thresh:
            run_len += 1
        else:
            if run_len >= 3:
                in_burst += run_len
            run_len = 0
    if run_len >= 3:
        in_burst += run_len
    total = len(sents)
    return round(in_burst / total, 4), round(long_cnt / total, 4)


def _scan_paragraphs(text: str) -> Tuple[float, Dict[str, List[int]]]:
    paras = [p.strip() for p in (text or "").splitlines() if _cjk_len(p) >= 12]
    if not paras:
        paras = [text.strip()] if (text or "").strip() else []
    diag: Dict[str, List[int]] = {
        "causal_paras": [],
        "emotion_paras": [],
        "abstract_tail_paras": [],
    }
    substantive = 0
    action_tail = 0
    for idx, p in enumerate(paras, 1):
        if _CAUSAL_RE.search(p):
            diag["causal_paras"].append(idx)
        if _EMOTION_LABEL_RE.search(p):
            diag["emotion_paras"].append(idx)
        if _cjk_len(p) >= 16:
            substantive += 1
            if _ABSTRACT_TAIL_RE.search(p[-26:]):
                diag["abstract_tail_paras"].append(idx)
            else:
                action_tail += 1
    ratio = round(action_tail / substantive, 4) if substantive else 1.0
    return ratio, diag



@functools.lru_cache(maxsize=1)
def load_business_domain_lexicon() -> Dict[str, Any]:
    """Load lexicon-backed business/webnovel domain classifier & 3 business feature tables."""
    p = Path(__file__).resolve().parent / "data" / "business_domain_lexicon.json"
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _compile_keyword_regex(keywords: Sequence[str]) -> re.Pattern[str]:
    cleaned = sorted({str(k).strip() for k in keywords if str(k).strip()}, key=len, reverse=True)
    if not cleaned:
        return re.compile(r"(?!x)x")
    parts: List[str] = []
    for kw in cleaned:
        if kw.isascii() and kw.isalnum():
            parts.append(rf"(?<![A-Za-z0-9]){re.escape(kw)}(?![A-Za-z0-9])")
        else:
            parts.append(re.escape(kw))
    return re.compile("|".join(parts), flags=re.IGNORECASE)


def _sorted_terms(raw_items: Any) -> List[str]:
    return sorted({str(x) for x in (raw_items or []) if x}, key=len, reverse=True)


def _alt_regex(terms: Sequence[str], fallback: str = r"(?!x)x") -> re.Pattern[str]:
    return re.compile("|".join(re.escape(t) for t in terms)) if terms else re.compile(fallback)


@functools.lru_cache(maxsize=1)
def _compiled_business_patterns() -> Dict[str, Any]:
    lex = load_business_domain_lexicon()
    bf = lex.get("business_features") or {}
    dc = lex.get("domain_classifier") or {}
    t2s_table = str.maketrans({
        str(k): str(v) for k, v in (lex.get("trad_to_simp") or {}).items()
        if len(str(k)) == 1 and len(str(v)) == 1
    })
    units = _sorted_terms(bf.get("numeric_units"))
    cjk_units = _sorted_terms(bf.get("cjk_strict_units"))
    suffixes = _sorted_terms(bf.get("entity_suffixes"))
    known = _sorted_terms(bf.get("entity_known_names"))
    hollow = _sorted_terms(bf.get("hollow_buzzwords"))
    stop_prefixes = tuple(_sorted_terms(bf.get("entity_stop_prefixes")))

    unit_alt = "|".join(re.escape(u) for u in units) if units else "%"
    cjk_unit_alt = "|".join(re.escape(u) for u in cjk_units) if cjk_units else "亿元|万元"
    num_re = re.compile(
        rf"(?:\d{{4}}年(?:\d{{1,2}}月(?:\d{{1,2}}[日号])?|第[一二三四1-4]季度|Q[1-4])"
        rf"|\d+(?:,\d{{3}})*(?:\.\d+)?\s*(?:{unit_alt})"
        rf"|[一二两三四五六七八九十百千万亿]+\s*(?:{cjk_unit_alt}))",
        flags=re.IGNORECASE,
    )
    suf_alt = "|".join(re.escape(s) for s in suffixes)
    ent_suffix_re = re.compile(rf"(?<![的了着是在这那])([一-鿿]{{2,6}})(?:{suf_alt})") if suf_alt else re.compile(r"(?!x)x")
    ent_known_re = _alt_regex(known)
    hol_re = _alt_regex(hollow)
    return {
        "t2s_table": t2s_table,
        "num_re": num_re,
        "ent_suffix_re": ent_suffix_re,
        "ent_known_re": ent_known_re,
        "stop_prefixes": stop_prefixes,
        "hol_re": hol_re,
        "biz_re": _compile_keyword_regex(dc.get("business_keywords") or []),
        "wn_re": _compile_keyword_regex(dc.get("webnovel_keywords") or []),
        "hist_re": _compile_keyword_regex(dc.get("history_keywords") or []),
        "min_biz": int(dc.get("min_business_hits", 2)),
        "min_wn": int(dc.get("min_webnovel_hits", 2)),
        "min_hist": int(dc.get("min_history_hits", 2)),
    }


def _count_entity_anchors(norm_text: str, pat: Dict[str, Any]) -> int:
    spans: List[Tuple[int, int]] = []
    for m in pat["ent_known_re"].finditer(norm_text):
        spans.append((m.start(), m.end()))
    stops = pat["stop_prefixes"]
    for m in pat["ent_suffix_re"].finditer(norm_text):
        prefix = m.group(1)
        if any(sp in prefix for sp in stops):
            continue
        if any(not (m.end() <= s or m.start() >= e) for s, e in spans):
            continue
        spans.append((m.start(), m.end()))
    return len(spans)


def extract_business_features(text: str) -> Dict[str, float]:
    """Extract 3 deterministic zero-dependency business features from lexicon tables."""
    raw = text or ""
    cjk = max(_cjk_len(raw), 1)
    scale = 1000.0 / cjk
    pat = _compiled_business_patterns()
    norm = raw.translate(pat["t2s_table"])
    num_hits = len(pat["num_re"].findall(norm))
    ent_hits = _count_entity_anchors(norm, pat)
    hol_hits = len(pat["hol_re"].findall(norm))
    return {
        "business_numeric_per_1k": round(num_hits * scale, 2),
        "business_entity_anchor_per_1k": round(ent_hits * scale, 2),
        "business_hollow_buzz_per_1k": round(hol_hits * scale, 2),
        "_raw_numeric_hits": float(num_hits),
        "_raw_entity_hits": float(ent_hits),
    }


def classify_text_domain(text: str) -> Dict[str, Any]:
    """Deterministic rule-based domain classifier (business / webnovel / history_nonfiction / other) with tie fallback."""
    raw = text or ""
    pat = _compiled_business_patterns()
    norm = raw.translate(pat["t2s_table"])
    biz_hits = len({m.group(0).lower() for m in pat["biz_re"].finditer(norm)})
    wn_hits = len({m.group(0).lower() for m in pat["wn_re"].finditer(norm)})
    hist_hits = len({m.group(0).lower() for m in pat["hist_re"].finditer(norm)})
    bf = extract_business_features(raw)
    num_hits, ent_hits = int(bf["_raw_numeric_hits"]), int(bf["_raw_entity_hits"])
    base = {"business_hits": biz_hits, "webnovel_hits": wn_hits, "history_hits": hist_hits}
    qualified: List[Tuple[int, str, str]] = []
    if wn_hits >= pat["min_wn"]:
        qualified.append((wn_hits, "webnovel", "webnovel_keyword_match"))
    if biz_hits >= pat["min_biz"] or (biz_hits >= 1 and num_hits >= 2 and ent_hits >= 1):
        qualified.append((max(biz_hits, pat["min_biz"]), "business", "business_keyword_and_anchor_match"))
    if hist_hits >= pat["min_hist"]:
        qualified.append((hist_hits, "history_nonfiction", "history_nonfiction_keyword_match"))
    if qualified:
        qualified.sort(key=lambda x: x[0], reverse=True)
        if len(qualified) >= 2 and qualified[0][0] == qualified[1][0]:
            return {"domain": "other", "confident": False, "domain_fallback": True, **base, "reason": "ambiguous_domain_tie_fallback_to_global"}
        _, win_dom, win_reason = qualified[0]
        return {"domain": win_dom, "confident": True, "domain_fallback": False, **base, "reason": win_reason}
    if biz_hits > 0 or wn_hits > 0 or hist_hits > 0:
        return {"domain": "other", "confident": False, "domain_fallback": True, **base, "reason": "ambiguous_borderline_fallback_to_global"}
    return {"domain": "other", "confident": True, "domain_fallback": False, **base, "reason": "general_domain"}


def select_calibrator_threshold(text: str, model: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Select domain-conditioned calibrator threshold; uncertain texts fall back to global threshold."""
    m = model if model is not None else load_calibrator_model()
    global_th = float((m or {}).get("threshold", 0.57))
    dom_map = (m or {}).get("domain_thresholds") or {}
    cls = classify_text_domain(text)
    dom = cls["domain"]
    if cls["domain_fallback"] or not cls["confident"]:
        th = global_th
        src = "global_fallback"
    elif dom in dom_map:
        th = float(dom_map[dom])
        src = f"domain_{dom}"
    else:
        th = global_th
        src = "global_default"
    return {**cls, "threshold": th, "global_threshold": global_th, "threshold_source": src}


def extract_mechanism_12d(text: str, author: Optional[str] = None) -> Dict[str, Any]:
    """Extract 16D stylistic mechanism vector + paragraph diagnostics (backward-compatible name)."""
    raw = text or ""
    cjk = max(_cjk_len(raw), 1)
    scale = 1000.0 / cjk
    base6 = style_fingerprint.extract_fingerprint_6d([raw]) if raw.strip() else {
        k: 0.0 for k in MECHANISM_16D_KEYS[:6]
    }
    short_burst, long_ratio = _sentence_cadence_ratios(raw)
    action_ratio, para_diag = _scan_paragraphs(raw)
    vec: Dict[str, float] = dict(base6)
    vec["short_burst_ratio"] = short_burst
    vec["long_sentence_ratio"] = long_ratio
    vec["causal_connector_per_1k"] = round(len(_CAUSAL_RE.findall(raw)) * scale, 2)
    vec["emotion_label_per_1k"] = round(len(_EMOTION_LABEL_RE.findall(raw)) * scale, 2)
    vec["colloquial_marker_per_1k"] = round(len(_COLLOQUIAL_RE.findall(raw)) * scale, 2)
    mat_hits = len(_MATERIAL_ANCHOR_RE.findall(raw))
    if author and author not in _SCIFI_AUTHORS and "scifi_cyber" in _MATERIAL_DOMAIN_RES:
        mat_hits = max(0, mat_hits - len(_MATERIAL_DOMAIN_RES["scifi_cyber"].findall(raw)))
    vec["material_color_anchor_per_1k"] = round(mat_hits * scale, 2)
    vec["classical_archaic_per_1k"] = round(len(_CLASSICAL_ARCHAIC_RE.findall(raw)) * scale, 2)
    vec["exclam_question_per_1k"] = round(len(_EXCLAM_Q_RE.findall(raw)) * scale, 2)
    vec["metaphor_simile_per_1k"] = round(len(_METAPHOR_RE.findall(raw)) * scale, 2)
    vec["action_tail_para_ratio"] = action_ratio
    bf = extract_business_features(raw)
    vec["business_numeric_per_1k"] = bf["business_numeric_per_1k"]
    vec["business_entity_anchor_per_1k"] = bf["business_entity_anchor_per_1k"]
    vec["business_hollow_buzz_per_1k"] = bf["business_hollow_buzz_per_1k"]
    return {
        "cjk_chars": _cjk_len(raw),
        "vector_12d": vec,
        "vector_16d": vec,
        "paragraph_diagnostics": para_diag,
    }


@functools.lru_cache(maxsize=1)
def load_calibrator_model() -> Optional[Dict[str, Any]]:
    model_path = Path(__file__).resolve().parent / "data" / "style_calibrator_model.json"
    if not model_path.is_file():
        return None
    try:
        return json.loads(model_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def predict_generic_ai_prob(vec: Dict[str, float], model: Optional[Dict[str, Any]] = None) -> Optional[float]:
    m = model if model is not None else load_calibrator_model()
    if not isinstance(m, dict) or not isinstance(m.get("weights"), dict):
        return None
    means = m.get("feature_means") or {}
    stds = m.get("feature_stds") or {}
    weights = m["weights"]
    z = float(m.get("bias", 0.0))
    for k, wj in weights.items():
        sd = float(stds.get(k, 1.0)) or 1.0
        z += float(wj) * max(-3.0, min(3.0, (float(vec.get(k, 0.0)) - float(means.get(k, 0.0))) / sd))
    if z >= 35.0:
        return 1.0
    if z <= -35.0:
        return 0.0
    return round(1.0 / (1.0 + math.exp(-z)), 4)


@functools.lru_cache(maxsize=1)
def _load_contracts_bundle() -> Dict[str, Any]:
    data_path = Path(__file__).resolve().parent / "data" / "style_contracts.json"
    if not data_path.is_file():
        return {}
    return json.loads(data_path.read_text(encoding="utf-8"))


def load_style_contracts(
    custom_contracts: Optional[Sequence[str]] = None,
    *,
    allow_override: bool = False,
) -> Dict[str, Dict[str, Any]]:
    base = dict(_load_contracts_bundle().get("authors") or {})
    if not custom_contracts:
        return base
    if __package__:
        from . import style_compiler as _scmp
    else:
        import style_compiler as _scmp  # type: ignore[no-redef]
    base.update(_scmp.load_custom_contracts(custom_contracts, builtin_names=set(base.keys()), allow_override=allow_override))
    return base


def _format_target_summary(targets: Dict[str, Dict[str, Any]]) -> str:
    parts: List[str] = []
    for k, b in targets.items():
        lbl = b.get("label", k)
        if "min" in b and "max" in b:
            parts.append(f"{lbl} {b['min']}–{b['max']}")
        elif "min" in b:
            parts.append(f"{lbl} ≥{b['min']}")
        elif "max" in b:
            parts.append(f"{lbl} ≤{b['max']}")
    return "；".join(parts)


def compile_author_contract_prompt(author: str, *, pressure: str = "normal", custom_contracts: Optional[Sequence[str]] = None, allow_override: bool = False) -> str:
    """Compile executable style contract prompt (`normal` compact or `high` quantitative pressure)."""
    contracts = load_style_contracts(custom_contracts, allow_override=allow_override)
    spec = contracts.get(str(author).strip())
    if not spec:
        return ""
    rules = spec.get("prompt_rules") or {}
    is_high = str(pressure).lower().strip() == "high"
    tag = f"{spec['author']}（{spec.get('tag', '')}）"
    header = f"【强压文风硬契约：{tag} — 违者打回返工】" if is_high else f"【目标文风契约：{tag}】"
    lines = [header]
    if is_high and rules.get("rhythm_skeleton"):
        lines.append(f"句法骨架：{rules['rhythm_skeleton']}")
    if is_high and spec.get("mechanism_targets"):
        lines.append(f"硬数值红线：{_format_target_summary(spec['mechanism_targets'])}")
    must_do = rules.get("must_do") or []
    if must_do:
        lines.append("必做：")
        for idx, item in enumerate(must_do, 1):
            lines.append(f"  {idx}. {item}")
    must_avoid = rules.get("must_avoid") or rules.get("must_not") or []
    if must_avoid:
        lines.append("禁踩：")
        for idx, item in enumerate(must_avoid, 1):
            lines.append(f"  {idx}. {item}")
    if is_high and spec.get("anti_style_traps"):
        lines.append(f"零容忍假仿写黑名单：{' / '.join(spec['anti_style_traps'])}")
    if is_high and spec.get("differentiation_rule"):
        nb = "/".join(spec.get("confusable_neighbors") or [])
        prefix = f"近亲防串味红线（vs {nb}）：" if nb else "近亲防串味红线："
        lines.append(f"{prefix}{spec['differentiation_rule']}")
    if rules.get("exempt_layer"):
        lines.append(f"豁免层：{rules['exempt_layer']}")
    return "\n".join(lines)


def _format_para_prefix(para_ids: Sequence[int]) -> str:
    if not para_ids:
        return "正文中"
    return f"第 {'、'.join(str(i) for i in list(para_ids)[:5])} 段"


def _para_key_for_metric(metric: str) -> Optional[str]:
    return {
        "causal_connector_per_1k": "causal_paras",
        "emotion_label_per_1k": "emotion_paras",
        "action_tail_para_ratio": "abstract_tail_paras",
    }.get(metric)


def _check_mechanism_targets(
    author: str,
    vec: Dict[str, float],
    para_diag: Dict[str, List[int]],
    targets: Dict[str, Dict[str, Any]],
    templates: Dict[str, str],
) -> Tuple[List[Dict[str, Any]], int, int]:
    violations: List[Dict[str, Any]] = []
    total_checks = 0
    passed_checks = 0
    for metric, bounds in targets.items():
        actual = float(vec.get(metric, 0.0))
        pkey = _para_key_for_metric(metric)
        offending = para_diag.get(pkey, []) if pkey else []
        para_prefix = _format_para_prefix(offending)
        for bound_key, is_min in (("min", True), ("max", False)):
            if bound_key not in bounds:
                continue
            total_checks += 1
            limit = float(bounds[bound_key])
            failed = (actual < limit) if is_min else (actual > limit)
            if not failed:
                passed_checks += 1
                continue
            suffix = "low" if is_min else "high"
            tpl = templates.get(f"{metric}_{suffix}", "{paras}{label}未达{author}契约（当前 {actual}，阈值 {target}）。")
            violations.append({
                "code": f"STYLE_CONTRACT_{metric.upper()}_{suffix.upper()}",
                "metric": metric,
                "actual": actual,
                f"target_{bound_key}": limit,
                "offending_paragraphs": offending[:6],
                "rewrite_directive": tpl.format(
                    paras=para_prefix, author=author, label=bounds.get("label", metric), actual=actual, target=limit
                ),
            })
    return violations, passed_checks, total_checks


def audit_style_contract(text: str, author: str, *, pressure: str = "normal", _extracted: Optional[Dict[str, Any]] = None, custom_contracts: Optional[Sequence[str]] = None, allow_override: bool = False) -> Dict[str, Any]:
    """Audit text against an author's 16D mechanism contract and return paragraph-anchored directives."""
    bundle = _load_contracts_bundle()
    spec = load_style_contracts(custom_contracts, allow_override=allow_override).get(str(author).strip())
    if not spec:
        return {
            "author": author,
            "contract_found": False,
            "pressure": pressure,
            "compliance_rate": 0.0,
            "passed": True,
            "violations": [],
            "note": f"未配置 {author} 的可执行机制契约",
        }
    extracted = _extracted if _extracted is not None else extract_mechanism_12d(text, author=spec['author'])
    vec = extracted["vector_16d"]
    templates = dict(bundle.get("default_directive_templates") or {})
    templates.update(spec.get("directive_templates") or {})

    violations, passed_checks, total_checks = _check_mechanism_targets(
        spec["author"], vec, extracted["paragraph_diagnostics"], spec.get("mechanism_targets") or {}, templates
    )

    traps = [t for t in (spec.get("anti_style_traps") or []) if t and t in (text or "")]
    total_checks += 1
    if traps:
        violations.append({
            "code": "STYLE_ANTI_PATTERN",
            "metric": "anti_style_traps",
            "matched_traps": traps,
            "offending_paragraphs": [],
            "rewrite_directive": f"命中{spec['author']}假仿写黑名单（{', '.join(traps)}）：整句删改，用具体动作或器物替代。",
        })
    else:
        passed_checks += 1

    cal_model = load_calibrator_model()
    ai_centroid = _GENERIC_AI_CENTROID
    ai_prob = predict_generic_ai_prob(vec, cal_model)
    dom_sel = select_calibrator_threshold(text, cal_model)
    defined_keys = list((spec.get("mechanism_targets") or {}).keys()) or list(MECHANISM_16D_KEYS)
    dist_target = _compute_contract_hinge_distance(vec, spec["author"], keys=defined_keys, custom_contracts=custom_contracts, allow_override=allow_override)
    dist_generic = compute_12d_distance(vec, ai_centroid, keys=defined_keys, cap=3.0)
    is_high = str(pressure).lower().strip() == "high"
    base_rate = (passed_checks / total_checks) if total_checks else 1.0
    # Calibrator is strictly advisory (never blocks); high-pressure collapse uses symmetric defined-dim bounded distance + compliance.
    collapsed = (dist_target >= dist_generic) or (base_rate < 0.50)
    if is_high and collapsed:
        total_checks += 1
        violations.append({
            "code": "STYLE_GENERIC_COLLAPSE",
            "metric": "generic_ai_separation",
            "distance_to_target": dist_target,
            "distance_to_generic_ai": dist_generic,
            "generic_ai_prob_advisory": ai_prob,
            "offending_paragraphs": [],
            "rewrite_directive": (
                f"强压文风失败：当前正文在已定义契约维度未脱离通用AI基线（距通用AI={dist_generic}，距{spec['author']}={dist_target}）。"
                f"必须彻底按骨架重铸：{spec.get('prompt_rules', {}).get('rhythm_skeleton', '')}"
            ),
        })

    rate = round(passed_checks / total_checks, 4) if total_checks else 1.0
    return {
        "author": spec["author"],
        "contract_found": True,
        "contract_type": spec.get("contract_type", "mechanism_contract"),
        "evidence_tier": spec.get("evidence_tier", "B"),
        "evidence_subtier": spec.get("evidence_subtier", "B2_copyright_technique_only"),
        "pressure": "high" if is_high else "normal",
        "passed": len(violations) == 0,
        "passed_checks": passed_checks,
        "total_checks": total_checks,
        "compliance_rate": rate,
        "distance_to_target_16d": dist_target,
        "distance_to_generic_ai_16d": dist_generic,
        "generic_ai_prob": ai_prob,
        "calibrator_advisory_only": True,
        "calibrator_domain": dom_sel["domain"],
        "calibrator_threshold": dom_sel["threshold"],
        "calibrator_threshold_source": dom_sel["threshold_source"],
        "calibrator_domain_fallback": dom_sel["domain_fallback"],
        "calibrator_advisory_flagged": bool(ai_prob is not None and ai_prob >= dom_sel["threshold"]),
        "vector_12d": vec,
        "vector_16d": vec,
        "violations": violations,
    }


def compute_12d_distance(
    vec_a: Dict[str, float],
    vec_b: Dict[str, float],
    keys: Optional[Sequence[str]] = None,
    cap: Optional[float] = None,
) -> float:
    """Standardized Euclidean distance over defined mechanism dimensions (or all 16D when keys is None)."""
    active_keys = [k for k in (keys or MECHANISM_16D_KEYS) if k in _NORM_SCALES] or list(MECHANISM_16D_KEYS)
    sq = 0.0
    for k in active_keys:
        scale = _NORM_SCALES[k]
        diff = abs(float(vec_a.get(k, 0.0)) - float(vec_b.get(k, 0.0))) / scale
        if cap is not None:
            diff = min(cap, diff)
        sq += diff * diff
    return round(math.sqrt(sq / len(active_keys)), 4)


def _compute_contract_hinge_distance(
    vec: Dict[str, float], author: str, keys: Optional[Sequence[str]] = None,
    custom_contracts: Optional[Sequence[str]] = None, allow_override: bool = False,
) -> float:
    """Bounded hinge distance over defined contract dimensions (or weighted 16D when keys is None)."""
    spec = load_style_contracts(custom_contracts, allow_override=allow_override).get(str(author).strip()) or {}
    targets = spec.get("mechanism_targets") or {}
    centroid = contract_target_centroid(author, custom_contracts=custom_contracts, allow_override=allow_override)
    active_keys = [k for k in (keys or MECHANISM_16D_KEYS) if k in _NORM_SCALES] or list(MECHANISM_16D_KEYS)
    uniform = keys is not None
    sq = 0.0
    w_sum = 0.0
    for k in active_keys:
        scale = _NORM_SCALES[k]
        val = float(vec.get(k, 0.0))
        if k in targets:
            b = targets[k]
            lo = float(b["min"]) if "min" in b else None
            hi = float(b["max"]) if "max" in b else None
            if lo is not None and val < lo:
                err = min(3.0, (lo - val) / scale)
            elif hi is not None and val > hi:
                err = min(3.0, (val - hi) / scale)
            else:
                err = 0.0
            w = 1.0 if uniform else 1.5
        else:
            err = min(3.0, abs(val - float(centroid.get(k, 0.0))) / scale)
            w = 1.0 if uniform else 0.5
        sq += w * err * err
        w_sum += w
    return round(math.sqrt(sq / w_sum), 4) if w_sum > 0 else 0.0


def contract_target_centroid(author: str, *, custom_contracts: Optional[Sequence[str]] = None, allow_override: bool = False) -> Dict[str, float]:
    """Derive a deterministic 16D reference centroid from an author's mechanism contract bounds."""
    spec = load_style_contracts(custom_contracts, allow_override=allow_override).get(str(author).strip()) or {}
    targets = spec.get("mechanism_targets") or {}
    centroid: Dict[str, float] = {
        "avg_sentence_len": 22.0,
        "sentence_length_cv": 0.48,
        "dialogue_ratio": 0.25,
        "sensory_density": 1.2,
        "narrator_explanation_ratio": 0.05,
        "lexical_diversity": 0.65,
        "short_burst_ratio": 0.08,
        "long_sentence_ratio": 0.12,
        "causal_connector_per_1k": 3.0,
        "emotion_label_per_1k": 2.0,
        "colloquial_marker_per_1k": 1.0,
        "material_color_anchor_per_1k": 2.2,
        "classical_archaic_per_1k": 0.5,
        "exclam_question_per_1k": 3.0,
        "metaphor_simile_per_1k": 1.5,
        "action_tail_para_ratio": 0.70,
    }
    for k, bounds in targets.items():
        if "min" in bounds and "max" in bounds:
            centroid[k] = round((float(bounds["min"]) + float(bounds["max"])) / 2.0, 4)
        elif "min" in bounds:
            centroid[k] = round(float(bounds["min"]) * 1.25, 4)
        elif "max" in bounds:
            centroid[k] = round(float(bounds["max"]) * 0.4, 4)
    return centroid


def attribute_author_blind(text: str, candidate_authors: Optional[Sequence[str]] = None, *, custom_contracts: Optional[Sequence[str]] = None, allow_override: bool = False) -> Dict[str, Any]:
    """Blindly rank candidate authors by 16D contract compliance + standardized distance."""
    contracts = load_style_contracts(custom_contracts, allow_override=allow_override)
    authors = [a for a in (candidate_authors or list(contracts.keys())) if a in contracts]
    extracted = extract_mechanism_12d(text)
    vec = extracted["vector_16d"]
    scored: List[Dict[str, Any]] = []
    for author in authors:
        audit = audit_style_contract(text, author, pressure="normal", _extracted=extracted, custom_contracts=custom_contracts, allow_override=allow_override)
        dist = float(audit["distance_to_target_16d"])
        score = round(audit["compliance_rate"] * 100.0 - dist * 25.0, 2)
        scored.append({
            "author": author,
            "score": score,
            "compliance_rate": audit["compliance_rate"],
            "distance_12d": dist,
            "distance_16d": dist,
        })
    scored.sort(key=lambda x: x["score"], reverse=True)
    return {
        "predicted_author": scored[0]["author"] if scored else None,
        "rankings": scored,
        "vector_12d": vec,
        "vector_16d": vec,
    }


def cmd_style_contract(args: argparse.Namespace) -> int:
    chapter_discovery.configure_utf8_stdio()
    cc = getattr(args, "custom_contract", None) or None
    ao = bool(getattr(args, "allow_override_builtin", False))
    if getattr(args, "list_authors", False):
        contracts = load_style_contracts(cc, allow_override=ao)
        tier_map = {a: spec.get("evidence_tier", "B") for a, spec in contracts.items()}
        counts = {t: sum(1 for v in tier_map.values() if v == t) for t in ("A", "B", "C")}
        subtier_counts: Dict[str, int] = {}
        for spec in contracts.values():
            st = str(spec.get("evidence_subtier", "B2_copyright_technique_only"))
            subtier_counts[st] = subtier_counts.get(st, 0) + 1
        print(json.dumps({"count": len(contracts), "evidence_tier_counts": counts, "evidence_subtier_counts": subtier_counts, "author_tiers": tier_map, "authors": list(contracts.keys())}, ensure_ascii=False))
        return 0
    if not args.author:
        print("请提供 --author 或 --list-authors。", file=sys.stderr)
        return 2
    pressure = getattr(args, "pressure", "normal")
    if args.print_prompt:
        prompt = compile_author_contract_prompt(args.author, pressure=pressure, custom_contracts=cc, allow_override=ao)
        if not prompt:
            print(f"未找到作者 {args.author} 的可执行机制契约。", file=sys.stderr)
            return 2
        print(prompt)
        return 0
    if not args.file:
        print("请提供 --file 或 --print-prompt。", file=sys.stderr)
        return 2
    try:
        chapter_discovery.ensure_no_symlink_in_path(str(args.file))
        text = chapter_discovery.read_chapter_text(str(args.file))
    except (FileNotFoundError, ValueError, UnicodeDecodeError, OSError) as exc:
        print(f"读取文稿失败：{exc}", file=sys.stderr)
        return 2
    report = audit_style_contract(text, args.author, pressure=pressure, custom_contracts=cc, allow_override=ao)
    if not report.get("contract_found", False):
        print(f"未找到作者 {args.author} 的可执行机制契约。", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"作者契约：{report['author']}（{report['pressure']}）| 达标率：{report['compliance_rate']:.0%} "
            f"({report.get('passed_checks', 0)}/{report.get('total_checks', 0)})"
        )
        print(
            f"域条件校准参考（永不阻断）：域={report.get('calibrator_domain', 'other')} | "
            f"AI概率={report.get('generic_ai_prob')} | 阈值={report.get('calibrator_threshold')} "
            f"({report.get('calibrator_threshold_source', 'global_default')})"
        )
        for v in report.get("violations") or []:
            print(f"  - [{v['code']}] {v['rewrite_directive']}")
    if getattr(args, "strict", False) and not report.get("passed", True):
        return 1
    return 0


def compute_targets_hinge_distance(
    vec: Dict[str, float],
    targets: Dict[str, Dict[str, Any]],
    *,
    cap: float = 3.0,
) -> float:
    """Public bounded hinge distance from a 16D vector to an arbitrary mechanism_targets dict."""
    active_keys = [k for k in targets if k in _NORM_SCALES]
    if not active_keys:
        return 0.0
    sq = 0.0
    for k in active_keys:
        scale = _NORM_SCALES[k]
        val = float(vec.get(k, 0.0))
        b = targets[k]
        lo = None if b.get("min") is None else float(b["min"])
        hi = None if b.get("max") is None else float(b["max"])
        if lo is not None and val < lo:
            err = min(cap, (lo - val) / scale)
        elif hi is not None and val > hi:
            err = min(cap, (val - hi) / scale)
        else:
            err = 0.0
        sq += err * err
    return round(math.sqrt(sq / len(active_keys)), 4)


# Public stable aliases for downstream modules (e.g., style_blend.py)
GENERIC_AI_CENTROID = _GENERIC_AI_CENTROID
load_contracts_bundle = _load_contracts_bundle
format_target_summary = _format_target_summary
check_mechanism_targets = _check_mechanism_targets


def add_contract_subparsers(sub: Any) -> None:
    p = sub.add_parser(
        "style-contract",
        help="Audit a draft against any of the 36 master 16D mechanism contracts or print its prompt.",
    )
    p.add_argument("--author", default=None, help="Master author name (all 36 WRITSEAL authors supported).")
    p.add_argument("--list-authors", action="store_true", help="List all 36 authors with executable contracts.")
    p.add_argument("--pressure", choices=["normal", "high"], default="normal", help="Contract enforcement pressure.")
    p.add_argument("--file", default=None, help="Path to draft .txt/.md file to audit.")
    p.add_argument("--print-prompt", action="store_true", help="Print the compiled style contract prompt.")
    p.add_argument("--custom-contract", action="append", default=[], help="Optional custom 16D contract JSON from `writseal style-compile` (repeatable).")
    p.add_argument("--allow-override-builtin", action="store_true", help="Allow a custom contract to override a built-in author name.")
    p.add_argument("--strict", action="store_true", help="Exit 1 if contract violations are found.")
    p.add_argument("--json", action="store_true", help="Emit JSON report.")
    p.set_defaults(func=cmd_style_contract)
