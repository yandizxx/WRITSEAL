#!/usr/bin/env python3
"""Zero-dependency 4-dimensional heuristic prose linter (v8.2.4).

Dimensions (each 0-100, open weights, explicitly heuristic):
  - language  (语言 AI 味, 0-100, lower = cleaner, <=30 pass; preserves v3.1.0 formula)
  - character (人物维度,   0-100, higher = more grounded: dialogue, name density, monologue tags, emotion telling)
  - plot      (情节维度,   0-100, higher = stronger drive: event verbs, transition abuse, suspense hooks, para variance)
  - narrative (叙事维度,   0-100, higher = steadier POV: POV mixing, tense clutter, flashback markers, info density)

Subcommands:
  scan     (--file <path> | --text <str>) [--config <json>] [--json]
  stats    (--file <path> | --text <str>) [--config <json>] [--json]
  score    (--file <path> | --text <str>) [--config <json>] [--json]
  compare  --before <path> --after <path> [--json]
"""

import argparse
import bisect
import glob
import json
import os
import math
import re
import sys
from collections.abc import Mapping
from typing import Dict, List, Optional, Tuple
if __package__:
    from .zh_char_tables import COMMON_2500_CHARS, STROKE_MAP
    from .chapter_discovery import discover_chapters, natural_path_key
    from .config_loader import ConfigValidationError, LintConfig, _deep_thaw, build_lint_config, get_package_version
else:
    from zh_char_tables import COMMON_2500_CHARS, STROKE_MAP
    from chapter_discovery import discover_chapters, natural_path_key
    from config_loader import ConfigValidationError, LintConfig, _deep_thaw, build_lint_config, get_package_version


HEURISTIC_NOTE = "默认仅提醒不拦截（加 --strict 超阈值返回退出码 1）；分数 <=30 只说明未踩词表，不代表读起来不像 AI，最终须人工通读。"

# Config-backed parameters (loaded from config/lint_config.json & config/authors_config.json)
SCORE_WEIGHTS: Dict[str, float] = {}
FOUR_DIM_WEIGHTS: Dict[str, float] = {}
CATEGORY_LABELS: Dict[str, str] = {}
RULE_PATTERNS: List[Tuple[str, str, re.Pattern, str]] = []
EMOTION_WORD_RE: re.Pattern = re.compile(r"$^")
DEFAULT_REWORK_THRESHOLD: float = 30.0
MIN_SCORE_CHARS: int = 200
SHORT_MIN_HITS: int = 2
ATTENTION_DENSITY_PER_1K: float = 1.5
REWORK_DENSITY_PER_1K: float = 3.0
APP_VERSION: str = f"v{get_package_version()}"
APHORISM_CAP_PER_1K: float = 10.0
SHORT_SLOP_MAX_CHARS: int = 160
SHORT_SLOP_MIN_DENSITY: float = 12.0
FOUR_LAYER_MIN_LONG_CHARS: int = 800
FLAT_SKETCH_MAX_SCORE: float = 15.0
FLAT_SKETCH_STACKED_MAX_SCORE: float = 30.0
AUTHOR_PROMPT_TIER: Dict[str, Dict[str, str]] = {}
GENRE_LEXICONS: Dict[str, List[str]] = {}
GENRE_LABELS: Dict[str, str] = {}
AUTHOR_PROFILES: Dict[str, Dict[str, object]] = {}
RECIPE_PROFILES: List[Dict[str, object]] = []
ADVISORY_RULES: Dict[str, object] = {}
STYLE_TRACKS: Dict[str, Dict[str, object]] = {}


_ACTIVE_CONFIG: Optional[LintConfig] = None


def load_runtime_config(override_path: Optional[str] = None) -> LintConfig:
    """Build an immutable LintConfig snapshot without mutating module globals."""
    if override_path is None and _ACTIVE_CONFIG is not None:
        return _ACTIVE_CONFIG
    return build_lint_config(override_path)


def get_active_config(config: Optional[LintConfig] = None) -> LintConfig:
    """Return explicit config if passed, otherwise the active default LintConfig."""
    if config is not None:
        return config
    if _ACTIVE_CONFIG is None:
        apply_config(None)
    assert _ACTIVE_CONFIG is not None
    return _ACTIVE_CONFIG


def apply_config(override_path: Optional[str] = None) -> LintConfig:
    """Backward-compatible helper syncing default LintConfig & module constants."""
    global _ACTIVE_CONFIG
    global SCORE_WEIGHTS, FOUR_DIM_WEIGHTS, CATEGORY_LABELS, RULE_PATTERNS, EMOTION_WORD_RE
    global DEFAULT_REWORK_THRESHOLD, MIN_SCORE_CHARS, SHORT_MIN_HITS, ATTENTION_DENSITY_PER_1K, REWORK_DENSITY_PER_1K
    global APHORISM_CAP_PER_1K, SHORT_SLOP_MAX_CHARS
    global SHORT_SLOP_MIN_DENSITY, FOUR_LAYER_MIN_LONG_CHARS, FLAT_SKETCH_MAX_SCORE, FLAT_SKETCH_STACKED_MAX_SCORE
    global AUTHOR_PROMPT_TIER, GENRE_LEXICONS, GENRE_LABELS, AUTHOR_PROFILES, RECIPE_PROFILES, ADVISORY_RULES, STYLE_TRACKS

    cfg = build_lint_config(override_path)
    _ACTIVE_CONFIG = cfg
    SCORE_WEIGHTS = dict(cfg.score_weights)
    FOUR_DIM_WEIGHTS = dict(cfg.four_dim_weights)
    CATEGORY_LABELS = dict(cfg.category_labels)
    RULE_PATTERNS = list(cfg.rule_patterns)
    EMOTION_WORD_RE = cfg.emotion_word_re
    DEFAULT_REWORK_THRESHOLD = cfg.rework_threshold
    MIN_SCORE_CHARS = cfg.min_score_chars
    SHORT_MIN_HITS = cfg.short_min_hits
    ATTENTION_DENSITY_PER_1K = cfg.attention_density_per_1k
    REWORK_DENSITY_PER_1K = cfg.rework_density_per_1k
    APHORISM_CAP_PER_1K = cfg.aphorism_cap_per_1k
    SHORT_SLOP_MAX_CHARS = cfg.short_slop_max_chars
    SHORT_SLOP_MIN_DENSITY = cfg.short_slop_min_density
    FOUR_LAYER_MIN_LONG_CHARS = cfg.four_layer_min_long_chars
    FLAT_SKETCH_MAX_SCORE = cfg.flat_sketch_max_score
    FLAT_SKETCH_STACKED_MAX_SCORE = cfg.flat_sketch_stacked_max_score
    AUTHOR_PROMPT_TIER = _deep_thaw(cfg.author_prompt_tier)
    GENRE_LEXICONS = _deep_thaw(cfg.genre_lexicons)
    GENRE_LABELS = _deep_thaw(cfg.genre_labels)
    AUTHOR_PROFILES = _deep_thaw(cfg.author_profiles)
    RECIPE_PROFILES = _deep_thaw(cfg.recipe_profiles)
    ADVISORY_RULES = _deep_thaw(cfg.advisory_rules)
    STYLE_TRACKS = _deep_thaw(cfg.style_tracks)
    return cfg


_INIT_CONFIG_ERROR: Optional[ConfigValidationError] = None
try:
    apply_config(None)
except ConfigValidationError as _init_exc:
    _INIT_CONFIG_ERROR = _init_exc


# Additional patterns for Character / Plot / Narrative dimensions
MONOLOGUE_TAG_RE = re.compile(r"心里想|暗自思忖|暗想|心道|不由得想|不禁心想|心想|默念道")
CHARACTER_REF_RE = re.compile(
    r"(?:老[陈王李张赵刘周林孙吴郑徐马朱胡郭何高罗]|小[王李张陈林周赵刘孙吴郑徐马朱胡郭何高罗]|"
    r"[陈王李张赵刘周林孙吴郑徐马朱胡郭何高罗](?:总|哥|姐|叔|姨|爷|奶|伯|师|队|导|老板|先生|女士|小姐|经理|主任|教授|医生|老师|师傅)|"
    r"母亲|父亲|老板|医生|老师|掌柜|师傅|队长|先生|女士|小姐|老爷子|老太太|儿子|丈夫|妻子)"
)
EVENT_VERB_RE = re.compile(
    r"推开|转身|站起|坐下|拿起|放下|递过|接过|敲|推|拉|关上|打开|锁上|"
    r"签|写|走|跑|追|盯|看|听|摸|掏出|塞进|夹起|倒进|买|扔|拍|抹|点亮|合上|撑开|插|跨过"
)
TRANSITION_ABUSE_RE = re.compile(r"然而|但是|于是|因此|所以|突然|忽然|不过|可是|竟然")
SUSPENSE_HOOK_RE = re.compile(r"[？?]|为什么|怎么会|不知为何|难道|究竟|却没有|不见了|少了一|失约|沾血")
TENSE_CLUTTER_RE = re.compile(r"正在[^，。！？\n]{1,10}了|曾经[^，。！？\n]{1,10}着|已经[^，。！？\n]{1,8}正在")
FLASHBACK_MARKER_RE = re.compile(r"回想起|想起了|回忆起|多年前|几年前|[一二三四五六七八九十百两\d]+年前|往事|从前")
FILLER_MODIFIER_RE = re.compile(r"非常|十分|极其|格外|显得|仿佛|似乎|一种|一丝|一阵|莫名|微微|轻轻|静静|缓缓")

DIALOGUE_SPAN_RE = re.compile(r"「[^」]*」|『[^』]*』|“[^”]*”|\"[^\"\n]*\"")
SENTENCE_BOUNDARY_RE = re.compile(r"[。！？!?；;\n]+")
STRIP_QUOTES_RE = re.compile(r"^[「」『』“”\"'\s]+|[「」『』“”\"'\s]+$")




# v8.1.0 precompiled hot-path regexes
_WS_RE = re.compile(r"\s+")
_ZH_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_FIRST_P_RE = re.compile(r"我")
_FIRST_P_COMPOUND_RE = re.compile(
    r"自我|你我|忘我|无我|敌我|唯我|舍我|物我|本我|超我|小我|大我|你争我夺|我行我素|你推我搡|你一言我一语|尔虞我诈|你追我赶|我方|我国|我军|我司|我院|我校|我省|我市"
)
_FIRST_P_EXT_RE = re.compile(r"我|咱|俺")
_THIRD_P_RE = re.compile(r"他|她")
_THIRD_P_COMPOUND_RE = re.compile(r"其他|吉他|他人|他乡|他日|他处|他国|他杀|利他|排他|无他")
_THIRD_P_HEADHOP_RE = re.compile(
    r"(?:他|她)[^。！？\n]{0,10}?(?:心里想|心想|暗自思忖|暗想|心道|不由得想|不禁心想|默念道|心中(?:涌起|一紧|一沉|暗道)|暗自觉得)"
)
_SENT_SPLIT_RE = re.compile(r"[。！？!?]+")
_CLAUSE_SPLIT_RE = re.compile(r"[，。！？；\n]+")

def read_text(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("gb18030")


def _expand_file_args(raw_files: List[str]) -> List[str]:
    expanded: List[str] = []
    seen = set()
    for item in raw_files:
        if os.path.isdir(item):
            targets = discover_chapters(item, require_non_empty=True)
        elif any(ch in item for ch in "*?[") and not os.path.exists(item):
            matches = sorted((p for p in glob.glob(item) if os.path.isfile(p)), key=lambda p: (natural_path_key(p), p))
            if not matches:
                raise FileNotFoundError(f"通配符未匹配到任何文件: {item}")
            targets = matches
        else:
            targets = [item]
        for t in targets:
            norm = os.path.realpath(t)
            if norm not in seen:
                seen.add(norm)
                expanded.append(t)
    return expanded


def _resolve_input_items(args: argparse.Namespace) -> List[Tuple[str, str]]:
    files = getattr(args, "file", None)
    if files:
        raw_list = files if isinstance(files, list) else [files]
        return [(read_text(p), str(p)) for p in _expand_file_args(raw_list)]
    return [(str(args.text), "<inline-text>")]


def _resolve_input_text(args: argparse.Namespace) -> Tuple[str, str]:
    files = getattr(args, "file", None)
    if files:
        raw_list = files if isinstance(files, list) else [files]
        if any(os.path.isdir(p) for p in raw_list):
            raise IsADirectoryError(f"当前子命令仅支持单文件输入，批量扫描目录请使用 scan 或 score: {raw_list[0]}")
        expanded = _expand_file_args(raw_list)
        if len(expanded) != 1:
            raise OSError(f"当前子命令仅支持单文件输入（匹配到 {len(expanded)} 个文件），批量扫描请使用 scan 或 score")
        return read_text(expanded[0]), str(expanded[0])
    return str(args.text), "<inline-text>"


def scan_text(text: str, config: Optional[LintConfig] = None) -> List[Dict[str, object]]:
    cfg = get_active_config(config)
    # Precompute newline & sentence boundary offsets once (O(n)) instead of O(hits * n)
    nl_offsets = [i for i, ch in enumerate(text) if ch == "\n"]
    sent_ends = [m.end() for m in SENTENCE_BOUNDARY_RE.finditer(text)]
    text_len = len(text)

    hits: List[Dict[str, object]] = []
    for category, label, regex, suggestion in cfg.rule_patterns:
        cat_cn = cfg.category_labels[category]
        for m in regex.finditer(text):
            start, end = m.start(), m.end()
            line_idx = bisect.bisect_left(nl_offsets, start)
            line = line_idx + 1
            col = start + 1 if line_idx == 0 else start - nl_offsets[line_idx - 1]
            # Find sentence span containing [start, end)
            left_idx = bisect.bisect_right(sent_ends, start)
            left = sent_ends[left_idx - 1] if left_idx > 0 else 0
            right_idx = bisect.bisect_left(sent_ends, end)
            right = sent_ends[right_idx] if right_idx < len(sent_ends) else text_len
            hits.append(
                {
                    "category": category,
                    "category_cn": cat_cn,
                    "label": label,
                    "matched": m.group(0),
                    "start": start,
                    "end": end,
                    "line": line,
                    "col": col,
                    "sentence": text[left:right].strip(),
                    "suggestion": suggestion,
                }
            )
    hits.sort(key=lambda h: (int(h["start"]), str(h["category"]), str(h["label"])))
    return hits


def compute_stats(text: str, config: Optional[LintConfig] = None) -> Dict[str, object]:
    cfg = get_active_config(config)
    non_ws = _WS_RE.sub("", text)
    total_chars = len(non_ws)
    if total_chars == 0:
        return {
            "total_chars": 0,
            "sentence_count": 0,
            "mean_len": 0.0,
            "variance": 0.0,
            "max_len": 0,
            "dialogue_chars": 0,
            "dialogue_ratio": 0.0,
            "emotion_count": 0,
            "emotion_words": [],
            "emotion_density_per_1k": 0.0,
        }

    raw_parts = SENTENCE_BOUNDARY_RE.split(text)
    sentences = []
    for part in raw_parts:
        cleaned = STRIP_QUOTES_RE.sub("", part).strip()
        cleaned_no_ws = _WS_RE.sub("", cleaned)
        if cleaned_no_ws:
            sentences.append(cleaned_no_ws)

    lengths = [len(s) for s in sentences]
    sentence_count = len(lengths)
    mean_len = sum(lengths) / sentence_count if sentence_count else 0.0
    variance = (
        sum((x - mean_len) ** 2 for x in lengths) / sentence_count
        if sentence_count
        else 0.0
    )
    max_len = max(lengths) if lengths else 0

    dialogue_chars = sum(
        len(_WS_RE.sub("", m.group(0))) for m in DIALOGUE_SPAN_RE.finditer(text)
    )
    dialogue_ratio = min(100.0, (dialogue_chars / total_chars) * 100.0)

    emotion_words = [m.group(0) for m in cfg.emotion_word_re.finditer(text)]
    emotion_count = len(emotion_words)
    emotion_density_per_1k = (emotion_count / total_chars) * 1000.0

    return {
        "total_chars": total_chars,
        "sentence_count": sentence_count,
        "mean_len": round(mean_len, 2),
        "variance": round(variance, 2),
        "max_len": max_len,
        "dialogue_chars": dialogue_chars,
        "dialogue_ratio": round(dialogue_ratio, 2),
        "emotion_count": emotion_count,
        "emotion_words": emotion_words,
        "emotion_density_per_1k": round(emotion_density_per_1k, 2),
    }


def _score_dim_language(
    lang_ai_score: float,
    lang_components: Dict[str, float],
    cat_counts: Dict[str, int],
) -> Dict[str, object]:
    lang_sug = []
    if cat_counts["cliche"] > 0:
        lang_sug.append(f"清理 {cat_counts['cliche']} 处 AI 套话句式")
    if cat_counts["emotion_label"] > 0:
        lang_sug.append(f"把 {cat_counts['emotion_label']} 处抽象情绪词换成物理动作或物件细节")
    if cat_counts["metaphor_abuse"] > 0:
        lang_sug.append(f"删减 {cat_counts['metaphor_abuse']} 处模板比喻")
    if cat_counts["ending_sublimation"] > 0:
        lang_sug.append(f"删掉 {cat_counts['ending_sublimation']} 处鸡汤升华结语")
    if cat_counts["parallelism_pileup"] > 0:
        lang_sug.append(f"打散 {cat_counts['parallelism_pileup']} 处三连排比")
    if lang_components.get("flat_sketch_ai", 0.0) > 0:
        lang_sug.append("检出克制白描型 AI 流水账特征（感官密度低/句式均匀/无人声与情绪起伏），建议补入具体感官细节或打散句长")
    if lang_components.get("style_caricature", 0.0) > 0:
        lang_sug.append("检出低质量模板模仿特征（如咆哮体伪陀氏或武侠皮肤词堆砌伪金庸），请用真实人物关系张力与叙事结构替换表面标签")
    if lang_components.get("overtrying_penalty", 0.0) > 0:
        lang_sug.append("检出刻意用力/警句密度超标特征（缺少闲笔呼吸空间），建议删减格言式句子并补入具体日常动作")
    if not lang_sug:
        lang_sug.append("语言层未检出规则库内 AI 废话特征")
    return {
        "score": lang_ai_score,
        "direction": "lower_is_better",
        "metrics": lang_components,
        "suggestions": lang_sug,
    }


def _score_dim_character(text: str, st: Dict[str, object], total_chars: int) -> Dict[str, object]:
    dialogue_ratio = float(st["dialogue_ratio"])
    char_refs = len(CHARACTER_REF_RE.findall(text))
    char_name_per_1k = (char_refs / total_chars) * 1000.0
    mono_hits = len(MONOLOGUE_TAG_RE.findall(text))
    mono_per_1k = (mono_hits / total_chars) * 1000.0
    emo_per_1k = float(st["emotion_density_per_1k"])

    dlg_bonus = 15.0 if 10.0 <= dialogue_ratio <= 65.0 else (8.0 if dialogue_ratio > 0 else 4.0)
    name_bonus = min(15.0, char_name_per_1k * 1.2)
    mono_pen = min(25.0, mono_per_1k * 5.0)
    emo_pen = min(35.0, emo_per_1k * 1.8)
    char_score = round(max(0.0, min(100.0, 70.0 + dlg_bonus + name_bonus - mono_pen - emo_pen)), 1)
    char_sug = []
    if emo_per_1k > 8.0:
        char_sug.append("抽象情感直述率偏高，改用角色生理动作与对话潜台词")
    if mono_hits > 0:
        char_sug.append(f"检出 {mono_hits} 处独白标签词（心里想/暗想），建议改为外显行为")
    if dialogue_ratio == 0.0 and total_chars >= 200:
        char_sug.append("长段无对话，可按场景补充短句交锋以立住人物腔调")
    if not char_sug:
        char_sug.append("人物动作与命名锚定清晰")
    return {
        "score": char_score,
        "direction": "higher_is_better",
        "metrics": {
            "dialogue_ratio": dialogue_ratio,
            "character_name_per_1k": round(char_name_per_1k, 2),
            "monologue_tag_hits": mono_hits,
            "emotion_telling_per_1k": round(emo_per_1k, 2),
        },
        "suggestions": char_sug,
    }


def _score_dim_plot(text: str, st: Dict[str, object], total_chars: int) -> Dict[str, object]:
    verb_hits = len(EVENT_VERB_RE.findall(text))
    verb_per_1k = (verb_hits / total_chars) * 1000.0
    trans_hits = len(TRANSITION_ABUSE_RE.findall(text))
    trans_per_1k = (trans_hits / total_chars) * 1000.0
    hook_hits = len(SUSPENSE_HOOK_RE.findall(text))
    paras = [len(_WS_RE.sub("", p)) for p in text.splitlines() if p.strip()]
    if len(paras) >= 2:
        p_mean = sum(paras) / len(paras)
        para_var = sum((x - p_mean) ** 2 for x in paras) / len(paras)
    else:
        para_var = float(st["variance"])

    verb_pts = min(40.0, verb_per_1k * 1.6)
    hook_pts = min(15.0, hook_hits * 7.5)
    rhythm_pts = min(15.0, math.sqrt(para_var) * 1.0)
    trans_pen = min(25.0, max(0.0, trans_per_1k - 8.0) * 1.5)
    plot_score = round(max(0.0, min(100.0, 35.0 + verb_pts + hook_pts + rhythm_pts - trans_pen)), 1)
    plot_sug = []
    if verb_per_1k < 15.0:
        plot_sug.append("事件动词密度偏低，增加推进场景的具体物理动作")
    if trans_per_1k > 12.0:
        plot_sug.append("转折/因果胶水词偏多（然而/于是/突然），删去连接词让事件直接碰撞")
    if hook_hits == 0:
        plot_sug.append("未检出显性悬念/冲突钩子，可按需要增加未解物件或反问")
    if not plot_sug:
        plot_sug.append("事件推进与节奏起伏较充分")
    return {
        "score": plot_score,
        "direction": "higher_is_better",
        "metrics": {
            "event_verb_per_1k": round(verb_per_1k, 2),
            "transition_per_1k": round(trans_per_1k, 2),
            "suspense_hook_hits": hook_hits,
            "paragraph_rhythm_var": round(para_var, 2),
        },
        "suggestions": plot_sug,
    }


def _score_dim_narrative(text: str, total_chars: int) -> Dict[str, object]:
    narration_only = DIALOGUE_SPAN_RE.sub("", text)
    first_p = len(_FIRST_P_RE.findall(_FIRST_P_COMPOUND_RE.sub("", narration_only)))
    third_p = len(_THIRD_P_RE.findall(_THIRD_P_COMPOUND_RE.sub("", narration_only)))
    is_first_person = first_p >= 2 and first_p >= third_p * 0.2
    if is_first_person:
        pov_mix = len(_THIRD_P_HEADHOP_RE.findall(narration_only))
    elif third_p >= 3 and first_p > 0:
        pov_mix = first_p
    else:
        pov_mix = 0
    tense_hits = len(TENSE_CLUTTER_RE.findall(text))
    flashback_hits = len(FLASHBACK_MARKER_RE.findall(text))
    filler_hits = len(FILLER_MODIFIER_RE.findall(text))
    filler_per_1k = (filler_hits / total_chars) * 1000.0
    info_density = round(max(0.0, min(100.0, 100.0 - filler_per_1k * 1.8)), 1)

    pov_pen = min(25.0, pov_mix * 4.0)
    tense_pen = min(20.0, tense_hits * 10.0)
    fb_pen = min(15.0, max(0, flashback_hits - 1) * 7.5)
    filler_pen = min(25.0, filler_per_1k * 0.9)
    narr_score = round(max(0.0, min(100.0, 100.0 - pov_pen - tense_pen - fb_pen - filler_pen)), 1)
    narr_sug = []
    if pov_mix > 0:
        if is_first_person:
            narr_sug.append(f"第一人称叙述中出现 {pov_mix} 处第三人称内心透视（视角越界）")
        else:
            narr_sug.append(f"第三人称叙述层混入 {pov_mix} 处第一人称「我」（他她:{third_p}），核对是否存在视角漂移")
    if tense_hits > 0:
        narr_sug.append(f"检出 {tense_hits} 处时态体标记冲突（如正在…了）")
    if filler_per_1k > 15.0:
        narr_sug.append("虚词/程度副词偏密（非常/一丝/仿佛），删去修饰词提升信息密度")
    if not narr_sug:
        narr_sug.append("人称视角稳定，信息密度良好")
    return {
        "score": narr_score,
        "direction": "higher_is_better",
        "metrics": {
            "pov_first_count": first_p,
            "pov_third_count": third_p,
            "pov_mix_hits": pov_mix,
            "tense_clutter_hits": tense_hits,
            "flashback_marker_hits": flashback_hits,
            "info_density": info_density,
        },
        "suggestions": narr_sug,
    }


def _compute_four_dimensions(
    text: str,
    st: Dict[str, object],
    lang_ai_score: float,
    lang_components: Dict[str, float],
    cat_counts: Dict[str, int],
) -> Dict[str, Dict[str, object]]:
    total_chars = int(st["total_chars"])
    if total_chars == 0:
        empty = {"score": 0.0, "metrics": {}, "suggestions": []}
        return {
            "language": {"score": 0.0, "direction": "lower_is_better", "metrics": {}, "suggestions": []},
            "character": {"direction": "higher_is_better", **empty},
            "plot": {"direction": "higher_is_better", **empty},
            "narrative": {"direction": "higher_is_better", **empty},
        }
    return {
        "language": _score_dim_language(lang_ai_score, lang_components, cat_counts),
        "character": _score_dim_character(text, st, total_chars),
        "plot": _score_dim_plot(text, st, total_chars),
        "narrative": _score_dim_narrative(text, total_chars),
    }


# Concrete sensory / color / temperature / sound / smell / tactile / botanical / material lexicon
# Used by v8.1.0 flat_sketch_ai detector to distinguish true human white-sketch (rich sensory grounding)
# from sterile, voice-less, uniform-rhythm AI routine summaries.
SENSORY_DETAIL_RE = re.compile(
    r"绿|红|白|黑|青|黄|蓝|紫|灰|暗|亮|光|影|月|雪|雨|风|雾|烟|火|霜|露|"
    r"冷|热|暖|凉|烫|寒|湿|干|潮|滑|糙|硬|软|沉|轻|紧|松|酸|甜|苦|辣|咸|香|臭|腥|"
    r"声|响|鸣|哭|笑|喊|叫|唱|叹|喘|咳|滴|砸|敲|刮|吹|飘|摇|晃|颤|抖|流|淌|"
    r"汗|泪|血|泥|灰|尘|茶|酒|肉|饭|蒜|葱|醋|汤|树|花|草|叶|竹|石|砖|瓦|木|铁|铜|银|金"
)
VOICE_PUNCT_RE = re.compile(r'[「『“”"！？!?：:——…]')


TENSION_MARKERS_RE = re.compile(
    r"却|但是|不过|偏偏|竟然|忽然|突然|猛地|逼|拦|拒|骂|吵|哭|逃|追|抢|杀|争|砸|摔|"
    r"冷笑|质问|反驳|试探|打断|推开|攥紧|愣|惊|怕|疑|怒|痛|恨|怨|亏|欠|骗|瞒|赌|死|伤|病|祸|险|危|债|审|罚|血|尸|案|警|法医|物证|凶"
)
SUBJECTIVE_POV_RE = re.compile(
    r"觉得|以为|明白|想起|记得|盘算|发愁|怀疑|估计|仿佛|好像|似乎|像|倒|原是|本来|实在|未免|竟|莫非|岂|何必|心里|心中|只见|不知|原来"
)
CAUSAL_CHAIN_RE = re.compile(
    r"因为|所以|因此|于是|便|却|但是|然而|不过|只因|全因|既然|若是|如果|只要|否则|免得|好让|为了|以致|竟然|原来|偏偏|反而|虽然|尽管"
)


def compute_narrative_dynamics(text: str, st: Dict[str, object]) -> Dict[str, float]:
    """Compute v8.1.0 three structural dynamics dimensions:
    narrative_tension (conflict/stakes density), perspective_progression (subjective POV & delta),
    and causal_chain (inter-sentence causal/contrastive linkage)."""
    zh_chars = max(1, len(_ZH_CHAR_RE.findall(text)))
    sent_count = max(1, int(st.get("sentence_count", 1)))
    voice_marks = len(VOICE_PUNCT_RE.findall(text))
    first_person = len(_FIRST_P_EXT_RE.findall(text))

    tension_hits = len(TENSION_MARKERS_RE.findall(text))
    narrative_tension = round(min(100.0, (tension_hits / zh_chars) * 100.0 * 35.0), 1)

    subj_hits = len(SUBJECTIVE_POV_RE.findall(text))
    pov_raw = voice_marks * 12.0 + first_person * 15.0 + subj_hits * 18.0
    perspective_progression = round(min(100.0, pov_raw / max(1.0, sent_count / 3.0)), 1)

    causal_hits = len(CAUSAL_CHAIN_RE.findall(text))
    causal_chain = round(min(100.0, (causal_hits / sent_count) * 100.0), 1)

    return {
        "narrative_tension": narrative_tension,
        "perspective_progression": perspective_progression,
        "causal_chain": causal_chain,
    }


CONCRETE_OBJECT_RE = re.compile(
    r"钓竿|船舷|渔线|木桨|帆布|面包|水壶|咖啡|玻璃杯|硬币|皮箱|站台|长椅|帐篷|炉火|铁壶|"
    r"刨子|木屑|锯末|手锯|白兰地|算盘|铁锹|冰棱|跳板|缆绳|带鱼|灯塔|枪托|弹壳|剪刀|毛巾|"
    r"茶碗|青砖|铜钱|断刀|油石|马蹄|木桩|乌篷船|斗笠|长匣|松针|刀背|汤药|短剑|竹筒|石亭|"
    r"羽箭|剑鞘|算盘|火折子|石阶|木门|窗台|药柜|暖气|扳手|轮胎|薄膜|番茄|滚筒|书架|台灯|"
    r"铁皮|铝盆|篮筐|手套|救生衣|电钻|钻头|咖啡机|木偶|充气泵|平底锅|键盘|水泵|鱼篓|货车|"
    r"卷帘门|电车|邮局|铁桩|烟灰|酒杯|衣领|门槛|石桥|茶杯|瓷碟|竹篙|木船|油灯|荷包|栗子"
)
ROUTINE_TIME_OPEN_RE = re.compile(r"^(?:周[一二三四五六日天]|星期[一二三四五六日天]|早上|清晨|上午|中午|下午|傍晚|晚上|次日|随后|接着|然后)")


def detect_sentence_repetition(text: str) -> Dict[str, object]:
    """Detect repetitive sentence-opening patterns (chronological routine templates or repeated 2-char prefixes)."""
    sents = [STRIP_QUOTES_RE.sub("", s).strip() for s in _SENT_SPLIT_RE.split(text) if s.strip()]
    if len(sents) < 3:
        return {"routine_time_openings": 0, "repeated_prefix_runs": 0, "flagged": False}
    time_opens = sum(1 for s in sents if ROUTINE_TIME_OPEN_RE.search(s))
    prefix_runs = 0
    for i in range(2, len(sents)):
        p0, p1, p2 = sents[i - 2][:2], sents[i - 1][:2], sents[i][:2]
        if len(p0) == 2 and p0 == p1 == p2:
            prefix_runs += 1
    flagged = (time_opens >= 3) or (prefix_runs >= 1)
    return {
        "routine_time_openings": time_opens,
        "repeated_prefix_runs": prefix_runs,
        "flagged": flagged,
    }


def _compute_flat_sketch_ai(
    text: str,
    st: Dict[str, object],
    cv: float,
    emotion_count: int,
    dynamics: Optional[Dict[str, float]] = None,
    struct_hits: int = 0,
    rep_info: Optional[Dict[str, object]] = None,
    config: Optional[LintConfig] = None,
) -> float:
    """Detect restrained/flat AI prose strictly via generalized structural defects (v8.1.0, zero sample overfitting):
    - Requires flat baseline (zh>=100, sents>=4, continuous fp_per_100<=0.8, dlg_ratio<=0.08, excl_q<2, emotion_count==0, cv<=0.30).
    - Counts ONLY genuine structural defects: sentence-opening repetition, sentence_structure rule hits (6 classes),
      or absence of concrete physical objects/sensory anchors.
    - Single structural defect strictly capped at FLAT_SKETCH_MAX_SCORE (15.0), unable to cross >30 alone.
    - 2+ simultaneous genuine structural defects stack up to FLAT_SKETCH_STACKED_MAX_SCORE (30.0).
    - Zero scene-specific regexes and zero non-fiction whitelists; zero-cliche flat AI prose without structural
      defects is honestly left unflagged rather than overfit."""
    zh_chars = len(_ZH_CHAR_RE.findall(text))
    sent_count = int(st["sentence_count"])
    if zh_chars < 100 or sent_count < 4:
        return 0.0
    fp_per_100 = (len(_FIRST_P_RE.findall(text)) / max(1, zh_chars)) * 100.0
    excl_q = text.count("！") + text.count("!") + text.count("？") + text.count("?")
    quote_zh = sum(len(_ZH_CHAR_RE.findall(m.group(0))) for m in re.finditer(r"“[^”]{1,400}”|「[^」]{1,400}」|\"[^\"]{1,400}\"", text))
    dlg_ratio = quote_zh / float(max(1, zh_chars))
    if not (fp_per_100 <= 0.8 and dlg_ratio <= 0.08 and excl_q < 2 and emotion_count == 0 and cv <= 0.30):
        return 0.0

    sensory_per_100 = (len(SENSORY_DETAIL_RE.findall(text)) / max(1, zh_chars)) * 100.0
    concrete_per_100 = (len(CONCRETE_OBJECT_RE.findall(text)) / max(1, zh_chars)) * 100.0
    rep = rep_info or detect_sentence_repetition(text)
    lacks_concrete = (concrete_per_100 < 0.8 and sensory_per_100 < 2.0)

    struct_defect_count = int(bool(rep.get("flagged"))) + min(2, int(struct_hits)) + int(lacks_concrete)
    if struct_defect_count == 0:
        return 0.0

    cfg = get_active_config(config)
    if struct_defect_count >= 2:
        cap = cfg.flat_sketch_stacked_max_score
        base = 22.0 + min(6.0, (struct_defect_count - 2) * 3.0)
        return round(min(cap, base + max(0.0, (0.30 - cv) * 15.0)), 1)

    cap = cfg.flat_sketch_max_score
    base = 10.0 + (3.0 if rep.get("flagged") else 0.0) + (2.0 if lacks_concrete else 0.0)
    return round(min(cap, base + max(0.0, (0.30 - cv) * 10.0)), 1)

SHOUTING_CARICATURE_RE = re.compile(
    r"(?:可笑|卑贱|走吧|都走吧|算了吧|滚吧|天啊|受够了|凭什么|太可笑了)[！!]"
)
WUXIA_SKIN_TOKENS = (
    "衣袂翻飞",
    "青衫",
    "半盏茶",
    "足尖轻点",
    "没入雨幕",
    "砸将下来",
    "呼出一口浊气",
    "长街尽头",
    "水光粼粼",
    "灯火次第",
    "豆大的雨点",
    "独立街角",
)


def _compute_style_caricature(text: str, st: Dict[str, object]) -> float:
    """Detect low-quality surface caricature mimicry (e.g., shouting-exclamation pseudo-Dostoevsky
    or costume-cliche pseudo-Jin Yong lacking relational/structural stakes)."""
    zh_chars = len(_ZH_CHAR_RE.findall(text))
    if zh_chars < 60:
        return 0.0

    excl_count = text.count("！") + text.count("!")
    excl_per_100 = (excl_count / max(1, zh_chars)) * 100.0
    shouting_hits = len(SHOUTING_CARICATURE_RE.findall(text))
    if excl_count >= 4 and excl_per_100 >= 2.0 and shouting_hits >= 1:
        return round(min(40.0, 32.0 + max(0.0, (excl_count - 4) * 2.0)), 1)

    wuxia_skin_hits = sum(1 for tok in WUXIA_SKIN_TOKENS if tok in text)
    dialogue_ratio = float(st.get("dialogue_ratio", 0.0))
    if wuxia_skin_hits >= 3 and dialogue_ratio == 0.0:
        return round(min(40.0, 32.0 + max(0.0, (wuxia_skin_hits - 3) * 2.0)), 1)

    return 0.0


APHORISM_PATTERNS = re.compile(
    r"(?:世人总|所谓.{1,8}(?:不过是|就是|从来不是)|真正的.{1,8}(?:在于|从来不是)|"
    r"从来不是.{2,14}而是|比.{2,10}更.{1,6}的(?:悲剧|美德|修辞|借口|虚伪|证明)|"
    r"总把.{2,12}(?:误认作|当作)|聪明人从不|最廉价的|不过是.{2,12}的(?:借口|演出|休战|修辞|账单))"
)
SIGNATURE_MARKER_RE = re.compile(
    r"(?:天鹅绒|琥珀色|香槟|悖论|勋爵|体面|慷慨|失礼|鹅毛笔|煤灰|算盘|衣袂|青衫|油灯|荒原|迷宫|异文|回执|条款|变量)"
)
IDLE_DETAIL_RE = re.compile(
    r"(?:茶杯|红茶|瓷碟|银匙|炭火|木炭|松木|烟灰|窗外|路灯|马路|雨|衣领|袖口|门槛|石阶|炉火|茶盘|"
    r"水珠|碗|筷|粥|汤|面包|栗子|手帕|皮靴|楼梯|壁炉|玻璃窗|桌布|风衣|纸箱|暖气|鞋底|拖鞋|扫帚)"
)
SCENE_SHIFT_RE = re.compile(
    r"(?:次日|翌日|次年|子夜|三更|三天后|两日后|三周后|一个月后|三年后|又过了|很多年以后|许多年以后|几年后|"
    r"傍晚|午夜|清晨|天亮|黄昏|转过|走出|来到|推开|回到|登上|踏入|坐进|码头|茶铺|茶棚|书房|阁楼|酒馆|"
    r"破庙|龙王庙|街角|会议室|渡口|警署|预审室|账房|营地|驿站|画舫|石桥|客厅)"
)
HOOK_END_RE = re.compile(
    r"(?:[？?]|没有回头|尚未|才刚刚|明天|再也没有|永远|冷光|沉默|未曾|信|钥匙|当票|停下|敲响|亮起|响起|走去|消失|推开|卷起|动身|走一遭|官道|风雪|雨云|调令)"
)


def compute_relaxation_metrics(
    text: str, st: Optional[Dict[str, object]] = None, config: Optional[LintConfig] = None
) -> Dict[str, object]:
    """Measure prose relaxedness: aphorism density, signature-token frequency, and idle-detail breathing room."""
    cfg = get_active_config(config)
    if st is None:
        st = compute_stats(text, config=cfg)
    total_chars = max(1, int(st["total_chars"]))
    sents = [s for s in _SENT_SPLIT_RE.split(text) if s.strip()]
    sent_count = max(1, len(sents))

    aphorism_hits = len(APHORISM_PATTERNS.findall(text))
    aphorism_per_1k = round((aphorism_hits / total_chars) * 1000.0, 2)

    sig_hits = len(SIGNATURE_MARKER_RE.findall(text))
    sig_per_1k = round((sig_hits / total_chars) * 1000.0, 2)

    idle_sents = sum(1 for s in sents if IDLE_DETAIL_RE.search(s))
    idle_ratio = round(idle_sents / sent_count, 3)

    aphorism_cap = cfg.aphorism_cap_per_1k
    aphorism_cap_exceeded = total_chars >= 80 and aphorism_hits >= 3 and aphorism_per_1k > aphorism_cap

    overtrying = 0.0
    if total_chars >= 80 and aphorism_hits >= 3 and aphorism_per_1k >= 12.0 and idle_ratio < 0.25:
        overtrying = round(min(40.0, 32.0 + (aphorism_hits - 3) * 3.0), 1)
    elif 50 <= total_chars < 180 and aphorism_hits >= 2 and aphorism_per_1k >= 12.0 and idle_ratio < 0.20:
        overtrying = 26.0
    elif aphorism_cap_exceeded:
        # v8.1.0 hard aphorism density cap guard (>10/1k with >=3 hits), even when idle words exist
        overtrying = round(min(28.0, 18.0 + (aphorism_hits - 3) * 3.0), 1)

    idle_floor = 0.10 if total_chars >= 800 else 0.25

    return {
        "aphorism_hits": aphorism_hits,
        "aphorism_per_1k": aphorism_per_1k,
        "aphorism_cap_per_1k": aphorism_cap,
        "aphorism_cap_exceeded": aphorism_cap_exceeded,
        "signature_hits": sig_hits,
        "signature_per_1k": sig_per_1k,
        "idle_detail_ratio": idle_ratio,
        "idle_floor": idle_floor,
        "overtrying_penalty": overtrying,
        "relaxed_pass": overtrying == 0.0 and (not aphorism_cap_exceeded) and aphorism_per_1k <= aphorism_cap and idle_ratio >= idle_floor,
    }


def compute_longform_metrics(text: str, config: Optional[LintConfig] = None) -> Dict[str, object]:
    """Evaluate chapter-level longform pacing: scene shift density, dialogue/narration wave, and ending hook."""
    cfg = get_active_config(config)
    st = compute_stats(text, config=cfg)
    total_chars = max(1, int(st["total_chars"]))
    paras = [p.strip() for p in text.splitlines() if p.strip()]
    para_count = max(1, len(paras))

    # Count distinct scene-transition paragraphs
    scene_shifts = sum(1 for p in paras if SCENE_SHIFT_RE.search(p[:45]))
    scene_shift_per_1k = round((scene_shifts / total_chars) * 1000.0, 2)

    # Split into 4 quartiles and measure dialogue ratio fluctuation (std dev)
    q_size = max(1, len(text) // 4)
    q_ratios = []
    for i in range(4):
        chunk = text[i * q_size : (i + 1) * q_size if i < 3 else len(text)]
        q_ratios.append(float(compute_stats(chunk, config=cfg)["dialogue_ratio"]))
    q_mean = sum(q_ratios) / 4.0
    q_std = round(math.sqrt(sum((r - q_mean) ** 2 for r in q_ratios) / 4.0), 2)

    # Ending hook check on final 140 chars
    tail = text.strip()[-140:]
    hook_hits = len(HOOK_END_RE.findall(tail))
    ending_hook_score = round(min(100.0, 60.0 + hook_hits * 15.0), 1)

    # Combine into heuristic longform score (0-100)
    scene_sub = min(35.0, scene_shifts * 7.0)
    wave_sub = min(35.0, 15.0 + q_std * 1.2) if q_std >= 3.0 else 10.0
    hook_sub = (ending_hook_score / 100.0) * 30.0
    longform_score = round(min(100.0, scene_sub + wave_sub + hook_sub), 1)

    return {
        "total_chars": total_chars,
        "paragraph_count": para_count,
        "scene_shifts": scene_shifts,
        "scene_shift_per_1k": scene_shift_per_1k,
        "quartile_dialogue_ratios": [round(x, 1) for x in q_ratios],
        "dialogue_wave_std": q_std,
        "ending_hook_score": ending_hook_score,
        "longform_score": longform_score,
    }



# --- v8.1.0: Chinese 4-Layer Foundational Logic Diagnostics ---
HYPOTACTIC_CONNECTIVES_RE = re.compile(
    r"(?:虽然|但是|因为|所以|然而|而且|并且|此外|与此同时|不仅如此|换句话说|尽管|因此|于是|可是|从而|进而)"
)
FORMAL_ABSTRACT_RE = re.compile(
    r"(?:进行|展开|呈现出|伴随着|予以|实施|体现出|展现出|折射出|散发着|弥漫着|彰显|凸显|蕴含着|流露出|充斥着)"
)
COLLOQUIAL_MARKERS_RE = re.compile(
    r"(?:啥|咱|嘛|呢|吧|瞅|晃|攥|拧|瞪|咧|哼|哎|呀|哪儿|这会儿|那会儿|老头|小伙|丫头)"
)
THEME_EXPLAIN_RE = re.compile(
    r"(?:终于明白|或许这就是|这让他意识到|这让她意识到|这意味着|人生就是|世事无常|其实每个人|归根结底|本质上|说到底|生活就是|时间会证明|这就是命运|让人不禁感叹|令人深思)"
)
NONLINEAR_TIME_RE = re.compile(
    r"(?:[一二三四五六七八九十百两\d]+年前|多年前|几年前|那年|当年|从前|彼时|回想起|往事|记忆里|倒退|半年前|去年|前年|小时候|那时候|昔日)"
)
# v8.1.0: Uses embedded zero-dependency 2,500 common chars & 3,500 stroke counts (ai_fixed/zh_char_tables.py)


def compute_chinese_four_layers(
    text: str, st: Optional[Dict[str, object]] = None, config: Optional[LintConfig] = None
) -> Dict[str, object]:
    """Compute v8.1.0 Chinese 4-layer foundational writing diagnostics (zero external deps)."""
    cfg = get_active_config(config)
    if st is None:
        st = compute_stats(text, config=cfg)
    total_chars = int(st.get("total_chars", 0))
    han_chars = [ch for ch in text if "\u4e00" <= ch <= "\u9fff"]
    han_count = len(han_chars)
    min_long = cfg.four_layer_min_long_chars
    is_short = total_chars < min_long
    short_note = f"样本太短(<{min_long}字)，仅作参考不判分" if is_short else f"篇幅达标(>={min_long}字)，启用判分"

    if total_chars == 0 or han_count == 0:
        empty_note = f"样本太短(<{min_long}字)，仅作参考不判分"
        return {
            "syntax": {"connective_density_per_1k": 0.0, "subject_repeat_ratio": 0.0, "sample_too_short": True, "note": empty_note},
            "prosody_register": {"register_mix_density_per_1k": 0.0, "register_mix_flag": False},
            "lexical_stats": {"common_char_ratio": 0.0, "avg_strokes": 0.0, "stroke_coverage_ratio": 0.0},
            "narrative_structure": {"theme_explain_density_per_1k": 0.0, "temporal_linearity": 1.0, "sample_too_short": True, "note": empty_note},
            "flags": {"syntax_over_hypotaxis": False, "register_mix": False, "low_common_char": False, "high_stroke_density": False, "theme_over_explain": False},
        }

    # Layer 1: Syntax (parataxis vs hypotaxis; >=800 chars required for hard flag)
    conn_hits = len(HYPOTACTIC_CONNECTIVES_RE.findall(text))
    connective_density = round((conn_hits / total_chars) * 1000.0, 2)

    clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(text) if c.strip()]
    pronoun_starts = [bool(re.match(r"^(?:他|她|它|我|他们|她们|我们)", c)) for c in clauses]
    repeat_pairs = sum(
        1 for i in range(1, len(pronoun_starts)) if pronoun_starts[i] and pronoun_starts[i - 1]
    )
    subject_repeat_ratio = round(
        repeat_pairs / max(1, len(clauses) - 1), 3
    ) if len(clauses) >= 2 else 0.0

    # Layer 2: Prosody & Register (3-tier register mismatch)
    formal_hits = len(FORMAL_ABSTRACT_RE.findall(text))
    colloq_hits = len(COLLOQUIAL_MARKERS_RE.findall(text))
    register_mix_density = round((formal_hits / total_chars) * 1000.0, 2)
    register_mix_flag = bool(formal_hits >= 1 and colloq_hits >= 1)

    # Layer 3: Lexical statistics (2,500 common chars + 3,500 verified stroke table)
    common_hits = sum(1 for ch in han_chars if ch in COMMON_2500_CHARS)
    common_char_ratio = round(common_hits / han_count, 3)

    stroke_vals = [STROKE_MAP[ch] for ch in han_chars if ch in STROKE_MAP]
    stroke_coverage = round(len(stroke_vals) / han_count, 3)
    avg_strokes = round(sum(stroke_vals) / len(stroke_vals), 2) if stroke_vals else 0.0

    # Layer 4: Narrative structure (theme over-explanation works at any length; temporal linearity requires >=800 chars)
    theme_hits = len(THEME_EXPLAIN_RE.findall(text))
    theme_explain_density = round((theme_hits / total_chars) * 1000.0, 2)
    nonlinear_hits = len(NONLINEAR_TIME_RE.findall(text))
    temporal_linearity = round(max(0.0, 1.0 - min(1.0, nonlinear_hits * 0.25)), 3)

    flags = {
        "syntax_over_hypotaxis": bool((not is_short) and (connective_density >= 12.0 or subject_repeat_ratio >= 0.35)),
        "register_mix": bool(register_mix_density >= 4.0 or register_mix_flag),
        "low_common_char": bool(han_count >= 40 and common_char_ratio < 0.72),
        "high_stroke_density": bool(han_count >= 40 and avg_strokes >= 9.5),
        "theme_over_explain": bool(theme_explain_density >= 2.0),
    }

    return {
        "syntax": {
            "connective_density_per_1k": connective_density,
            "subject_repeat_ratio": subject_repeat_ratio,
            "sample_too_short": is_short,
            "note": short_note,
        },
        "prosody_register": {
            "register_mix_density_per_1k": register_mix_density,
            "register_mix_flag": register_mix_flag,
        },
        "lexical_stats": {
            "common_char_ratio": common_char_ratio,
            "avg_strokes": avg_strokes,
            "stroke_coverage_ratio": stroke_coverage,
        },
        "narrative_structure": {
            "theme_explain_density_per_1k": theme_explain_density,
            "temporal_linearity": temporal_linearity,
            "sample_too_short": is_short,
            "note": short_note,
        },
        "flags": flags,
    }


def compute_score(text: str, config: Optional[LintConfig] = None) -> Dict[str, object]:
    """Compute language AI-slop score (0-100, lower is cleaner) plus 4-dimension heuristic scores."""
    cfg = get_active_config(config)
    hits = scan_text(text, config=cfg)
    st = compute_stats(text, config=cfg)
    total_chars = int(st["total_chars"])
    sw, fw = cfg.score_weights, cfg.four_dim_weights
    counts = {k: 0 for k in cfg.category_labels}
    for h in hits:
        counts[str(h["category"])] += 1

    if total_chars == 0 or len(_ZH_CHAR_RE.findall(text)) == 0:
        dims = _compute_four_dimensions(text, st, 0.0, {k: 0.0 for k in sw}, counts)
        return {
            "total": 0.0, "overall_craft": 0.0, "verdict": "无有效中文文本",
            "total_chars": total_chars, "total_hits": 0, "category_counts": counts,
            "components": {**{k: 0.0 for k in sw}, "sentence_structure": 0.0, "flat_sketch_ai": 0.0, "style_caricature": 0.0, "overtrying_penalty": 0.0, "short_slop_density": 0.0},
            "weights": dict(sw), "four_dim_weights": dict(fw), "dimensions": dims, "cv": 0.0, "stats": st,
            "narrative_dynamics": {"narrative_tension": 0.0, "perspective_progression": 0.0, "causal_chain": 0.0},
            "chinese_four_layers": compute_chinese_four_layers("", st, config=cfg),
            "schema_version": _score_meter().SCHEMA_VERSION,
            "meter": _score_meter().evaluate_meter(0, [], 0.0, min_score_chars=cfg.min_score_chars, short_min_hits=cfg.short_min_hits, attention_density_per_1k=cfg.attention_density_per_1k, rework_density_per_1k=cfg.rework_density_per_1k, rework_score_threshold=cfg.rework_threshold),
            "hits": [], "heuristic_note": HEURISTIC_NOTE,
        }

    per_1k = {k: (counts[k] / total_chars) * 1000.0 for k in counts}
    cliche_score = min(sw["cliche"], per_1k["cliche"] * 2.5)
    emotion_score = min(sw["emotion_label"], per_1k["emotion_label"] * 1.4)
    metaphor_score = min(sw["metaphor_abuse"], per_1k["metaphor_abuse"] * 2.0)
    sublimation_score = min(sw["ending_sublimation"], per_1k["ending_sublimation"] * 2.5)
    parallel_score = min(sw["parallelism_pileup"], per_1k["parallelism_pileup"] * 2.5)

    mean_len, variance, sentence_count = float(st["mean_len"]), float(st["variance"]), int(st["sentence_count"])
    cv = (math.sqrt(variance) / mean_len) if (sentence_count >= 3 and mean_len > 0) else 0.45
    rhythm_score = ((0.45 - cv) / 0.45) * sw["rhythm_uniformity"] if (sentence_count >= 3 and cv < 0.45) else 0.0

    narrative_dynamics = compute_narrative_dynamics(text, st)
    rep_info = detect_sentence_repetition(text)
    struct_hits = counts.get("sentence_structure", 0)
    struct_per_1k = (struct_hits / total_chars) * 1000.0
    sentence_structure_score = round(min(25.0, struct_per_1k * 2.8 + (8.0 if rep_info["flagged"] else 0.0)), 1)
    flat_sketch_score = _compute_flat_sketch_ai(
        text, st, cv, counts["emotion_label"], narrative_dynamics, struct_hits=struct_hits, rep_info=rep_info, config=cfg
    )
    caricature_score = _compute_style_caricature(text, st)
    relax = compute_relaxation_metrics(text, st, config=cfg)
    overtrying_score = float(relax["overtrying_penalty"])
    hard_slop_hits = counts["cliche"] + counts["metaphor_abuse"] + counts["ending_sublimation"]
    hard_slop_per_1k = (hard_slop_hits / total_chars) * 1000.0 if total_chars > 0 else 0.0
    short_slop_boost = (
        round(min(35.0, (hard_slop_per_1k - 6.0) * 1.8), 1)
        if (total_chars <= cfg.short_slop_max_chars and hard_slop_hits >= 1 and hard_slop_per_1k >= cfg.short_slop_min_density)
        else 0.0
    )
    components = {
        "cliche": round(cliche_score, 1), "emotion_label": round(emotion_score, 1),
        "metaphor_abuse": round(metaphor_score, 1), "ending_sublimation": round(sublimation_score, 1),
        "parallelism_pileup": round(parallel_score, 1), "rhythm_uniformity": round(rhythm_score, 1),
        "sentence_structure": sentence_structure_score, "flat_sketch_ai": flat_sketch_score,
        "style_caricature": caricature_score, "overtrying_penalty": overtrying_score,
        "short_slop_density": short_slop_boost,
    }
    total = round(min(100.0, cliche_score + emotion_score + metaphor_score + sublimation_score + parallel_score + rhythm_score + sentence_structure_score + flat_sketch_score + caricature_score + overtrying_score + short_slop_boost), 1)
    meter = _score_meter().evaluate_meter(total_chars, hits, total, min_score_chars=cfg.min_score_chars, short_min_hits=cfg.short_min_hits, attention_density_per_1k=cfg.attention_density_per_1k, rework_density_per_1k=cfg.rework_density_per_1k, rework_score_threshold=cfg.rework_threshold)
    verdict = str(meter["state_label"])
    dims = _compute_four_dimensions(text, st, total, components, counts)
    overall_craft = round(
        (
            fw["language_clean"] * (100.0 - total)
            + fw["character"] * float(dims["character"]["score"])
            + fw["plot"] * float(dims["plot"]["score"])
            + fw["narrative"] * float(dims["narrative"]["score"])
        ) / 100.0,
        1,
    )
    return {
        "schema_version": _score_meter().SCHEMA_VERSION, "total": total, "overall_craft": overall_craft,
        "verdict": verdict, "meter": meter, "hits": hits, "total_chars": total_chars,
        "total_hits": len(hits), "category_counts": counts, "components": components,
        "weights": dict(sw), "four_dim_weights": dict(fw), "dimensions": dims, "cv": round(cv, 3),
        "stats": st, "narrative_dynamics": narrative_dynamics,
        "chinese_four_layers": compute_chinese_four_layers(text, st, config=cfg),
        "heuristic_note": HEURISTIC_NOTE,
    }


def _emit_json(payload: Dict[str, object]) -> int:
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def resolve_style_guidance(style_arg: Optional[str], config: Optional[LintConfig] = None) -> Optional[Dict[str, object]]:
    """Resolve optional --style (<author|subtraction|structural>) into track guidance."""
    if not style_arg:
        return None
    cfg = get_active_config(config)
    key = style_arg.strip()
    if key in cfg.style_tracks:
        track = key
        source = key
    elif key in cfg.author_prompt_tier:
        track = str(cfg.author_prompt_tier[key].get("style_track", "structural"))
        source = key
    else:
        valid = ", ".join(sorted(cfg.style_tracks.keys()))
        raise ValueError(f"未识别的 --style 值: `{key}`（支持 {valid} 或 {len(cfg.author_profiles)} 位内置作家名）")
    meta = cfg.style_tracks.get(track, {})
    return {
        "requested": source,
        "track": track,
        "label": str(meta.get("label", track)),
        "focus": str(meta.get("focus", "")),
        "checklist": list(meta.get("checklist", [])),
    }


def scan_lifestyle_brand_advisory(text: str, config: Optional[LintConfig] = None) -> Dict[str, object]:
    """Advisory-only lifestyle brand density detector (never triggers --strict)."""
    active = get_active_config(config)
    cfg = active.advisory_rules.get("lifestyle_brands") if hasattr(active.advisory_rules, "get") else None
    if not isinstance(cfg, Mapping) or not cfg.get("enabled", False):
        return {"triggered": False, "total_hits": 0, "unique_count": 0, "max_unique_in_window": 0, "repeated_brands": {}, "brands": []}
    win_size = int(cfg.get("scene_window_chars", 600))
    win_thresh = int(cfg.get("scene_unique_threshold", 2))
    rep_thresh = int(cfg.get("chapter_repeat_threshold", 3))
    occurrences: List[Tuple[int, str]] = []
    counts: Dict[str, int] = {}
    for label, pat in cfg.get("patterns", []):
        for m in pat.finditer(text):
            occurrences.append((m.start(), label))
            counts[label] = counts.get(label, 0) + 1
    occurrences.sort(key=lambda x: x[0])
    max_win = 0
    max_win_brands: List[str] = []
    left = 0
    win_counts: Dict[str, int] = {}
    for right, (pos, lbl) in enumerate(occurrences):
        win_counts[lbl] = win_counts.get(lbl, 0) + 1
        while pos - occurrences[left][0] > win_size:
            old_lbl = occurrences[left][1]
            win_counts[old_lbl] -= 1
            if win_counts[old_lbl] == 0:
                del win_counts[old_lbl]
            left += 1
        if len(win_counts) > max_win:
            max_win = len(win_counts)
            max_win_brands = sorted(win_counts.keys())
    repeated = {k: v for k, v in counts.items() if v >= rep_thresh}
    triggered = (max_win >= win_thresh) or bool(repeated)
    return {
        "triggered": triggered,
        "advisory_only": True,
        "total_hits": len(occurrences),
        "unique_count": len(counts),
        "max_unique_in_window": max_win,
        "window_chars": win_size,
        "window_brands": max_win_brands,
        "repeated_brands": repeated,
        "brands": sorted(counts.keys()),
        "message": (
            f"单 {win_size} 字窗内出现 {max_win} 个生活方式品牌（{', '.join(max_win_brands)}）"
            + (f"；跨场高频复读: {repeated}" if repeated else "")
            + "。建议保留 <=1 个功能道具，其余改材质白描（仅提醒，不触发 --strict）。"
            if triggered else ""
        ),
    }


def cmd_scan(args: argparse.Namespace) -> int:
    cfg = getattr(args, "_runtime_config", None) or get_active_config()
    try:
        style_guidance = resolve_style_guidance(getattr(args, "style", None), config=cfg)
    except ValueError as exc:
        print(f"参数错误：{exc}", file=sys.stderr)
        return 2
    items = _resolve_input_items(args)
    strict = bool(getattr(args, "strict", False))
    results, total_hits, any_hit = [], 0, False
    for text, source_label in items:
        hits = scan_text(text, config=cfg)
        advisory = {"brand_density": scan_lifestyle_brand_advisory(text, config=cfg)}
        total_hits += len(hits)
        any_hit = any_hit or bool(hits)
        if args.json:
            by_cat = {k: 0 for k in cfg.category_labels}
            for h in hits:
                by_cat[str(h["category"])] += 1
            ds, ov = _score_meter().summarize_hit_sentences(hits)
            results.append({"schema_version": _score_meter().SCHEMA_VERSION, "file": source_label, "hit_count": len(hits), "distinct_sentences": ds, "rule_overlap": ov, "category_counts": by_cat, "hits": hits, "advisory": advisory})
            continue
        print(f"=== SEPIA LINT // SCAN ({source_label}) ===")
        print(f"命中总数: {len(hits)}")
        if not hits:
            print("未检出规则库内 AI 废话特征。")
        else:
            for idx, h in enumerate(hits, 1):
                print(
                    f"[{idx}] 类别: {h['category_cn']}({h['category']}) | 规则: {h['label']} "
                    f"| 命中: 「{h['matched']}」 | 位置: 第{h['line']}行第{h['col']}列 (偏移 {h['start']})"
                )
                print(f"    所在句: {h['sentence']}")
                print(f"    建议改法: {h['suggestion']}")
        if advisory["brand_density"]["triggered"]:
            print(f"[提示·不拦截] 消费品牌密度: {advisory['brand_density']['message']}")
    if args.json:
        failed_scan = [r["file"] for r in results if r["hit_count"] > 0]
        payload = {"schema_version": _score_meter().SCHEMA_VERSION, "file_count": len(results), "total_hits": total_hits, "failed_files": failed_scan, "files": results}
        if style_guidance is not None:
            payload["style_guidance"] = style_guidance
        _emit_json(payload)
    else:
        if style_guidance is not None:
            print(f"=== 文风轨道引导 ({style_guidance['requested']} -> {style_guidance['label']}) ===")
            print(f"  重点: {style_guidance['focus']}")
        if len(items) > 1:
            print(f"=== 批量扫描汇总: 共 {len(items)} 个文件，命中总数 {total_hits} ===")
    return 1 if (strict and any_hit) else 0


def cmd_stats(args: argparse.Namespace) -> int:
    cfg = getattr(args, "_runtime_config", None) or get_active_config()
    text, source_label = _resolve_input_text(args)
    st = compute_stats(text, config=cfg)
    if args.json:
        return _emit_json({"file": source_label, **st})

    print(f"=== SEPIA LINT // STATS ({source_label}) ===")
    print(f"总字数: {st['total_chars']}")
    print(f"句数: {st['sentence_count']}")
    print(f"句长分布: 均值: {st['mean_len']:.2f} 字 | 方差: {st['variance']:.2f} | 最长句: {st['max_len']} 字")
    print(f"对话占比: {st['dialogue_ratio']:.1f}% ({st['dialogue_chars']} 字)")
    words_str = "、".join(st["emotion_words"]) if st["emotion_words"] else "无"
    print(f"抽象情绪词密度: {st['emotion_density_per_1k']:.2f} 次/千字 (命中 {st['emotion_count']} 次: {words_str})")
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    cfg = getattr(args, "_runtime_config", None) or get_active_config()
    items = _resolve_input_items(args)
    strict = bool(getattr(args, "strict", False))
    max_hits = int(getattr(args, "max_hits", 10))
    sm = _score_meter()
    results, failed_files = [], []
    for text, source_label in items:
        sc = compute_score(text, config=cfg)
        m = sc["meter"]
        if m["state"] == sm.STATE_REVIEW:
            failed_files.append(source_label)
        if args.json:
            results.append({"schema_version": sm.SCHEMA_VERSION, "file": source_label, **sc})
            continue
        for line in sm.render_score_report(source_label, sc, sc.get("hits", []), max_hits=max_hits, heuristic_note=HEURISTIC_NOTE):
            print(line)
    if args.json:
        _emit_json({
            "schema_version": sm.SCHEMA_VERSION,
            "file_count": len(results),
            "review_recommended_count": len(failed_files),
            "failed_files": failed_files,
            "files": results,
        })
    elif len(items) > 1:
        print(f"=== 批量评估汇总: 共 {len(items)} 个文件，建议人工复核 {len(failed_files)} 个 ===")
    return 1 if (strict and len(failed_files) > 0) else 0

def cmd_compare(args: argparse.Namespace) -> int:
    cfg = getattr(args, "_runtime_config", None) or get_active_config()
    before_text = read_text(args.before)
    after_text = read_text(args.after)
    b = compute_score(before_text, config=cfg)
    a = compute_score(after_text, config=cfg)
    bs, as_ = b["stats"], a["stats"]
    bd, ad = b["dimensions"], a["dimensions"]

    delta = {
        "total_hits": a["total_hits"] - b["total_hits"],
        "cliche_hits": a["category_counts"]["cliche"] - b["category_counts"]["cliche"],
        "mean_len": round(as_["mean_len"] - bs["mean_len"], 2),
        "variance": round(as_["variance"] - bs["variance"], 2),
        "emotion_density_per_1k": round(as_["emotion_density_per_1k"] - bs["emotion_density_per_1k"], 2),
        "score": round(a["total"] - b["total"], 1),
        "character": round(ad["character"]["score"] - bd["character"]["score"], 1),
        "plot": round(ad["plot"]["score"] - bd["plot"]["score"], 1),
        "narrative": round(ad["narrative"]["score"] - bd["narrative"]["score"], 1),
    }

    if args.json:
        return _emit_json({"before_file": args.before, "after_file": args.after, "before": b, "after": a, "delta": delta})

    rows = [
        ("套话命中 (次)", f"{b['category_counts']['cliche']}", f"{a['category_counts']['cliche']}", f"{delta['cliche_hits']:+d}"),
        ("平均句长 (字)", f"{bs['mean_len']:.2f}", f"{as_['mean_len']:.2f}", f"{delta['mean_len']:+.2f}"),
        ("情绪词密度 (/千字)", f"{bs['emotion_density_per_1k']:.2f}", f"{as_['emotion_density_per_1k']:.2f}", f"{delta['emotion_density_per_1k']:+.2f}"),
        ("AI 味综合分 (语言)", f"{b['total']:.1f}", f"{a['total']:.1f}", f"{delta['score']:+.1f}"),
        ("人物维 (/100)", f"{bd['character']['score']:.1f}", f"{ad['character']['score']:.1f}", f"{delta['character']:+.1f}"),
        ("情节维 (/100)", f"{bd['plot']['score']:.1f}", f"{ad['plot']['score']:.1f}", f"{delta['plot']:+.1f}"),
        ("叙事维 (/100)", f"{bd['narrative']['score']:.1f}", f"{ad['narrative']['score']:.1f}", f"{delta['narrative']:+.1f}"),
    ]

    print("=== SEPIA LINT // AI 套话定位对比 ===")
    print(f"改前: {args.before}  ->  改后: {args.after}")
    print("| 指标 | 改前 | 改后 | 变化 |")
    print("| --- | ---: | ---: | ---: |")
    for name, bv, av, dv in rows:
        print(f"| {name} | {bv} | {av} | {dv} |")
    return 0


# --- v8.2.4: Style routing, near-kin distinction, outline & polish moved to ai_fixed/style_tools.py ---
def _style_tools():
    if __package__:
        from . import style_tools
    else:
        import style_tools
    return style_tools


def _score_meter():
    if __package__:
        from . import score_meter
    else:
        import score_meter
    return score_meter



def _evaluator():
    if __package__:
        from . import evaluator as ev
        return ev
    import evaluator as ev
    return ev


def cmd_evaluate(args: argparse.Namespace) -> int:
    return _evaluator().cmd_evaluate(args)

def route_text(text: str, config: Optional[LintConfig] = None) -> Dict[str, object]:
    return _style_tools().route_text(text, config=config)


def cmd_route(args: argparse.Namespace) -> int:
    return _style_tools().cmd_route(args)


def cmd_outline(args: argparse.Namespace) -> int:
    return _style_tools().cmd_outline(args)


def build_polish_plan(text: str, source_label: str = "<inline-text>", style: Optional[str] = None, config: Optional[LintConfig] = None) -> Dict[str, object]:
    return _style_tools().build_polish_plan(text, source_label=source_label, style=style, config=config)


def cmd_polish(args: argparse.Namespace) -> int:
    return _style_tools().cmd_polish(args)


def compare_near_kin_style(text: str, pair: str = "camus_vs_chekhov", config: Optional[LintConfig] = None) -> Dict[str, object]:
    return _style_tools().compare_near_kin_style(text, pair=pair, config=config)


def cmd_style_check(args: argparse.Namespace) -> int:
    return _style_tools().cmd_style_check(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sepia-lint",
        description=f"中文小说套话定位器（零依赖规则扫描 + 作家技法包辅助，默认只提醒不拦截，{APP_VERSION}）.",
        epilog="退出码约定：0 = 正常完成（默认提醒模式即使有命中也返回 0）；1 = 显式加 --strict 且有命中或超阈值（CI 阻断）；2 = 参数错误、文件不存在或配置校验失败。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {APP_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, fn, help_txt in (
        ("scan", cmd_scan, "Scan manuscript for cliche & structural patterns (remind-only by default; use --strict to exit 1 on hits)."),
        ("stats", cmd_stats, "Compute prose rhythm & emotion statistics."),
        ("score", cmd_score, "Compute reference score (remind-only by default; use --strict to exit 1 above threshold)."),
    ):
        p = sub.add_parser(name, help=help_txt)
        grp_in = p.add_mutually_exclusive_group(required=True)
        if name in ("scan", "score"):
            grp_in.add_argument("--file", action="extend", nargs="+", help="Path(s), directory, or glob pattern to UTF-8/GBK text file(s) (repeatable).")
        else:
            grp_in.add_argument("--file", help="Path to UTF-8 text file.")
        grp_in.add_argument("--text", help="Inline UTF-8 text string.")
        p.add_argument("--config", help="Optional path to custom JSON config override.")
        p.add_argument("--json", action="store_true", help="Emit JSON output.")
        if name in ("scan", "score"):
            p.add_argument("--strict", action="store_true", help="Exit with code 1 on hits/review-recommended (default: remind-only exit 0).")
        if name == "scan":
            p.add_argument("--style", help="Optional style track or author name (subtraction|structural|<author>) for advisory guidance only.")
        if name == "score":
            p.add_argument("--max-hits", type=_score_meter().parse_non_neg_int, default=10, help="Max hit details to print in score output (default: 10).")
        p.set_defaults(func=fn)

    p_route = sub.add_parser("route", help="Route manuscript to top-3 authors + 1 hybrid recipe.")
    grp_r = p_route.add_mutually_exclusive_group(required=True)
    grp_r.add_argument("--file", help="Path to UTF-8 text file.")
    grp_r.add_argument("--text", help="Inline UTF-8 text string.")
    p_route.add_argument("--config", help="Optional path to custom JSON config override.")
    p_route.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_route.set_defaults(func=cmd_route)

    p_st = sub.add_parser("style-check", help="Computable 6-dim near-kin style distinction (camus_vs_chekhov / shen_vs_wang).")
    grp_st = p_st.add_mutually_exclusive_group(required=True)
    grp_st.add_argument("--file", help="Path to UTF-8 text file.")
    grp_st.add_argument("--text", help="Inline UTF-8 text string.")
    p_st.add_argument("--pair", choices=["camus_vs_chekhov", "shen_vs_wang"], default="camus_vs_chekhov")
    p_st.add_argument("--config", help="Optional path to custom JSON config override.")
    p_st.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_st.set_defaults(func=cmd_style_check)

    p_cmp = sub.add_parser("compare", help="Compare before vs after across 4 dimensions.")
    p_cmp.add_argument("--before", required=True, help="Path to original draft.")
    p_cmp.add_argument("--after", required=True, help="Path to revised draft.")
    p_cmp.add_argument("--config", help="Optional path to custom JSON config override.")
    p_cmp.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_cmp.set_defaults(func=cmd_compare)

    p_out = sub.add_parser("outline", help="Analyze novel outline across 5 dimensions and recommend complementary style combos.")
    grp = p_out.add_mutually_exclusive_group(required=True)
    grp.add_argument("--file", help="Path to UTF-8 outline text file.")
    grp.add_argument("--text", help="Inline outline text string.")
    p_out.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_out.set_defaults(func=cmd_outline)

    p_pol = sub.add_parser("polish", help="One-stop polish plan: detect -> recommend combo & prompt weight -> copyable rewrite prompt.")
    grp_p = p_pol.add_mutually_exclusive_group(required=True)
    grp_p.add_argument("--file", help="Path to UTF-8 draft file.")
    grp_p.add_argument("--text", help="Inline draft text string.")
    p_pol.add_argument("--config", help="Optional path to custom JSON config override.")
    p_pol.add_argument("--style", help="Optional style track or author name (subtraction|structural|<author>) for track-specific guidance.")
    p_pol.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_pol.set_defaults(func=cmd_polish)

    _evaluator().register_evaluate_subparser(sub, cmd_evaluate)
    return parser


def _print_config_error(exc: Exception) -> int:
    print(f"配置错误：{exc}", file=sys.stderr)
    print("请检查 config/lint_config.json 或 --config 指定文件的 JSON 语法与字段范围（退出码 2）。", file=sys.stderr)
    return 2


def main(argv: Optional[List[str]] = None) -> int:
    if __package__:
        from .chapter_discovery import configure_utf8_stdio as _cfg_utf8
    else:
        from chapter_discovery import configure_utf8_stdio as _cfg_utf8
    _cfg_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    custom_cfg = getattr(args, "config", None)
    if not custom_cfg and _INIT_CONFIG_ERROR is not None:
        return _print_config_error(_INIT_CONFIG_ERROR)
    try:
        args._runtime_config = load_runtime_config(custom_cfg)
        return args.func(args)
    except ConfigValidationError as exc:
        return _print_config_error(exc)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"文件读取错误：{exc}", file=sys.stderr)
        print("请确认目标文件路径存在且为 UTF-8/GBK 编码文本（退出码 2）。", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
