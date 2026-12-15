#!/usr/bin/env python3
"""Feature extraction and four-layer prose metrics for WRITSEAL sepia_lint."""

from __future__ import annotations

import math
import re
from typing import Dict, List, Optional

if __package__:
    from .zh_char_tables import COMMON_2500_CHARS, STROKE_MAP
    from .config_loader import LintConfig
else:
    from zh_char_tables import COMMON_2500_CHARS, STROKE_MAP  # type: ignore
    from config_loader import LintConfig  # type: ignore

STRIP_QUOTES_RE = re.compile(r"^[「」『』“”\"'\s]+|[「」『』“”\"'\s]+$")
_ZH_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_FIRST_P_RE = re.compile(r"我")
_FIRST_P_EXT_RE = re.compile(r"我|咱|俺")
_SENT_SPLIT_RE = re.compile(r"[。！？!?]+")
_CLAUSE_SPLIT_RE = re.compile(r"[，。！？；\n]+")


def _lint():
    if __package__:
        from . import sepia_lint
        return sepia_lint
    import sepia_lint  # type: ignore
    return sepia_lint


def get_active_config(config: Optional[LintConfig] = None) -> LintConfig:
    return _lint().get_active_config(config)


def compute_stats(text: str, config: Optional[LintConfig] = None) -> Dict[str, object]:
    return _lint().compute_stats(text, config=config)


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


