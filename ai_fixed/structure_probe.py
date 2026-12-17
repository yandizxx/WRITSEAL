#!/usr/bin/env python3
"""WRITSEAL Layer 4 Deterministic Structural Proxy Probe (v3.3.2, advisory-only).

Zero external dependencies, pure Python >= 3.10 standard library.
Provides strictly non-blocking structural proxy evidence inspired by:
- StoryScope (COLM 2026, arXiv:2604.03136): somatic over-writing, tidy endings,
  temporal discontinuity, and character/world situatedness.
- TextPulse (2026): sentence-length burstiness (CV) as remind-only evidence.
- Empirical Chinese prose calibration: adverb/「地」 density & uniformity,
  sentence-level sensory variance (uniformity), and round-money ratio.

Hard contract: ALWAYS `advisory_only=True`, `blocking=False`. Never outputs an
AI-generation probability, never alters `--strict` exit codes.
"""

from __future__ import annotations

import re
import statistics
from typing import Any, Dict, List, Optional, Sequence, Tuple

STRUCTURAL_RUBRIC_FIELDS: Tuple[str, ...] = (
    "theme_explicit_1_5",
    "ending_tidy_1_5",
    "moral_ambiguity_1_5",
    "externalized_char_1_5",
    "recontext_depth_1_5",
    "world_situated_1_5",
)

STRUCTURAL_RUBRIC_PROMPT = (
    "【可选结构级 6 维诊断参考（StoryScope 映射，每项 1-5 分，仅作修订参考，不替代硬伤判定）】\n"
    "1. 主题显性说教（theme_explicit_1_5）：1=全靠事件留白，5=旁白/角色直白点题说教；\n"
    "2. 章尾整洁度（ending_tidy_1_5）：1=带余波或未决压力，5=公式化圆满收束或强行和解；\n"
    "3. 主角道德模糊度（moral_ambiguity_1_5）：1=纯工具人/单向正确，5=存在真实私心与灰度抉择；\n"
    "4. 外部化人物描写（externalized_char_1_5）：1=内外张力与潜台词兼具，5=仅靠外部动作/表情标签堆砌（常见模型指纹）；\n"
    "5. 伏笔重读深度（recontext_depth_1_5）：1=单线平推，5=揭示后迫使读者重释前文细节；\n"
    "6. 外部现实互文（world_situated_1_5）：1=真空摄影棚舞台，5=嵌入具体社会/行业/生活质感。"
)

_SENTENCE_SPLIT_RE = re.compile(r"[。！？!?\n]+")
_QUOTE_STRIP_CHARS = "”’」』\"'“‘「『"
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

_SOMATIC_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("喉咙发紧", re.compile(r"喉咙(?:发紧|一紧|发涩|干涩|像是被堵住)")),
    ("指节发白", re.compile(r"指节(?:发白|泛白|捏得发白|攥得发白)")),
    ("瞳孔骤缩", re.compile(r"瞳孔(?:骤缩|一缩|微缩|猛地一缩)")),
    ("呼吸一滞", re.compile(r"呼吸(?:一滞|一窒|骤停|不由得一滞)")),
    ("心跳漏拍", re.compile(r"心跳(?:漏了一拍|漏拍|猛地加速|骤然加速)")),
    ("胃里翻涌", re.compile(r"胃里(?:一紧|发沉|翻涌|一阵翻涌)")),
    ("后背发凉", re.compile(r"后背(?:发凉|一凉|冒出冷汗|渗出冷汗)")),
    ("拳头攥紧", re.compile(r"(?:拳头|双手)(?:暗暗攥紧|死死攥紧|下意识攥紧)")),
    ("胸口发闷", re.compile(r"胸口(?:发闷|一闷|像压了块石头|堵得慌)")),
    ("寒意窜过", re.compile(r"(?:一阵寒意|一股寒意|冰凉的寒意)(?:窜过|席卷全身|顺着脊背)|电流般(?:窜过|划过)(?:全身|脊背|脊椎|四肢)")),
)

_ENDING_CLOSURE_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("主题总结", re.compile(r"(?:终于明白|深刻地?意识到|这一刻[我他她]懂了|或许这就是|这就是人生)")),
    ("强行升华", re.compile(r"(?:最好的注脚|最好的安排|新的征程|未来可期|故事还在继续|奔赴更好的人生)")),
    ("强行和解", re.compile(r"(?:释怀地笑了|微笑着告别|冰释前嫌|一切都会好起来|心中的阴霾一扫而空)")),
)

_TEMPORAL_JUMP_RE = re.compile(
    r"(?:(?:[一二两三四五六七八九十百\d]+)年前|多年前|那年(?:夏天|冬天|秋天|春天)|"
    r"回想起|记忆拉回|(?:时间|思绪|记忆)倒回|彼时|当年那(?:场|次|个|天|年)|次年|转眼过了|数月后|半年后|几年后)"
)

_DE_ADVERB_RE = re.compile(
    r"(?:(?<!土)(?<!草)(?<!工)(?<!场)(?<!当)(?<!天)(?<!大)(?<!高)(?<!低)(?<!外)(?<!内)(?<!本)(?<!各)(?<!实)[\u4e00-\u9fff]{1,3}地(?![方址图位道基面区板铁球带步下摊盘窖狱砖][\u4e00-\u9fff]?)(?=[\u4e00-\u9fff]))|"
    r"(?:不由自主|下意识|缓缓|微微|轻轻|静静|默默|悄悄|深深|淡淡|冷冷|狠狠|紧紧|慢慢|突然|忽然|猛然|竟然|居然|仿佛|似乎)"
)

_SENSORY_WORD_RE = re.compile(
    r"(?:光|亮|暗|黑|白|红|黄|蓝|绿|灰|影|雾|烟|尘|声|响|鸣|吵|静|嗡|啪|咔|嚓|沙沙|"
    r"冷|热|凉|烫|暖|湿|干|潮|硬|软|糙|滑|疼|痛|酸|麻|痒|香|臭|腥|焦|苦|甜|咸|辣|涩|霉|锈|汗|血|风|雨|雪)"
)

_MONEY_AMOUNT_RE = re.compile(
    r"(?:(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>万元|块钱|万|元|块|角|毛)|(?P<zh>[一二两三四五六七八九十百千万亿]+)\s*(?P<unit2>万元|块钱|元|角|毛))"
)


def _non_ws_len(text: str) -> int:
    return len(re.sub(r"\s+", "", text or ""))


def _validate_positive_floor(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    return max(1, value)


def compute_sentence_length_cv(text: str, *, min_chars: int = 300) -> Optional[float]:
    """Return sample coefficient of variation (std / mean) of sentence lengths, or None."""
    eff_min = _validate_positive_floor(min_chars, "min_chars")
    if not isinstance(text, str) or _non_ws_len(text) < eff_min:
        return None
    lengths = [
        len(re.sub(r"\s+", "", seg).strip(_QUOTE_STRIP_CHARS))
        for seg in _SENTENCE_SPLIT_RE.split(text)
    ]
    lengths = [n for n in lengths if n >= 2]
    if len(lengths) < 3:
        return None
    mean_len = statistics.mean(lengths)
    if mean_len <= 0:
        return None
    return round(statistics.stdev(lengths) / mean_len, 4)


def scan_somatic_overload(
    text: str,
    *,
    min_chars: int = 300,
    advisory_per_1k: float = 6.0,
) -> Dict[str, Any]:
    """Detect high-frequency bodily/sensory reaction crutches (advisory only)."""
    eff_min = _validate_positive_floor(min_chars, "min_chars")
    raw = text if isinstance(text, str) else ""
    char_count = _non_ws_len(raw)
    hits: List[Dict[str, Any]] = []
    for line_no, line in enumerate(raw.splitlines(), 1):
        for label, pat in _SOMATIC_PATTERNS:
            for m in pat.finditer(line):
                hits.append({"line": line_no, "label": label, "match": m.group(0)})
    if char_count <= 0 or char_count < eff_min:
        return {
            "status": "insufficient_length",
            "hit_count": len(hits),
            "density_per_1k": None,
            "advisory_triggered": False,
            "hits": hits[:20],
        }
    density = round(len(hits) * 1000.0 / char_count, 2)
    return {
        "status": "ok",
        "hit_count": len(hits),
        "density_per_1k": density,
        "advisory_triggered": density >= advisory_per_1k and len(hits) >= 2,
        "hits": hits[:20],
    }


def scan_ending_tail_closure(text: str, *, tail_chars: int = 200) -> Dict[str, Any]:
    """Scan only the final `tail_chars` non-whitespace chars for tidy-ending/moralizing clichés."""
    if isinstance(tail_chars, bool) or not isinstance(tail_chars, int):
        raise ValueError("tail_chars must be an integer")
    raw = text if isinstance(text, str) else ""
    compact = re.sub(r"\s+", "", raw)
    if not compact or tail_chars <= 0:
        return {
            "tail_chars_scanned": 0,
            "hit_count": 0,
            "advisory_triggered": False,
            "hits": [],
        }
    tail = compact[-tail_chars:]
    hits: List[Dict[str, str]] = []
    for label, pat in _ENDING_CLOSURE_PATTERNS:
        for m in pat.finditer(tail):
            hits.append({"label": label, "match": m.group(0)})
    return {
        "tail_chars_scanned": len(tail),
        "hit_count": len(hits),
        "advisory_triggered": len(hits) >= 1,
        "hits": hits[:10],
    }


def scan_adverb_de_density(
    text: str,
    *,
    min_chars: int = 300,
    advisory_per_1k: float = 18.0,
) -> Dict[str, Any]:
    """Pure-count probe for 「地」-adverbials & modal adverbs density + 4-chunk uniformity (remind-only)."""
    eff_min = _validate_positive_floor(min_chars, "min_chars")
    raw = text if isinstance(text, str) else ""
    cjk_count = len(_CJK_RE.findall(raw))
    matches = _DE_ADVERB_RE.findall(raw)
    if cjk_count <= 0 or cjk_count < eff_min:
        return {
            "advisory_only": True,
            "blocking": False,
            "status": "insufficient_length",
            "hit_count": len(matches),
            "density_per_1k": None,
            "chunk_cv": None,
            "advisory_triggered": False,
        }
    density = round(len(matches) * 1000.0 / cjk_count, 2)
    step = max(1, len(raw) // 4)
    chunks = [raw[i * step : (i + 1) * step if i < 3 else len(raw)] for i in range(4)]
    chunk_counts = [len(_DE_ADVERB_RE.findall(ch)) for ch in chunks]
    mean_c = statistics.mean(chunk_counts)
    chunk_cv = round(statistics.stdev(chunk_counts) / mean_c, 4) if (sum(chunk_counts) >= 4 and mean_c > 0) else None
    triggered = (density >= advisory_per_1k and len(matches) >= 5) or (
        density >= 12.0 and chunk_cv is not None and chunk_cv <= 0.30 and len(matches) >= 8
    )
    return {
        "advisory_only": True,
        "blocking": False,
        "status": "ok",
        "hit_count": len(matches),
        "density_per_1k": density,
        "chunk_cv": chunk_cv,
        "advisory_triggered": triggered,
    }


def scan_sensory_sentence_variance(
    text: str,
    *,
    min_chars: int = 300,
    min_sentences: int = 8,
    flat_fano_threshold: float = 0.45,
) -> Dict[str, Any]:
    """Pure-count probe for sentence-level sensory uniformity (low variance/Fano = mechanical sprinkling)."""
    eff_min = _validate_positive_floor(min_chars, "min_chars")
    raw = text if isinstance(text, str) else ""
    if _non_ws_len(raw) < eff_min:
        return {
            "advisory_only": True,
            "blocking": False,
            "status": "insufficient_length",
            "sentence_count": 0,
            "mean_per_sentence": None,
            "variance": None,
            "fano_factor": None,
            "advisory_triggered": False,
        }
    sents = [
        re.sub(r"\s+", "", seg).strip(_QUOTE_STRIP_CHARS)
        for seg in _SENTENCE_SPLIT_RE.split(raw)
    ]
    sents = [s for s in sents if len(_CJK_RE.findall(s)) >= 4]
    if len(sents) < max(3, int(min_sentences)):
        return {
            "advisory_only": True,
            "blocking": False,
            "status": "insufficient_sentences",
            "sentence_count": len(sents),
            "mean_per_sentence": None,
            "variance": None,
            "fano_factor": None,
            "advisory_triggered": False,
        }
    counts = [len(_SENSORY_WORD_RE.findall(s)) for s in sents]
    mean_s = statistics.mean(counts)
    var_s = statistics.variance(counts)
    fano = round(var_s / mean_s, 4) if mean_s > 0 else None
    triggered = mean_s >= 1.0 and fano is not None and fano <= flat_fano_threshold
    return {
        "advisory_only": True,
        "blocking": False,
        "status": "ok",
        "sentence_count": len(sents),
        "mean_per_sentence": round(mean_s, 3),
        "variance": round(var_s, 4),
        "fano_factor": fano,
        "advisory_triggered": triggered,
    }


def _is_round_money_match(m: re.Match[str]) -> bool:
    num, zh, unit = m.group("num"), m.group("zh"), (m.group("unit") or m.group("unit2") or "")
    if unit in ("角", "毛", "分"):
        return False
    if num:
        if "." in num and not num.endswith(".0") and not num.endswith(".00"):
            return False
        iv = int(float(num))
        if unit in ("万", "万元"):
            return True
        return iv >= 10 and (iv % 10 == 0 or iv % 5 == 0)
    if zh:
        if unit in ("万", "万元"):
            return len(zh) <= 2 or zh[-1] in ("十", "百", "千")
        return zh[-1] in ("十", "百", "千", "万")
    return False


def scan_round_money_ratio(
    text: str,
    *,
    min_mentions: int = 3,
    advisory_ratio: float = 0.85,
) -> Dict[str, Any]:
    """Pure-count probe for ratio of round monetary amounts vs odd-change ledger realism (remind-only)."""
    raw = text if isinstance(text, str) else ""
    matches = list(_MONEY_AMOUNT_RE.finditer(raw))
    total = len(matches)
    if total < max(1, int(min_mentions)):
        return {
            "advisory_only": True,
            "blocking": False,
            "status": "insufficient_mentions",
            "amount_count": total,
            "round_count": 0,
            "non_round_count": 0,
            "round_ratio": None,
            "samples": [m.group(0) for m in matches[:10]],
            "advisory_triggered": False,
        }
    round_cnt = sum(1 for m in matches if _is_round_money_match(m))
    ratio = round(round_cnt / total, 4)
    return {
        "advisory_only": True,
        "blocking": False,
        "status": "ok",
        "amount_count": total,
        "round_count": round_cnt,
        "non_round_count": total - round_cnt,
        "round_ratio": ratio,
        "samples": [m.group(0) for m in matches[:10]],
        "advisory_triggered": ratio >= advisory_ratio,
    }


def analyze_chapter_structure(
    text: str,
    *,
    min_chars: int = 300,
    tail_chars: int = 200,
) -> Dict[str, Any]:
    """Run deterministic, non-blocking structural proxy checks on a single chapter."""
    eff_min = _validate_positive_floor(min_chars, "min_chars")
    if isinstance(tail_chars, bool) or not isinstance(tail_chars, int):
        raise ValueError("tail_chars must be an integer")
    raw = text if isinstance(text, str) else ""
    char_count = _non_ws_len(raw)
    status = "ok" if char_count >= eff_min else "insufficient_length"
    somatic = scan_somatic_overload(raw, min_chars=eff_min)
    if status == "insufficient_length":
        ending = {
            "tail_chars_scanned": 0,
            "hit_count": 0,
            "advisory_triggered": False,
            "hits": [],
        }
    else:
        ending = scan_ending_tail_closure(raw, tail_chars=tail_chars)
    cv = compute_sentence_length_cv(raw, min_chars=eff_min)
    temporal_jumps = len(_TEMPORAL_JUMP_RE.findall(raw))
    adverb_de = scan_adverb_de_density(raw, min_chars=eff_min)
    sensory_var = scan_sensory_sentence_variance(raw, min_chars=eff_min)
    round_money = scan_round_money_ratio(raw)
    return {
        "advisory_only": True,
        "blocking": False,
        "status": status,
        "char_count": char_count,
        "sentence_length_cv": cv,
        "somatic_overload": somatic,
        "ending_tail_closure": ending,
        "adverb_de_density": adverb_de,
        "sensory_sentence_variance": sensory_var,
        "round_money_ratio": round_money,
        "temporal_jump_markers": temporal_jumps,
    }


def _extract_distinct_entity_count(state_audit: Optional[Dict[str, Any]]) -> int:
    """Extract distinct entity count from `novel_state_core.audit_chapters_unified()` or legacy dicts."""
    if not isinstance(state_audit, dict):
        return 0
    ent_names: set[str] = set()
    raw_ents = state_audit.get("known_entities")
    if isinstance(raw_ents, list):
        ent_names.update(str(e).strip() for e in raw_ents if str(e).strip())
    sem3 = state_audit.get("semantic_v3")
    sem3_count = 0
    if isinstance(sem3, dict):
        intervals = sem3.get("entity_state_intervals")
        if isinstance(intervals, dict):
            ent_names.update(str(k).strip() for k in intervals.keys() if str(k).strip())
        if isinstance(sem3.get("known_character_count"), int) and not isinstance(sem3.get("known_character_count"), bool):
            sem3_count = max(0, int(sem3["known_character_count"]))
    return max(len(ent_names), sem3_count)


def analyze_book_structure(
    chapters_data: Sequence[Tuple[str, str]],
    state_audit: Optional[Dict[str, Any]] = None,
    *,
    min_chars: int = 300,
    tail_chars: int = 200,
) -> Dict[str, Any]:
    """Aggregate deterministic structural proxies across a chapter sequence (advisory only)."""
    per_chapter: List[Dict[str, Any]] = []
    cvs: List[float] = []
    somatic_flagged = 0
    ending_flagged = 0
    adverb_flagged = 0
    sensory_flagged = 0
    money_flagged = 0
    total_temporal_jumps = 0
    for name, body in chapters_data:
        res = analyze_chapter_structure(body, min_chars=min_chars, tail_chars=tail_chars)
        per_chapter.append({"chapter": str(name), **res})
        if isinstance(res["sentence_length_cv"], (int, float)):
            cvs.append(float(res["sentence_length_cv"]))
        if res["somatic_overload"]["advisory_triggered"]:
            somatic_flagged += 1
        if res["ending_tail_closure"]["advisory_triggered"]:
            ending_flagged += 1
        if res["adverb_de_density"]["advisory_triggered"]:
            adverb_flagged += 1
        if res["sensory_sentence_variance"]["advisory_triggered"]:
            sensory_flagged += 1
        if res["round_money_ratio"]["advisory_triggered"]:
            money_flagged += 1
        total_temporal_jumps += int(res["temporal_jump_markers"])

    ch_count = len(per_chapter)
    return {
        "advisory_only": True,
        "blocking": False,
        "chapter_count": ch_count,
        "mean_sentence_length_cv": round(statistics.mean(cvs), 4) if cvs else None,
        "somatic_flagged_chapters": somatic_flagged,
        "ending_closure_flagged_chapters": ending_flagged,
        "adverb_de_flagged_chapters": adverb_flagged,
        "sensory_flat_flagged_chapters": sensory_flagged,
        "round_money_flagged_chapters": money_flagged,
        "total_temporal_jump_markers": total_temporal_jumps,
        "temporal_jumps_per_chapter": round(total_temporal_jumps / ch_count, 2) if ch_count else 0.0,
        "distinct_entity_count": _extract_distinct_entity_count(state_audit),
        "chapters": per_chapter,
    }
