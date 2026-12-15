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



if __package__:
    from .sepia_features import (
        APHORISM_PATTERNS,
        CAUSAL_CHAIN_RE,
        COLLOQUIAL_MARKERS_RE,
        CONCRETE_OBJECT_RE,
        FORMAL_ABSTRACT_RE,
        HOOK_END_RE,
        HYPOTACTIC_CONNECTIVES_RE,
        IDLE_DETAIL_RE,
        NONLINEAR_TIME_RE,
        ROUTINE_TIME_OPEN_RE,
        SCENE_SHIFT_RE,
        SENSORY_DETAIL_RE,
        SHOUTING_CARICATURE_RE,
        SIGNATURE_MARKER_RE,
        SUBJECTIVE_POV_RE,
        TENSION_MARKERS_RE,
        THEME_EXPLAIN_RE,
        VOICE_PUNCT_RE,
        WUXIA_SKIN_TOKENS,
        _compute_flat_sketch_ai,
        _compute_style_caricature,
        compute_chinese_four_layers,
        compute_longform_metrics,
        compute_narrative_dynamics,
        compute_relaxation_metrics,
        detect_sentence_repetition,
    )
else:
    from sepia_features import (  # type: ignore
        APHORISM_PATTERNS,
        CAUSAL_CHAIN_RE,
        COLLOQUIAL_MARKERS_RE,
        CONCRETE_OBJECT_RE,
        FORMAL_ABSTRACT_RE,
        HOOK_END_RE,
        HYPOTACTIC_CONNECTIVES_RE,
        IDLE_DETAIL_RE,
        NONLINEAR_TIME_RE,
        ROUTINE_TIME_OPEN_RE,
        SCENE_SHIFT_RE,
        SENSORY_DETAIL_RE,
        SHOUTING_CARICATURE_RE,
        SIGNATURE_MARKER_RE,
        SUBJECTIVE_POV_RE,
        TENSION_MARKERS_RE,
        THEME_EXPLAIN_RE,
        VOICE_PUNCT_RE,
        WUXIA_SKIN_TOKENS,
        _compute_flat_sketch_ai,
        _compute_style_caricature,
        compute_chinese_four_layers,
        compute_longform_metrics,
        compute_narrative_dynamics,
        compute_relaxation_metrics,
        detect_sentence_repetition,
    )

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



if __package__:
    from .sepia_cli import (
        _evaluator,
        _print_config_error,
        _score_meter,
        _style_tools,
        build_parser,
        build_polish_plan,
        cmd_compare,
        cmd_evaluate,
        cmd_outline,
        cmd_polish,
        cmd_route,
        cmd_scan,
        cmd_score,
        cmd_stats,
        cmd_style_check,
        compare_near_kin_style,
        main,
        route_text,
    )
else:
    from sepia_cli import (  # type: ignore
        _evaluator,
        _print_config_error,
        _score_meter,
        _style_tools,
        build_parser,
        build_polish_plan,
        cmd_compare,
        cmd_evaluate,
        cmd_outline,
        cmd_polish,
        cmd_route,
        cmd_scan,
        cmd_score,
        cmd_stats,
        cmd_style_check,
        compare_near_kin_style,
        main,
        route_text,
    )


if __name__ == "__main__":
    sys.exit(main())
