#!/usr/bin/env python3
"""6-Dimensional Author Style Profile & Windowed Flat-Sketch Advisory (v2.4.1).

Pure Python >= 3.10 standard library, offline-first, zero external dependencies.
Computes 6 transparent, domain-general style metrics:
  1. sentence_length_cv (plus sentence_length_entropy)
  2. dialogue_ratio
  3. sensory_density (per 100 CJK chars)
  4. narrator_explanation_ratio
  5. lexical_diversity (moving-window CJK type-token ratio)
  6. dialogue_js_divergence (mean pairwise Jensen-Shannon divergence across distinct speakers)

All flat-sketch & style-drift outputs are strictly non-blocking (`advisory_only=True`) and
never alter the 22-rule Core blocking gate or the 0/95 human guard baseline.
"""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import sepia_lint
    from .chapter_discovery import discover_chapters, ensure_no_symlink_in_path, read_chapter_text
    from .config_loader import get_package_version
else:
    import sepia_lint  # type: ignore
    from chapter_discovery import discover_chapters, ensure_no_symlink_in_path, read_chapter_text  # type: ignore
    from config_loader import get_package_version  # type: ignore

APP_VERSION: str = f"v{get_package_version()}"
STYLE_PROFILE_SCHEMA_VERSION: str = "1.1"

_SENT_SPLIT_RE = re.compile(r"[。！？!?]+")
_ZH_RE = re.compile(r"[\u4e00-\u9fff]")
_QUOTE_RE = re.compile(r"“([^”]{1,400})”|「([^」]{1,400})」|\"([^\"]{1,400})\"")
_SPEAKER_STOP = frozenset({"冷冷地", "慢慢地", "轻轻地", "静静地", "淡淡地", "悄悄地", "急急地", "缓缓地", "低声地", "大声地", "笑着", "冷笑着", "轻声", "低声", "大声"})
_SPEAKER_ADV = r"(?:(?:冷冷地|慢慢地|轻轻地|静静地|淡淡地|悄悄地|缓缓地|低声地|大声地|冷笑着|笑着|轻声|低声|大声|冷声|突然|忽然|只是|连忙|赶紧)?)"
_SPEECH_VERB = r"(?:说道|问道|答道|笑道|冷笑道|冷声道|低声道|回道|叹道|喊道|叫道|说|问|答|喊|叫|道)"
_SPEAKER_PRE_RE = re.compile(
    rf"(?:^|(?<=[，,。！？!?\n“”「」\s])|(?<=于是)|(?<=但是)|(?<=不过)|(?<=然后)|(?<=接着)|(?<=只见))([\u4e00-\u9fff]{{2,3}}?){_SPEAKER_ADV}{_SPEECH_VERB}[：:，,]?\s*(?:“([^”]{{2,300}})”|「([^」]{{2,300}})」)"
)
_SPEAKER_POST_RE = re.compile(
    rf"(?:“([^”]{{2,300}})”|「([^」]{{2,300}})」)[ \t]*([\u4e00-\u9fff]{{2,3}}?){_SPEAKER_ADV}{_SPEECH_VERB}(?![：:，,]?\s*[“「])"
)
_SENSORY_CUE_RE = re.compile(
    r"冷|热|烫|冰凉|潮湿|干燥|发涩|刺鼻|腥|甜|苦|酸|咸|粗糙|光滑|黏腻|沉重|"
    r"嗡|咔哒|咯吱|沙沙|滴答|啪|砰|闷响|刺耳|昏暗|刺眼|苍白|发黄|泛白|铁锈|油烟|霉味"
)

_ACTION_VERB_RE = re.compile(r"(?:冲出|冲进|冲向|扑向|扑倒|劈下|劈开|砸向|砸碎|挥刀|挥剑|挥拳|拔出|抽出|闪身|翻身|跃起|猛地|飞身|扣动|扣下|格挡|疾步|奔跑|撞开|踹翻|踹开)")
_INTERIOR_CUE_RE = re.compile(r"(?:心想|暗想|觉得|以为|思索|犹豫|怀疑|心里|心头|脑海|念头|回忆|恍惚|明白|意识到)")
_MODAL_PARTICLE_RE = re.compile(r"[啊呢吧吗嘛呀哈哦唉嗯]")
INTENTIONAL_SHIFT_RE = re.compile(r"(?:<!--\s*writseal:\s*intentional_style_shift\s*-->|\[刻意变奏\])", re.IGNORECASE)

_EXPLAIN_SENT_RE = re.compile(
    r"(?:这意味着|其实|归根结底|换句话说|本质上|说到底|不得不说|显而易见|某种意义上|更重要的是|由此可见|正因如此)"
)

_REQUIRED_PROFILE_KEYS = (
    "sentence_length_cv",
    "sentence_length_entropy",
    "dialogue_ratio",
    "sensory_density",
    "narrator_explanation_ratio",
    "lexical_diversity",
    "comma_cadence_std",
)


_SENT_CHUNK_RE = re.compile(r"[^。！？!?\n]+[。！？!?]*[”」』\"]*")


def _sentence_lengths(text: str) -> Tuple[List[str], List[int]]:
    sents: List[str] = []
    lengths: List[int] = []
    for raw in _SENT_CHUNK_RE.findall(text):
        zh_n = len(_ZH_RE.findall(raw))
        if zh_n >= 2:
            sents.append(raw.strip())
            lengths.append(zh_n)
    return sents, lengths


def _length_entropy(lengths: Sequence[int]) -> float:
    if not lengths:
        return 0.0
    bins = Counter(min(x // 10, 6) for x in lengths)
    total = float(len(lengths))
    ent = 0.0
    for cnt in bins.values():
        p = cnt / total
        ent -= p * math.log2(p)
    return round(ent, 4)


def _moving_window_ttr(zh_chars: Sequence[str], window: int = 100) -> float:
    n = len(zh_chars)
    if n == 0:
        return 0.0
    if n <= window:
        return round(len(set(zh_chars)) / n, 4)
    step = max(1, window // 2)
    ratios: List[float] = []
    for i in range(0, n - window + 1, step):
        seg = zh_chars[i : i + window]
        ratios.append(len(set(seg)) / float(window))
    return round(sum(ratios) / len(ratios), 4)


def _js_divergence_probs(p_dist: Dict[str, float], q_dist: Dict[str, float]) -> float:
    """Exact Jensen-Shannon divergence via sparse intersection: O(min(|P|, |Q|))."""
    if not p_dist or not q_dist:
        return 0.0
    small, large = (p_dist, q_dist) if len(p_dist) <= len(q_dist) else (q_dist, p_dist)
    log2 = math.log2
    delta = 0.0
    for tok, p in small.items():
        if p <= 0.0:
            continue
        q = large.get(tok)
        if q is not None and q > 0.0:
            pq = p + q
            delta += p * log2((2.0 * p) / pq) + q * log2((2.0 * q) / pq) - pq
    val = 1.0 + 0.5 * delta
    return 0.0 if val < 0.0 else (1.0 if val > 1.0 else val)


def _js_divergence(c1: Counter, c2: Counter) -> float:
    t1 = float(sum(c1.values()))
    t2 = float(sum(c2.values()))
    if t1 == 0.0 or t2 == 0.0:
        return 0.0
    p_dist = {k: v / t1 for k, v in c1.items() if v > 0}
    q_dist = {k: v / t2 for k, v in c2.items() if v > 0}
    return _js_divergence_probs(p_dist, q_dist)


_SPEAKER_BAD_PREFIX = frozenset("他她我你它谁不没别也都就只再又还很太真这那")


def _is_valid_speaker(speaker: str) -> bool:
    if not speaker or speaker in _SPEAKER_STOP or speaker.endswith("地"):
        return False
    return speaker[0] not in _SPEAKER_BAD_PREFIX


def _iter_speaker_utterances(text: str) -> List[Tuple[str, str]]:
    found: List[Tuple[str, str]] = []
    seen_quotes: set = set()
    for m in _SPEAKER_PRE_RE.finditer(text):
        spk = m.group(1)
        grp = 2 if m.group(2) is not None else 3
        utt = (m.group(grp) or "").strip()
        if _is_valid_speaker(spk) and len(_ZH_RE.findall(utt)) >= 2:
            seen_quotes.add(m.span(grp))
            found.append((spk, utt))
    for m in _SPEAKER_POST_RE.finditer(text):
        spk = m.group(3)
        grp = 1 if m.group(1) is not None else 2
        if m.span(grp) in seen_quotes:
            continue
        utt = (m.group(grp) or "").strip()
        if _is_valid_speaker(spk) and len(_ZH_RE.findall(utt)) >= 2:
            found.append((spk, utt))
    return found


def _record_speaker_utter(speaker_tokens: Dict[str, Counter], speaker: str, utter: str) -> None:
    if not _is_valid_speaker(speaker):
        return
    chars = _ZH_RE.findall(utter)
    if len(chars) < 2:
        return
    cnt = speaker_tokens.setdefault(speaker, Counter())
    cnt.update(chars)
    for i in range(len(chars) - 1):
        cnt[chars[i] + chars[i + 1]] += 1


def _dialogue_js_divergence(texts: Sequence[str], allowed_speakers: Optional[set] = None) -> Optional[float]:
    speaker_tokens: Dict[str, Counter] = {}
    for text in texts:
        for spk, utt in _iter_speaker_utterances(text):
            if allowed_speakers is not None and spk not in allowed_speakers:
                continue
            _record_speaker_utter(speaker_tokens, spk, utt)
    speaker_probs: List[Dict[str, float]] = []
    for s in sorted(speaker_tokens):
        c = speaker_tokens[s]
        tot = float(sum(c.values()))
        if tot >= 4.0:
            speaker_probs.append({k: v / tot for k, v in c.items() if v > 0})
    n_spk = len(speaker_probs)
    if n_spk < 2:
        return None
    total_div = 0.0
    pair_count = 0
    for i in range(n_spk):
        pi = speaker_probs[i]
        for j in range(i + 1, n_spk):
            total_div += _js_divergence_probs(pi, speaker_probs[j])
            pair_count += 1
    return round(total_div / pair_count, 4) if pair_count else None



def _classify_paragraph_scene(para: str) -> str:
    zh_n = len(_ZH_RE.findall(para))
    if zh_n == 0:
        return "description"
    q_zh = sum(len(_ZH_RE.findall(m.group(1) or m.group(2) or m.group(3) or "")) for m in _QUOTE_RE.finditer(para))
    if (q_zh / float(zh_n)) >= 0.40:
        return "dialogue"
    act_rate = (len(_ACTION_VERB_RE.findall(para)) / float(zh_n)) * 100.0
    int_rate = (len(_INTERIOR_CUE_RE.findall(para)) / float(zh_n)) * 100.0
    if act_rate >= 3.0 and act_rate >= int_rate:
        return "action"
    if int_rate >= 2.5:
        return "interior"
    return "description"


def extract_scene_baselines(texts: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    """Build per-scene style baselines (dialogue / action / interior / description)."""
    buckets: Dict[str, List[str]] = {}
    for text in texts:
        for raw_p in re.split(r"\n+", text):
            para = raw_p.strip()
            if len(_ZH_RE.findall(para)) < 12:
                continue
            scene = _classify_paragraph_scene(para)
            buckets.setdefault(scene, []).append(para)

    out: Dict[str, Dict[str, Any]] = {}
    for scene, paras in sorted(buckets.items()):
        joined = "\n".join(paras)
        zh_n = len(_ZH_RE.findall(joined))
        _, slens = _sentence_lengths(joined)
        mean_s = sum(slens) / float(len(slens)) if slens else 0.0
        cv_s = (
            math.sqrt(sum((x - mean_s) ** 2 for x in slens) / float(len(slens))) / mean_s
            if slens and mean_s > 0
            else 0.0
        )
        q_zh = sum(len(_ZH_RE.findall(m.group(1) or m.group(2) or m.group(3) or "")) for m in _QUOTE_RE.finditer(joined))
        sens = len(sepia_lint.CONCRETE_OBJECT_RE.findall(joined)) + len(_SENSORY_CUE_RE.findall(joined))
        out[scene] = {
            "paragraph_count": len(paras),
            "mean_sent_len": round(mean_s, 2),
            "sentence_length_cv": round(cv_s, 4),
            "dialogue_ratio": round(min(1.0, q_zh / float(zh_n)), 4) if zh_n else 0.0,
            "sensory_density": round((sens / float(zh_n)) * 100.0, 4) if zh_n else 0.0,
        }
    return out


def extract_character_dialogue_profiles(texts: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    """Extract per-character dialogue fingerprints for speakers with >= 2 utterances."""
    utterances: Dict[str, List[str]] = {}
    for text in texts:
        for spk, utt in _iter_speaker_utterances(text):
            utterances.setdefault(spk, []).append(utt)

    profiles: Dict[str, Dict[str, Any]] = {}
    for spk in sorted(utterances):
        utts = utterances[spk]
        if len(utts) < 2:
            continue
        lens = [len(_ZH_RE.findall(u)) for u in utts]
        total_u = float(len(utts))
        q_cnt = sum(1 for u in utts if ("？" in u or "?" in u))
        e_cnt = sum(1 for u in utts if ("！" in u or "!" in u))
        m_cnt = sum(1 for u in utts if _MODAL_PARTICLE_RE.search(u))
        bigrams: Counter = Counter()
        for u in utts:
            chs = _ZH_RE.findall(u)
            for i in range(len(chs) - 1):
                bigrams[chs[i] + chs[i + 1]] += 1
        profiles[spk] = {
            "utterance_count": len(utts),
            "mean_utterance_len": round(sum(lens) / total_u, 2),
            "question_ratio": round(q_cnt / total_u, 4),
            "exclaim_ratio": round(e_cnt / total_u, 4),
            "modal_particle_ratio": round(m_cnt / total_u, 4),
            "top_bigrams": [bg for bg, _ in bigrams.most_common(5)],
        }
    return profiles


def _dialogue_homogeneity_advisory(
    char_profiles: Dict[str, Dict[str, Any]],
    js_div: Optional[float],
) -> Dict[str, Any]:
    if len(char_profiles) < 2 or js_div is None:
        return {"triggered": False, "advisory_only": True, "speaker_count": len(char_profiles), "message": ""}
    lens = [float(p["mean_utterance_len"]) for p in char_profiles.values()]
    spread = round(max(lens) - min(lens), 2)
    triggered = float(js_div) < 0.25 and spread < 3.0
    msg = (
        f"人物对白同质化提示（仅作参考）：{len(char_profiles)} 位角色对白 JS 散度偏低（{js_div}）且均句长差仅 {spread} 字，建议拉开口癖/句长区分度。"
        if triggered
        else ""
    )
    return {
        "triggered": triggered,
        "advisory_only": True,
        "speaker_count": len(char_profiles),
        "mean_len_spread": spread,
        "dialogue_js_divergence": js_div,
        "message": msg,
    }


def extract_style_profile(texts: Sequence[str]) -> Dict[str, Any]:
    """Extract 6 transparent style-profile metrics across one or more Chinese prose texts."""
    non_empty = [t for t in texts if isinstance(t, str) and t.strip()]
    joined = "\n".join(non_empty)
    zh_chars = _ZH_RE.findall(joined)
    total_zh = len(zh_chars)
    sents, slens = _sentence_lengths(joined)

    if slens:
        mean_s = sum(slens) / float(len(slens))
        cv_s = math.sqrt(sum((x - mean_s) ** 2 for x in slens) / float(len(slens))) / mean_s if mean_s > 0 else 0.0
        commas = [s.count("，") + s.count(",") for s in sents]
        mean_c = sum(commas) / float(len(commas))
        c_std = math.sqrt(sum((x - mean_c) ** 2 for x in commas) / float(len(commas)))
    else:
        mean_s, cv_s, c_std = 0.0, 0.0, 0.0

    quote_zh = 0
    for m in _QUOTE_RE.finditer(joined):
        q = m.group(1) or m.group(2) or m.group(3) or ""
        quote_zh += len(_ZH_RE.findall(q))
    dialogue_ratio = round(min(1.0, quote_zh / float(total_zh)), 4) if total_zh else 0.0

    sensory_hits = len(sepia_lint.CONCRETE_OBJECT_RE.findall(joined)) + len(_SENSORY_CUE_RE.findall(joined))
    sensory_density = round((sensory_hits / float(total_zh)) * 100.0, 4) if total_zh else 0.0

    explain_sents = sum(1 for s in sents if _EXPLAIN_SENT_RE.search(s))
    narrator_explain_ratio = round(explain_sents / float(len(sents)), 4) if sents else 0.0

    return {
        "schema_version": STYLE_PROFILE_SCHEMA_VERSION,
        "version": APP_VERSION,
        "sample_count": len(non_empty),
        "total_chars": total_zh,
        "sentence_count": len(sents),
        "avg_sentence_len": round(mean_s, 4),
        "sentence_length_cv": round(cv_s, 4),
        "sentence_length_entropy": _length_entropy(slens),
        "dialogue_ratio": dialogue_ratio,
        "sensory_density": sensory_density,
        "narrator_explanation_ratio": narrator_explain_ratio,
        "lexical_diversity": _moving_window_ttr(zh_chars),
        "comma_cadence_std": round(c_std, 4),
        "scene_baselines": extract_scene_baselines(non_empty),
        "character_dialogue_profiles": (char_profs := extract_character_dialogue_profiles(non_empty)),
        "dialogue_js_divergence": (js_div := (_dialogue_js_divergence(non_empty, allowed_speakers=set(char_profs)) if len(char_profs) >= 2 else _dialogue_js_divergence(non_empty))),
        "dialogue_homogeneity_advisory": _dialogue_homogeneity_advisory(char_profs, js_div if len(char_profs) >= 2 else None),
    }


def _eval_flat_window(window_text: str, sents: Sequence[str]) -> Tuple[bool, float, float]:
    zh_n = len(_ZH_RE.findall(window_text))
    if zh_n < 100 or len(sents) < 4:
        return False, 0.0, 0.0
    q_zh = sum(len(_ZH_RE.findall(m.group(1) or m.group(2) or m.group(3) or "")) for m in _QUOTE_RE.finditer(window_text))
    dlg_ratio = q_zh / float(zh_n)
    fp_per_100 = (len(sepia_lint._FIRST_P_RE.findall(window_text)) / float(zh_n)) * 100.0
    excl_q = window_text.count("！") + window_text.count("!") + window_text.count("？") + window_text.count("?")
    if dlg_ratio > 0.08 or fp_per_100 > 0.8 or excl_q >= 2:
        return False, 0.0, 0.0
    slens = [len(_ZH_RE.findall(s)) for s in sents]
    mean_s = sum(slens) / float(len(slens))
    if mean_s <= 0.0:
        return False, 0.0, 0.0
    cv_s = math.sqrt(sum((x - mean_s) ** 2 for x in slens) / float(len(slens))) / mean_s
    commas = [s.count("，") for s in sents]
    mean_c = sum(commas) / float(len(commas))
    c_std = math.sqrt(sum((x - mean_c) ** 2 for x in commas) / float(len(commas)))
    if not (cv_s <= 0.25 and c_std <= 0.80):
        return False, round(cv_s, 4), round(c_std, 4)
    sens_hits = len(sepia_lint.CONCRETE_OBJECT_RE.findall(window_text)) + len(_SENSORY_CUE_RE.findall(window_text))
    sens_per_100 = (sens_hits / float(zh_n)) * 100.0
    rep = sepia_lint.detect_sentence_repetition(window_text)
    expl = sum(1 for s in sents if _EXPLAIN_SENT_RE.search(s))
    is_flat = (sens_per_100 < 2.5) or bool(rep.get("flagged")) or (expl >= 1)
    return is_flat, round(cv_s, 4), round(c_std, 4)


def detect_flat_sketch_advisory(
    text: str,
    baseline_profile: Optional[Dict[str, Any]] = None,
    window_sents: int = 5,
    intentional_shift: bool = False,
) -> Dict[str, Any]:
    """Windowed non-blocking flat-sketch cadence advisory with author-baseline & intentional-shift protection."""
    if intentional_shift or INTENTIONAL_SHIFT_RE.search(text):
        return {
            "triggered": False,
            "advisory_only": True,
            "suppressed_by_baseline": False,
            "suppressed_by_intentional_shift": True,
            "flagged_windows": 0,
            "total_windows": 0,
            "min_cv": None,
            "min_comma_std": None,
            "message": "",
        }
    sents, _ = _sentence_lengths(text)
    if len(sents) < 4 or len(_ZH_RE.findall(text)) < 100:
        return {
            "triggered": False,
            "advisory_only": True,
            "suppressed_by_baseline": False,
            "flagged_windows": 0,
            "total_windows": 0,
            "min_cv": None,
            "min_comma_std": None,
            "message": "",
        }

    windows: List[Sequence[str]] = []
    if len(sents) <= window_sents:
        windows.append(sents)
    else:
        step = max(1, window_sents // 2)
        for i in range(0, len(sents) - window_sents + 1, step):
            windows.append(sents[i : i + window_sents])
        if (len(sents) - window_sents) % step != 0:
            windows.append(sents[-window_sents:])

    flagged = 0
    best_cv: Optional[float] = None
    best_cstd: Optional[float] = None
    for w in windows:
        w_text = "".join(w)
        hit, cv_s, c_std = _eval_flat_window(w_text, w)
        if hit:
            flagged += 1
            if best_cv is None or cv_s < best_cv:
                best_cv, best_cstd = cv_s, c_std

    majority_flat = flagged > 0 and (flagged * 2 >= len(windows))
    suppressed = False
    if majority_flat and baseline_profile is not None:
        base_cv = float(baseline_profile.get("sentence_length_cv", 1.0))
        base_sens = float(baseline_profile.get("sensory_density", 0.0))
        if base_cv <= 0.30 and base_sens < 3.0:
            suppressed = True

    triggered = majority_flat and not suppressed
    msg = (
        f"窗口化白描节奏提示（仅作参考）：检出 {flagged}/{len(windows)} 个连续窗口呈现低对白低感官且句长/逗号节奏高度均一（CV={best_cv}, comma_std={best_cstd}），建议核查是否偏平淡流水账。"
        if triggered
        else ""
    )
    return {
        "triggered": triggered,
        "advisory_only": True,
        "suppressed_by_baseline": suppressed,
        "flagged_windows": flagged,
        "total_windows": len(windows),
        "min_cv": best_cv,
        "min_comma_std": best_cstd,
        "message": msg,
    }


def compare_against_author_baseline(
    draft_text: str,
    baseline_profile: Dict[str, Any],
    intentional_shift: bool = False,
) -> Dict[str, Any]:
    """Compare a draft against an author's 6-dim style baseline and emit non-blocking drift advisories."""
    draft_prof = extract_style_profile([draft_text])
    thresholds = {
        "sentence_length_cv": 0.18,
        "dialogue_ratio": 0.22,
        "sensory_density": 1.5,
        "narrator_explanation_ratio": 0.15,
        "lexical_diversity": 0.12,
        "dialogue_js_divergence": 0.18,
    }
    deltas: Dict[str, Optional[float]] = {}
    drifted: List[str] = []
    norm_scores: List[float] = []

    for key, thr in thresholds.items():
        d_val = draft_prof.get(key)
        b_val = baseline_profile.get(key)
        if d_val is None or b_val is None:
            deltas[key] = None
            continue
        diff = round(float(d_val) - float(b_val), 4)
        deltas[key] = diff
        ratio = min(2.0, abs(diff) / thr)
        norm_scores.append(ratio)
        if abs(diff) >= thr:
            drifted.append(key)

    drift_score = round(min(1.0, (sum(norm_scores) / (len(norm_scores) * 1.5))), 4) if norm_scores else 0.0
    is_intentional = bool(intentional_shift) or bool(INTENTIONAL_SHIFT_RE.search(draft_text))
    flat_adv = detect_flat_sketch_advisory(draft_text, baseline_profile=baseline_profile, intentional_shift=is_intentional)
    hom_adv = dict(draft_prof.get("dialogue_homogeneity_advisory") or {})
    if is_intentional and hom_adv.get("triggered"):
        hom_adv = {**hom_adv, "triggered": False, "suppressed_by_intentional_shift": True, "message": ""}
    return {
        "advisory_only": True,
        "intentional_shift_exempted": is_intentional,
        "draft_profile": draft_prof,
        "deltas": deltas,
        "drifted_metrics": drifted,
        "style_drift_score": drift_score,
        "style_drift_flagged": False if is_intentional else (len(drifted) >= 2),
        "flat_sketch_advisory": flat_adv,
        "dialogue_homogeneity_advisory": hom_adv,
    }


def build_profile_from_dir(works_dir: str) -> Dict[str, Any]:
    files = discover_chapters(works_dir, require_non_empty=True)
    texts = [read_chapter_text(fp) for fp in files]
    profile = extract_style_profile(texts)
    if int(profile.get("total_chars", 0)) == 0:
        raise ValueError(f"参考作品目录所有文件均为空白（0 中文字）: {works_dir}")
    profile["source_dir"] = os.path.basename(os.path.abspath(works_dir))
    return profile


def save_style_profile(profile: Dict[str, Any], out_path: str) -> None:
    target = Path(out_path)
    ensure_no_symlink_in_path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(profile, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".writseal_profile_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(raw)
        os.replace(tmp_name, target)
    except OSError:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_style_profile(path: str) -> Dict[str, Any]:
    target = Path(path)
    ensure_no_symlink_in_path(target)
    if not target.is_file():
        raise FileNotFoundError(f"作者文风基线文件不存在: {path}")
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("作者文风基线 JSON 顶层必须为对象。")
    missing = [k for k in _REQUIRED_PROFILE_KEYS if k not in data]
    if missing:
        raise ValueError(f"作者文风基线缺少必要字段: {missing}")
    for k in _REQUIRED_PROFILE_KEYS:
        val = data[k]
        if not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isfinite(float(val)):
            raise ValueError(f"作者文风基线字段 {k!r} 必须为有限数值，实际为: {val!r}")
    jsd = data.get("dialogue_js_divergence")
    if jsd is not None and (not isinstance(jsd, (int, float)) or isinstance(jsd, bool) or not math.isfinite(float(jsd))):
        raise ValueError(f"作者文风基线字段 'dialogue_js_divergence' 必须为有限数值或 null，实际为: {jsd!r}")
    return data


_ELLIPSIS_RE = re.compile(r"……|\.\.\.")
_FIRST_PERSON_RE = re.compile(r"我(?:们|自己)?")
_THIRD_PERSON_RE = re.compile(r"他(?:们)?|她(?:们)?")
_DIALOGUE_SPAN_RE = re.compile(r"[“「『]([^”」』\n]{1,300})[”」』]")
_SENT_SPLIT_VP_RE = re.compile(r"[。！？!?…\n]+")


def _finite_float(mapping: Optional[Dict[str, Any]], *keys: str) -> Optional[float]:
    if not isinstance(mapping, dict):
        return None
    for k in keys:
        val = mapping.get(k)
        if isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val)):
            return float(val)
    return None


def extract_voice_preservation_signals(text: str) -> Dict[str, Any]:
    """Extract POV (narration-only), dialogue habit, and intentional craft/negative-space signals."""
    raw = text or ""
    zh_total = max(len(_ZH_RE.findall(raw)), 1)
    sents = [s.strip() for s in _SENT_SPLIT_VP_RE.split(raw) if len(_ZH_RE.findall(s)) >= 1]
    sent_cnt = max(len(sents), 1)
    sent_lens = [len(_ZH_RE.findall(s)) for s in sents]

    short_sents = [n for n in sent_lens if n <= 6]
    ellipsis_hits = len(_ELLIPSIS_RE.findall(raw))
    narration_only = _DIALOGUE_SPAN_RE.sub("", raw)
    fp_hits = len(_FIRST_PERSON_RE.findall(narration_only))
    tp_hits = len(_THIRD_PERSON_RE.findall(narration_only))
    pov_total = max(fp_hits + tp_hits, 1)

    utters = _DIALOGUE_SPAN_RE.findall(raw)
    dialogue_chars = sum(len(_ZH_RE.findall(u)) for u in utters)

    anaphora_count = 0
    for i in range(1, len(sents)):
        prev_prefix = re.sub(r"[^\u4e00-\u9fff]", "", sents[i - 1])[:2]
        cur_prefix = re.sub(r"[^\u4e00-\u9fff]", "", sents[i])[:2]
        if len(prev_prefix) == 2 and prev_prefix == cur_prefix:
            anaphora_count += 1

    short_ratio = round(len(short_sents) / sent_cnt, 4)
    ellipsis_per_1k = round(ellipsis_hits * 1000.0 / zh_total, 2)
    protected: List[str] = []
    if short_ratio >= 0.35:
        protected.append("intentional_short_staccato")
    if ellipsis_per_1k >= 6.0 or ellipsis_hits >= 3:
        protected.append("intentional_ellipsis_negative_space")
    if anaphora_count >= 2:
        protected.append("intentional_repetition_anaphora")

    return {
        "first_person_ratio": round(fp_hits / pov_total, 4),
        "third_person_ratio": round(tp_hits / pov_total, 4),
        "dialogue_ratio": round(dialogue_chars / zh_total, 4),
        "avg_sentence_len": round(sum(sent_lens) / sent_cnt, 2) if sent_lens else 0.0,
        "avg_utterance_chars": round(dialogue_chars / max(len(utters), 1), 2) if utters else 0.0,
        "short_sentence_ratio": short_ratio,
        "ellipsis_per_1k": ellipsis_per_1k,
        "anaphora_repetition_count": anaphora_count,
        "protected_craft_signals": protected,
    }


def detect_chapter_voice_drift(
    chapters_data: Sequence[Tuple[str, str]],
    baseline_profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Track chapter-to-chapter & baseline voice drift while preserving intentional authorial craft."""
    base_dr = _finite_float(baseline_profile, "dialogue_ratio")
    base_sl = _finite_float(baseline_profile, "sentence_length_mean", "avg_sentence_len")
    baseline_applied = base_dr is not None or base_sl is not None

    chapter_reports: List[Dict[str, Any]] = []
    drift_advisories: List[Dict[str, Any]] = []
    prev_sig: Optional[Dict[str, Any]] = None

    for ch_idx, (ch_name, text) in enumerate(chapters_data, 1):
        sig = extract_voice_preservation_signals(text)
        pov_shift = 0.0
        dialogue_shift = 0.0
        if prev_sig is not None:
            pov_shift = round(abs(sig["first_person_ratio"] - prev_sig["first_person_ratio"]), 4)
            dialogue_shift = round(abs(sig["dialogue_ratio"] - prev_sig["dialogue_ratio"]), 4)
            if pov_shift >= 0.55:
                drift_advisories.append({
                    "type": "chapter_voice_pov_drift",
                    "severity": "advisory",
                    "chapter": ch_idx,
                    "chapter_name": ch_name,
                    "pov_shift": pov_shift,
                    "message": f"第{ch_idx}章（{ch_name}）叙述视角比例较前章偏移 {pov_shift:.2f}，建议确认是否为有意切视角",
                })
        entry: Dict[str, Any] = {
            "chapter": ch_idx,
            "chapter_name": ch_name,
            "pov_shift_from_prev": pov_shift,
            "dialogue_shift_from_prev": dialogue_shift,
            **sig,
        }
        if base_dr is not None:
            dr_delta = round(sig["dialogue_ratio"] - base_dr, 4)
            entry["baseline_dialogue_delta"] = dr_delta
            if abs(dr_delta) >= 0.35:
                drift_advisories.append({
                    "type": "chapter_baseline_dialogue_drift",
                    "severity": "advisory",
                    "chapter": ch_idx,
                    "chapter_name": ch_name,
                    "baseline_dialogue_delta": dr_delta,
                    "message": f"第{ch_idx}章（{ch_name}）对白比相对作者基线偏移 {dr_delta:+.2f}，建议确认是否符合本章节奏",
                })
        if base_sl is not None:
            entry["baseline_sent_len_delta"] = round(sig["avg_sentence_len"] - base_sl, 2)
        chapter_reports.append(entry)
        prev_sig = sig

    return {
        "schema_version": "1.0",
        "chapters": chapter_reports,
        "drift_advisories": drift_advisories,
        "baseline_applied": baseline_applied,
    }


def load_pd_author_baselines() -> Dict[str, Any]:
    """Load verified 12-author Public-Domain quantitative style baselines (zero copyrighted works)."""
    data_path = Path(__file__).resolve().parent / "data" / "pd_author_style_baselines.json"
    if not data_path.is_file():
        raise FileNotFoundError(f"PD author baselines not found: {data_path}")
    return json.loads(data_path.read_text(encoding="utf-8"))
