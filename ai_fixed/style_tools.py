#!/usr/bin/env python3
"""Style routing, 6-dim near-kin distinction, outline & polish helpers for sepia_lint (v8.2.4).

Extracted from ai_fixed/sepia_lint.py so core cliché/structure linting stays isolated from
author-routing and polish-plan presentation logic.
"""

from __future__ import annotations

import argparse
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

if __package__:
    from . import sepia_lint
else:
    import sepia_lint

_LIVE_CONFIG_ATTRS = frozenset({
    "AUTHOR_PROMPT_TIER", "GENRE_LEXICONS", "GENRE_LABELS", "AUTHOR_PROFILES",
    "RECIPE_PROFILES", "CATEGORY_LABELS", "DEFAULT_REWORK_THRESHOLD",
})


def __getattr__(name: str) -> Any:
    if name in _LIVE_CONFIG_ATTRS:
        return getattr(sepia_lint, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


read_text = sepia_lint.read_text
_ZH_CHAR_RE = sepia_lint._ZH_CHAR_RE
_SENT_SPLIT_RE = sepia_lint._SENT_SPLIT_RE
_FIRST_P_RE = sepia_lint._FIRST_P_RE
_THIRD_P_RE = sepia_lint._THIRD_P_RE
_resolve_input_text = sepia_lint._resolve_input_text
_emit_json = sepia_lint._emit_json
compute_score = sepia_lint.compute_score
compute_stats = sepia_lint.compute_stats
scan_text = sepia_lint.scan_text
HEURISTIC_NOTE = sepia_lint.HEURISTIC_NOTE

# --- v8.1.0 One-Click Style & Recipe Router (data loaded from config/authors_config.json) ---


def _score_authors_for_route(
    genre_hits: Dict[str, List[str]],
    primary_genre: str,
    emo_bucket: str,
    dlg_bucket: str,
    len_bucket: str,
    emo_density: float,
    dialogue_ratio: float,
    total_chars: int,
    config: Optional[object] = None,
) -> List[Dict[str, object]]:
    cfg = sepia_lint.get_active_config(config)
    scored_authors = []
    emo_cn = {"low": "低", "mid": "中", "high": "高"}
    for author, prof in cfg.author_profiles.items():
        score = 0.0
        reasons = []
        matched_kws: List[str] = []
        for idx, g in enumerate(prof["genres"]):
            if g in genre_hits:
                base_w = 22.0 if idx == 0 else (10.0 if idx == 1 else 6.0)
                mult = 1.0 if g == primary_genre else 0.45
                score += (base_w + min(6.0, len(genre_hits[g]) * 1.6)) * mult
                matched_kws.extend(genre_hits[g][:3])
        if matched_kws:
            uniq_kws = list(dict.fromkeys(matched_kws))[:4]
            reasons.append(f"命中题材词「{'/'.join(uniq_kws)}」")
        if prof["pref_emo"] == emo_bucket:
            score += 3.0
            reasons.append(f"情感词密度 {emo_density:.1f}/千字 匹配其{emo_cn[emo_bucket]}情绪控制")
        if prof["pref_dlg"] == dlg_bucket:
            score += 3.5
            reasons.append(f"对话占比 {dialogue_ratio:.1f}% 契合其叙事推进方式")
        if prof["pref_len"] == len_bucket:
            score += 2.0
            reasons.append(f"篇幅 {total_chars} 字适配「{prof['tag']}」")
        if not reasons:
            reasons.append(f"篇幅 {total_chars} 字、对话 {dialogue_ratio:.1f}% 适合用「{prof['tag']}」破局")
        scored_authors.append((score, author, "；".join(reasons[:3])))
    scored_authors.sort(key=lambda x: (-x[0], x[1]))
    return [{"author": a, "score": round(s, 1), "reason": r} for s, a, r in scored_authors[:3]]


def _score_recipes_for_route(
    genre_hits: Dict[str, List[str]],
    primary_genre: str,
    emo_bucket: str,
    dlg_bucket: str,
    emo_density: float,
    dialogue_ratio: float,
    total_chars: int,
    config: Optional[object] = None,
) -> Dict[str, object]:
    cfg = sepia_lint.get_active_config(config)
    scored_recipes = []
    for rec in cfg.recipe_profiles:
        rscore = 0.0
        r_kws: List[str] = []
        for idx, g in enumerate(rec["genres"]):
            if g in genre_hits:
                rscore += (15.0 if idx == 0 else 9.0) + min(5.0, len(genre_hits[g]) * 1.5)
                r_kws.extend(genre_hits[g][:3])
        if primary_genre in rec["genres"]:
            rscore += 6.0
        if rec["slug"] == "04_dostoevsky_x_camus" and emo_bucket == "high":
            rscore += 4.0
        if rec["slug"] == "02_jin_yong_x_hemingway" and dlg_bucket == "high":
            rscore += 2.0
        uniq_r = list(dict.fromkeys(r_kws))[:4]
        kw_note = f"命中「{'/'.join(uniq_r)}」" if uniq_r else f"主信号偏向{cfg.genre_labels.get(primary_genre, primary_genre)}"
        reason = f"{kw_note}，原文 {total_chars} 字/对话 {dialogue_ratio:.1f}%/情绪密度 {emo_density:.1f}/千字；{rec['fit']}"
        scored_recipes.append((rscore, rec, reason))
    scored_recipes.sort(key=lambda x: (-x[0], x[1]["slug"]))
    best_rscore, best_rec, best_reason = scored_recipes[0]
    return {
        "slug": best_rec["slug"],
        "name": best_rec["name"],
        "card_path": best_rec["card_path"],
        "score": round(best_rscore, 1),
        "reason": best_reason,
    }


def route_text(text: str, config: Optional[object] = None) -> Dict[str, object]:
    """Deterministically route an input manuscript to top-3 authors + 1 hybrid recipe
    based on genre keywords, emotion density, dialogue ratio, and length."""
    cfg = sepia_lint.get_active_config(config)
    st = compute_stats(text, config=cfg)
    total_chars = int(st["total_chars"])
    dialogue_ratio = float(st["dialogue_ratio"])
    emo_density = float(st["emotion_density_per_1k"])

    genre_hits = {g: m for g, words in cfg.genre_lexicons.items() if (m := [w for w in words if w in text])}
    ranked_genres = sorted(genre_hits.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    primary_genre = ranked_genres[0][0] if ranked_genres else ("cold_bleak" if emo_density < 5.0 else "psychological")

    emo_bucket = "high" if emo_density >= 10.0 else ("mid" if emo_density >= 4.0 else "low")
    dlg_bucket = "high" if dialogue_ratio >= 20.0 else ("mid" if dialogue_ratio >= 6.0 else "low")
    len_bucket = "short" if total_chars <= 165 else ("mid" if total_chars <= 300 else "long")

    top_authors = _score_authors_for_route(
        genre_hits, primary_genre, emo_bucket, dlg_bucket, len_bucket, emo_density, dialogue_ratio, total_chars, config=cfg
    )
    recommended_recipe = _score_recipes_for_route(
        genre_hits, primary_genre, emo_bucket, dlg_bucket, emo_density, dialogue_ratio, total_chars, config=cfg
    )
    return {
        "features": {
            "total_chars": total_chars,
            "dialogue_ratio": dialogue_ratio,
            "emotion_density_per_1k": emo_density,
            "primary_genre": primary_genre,
            "primary_genre_label": cfg.genre_labels.get(primary_genre, primary_genre),
            "matched_keywords": {g: kws for g, kws in ranked_genres[:3]},
        },
        "top_authors": top_authors,
        "recommended_recipe": recommended_recipe,
    }

def cmd_route(args: argparse.Namespace) -> int:
    text, source_label = _resolve_input_text(args)
    res = route_text(text, config=getattr(args, "_runtime_config", None))
    if args.json:
        return _emit_json({"file": source_label, **res})
    f = res["features"]
    print("=== SEPIA LINT // STYLE & RECIPE ROUTER ===")
    print(f"来源: {source_label}")
    print(
        f"原文特征: 篇幅 {f['total_chars']} 字 | 对话占比 {f['dialogue_ratio']}% | "
        f"情感词密度 {f['emotion_density_per_1k']}/千字 | 主信号 {f['primary_genre_label']}"
    )
    print("推荐 3 位单人作家:")
    for idx, a in enumerate(res["top_authors"], 1):
        print(f"  {idx}. {a['author']}（匹配度 {a['score']}）— {a['reason']}")
    rec = res["recommended_recipe"]
    print(f"推荐 1 套混合配方: {rec['name']}")
    print(f"  理由: {rec['reason']}")
    print(f"  指令卡: {rec['card_path']}")
    return 0




def cmd_outline(args: argparse.Namespace) -> int:
    from pathlib import Path as _Path
    cli_dir = str(_Path(__file__).resolve().parent)
    if cli_dir not in sys.path:
        sys.path.insert(0, cli_dir)
    if __package__:
        from . import outline_recommender as rec
    else:
        import outline_recommender as rec

    if args.file:
        text = read_text(args.file)
        source_label = args.file
    else:
        text = args.text
        source_label = "<inline-text>"
    res = rec.analyze_outline(text)
    if args.json:
        return _emit_json({"source": source_label, **res})
    print(rec.format_outline_report(res, source_label=source_label))
    return 0



# v8.1.0 作家提示词重量分级（数据已抽离至 config/authors_config.json）


def build_polish_plan(text: str, source_label: str = "<inline-text>", style: Optional[str] = None, config: Optional[object] = None) -> Dict[str, object]:
    """One-stop polish pipeline: detect -> recommend combo & prompt tiers -> copyable rewrite prompt."""
    from pathlib import Path as _Path
    cli_dir = str(_Path(__file__).resolve().parent)
    if cli_dir not in sys.path:
        sys.path.insert(0, cli_dir)
    if __package__:
        from . import outline_recommender as rec
    else:
        import outline_recommender as rec

    cfg = sepia_lint.get_active_config(config)
    hits = scan_text(text, config=cfg)
    sc = compute_score(text, config=cfg)
    out_res = rec.analyze_outline(text)
    combo = out_res["primary_combo"]
    roles = combo["roles"]

    tiers = []
    structural_authors = []
    for role_key, role_cn in (("bone", "骨"), ("flesh", "肉"), ("flavor", "味")):
        author = str(roles[role_key]["author"])
        info = cfg.author_prompt_tier.get(
            author,
            {"tier": "语感意象型", "prompt_weight": "中度（建议附 SKILL.md 规则）", "skill_path": "03-进阶Skills完整版/"},
        )
        tiers.append({"role": role_cn, "author": author, **info})
        if info["tier"] == "结构型":
            structural_authors.append(f"{author}（请贴入 `{info['skill_path']}` 五维叙事结构层）")

    banned_phrases = sorted({str(h["matched"]) for h in hits})[:12]
    banned_line = "、".join(banned_phrases) if banned_phrases else "（原稿未命中硬套话，保持零套话与零主题升华）"
    structural_note = (
        "；".join(structural_authors)
        if structural_authors
        else "本组无结构型高衰减作家，按下方分工与禁区即可轻量执行"
    )

    prompt_lines = [
        f"请在不改变原稿事实、人物与核心事件的前提下，按【{combo['name']}】组合重写下方文本，清掉下方命中的套话病灶并以具象动作/物件重写（分数仅作下限参考，改完后须人工通读）：",
        f"1. 组合分工：骨={roles['bone']['author']}（骨架与结构推进）；肉={roles['flesh']['author']}（细节与人物肉身）；味={roles['flavor']['author']}（气味与句法余韵）。",
        f"2. 提示词重量要求：{structural_note}。",
        f"3. 本稿命中病灶（必须彻底删除，改写为具象动作/物件/对话）：{banned_line}。",
        "4. 反大模型叙事重力三钉：关系不洗白、伏笔不圆满、收尾提前一拍（砍掉感悟总结）。",
        "5. 总纲四层底线（全员 0 豁免）：禁显性因果连词堆砌、禁公文抽象词混用、禁 AI 修饰副词堆砌、禁主题解释句。",
    ]
    style_guidance = sepia_lint.resolve_style_guidance(style, config=cfg)
    advisory = {"brand_density": sepia_lint.scan_lifestyle_brand_advisory(text, config=cfg)}
    if style_guidance is not None:
        prompt_lines.append(f"6. 双轨重点（{style_guidance['label']}）：{style_guidance['focus']}")
    if advisory["brand_density"]["triggered"]:
        prompt_lines.append(f"7. 品牌去重提醒：{advisory['brand_density']['message']}")
    prompt_lines.extend(["原稿：", text.strip()])
    copyable_prompt = "\n".join(prompt_lines)
    retest_cmd = (
        f"python3 -B ai_fixed/sepia_lint.py compare --before {source_label} --after polished.txt"
        if source_label != "<inline-text>"
        else "python3 -B ai_fixed/sepia_lint.py score --file polished.txt"
    )
    return {
        "source": source_label,
        "workflow_doc": "docs/polish-workflow.md",
        "detection": {
            "score": sc,
            "hits": hits,
        },
        "recommendation": {
            "primary_combo": combo,
            "author_prompt_tiers": tiers,
            "exemption_notes": out_res.get("exemption_notes", []),
        },
        "advisory": advisory,
        **({"style_guidance": style_guidance} if style_guidance is not None else {}),
        "copyable_prompt": copyable_prompt,
        "retest_command": retest_cmd,
    }


def cmd_polish(args: argparse.Namespace) -> int:
    if args.file:
        text = read_text(args.file)
        source_label = args.file
    else:
        text = args.text
        source_label = "<inline-text>"
    try:
        plan = build_polish_plan(text, source_label=source_label, style=getattr(args, "style", None), config=getattr(args, "_runtime_config", None))
    except ValueError as exc:
        print(f"参数错误：{exc}", file=sys.stderr)
        return 2
    if args.json:
        return _emit_json(plan)

    sc = plan["detection"]["score"]
    hits = plan["detection"]["hits"]
    combo = plan["recommendation"]["primary_combo"]
    tiers = plan["recommendation"]["author_prompt_tiers"]

    print(f"=== SEPIA LINT // 六步文章润色一条龙 ({sepia_lint.APP_VERSION}) ===")
    print(f"输入来源: {source_label} | 完整指南: {plan['workflow_doc']}")
    print()
    print("【1. 检测定位】")
    meter = sc.get("meter") if isinstance(sc.get("meter"), dict) else {}
    if meter.get("state") == "unscored":
        print(f"  语言 AI 味分: 暂不判分（不足 {meter.get('min_score_chars', 200)} 字，{sc['verdict']}） | 命中条数: {sc['total_hits']}")
    else:
        print(
            f"  语言 AI 味分: {sc['total']}/100 ({sc['verdict']}) | "
            f"四维工艺分: {sc['overall_craft']}/100 | 命中条数: {sc['total_hits']}"
        )
    if hits:
        for idx, h in enumerate(hits[:10], 1):
            print(f"  {idx}. [{h['category_cn']}] 「{h['matched']}」 -> {h['suggestion']}")
    else:
        print("  未命中硬套话规则（若需风格强化，可按下方配方润色）。")
    print()
    print("【2. 推荐配方与提示词重量（结构型必带完整指纹 / 减法型可轻量）】")
    if getattr(args, "style", None):
        print(f"  指定作家/流派: {args.style}（已附加双轨焦点约束）")
    print(f"  主推组合: {combo['name']}")
    for t in tiers:
        print(f"  - [{t['role']}] {t['author']} | {t['tier']} | {t['prompt_weight']} | {t['skill_path']}")
    print()
    print("【3. 可复制改写指令（含总纲四层兜底）】")
    print("```text")
    print(plan["copyable_prompt"])
    print("```")
    print()
    print("【4. 改写后辅助核对（默认只提醒不拦截，清掉明显套话后进入人工通读）】")
    print(f"  {plan['retest_command']}")
    return 0



# --- v8.1.0: Computable 6-Dim Near-Kin Style Distinction (加缪 vs 契诃夫, 沈从文 vs 汪曾祺) ---
_CAMUS_COLD_SENSORY_RE = re.compile(r"太阳|热气|水泥|石板|发干|灯泡|铁钉|白墙|电车|收音机|木椅|阶梯|台阶|灰烟|干冷|刺眼|强光")
_CHEKHOV_DAILY_WARM_RE = re.compile(r"伞|水珠|眼镜|手套|手帕|喷嚏|白菜|酸菜|旧车票|浑水|木檐|发愁|叹|小心|可不是|省着|戈比|茶炊|外套|咳嗽")
_TIME_NUM_RE = re.compile(r"(?:[一二三四五六七八九十两\d]+点(?:半|整|[一二三四五六七八九十]+分)?|第?[一二三四五六七八九十\d]+(?:级|路|号|层))")
_SHEN_LANDSCAPE_RE = re.compile(r"河面|渡口|白雾|篁竹|吊脚楼|木船|竹篙|芦苇|白鹭|山坳|山谷|石码头|细雨|水面|黄桷树|菜油灯|桐油|溪|青山|深绿|东流")
_WANG_CULINARY_RE = re.compile(r"栗子|火候|麦芽糖|铁铲|毛豆|盐水|八角|粥|纸袋|菜摊|摊|煮|剥|咸鸭蛋|红油|青蒜|腊肉|热汤|清口|甜香|又粉又糯|滚烫|茶")
_SHEN_VAST_TIME_RE = re.compile(r"千年万年|聚了又散|愈来愈|归于沉静|褪了色|留不住|缓缓|微弱")
_WANG_FOLK_CHAT_RE = re.compile(r"极讲究|顺手|顺嘴|打趣|老[胡赵陈李王]|隔壁|你家那位|暖手|软绵绵|清甜|不慌不忙")


_NK_PITY_RE = re.compile(r"发愁|可怜|叹|小心|替他|替她|省着|冻|可不是")
_NK_COLD_CLOSE_RE = re.compile(r"天气预报|关门|锁|没什么关系|关灯|睡下|结束")
_NK_WARM_CLOSE_RE = re.compile(r"茶|灯|雨|窗|桌|手|笑|叹|发愁|袖口|屋里")
_NK_ANON_DIST_RE = re.compile(r"老人|年轻人|姑娘|船夫|高岸|远望|山谷")
_NK_ACQUAINT_RE = re.compile(r"老[胡赵陈李王]|隔壁|巷口|铺|摊|你家")
_NK_WATER_LIGHT_RE = re.compile(r"光影|碎亮|昏黄|深绿|白雾|细雨|水")
_NK_TASTE_SMELL_RE = re.compile(r"甜香|清口|又粉又糯|清甜|滚烫|热乎|哗啦")


def _lean_pair(va: int, vb: int, a_lbl: str, b_lbl: str) -> str:
    if va == vb:
        return "中性"
    return a_lbl if va > vb else b_lbl


def _dims_camus_vs_chekhov(text: str, dlg_ratio: float) -> Tuple[str, str, List[Dict[str, str]]]:
    a_name, b_name = "加缪", "契诃夫"
    first_p = len(_FIRST_P_RE.findall(text))
    third_p = len(_THIRD_P_RE.findall(text))
    d1_val = round((first_p - third_p) / max(1, first_p + third_p), 2)
    d1_lean = "中性" if (first_p == 0 and third_p == 0) or first_p == third_p else (a_name if d1_val > 0 else b_name)

    cam_s = len(_CAMUS_COLD_SENSORY_RE.findall(text))
    chk_s = len(_CHEKHOV_DAILY_WARM_RE.findall(text))
    d2_lean = _lean_pair(cam_s, chk_s, a_name, b_name)
    d3_lean = a_name if dlg_ratio < 5.0 else b_name

    pity_hits = len(_NK_PITY_RE.findall(text))
    d4_lean = a_name if (pity_hits == 0 and (cam_s > 0 or first_p > 0)) else (b_name if pity_hits > 0 else "中性")

    time_num_hits = len(_TIME_NUM_RE.findall(text))
    d5_lean = a_name if time_num_hits >= 2 else (b_name if (chk_s > 0 or pity_hits > 0) else "中性")

    cold_close = bool(_NK_COLD_CLOSE_RE.search(text[-60:]))
    warm_close = bool(_NK_WARM_CLOSE_RE.search(text[-60:]))
    d6_lean = a_name if cold_close else (b_name if warm_close else "中性")

    dims = [
        {"name": "1. 人称疏离度（第一 vs 第三人称）", "value": f"我={first_p}, 他她={third_p} (净值 {d1_val:+.2f})", "lean": d1_lean},
        {"name": "2. 感官通道（冷硬光热 vs 琐碎体恤）", "value": f"冷硬={cam_s}, 日常体恤={chk_s}", "lean": d2_lean},
        {"name": "3. 对话与闲谈占比", "value": f"{dlg_ratio:.1f}%", "lean": d3_lean},
        {"name": "4. 温和怜悯介入度", "value": f"{pity_hits} 次", "lean": d4_lean},
        {"name": "5. 精确报时/数字断层", "value": f"{time_num_hits} 处", "lean": d5_lean},
        {"name": "6. 收束姿态（机械截断 vs 生活余温）", "value": "机械日常截断" if cold_close else ("生活琐碎留白" if warm_close else "无明显收束信号"), "lean": d6_lean},
    ]
    return a_name, b_name, dims


def _dims_shen_vs_wang(text: str, dlg_ratio: float, mean_len: float) -> Tuple[str, str, List[Dict[str, str]]]:
    a_name, b_name = "沈从文", "汪曾祺"
    shen_l = len(_SHEN_LANDSCAPE_RE.findall(text))
    wang_c = len(_WANG_CULINARY_RE.findall(text))
    d1_lean = _lean_pair(shen_l, wang_c, a_name, b_name)
    d2_lean = a_name if (dlg_ratio < 5.0 and shen_l > 0) else (b_name if dlg_ratio >= 5.0 else "中性")
    d3_lean = a_name if mean_len >= 38.0 else (b_name if (wang_c > 0 or dlg_ratio >= 5.0) else "中性")

    vast_hits = len(_SHEN_VAST_TIME_RE.findall(text))
    folk_hits = len(_WANG_FOLK_CHAT_RE.findall(text))
    d4_lean = _lean_pair(vast_hits, folk_hits, a_name, b_name)

    anon_dist = len(_NK_ANON_DIST_RE.findall(text))
    acquaint = len(_NK_ACQUAINT_RE.findall(text))
    d5_lean = _lean_pair(anon_dist, acquaint, a_name, b_name)

    water_light = len(_NK_WATER_LIGHT_RE.findall(text))
    taste_smell = len(_NK_TASTE_SMELL_RE.findall(text))
    d6_lean = _lean_pair(water_light, taste_smell, a_name, b_name)

    dims = [
        {"name": "1. 意象主轴（山水远景 vs 吃食风物）", "value": f"山水={shen_l}, 吃食风物={wang_c}", "lean": d1_lean},
        {"name": "2. 街头对话烟火占比", "value": f"{dlg_ratio:.1f}%", "lean": d2_lean},
        {"name": "3. 句长流动度（舒缓长句 vs 错落平视）", "value": f"均值 {mean_len:.1f} 字", "lean": d3_lean},
        {"name": "4. 苍茫恒久 vs 闲笔风趣", "value": f"苍茫={vast_hits}, 闲笔风趣={folk_hits}", "lean": d4_lean},
        {"name": "5. 人物距离（远观无名 vs 巷口熟人）", "value": f"远观={anon_dist}, 熟人={acquaint}", "lean": d5_lean},
        {"name": "6. 声色主通道（光影水声 vs 味觉口感）", "value": f"光影水声={water_light}, 味觉口感={taste_smell}", "lean": d6_lean},
    ]
    return a_name, b_name, dims


def compare_near_kin_style(text: str, pair: str = "camus_vs_chekhov", config: Optional[object] = None) -> Dict[str, object]:
    """Compute 6 measurable stylistic dimensions to distinguish near-kin author pairs."""
    pair_authors = {"camus_vs_chekhov": ("加缪", "契诃夫"), "shen_vs_wang": ("沈从文", "汪曾祺")}
    if pair not in pair_authors:
        raise ValueError(f"Unsupported near-kin pair: {pair}")
    zh_len = len(_ZH_CHAR_RE.findall(text))
    if zh_len < 40:
        a_name, b_name = pair_authors[pair]
        return {
            "pair": pair,
            "authors": [a_name, b_name],
            "scores": {a_name: 0, b_name: 0},
            "margin": 0,
            "predicted_author": "中性/信号不足",
            "dimensions": [{"name": "0. 有效篇幅门控", "value": f"有效汉字仅 {zh_len} 字 (<40)", "lean": "中性"}],
        }
    st = compute_stats(text, config=config)
    dlg_ratio = float(st["dialogue_ratio"])
    mean_len = float(st["mean_len"])

    if pair == "camus_vs_chekhov":
        a_name, b_name, dims = _dims_camus_vs_chekhov(text, dlg_ratio)
    else:
        a_name, b_name, dims = _dims_shen_vs_wang(text, dlg_ratio, mean_len)

    score_a = sum(1 for d in dims if d["lean"] == a_name)
    score_b = sum(1 for d in dims if d["lean"] == b_name)
    predicted = "中性/信号不足" if abs(score_a - score_b) < 2 else (a_name if score_a > score_b else b_name)
    return {
        "pair": pair,
        "authors": [a_name, b_name],
        "scores": {a_name: score_a, b_name: score_b},
        "margin": abs(score_a - score_b),
        "predicted_author": predicted,
        "dimensions": dims,
    }

def cmd_style_check(args: argparse.Namespace) -> int:
    text, source_label = _resolve_input_text(args)
    res = compare_near_kin_style(text, pair=args.pair, config=getattr(args, "_runtime_config", None))
    if args.json:
        return _emit_json({"file": source_label, **res})
    print(f"=== SEPIA LINT // NEAR-KIN 6-DIM STYLE CHECK ({res['pair']}) ===")
    print(f"来源: {source_label} | 倾向判定: {res['predicted_author']} ({res['scores']})")
    for d in res["dimensions"]:
        print(f"  {d['name']}: {d['value']} -> {d['lean']}")
    return 0


