#!/usr/bin/env python3
"""2,000+ char/chapter programmatic continuity fault-injection benchmark (#5).

Generates clean 100% original long-form Chinese narrative chapters (>= 2,000 visible
chars each) and deterministically injects targeted continuity faults to measure exact
issue-type recall and false-positive rate under real chapter-length conditions.
"""

from __future__ import annotations

import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

if __package__:
    from .chapter_discovery import count_visible_chars
    from . import pipeline
else:
    from chapter_discovery import count_visible_chars  # type: ignore
    import pipeline  # type: ignore

MIN_LONGFORM_CHAPTER_CHARS: int = 2000

_SCENE_PARAGRAPHS: Tuple[str, ...] = (
    "码头的铁皮顶棚被早潮的咸风吹得轻微作响，老梁把一箱六角螺母搬上工作台，顺手用棉纱擦掉外盒上的水珠。台面左侧排着三把不同口径的活动扳手，右边压着一张泛黄的零件清单，字迹被机油洇开了一小角。",
    "「这批不锈钢垫片比上回厚半毫米，装水泵法兰正好。」阿顺把游标卡尺合上，抬头朝门口喊了一声，「老梁，三号泊位那条木壳拖网船一会儿靠岸，船老大说尾轴轴承有点发烫，让咱们先备两套备件。」",
    "老梁应了一声，弯腰从货架最底层拖出装满黄油枪和铜套的木箱。铁轨滑槽里积了细沙，拉动时发出干涩的摩擦声。他蹲下身逐个核对内径刻字，把两只磨毛了边的旧铜套挑出来扔进废料桶，又从新纸盒里补足数量。",
    "巷口早点摊的煤炉刚换过蜂窝煤，白烟顺着潮湿的砖墙贴地散开。卖豆浆的大婶把塑料袋扎紧递给路过的船工，顺口问起昨晚涨潮有没有淹到防波堤台阶。船工摆摆手，说只漫过第二级石阶，天亮前已经退干。",
    "修理间的日光灯管闪了两下才彻底亮稳，照出墙上挂着的一排船用电路图。阿顺搬来木凳踩上去，把卷边的图角用透明胶带重新粘牢，又拿铅笔在备用蓄电池接线柱旁标了电压参数，省得夜班换件时看岔。",
    "上午九点刚过，拖网船慢吞吞地靠进三号泊位，缆绳在铁桩上绕了两圈发出闷响。船老大跳上石阶，裤脚还带着水渍，手里拎着一个生锈的滤清器铁壳。「跑了四十海里就开始掉转速，多半是油路进水了。」",
    "老梁接过铁壳在工作台边轻轻磕了两下，几滴浑浊的柴油顺着焊缝渗出来。他拿手电照了照内壁，指着滤网边缘的铁锈说：「底阀弹簧松了，光换滤芯不顶用，得把油箱底部的沉淀水先放干净，再换一根耐油胶管。」",
    "「行，反正今天风浪大，下午也不出海。」船老大从兜里摸出记事本记下零件单价，「你们慢慢弄，我去合作社把冰块订单改到明早五点，中午顺便给你们带两盒卤味回来。」说完沿着堤岸往东头走去。",
    "拆油路最费工夫的是清理陈年油泥。阿顺找来一只敞口铁盆接在管口下方，拧开铜接头时，黑褐色的积液混着细碎铁屑哗啦流出来。他拿细铁丝通了三遍回油管，又用压缩空气反复吹净，直到喷出的气雾不再带油点。",
    "隔壁渔网厂的织机声隔着矮墙传过来，低沉而有节律。窗台上的绿萝长出几条新藤，垂下来正好挡住半格百叶窗。老梁趁机去后院洗了把冷水脸，把毛巾搭在铁丝上晾着，顺手检查了水箱浮球阀有没有滴漏。",
    "中午的卤味摊子生意极好，船老大提回来的饭盒还烫手。三人围着折叠圆桌坐下，桌上摆着切块的卤豆腐、海带结和一锅紫菜蛋花汤。阿顺夹了一筷子萝卜干，说起镇上新修的冷库月底就要试机，以后鲜鱼周转能快半天。",
    "「冷库建起来是好事，制冷压缩机维护活儿肯定多。」老梁盛了半碗汤慢慢吹凉，「咱们得把常用的温控继电器和铜管焊条备齐，别等旺季机器趴窝了才临时去市里调货，来回光运费就不划算。」",
    "午后云层压低，海面变成一片发灰的铅色。阿顺把新胶管截成合适长度，套上不锈钢卡箍，用套筒扳手逐个拧紧。试车时柴油机咳了两声，很快转成平顺的低鸣，排气管冒出淡淡青烟，转速表指针稳稳停在刻度线上。",
    "船老大踩着跳板进机舱听了两分钟，伸手摸了摸缸体温度，笑着比了个手势：「这回听着顺耳多了，怠速一点不抖。」他把修理工单签好字，又顺手多买了一罐防锈喷剂和两卷耐高温绝缘胶带，装进帆布袋拎回船上。",
    "傍晚四点半，雨丝稀稀拉拉落下来，敲在棚顶上沙沙作响。老梁把门外的铁皮推车推回屋檐下，用帆布罩盖住新到的镀锌链条。阿顺坐在灯下核对当天的进出货台账，把每一笔现金收据和欠条按日期夹进硬壳文件夹。",
    "收工前还有最后一项例行检查：关掉空压机总闸，放干储气罐底部的冷凝水，再把电焊机电缆一圈圈盘整齐挂上挂钩。铁门落锁时发出清脆的咔哒声，巷子里的路灯刚好亮起，把湿漉漉的水泥地面映得发亮。",
)

_CHAPTER_HEADERS: Tuple[Tuple[str, str, str], ...] = (
    ("ch01.txt", "第1章：2024年4月2日，海港五金维修社迎来早潮后的第一批修船活儿。", "清晨"),
    ("ch02.txt", "第2章：2024年4月6日，冷库试机前的备件清点与油路检修顺次展开。", "上午"),
    ("ch03.txt", "第3章：2024年4月12日，码头完成季度盘点，新一批船用零件入库归档。", "午后"),
)


def generate_clean_longform_book(seed: int = 1) -> List[Tuple[str, str]]:
    """Generate 3 original clean chapters, each guaranteed >= 2,000 visible Chinese chars."""
    chapters: List[Tuple[str, str]] = []
    n_pool = len(_SCENE_PARAGRAPHS)
    for idx, (fname, header, period) in enumerate(_CHAPTER_HEADERS):
        parts: List[str] = [header]
        cursor = (seed * 3 + idx * 5) % n_pool
        round_no = 0
        while count_visible_chars("\n\n".join(parts)) < MIN_LONGFORM_CHAPTER_CHARS + 120:
            para = _SCENE_PARAGRAPHS[cursor % n_pool]
            if round_no > 0:
                para = f"到了{period}第{round_no + 1}轮巡检时，{para}"
            parts.append(para)
            cursor += 1
            if cursor % n_pool == (seed * 3 + idx * 5) % n_pool:
                round_no += 1
        chapters.append((fname, "\n\n".join(parts) + "\n"))
    return chapters


def _inject_at(chapters: List[Tuple[str, str]], ch_idx: int, snippet: str, at_top: bool = False) -> List[Tuple[str, str]]:
    out = list(chapters)
    fname, text = out[ch_idx]
    if at_top:
        lines = text.splitlines()
        out[ch_idx] = (fname, lines[0] + "\n\n" + snippet + "\n\n" + "\n".join(lines[1:]) + "\n")
    else:
        out[ch_idx] = (fname, text.rstrip() + "\n\n" + snippet + "\n")
    return out


def _case_timeline_regression(base: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
    out = list(base)
    fname, text = out[2]
    out[2] = (fname, text.replace("2024年4月12日", "2024年4月3日", 1))
    return out


def _case_underage_driving(base: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
    out = _inject_at(base, 0, "那天下午阿顺独自开车上高速去市里拉货，方向盘握得稳稳当当。")
    fname3, text3 = out[2]
    out[2] = (fname3, text3.replace("2024年4月12日", "2024年9月12日", 1))
    return _inject_at(out, 2, "2024年9月12日这天，阿顺才刚满十八岁，合作社大伙儿凑钱给他买了只蛋糕。")


def _case_valuation_scale_jump(base: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
    return _inject_at(
        base,
        1,
        "合作社下属的冷链配货站刚刚拿到2000万人民币投后估值，可同一份招商册子末尾却写着15000万投后估值。",
    )


def _case_store_status_conflict(base: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
    return _inject_at(
        base,
        1,
        "台账上明写着第8家直营店仍在筹备中、尚未开业，可下一页报表又把8家直营店在营运转的流水算了进去。",
    )


def _case_store_ledger_regression(base: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
    out = _inject_at(base, 0, "镇上冷链合作社的第10家直营店已经正式挂牌收货。")
    return _inject_at(out, 2, "季度复盘材料里却写着原本6家门面维持周转，前后未交代任何撤店。")


def _case_prop_wardrobe_shift(base: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
    return _inject_at(
        base,
        1,
        "老梁披着藏青夹克走进仓库，转到货架背面清点完清单出来，身上穿着的已是厚实的黑色羽绒服。",
    )


FaultSpec = Tuple[str, Callable[[List[Tuple[str, str]]], List[Tuple[str, str]]], List[str], bool]

FAULT_SPECS: Tuple[FaultSpec, ...] = (
    ("inject_timeline_regression", _case_timeline_regression, ["timeline_conflict"], True),
    ("inject_underage_driving", _case_underage_driving, ["underage_action_conflict"], True),
    ("inject_valuation_scale_jump", _case_valuation_scale_jump, ["valuation_scale_conflict"], True),
    ("inject_store_status_conflict", _case_store_status_conflict, ["store_status_conflict"], True),
    ("inject_store_ledger_regression", _case_store_ledger_regression, ["store_ledger_regression"], True),
    ("inject_prop_wardrobe_shift", _case_prop_wardrobe_shift, ["prop_or_wardrobe_shift"], False),
)


def _eval_book(
    case_id: str,
    chapters: List[Tuple[str, str]],
    expected_types: List[str],
    expected_strict: bool,
) -> Dict[str, Any]:
    char_counts = [count_visible_chars(txt) for _, txt in chapters]
    with tempfile.TemporaryDirectory() as td:
        for fname, txt in chapters:
            Path(td, fname).write_text(txt, encoding="utf-8")
        report = pipeline.run_pipeline_check(chapters_dir=td, strict_ledgers=True)
    summary = report["summary"]
    issues = (report.get("memory") or {}).get("issues") or []
    detected_types = sorted({str(it.get("type", "")) for it in issues if it.get("type")})
    actual_strict = bool(summary["strict_failed"])
    core_reviews = int(summary["core_review_files"])
    exact_match = set(expected_types).issubset(set(detected_types))
    no_unexpected = set(detected_types) == set(expected_types)
    passed = (
        min(char_counts) >= MIN_LONGFORM_CHAPTER_CHARS
        and core_reviews == 0
        and actual_strict == expected_strict
        and exact_match
        and no_unexpected
    )
    return {
        "id": case_id,
        "chapter_count": len(chapters),
        "min_chapter_chars": min(char_counts),
        "total_chars": sum(char_counts),
        "expected_strict_fail": expected_strict,
        "actual_strict_fail": actual_strict,
        "expected_issue_types": expected_types,
        "detected_issue_types": detected_types,
        "exact_type_hit": exact_match,
        "passed": passed,
    }


def run_fault_injection_suite(seed: int = 1) -> Dict[str, Any]:
    """Run clean 2,000+ char control plus all 6 programmatic fault-injection cases."""
    t0 = time.perf_counter()
    base = generate_clean_longform_book(seed=seed)
    results: List[Dict[str, Any]] = [_eval_book("clean_2k_control", base, [], False)]
    for case_id, fn, exp_types, exp_strict in FAULT_SPECS:
        results.append(_eval_book(case_id, fn(base), exp_types, exp_strict))

    injected = results[1:]
    exact_hits = sum(1 for r in injected if r["exact_type_hit"])
    clean_cases = [r for r in results if not r["expected_strict_fail"]]
    fps = sum(1 for r in clean_cases if r["actual_strict_fail"])
    passed_all = all(r["passed"] for r in results)

    return {
        "schema_version": "1.0",
        "cases": len(results),
        "chapters": sum(r["chapter_count"] for r in results),
        "min_chapter_chars": min(r["min_chapter_chars"] for r in results),
        "total_chars": sum(r["total_chars"] for r in results),
        "exact_type_recall": round(exact_hits / len(injected), 4) if injected else 1.0,
        "fpr": round(fps / len(clean_cases), 4) if clean_cases else 0.0,
        "gate_passed": passed_all,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        "results": results,
    }
