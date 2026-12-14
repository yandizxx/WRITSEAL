#!/usr/bin/env python3
"""Zero-dependency deterministic fiction memory extractor & consistency checker (v8.2.4).

Strictly rule-based extraction from chapter text (zero LLM hallucination).
Anything requiring deep implicit coreference or unstated world semantics is
explicitly marked in `limitations` rather than fabricated.

Subcommands:
  extract --dir <chapters_dir> --out <memory.json>
  check   --memory <memory.json> [--json]
"""

import argparse
import datetime
import glob
import json
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

if __package__:
    from .config_loader import get_package_version
else:
    from config_loader import get_package_version

APP_VERSION: str = f"v{get_package_version()}"

COMMON_SURNAMES = "林陈周王李张赵刘孙吴郑黄徐朱马胡郭何高罗梁宋谢唐韩曹许邓萧冯程袁沈曾彭吕苏卢蒋蔡贾丁魏薛叶阎余潘杜戴夏钟汪田任姜范方石姚谭廖邹熊金陆郝孔白崔康毛邱秦江史顾侯邵孟龙万段雷钱汤尹黎易常武乔贺赖龚文楚裴严陶鲁韦傅莫霍凌温庄季童颜梅盛齐穆倪殷毕鲍柳俞苗葛庞纪舒屈祝阮蓝骆樊虞柯杭洪邢甄靳焦仲仇詹司蒲卓蒙翟姬桑桂晏柴艾耿寇聂辛饶游"

# Explicit dialogue/action subject name patterns (2-3 chars starting with common surname or 老/小/阿 + surname)
NAME_WITH_ACTION_RE = re.compile(
    rf"(?<![一-龥])([{COMMON_SURNAMES}][一-龥]{{1,2}})(?:说|道|问|答|站|坐|走|推开|把|拿|盯|看|摸|回|在|将|递|接|笑|叹|摇|点|转身|靠|蹲|提)"
)
TITLE_NAME_RE = re.compile(rf"(?<![一-龥])((?:老|小|阿)[{COMMON_SURNAMES}]|[{COMMON_SURNAMES}](?:伯|叔|姨|姐|哥|总|先生|小姐|老师|主任|局长))")
VOCATIVE_RE = re.compile(rf"[「“\"]([{COMMON_SURNAMES}][一-龥]{{1,2}})[，,！!]")

STOP_NAMES = {
    "林里", "林间", "林中", "心里", "心中", "时候", "时间", "地方", "东西", "什么", "怎么",
    "但是", "然而", "于是", "因此", "所以", "如果", "虽然", "已经", "没有", "不是", "只是",
    "公证", "码头", "街角", "会议", "公司", "房间", "门口", "前台", "文件", "协议", "账本",
    "雨水", "路灯", "电车", "大衣", "口袋", "火柴", "烟盒", "皮鞋", "窗帘", "茶会", "荒原",
    "厨房", "饭桌", "饺子", "红烧", "老花", "老屋", "老城", "老手", "老太", "老爷", "小子",
}

DATE_RE = re.compile(r"(?:(\d{4})年)?(\d{1,2})月(\d{1,2})日")
TIME_ANCHOR_RE = re.compile(r"((?:\d{4}年)?\d{1,2}月\d{1,2}日(?:清晨|上午|中午|下午|傍晚|午夜|夜晚)?|次日|三天后|两天后|一周后|次年|清晨|傍晚|午夜)")

TRACKED_ITEMS = [
    "铜袖扣", "银袖扣", "袖扣", "船票", "半张船票", "账本", "钥匙", "怀表",
    "信封", "钢笔", "戒指", "工牌", "雨伞", "火柴", "烟盒", "皮鞋", "证物袋", "订书机",
]

FORESHADOW_CUE_RE = re.compile(r"以后总有用处|总有用处|暗藏|不知为何|伏笔|奇怪的是|为什么[^。！？\n]{1,20}[？?]|藏进|留着")

# Setting numeric/attribute declarations like "公证处共有三层" / "公证处共有五层"
CN_NUM_MAP = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
SETTING_FLOOR_RE = re.compile(r"([一-龥]{2,6})(?:共有|有)([一二两三四五六七八九十\d]+)(层|楼|间|名|位|年|座)")

HONORIFIC_PREFIXES = ("老", "小", "阿")
TITLE_SUFFIXES = ("总", "叔", "伯", "姨", "姐", "哥", "董", "导", "师", "工", "先生", "小姐", "老师", "主任", "局长")
NAME_VERB_TAILS = set("半站走说笑看点抬低转递接推拉坐听问回摇皱把从在的了着也都仍没不又刚正轻缓静微")

CN_DIGIT_MAP = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_MONTH_MAP = {"正": 1, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11, "冬": 11, "十二": 12, "腊": 12, "元": 1}

YEAR_MONTH_RE = re.compile(r"(?:(19\d{2}|20\d{2}|[一二][零〇一二三四五六七八九]{3})\s*[年\s·：:\-]?\s*)?(十[一二]|[一二三四五六七八九十冬腊正元]|\d{1,2})\s*月")
VALUATION_RE = re.compile(r"([一二两三四五六七八九十百千万多余\d\.]+)\s*万\s*(?:美金|美元|元|人民币)?\s*(?:高?估值|投后估值|投前估值)")
PHASE_RE = re.compile(r"([一二两三四五六七八九十\d]+)期(?:扩容|节点|采购|备忘录|工程|项目)")
COUNTDOWN_3D_RE = re.compile(r"(?:还有|只剩|差)\s*(?:三|3)\s*天")
BIRTHDAY_18_RE = re.compile(r"满十八岁|十八岁生日|十八岁前夜")
DRIVING_ACTION_RE = re.compile(r"(?:我|他|她)开车|独自(?:开车|驾驶)|跑高速|上高速|方向盘")
HEIGHT_RE = re.compile(r"一米[五六七八九][一二三四五六七八九十零]|1[5-9]\d\s*(?:cm|厘米)")
TEMPLATE_MOTIFS = ("薄唇轻抿", "喉结滚动", "眼尾泛红")

PENDING_STORE_RE = re.compile(r"(?:第)?([一二两三四五六七八九十\d]+)(?:号店|家(?:直营)?店)[^。\n]{0,35}(?:尚未动工|毛坯|尚未开业|未开业|筹备中|下周[^。\n]{0,18}配好)")
ACTIVE_STORE_RE = re.compile(r"([一二两三四五六七八九十\d]+)家(?:[一-龥]{0,5})?(?:门店|直营店|店)(?=[^。\n]{0,40}(?:跑过|流水|营收|入库|在营|运转|吞吐))")
ESTABLISHED_STORE_RE = re.compile(r"(?:第([一二两三四五六七八九十\d]+)家(?:直营)?店|([一二两三四五六七八九十\d]+)号店)")
BASELINE_STORE_RE = re.compile(r"原本([一二两三四五六七八九十\d]+)家")
SWAP_CUE_RE = re.compile(r"换了件|换上|换回|回屋换|回房换|双机|两台相机")
OUTERWEAR_TYPES = (("夹克", re.compile(r"夹克")), ("冲锋衣/硬壳外套", re.compile(r"冲锋衣|硬壳外套")), ("羽绒服", re.compile(r"羽绒服")), ("风衣", re.compile(r"风衣")), ("大衣", re.compile(r"大衣")))
CAMERA_TYPES = (("微单", re.compile(r"微单")), ("胶片机", re.compile(r"胶片机")), ("单反", re.compile(r"单反")), ("拍立得", re.compile(r"拍立得")))




def _read(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("gb18030")


def _parse_num(s: str) -> int:
    if s.isdigit():
        return int(s)
    val = _parse_cn_number(s)
    return int(val) if val > 0 else -1


def _extract_chapter_characters(
    text: str, ch_idx: int, characters: Dict[str, Dict[str, object]]
) -> None:
    ch_chars = set()
    for rx in (NAME_WITH_ACTION_RE, TITLE_NAME_RE, VOCATIVE_RE):
        for m in rx.finditer(text):
            cand = m.group(1)
            if len(cand) == 3 and cand[-1] in NAME_VERB_TAILS:
                cand = cand[:2]
            if cand not in STOP_NAMES and len(cand) >= 2:
                ch_chars.add(cand)
    for name in sorted(ch_chars):
        if name not in characters:
            characters[name] = {"first_chapter": ch_idx, "chapters": [], "co_occurs_with": []}
        if ch_idx not in characters[name]["chapters"]:
            characters[name]["chapters"].append(ch_idx)
    for name in ch_chars:
        others = sorted(ch_chars - {name})
        characters[name]["co_occurs_with"] = sorted(set(characters[name]["co_occurs_with"]) | set(others))


def _extract_chapter_timeline(
    text: str, ch_idx: int, fname: str, ch_title: str, timeline: List[Dict[str, object]]
) -> None:
    for m in TIME_ANCHOR_RE.finditer(text):
        anchor = m.group(1)
        dm = DATE_RE.search(anchor)
        iso_date = None
        date_tuple = None
        if dm:
            yr = int(dm.group(1)) if dm.group(1) else None
            mo, dy = int(dm.group(2)), int(dm.group(3))
            try:
                datetime.date(yr if yr is not None else 2000, mo, dy)
                iso_date = f"{yr:04d}-{mo:02d}-{dy:02d}" if yr is not None else f"????-{mo:02d}-{dy:02d}"
                date_tuple = [yr, mo, dy]
            except ValueError:
                pass
        left = max(text.rfind("\n", 0, m.start()), text.rfind("。", 0, m.start())) + 1
        cands = [r for r in (text.find("\n", m.end()), text.find("。", m.end())) if r != -1]
        right = min(cands) + 1 if cands else len(text)
        timeline.append(
            {
                "chapter": ch_idx,
                "file": fname,
                "chapter_title": ch_title,
                "anchor": anchor,
                "iso_date": iso_date,
                "date_tuple": date_tuple,
                "event": text[left:right].strip(),
            }
        )


_ENT_PREFIX_STRIP_RE = re.compile(r"^(?:发现|看到|得知|原来|其实|听闻|走进|离开|来到|到了|听说|记得|查明|确认|这栋|这座|那栋|那座)")
_PAYOFF_NEG_RE = re.compile(r"(?:没再提起|从未再提|没有再提|未再提及|始终没提|始终未提|再也没提|忘了)")
_CN_NUM_CLEAN_RE = re.compile(r"[多余来约近左右\s]")
_CJK_LINEWRAP_RE = re.compile(r"(?<=[一-龥\d])\n(?=[一-龥\d])")
_SENT_SPLIT_NM_RE = re.compile(r"[\n。！？!?]")


def _extract_chapter_items_and_cues(
    text: str,
    lines: List[str],
    ch_idx: int,
    fname: str,
    items: Dict[str, Dict[str, object]],
    foreshadowing: List[Dict[str, object]],
    settings: List[Dict[str, object]],
) -> None:
    for it in TRACKED_ITEMS:
        if it in text:
            if it not in items:
                items[it] = {"first_chapter": ch_idx, "chapters": [], "mentions": 0}
            if ch_idx not in items[it]["chapters"]:
                items[it]["chapters"].append(ch_idx)
            items[it]["mentions"] = int(items[it]["mentions"]) + text.count(it)

    for ln in lines:
        if FORESHADOW_CUE_RE.search(ln):
            foreshadowing.append(
                {
                    "chapter": ch_idx,
                    "file": fname,
                    "cue_sentence": ln,
                    "linked_items": [it for it in TRACKED_ITEMS if it in ln],
                    "status": "open",
                    "payoff_chapters": [],
                }
            )

    for m in SETTING_FLOOR_RE.finditer(text):
        ent, raw_num, unit = m.group(1), m.group(2), m.group(3)
        ent = _ENT_PREFIX_STRIP_RE.sub("", ent)
        if len(ent) < 2:
            continue
        settings.append(
            {
                "chapter": ch_idx,
                "file": fname,
                "entity": ent,
                "attribute": unit,
                "value": _parse_num(raw_num),
                "raw": m.group(0),
            }
        )


def _resolve_foreshadowing_payoffs(
    foreshadowing: List[Dict[str, object]],
    items: Dict[str, Dict[str, object]],
    chapter_sents: Dict[int, List[str]],
) -> None:
    neg_re = _PAYOFF_NEG_RE
    for fs in foreshadowing:
        ch_set = int(fs["chapter"])
        linked = sorted(fs["linked_items"], key=len, reverse=True)
        if not linked:
            continue
        primary = linked[0]
        later = [
            c
            for c in items.get(primary, {}).get("chapters", [])
            if c > ch_set and any(primary in s and not neg_re.search(s) for s in chapter_sents.get(c, []))
        ]
        if later:
            fs["status"] = "paid_off"
            fs["payoff_chapters"] = later


def _is_honorific_or_title(name: str) -> bool:
    return name.startswith(HONORIFIC_PREFIXES) or name.endswith(TITLE_SUFFIXES)


def _parse_cn_number(raw: str) -> float:
    cleaned = _CN_NUM_CLEAN_RE.sub("", raw)
    if not cleaned:
        return -1.0
    try:
        return float(cleaned)
    except ValueError:
        pass
    total, section, cur, last_unit = 0.0, 0.0, 0.0, 1.0
    small_units = {"十": 10.0, "百": 100.0, "千": 1000.0}
    for ch in cleaned:
        if ch in CN_DIGIT_MAP:
            cur = float(CN_DIGIT_MAP[ch])
        elif ch in small_units:
            u = small_units[ch]
            section += (cur if cur > 0 else 1.0) * u
            cur, last_unit = 0.0, u
        elif ch == "万":
            section = (section + cur) if (section > 0 or cur > 0) else 1.0
            total += section * 10000.0
            section, cur, last_unit = 0.0, 0.0, 10000.0
        else:
            return -1.0
    if cur > 0 and last_unit >= 100.0 and len(cleaned) >= 2 and cleaned[-2] in ("百", "千", "万"):
        cur *= last_unit / 10.0
    return total + section + cur


def _extract_chapter_ym(text: str, last_year: Optional[int]) -> Tuple[Optional[int], Optional[int]]:
    head = text[:260]
    def _pick(region: str, require_year: bool = False) -> Tuple[Optional[int], Optional[int]]:
        for m in YEAR_MONTH_RE.finditer(region):
            if require_year and not m.group(1):
                continue
            mo_raw = m.group(2)
            mo = int(mo_raw) if mo_raw.isdigit() else CN_MONTH_MAP.get(mo_raw)
            if mo is None or not (1 <= mo <= 12):
                continue
            if m.group(1):
                y_raw = m.group(1)
                yr = int(y_raw) if y_raw.isdigit() else int("".join(str(CN_DIGIT_MAP.get(c, 0)) for c in y_raw))
            else:
                yr = last_year
            return yr, mo
        return None, None
    yr, mo = _pick(head, require_year=True)
    if mo is not None:
        return yr, mo
    yr, mo = _pick(head, require_year=False)
    if mo is not None:
        # Also allow explicit 202x/current-era year later in chapter only if no year in head and year >= (last_year or 2000)
        if yr == last_year:
            byr, bmo = _pick(text, require_year=True)
            if byr is not None and (last_year is None or abs(byr - last_year) <= 5):
                return byr, bmo
        return yr, mo
    yr, mo = _pick(text, require_year=True)
    return (yr, mo) if mo is not None else (last_year, None)


def _extract_chapter_ledgers(
    text: str, ch_idx: int, fname: str, ledgers: Dict[str, List[Dict[str, object]]]
) -> None:
    text = _CJK_LINEWRAP_RE.sub("", text)
    for m in VALUATION_RE.finditer(text):
        val = _parse_cn_number(m.group(1))
        if val > 0:
            ledgers["valuations"].append({"chapter": ch_idx, "file": fname, "value_wan": val, "raw": m.group(0)})
    for m in PHASE_RE.finditer(text):
        val = _parse_cn_number(m.group(1))
        if val > 0:
            ledgers["phases"].append({"chapter": ch_idx, "file": fname, "phase": int(val), "raw": m.group(0)})
    for m in COUNTDOWN_3D_RE.finditer(text):
        win = text[max(0, m.start() - 120):min(len(text), m.end() + 180)]
        if "后天" in win:
            ledgers["countdowns"].append({"chapter": ch_idx, "file": fname, "raw": win.strip()[:80]})
            break


def _extract_chapter_age_events(
    text: str, ch_idx: int, fname: str, ym: Tuple[Optional[int], Optional[int]], age_events: List[Dict[str, object]]
) -> None:
    yr, mo = ym
    bm = BIRTHDAY_18_RE.search(text)
    if bm and yr is not None and mo is not None:
        age_events.append({"kind": "18th_birthday", "chapter": ch_idx, "file": fname, "year": yr, "month": mo, "raw": bm.group(0)})
    dm = DRIVING_ACTION_RE.search(text)
    if dm and yr is not None and mo is not None:
        age_events.append({"kind": "driving", "chapter": ch_idx, "file": fname, "year": yr, "month": mo, "raw": dm.group(0)})


def _extract_chapter_motifs(text: str, ch_idx: int, motifs: Dict[str, Dict[str, object]]) -> None:
    found: List[str] = [m.group(0) for m in HEIGHT_RE.finditer(text)]
    for tpl in TEMPLATE_MOTIFS:
        cnt = text.count(tpl)
        if cnt:
            found.extend([tpl] * cnt)
    for token in found:
        entry = motifs.setdefault(token, {"total": 0, "chapters": []})
        entry["total"] = int(entry["total"]) + 1
        if ch_idx not in entry["chapters"]:
            entry["chapters"].append(ch_idx)


def _check_name_variants(mem: Dict[str, object], issues: List[Dict[str, object]]) -> None:
    names = sorted(mem.get("characters", {}).keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            if _is_honorific_or_title(a) or _is_honorific_or_title(b):
                continue
            if len(a) == len(b) and len(a) >= 2 and a[0] == b[0]:
                if sum(1 for x, y in zip(a, b) if x != y) == 1:
                    issues.append({
                        "type": "name_variant",
                        "severity": "warning",
                        "detail": f"疑似人名笔误/变体：「{a}」(第{mem['characters'][a]['chapters']}章) vs 「{b}」(第{mem['characters'][b]['chapters']}章)",
                    })


def _check_ledgers(mem: Dict[str, object], issues: List[Dict[str, object]], ledger_sev: str = "warning") -> None:
    ledgers = mem.get("ledgers")
    if not isinstance(ledgers, dict):
        return
    val_by_ch: Dict[int, List[Dict[str, object]]] = {}
    for v in ledgers.get("valuations", []):
        val_by_ch.setdefault(int(v["chapter"]), []).append(v)
    for ch, vals in val_by_ch.items():
        if len(vals) >= 2:
            lo = min(vals, key=lambda x: float(x["value_wan"]))
            hi = max(vals, key=lambda x: float(x["value_wan"]))
            if float(hi["value_wan"]) / max(float(lo["value_wan"]), 0.01) >= 5.0:
                issues.append({
                    "type": "valuation_scale_conflict",
                    "severity": ledger_sev,
                    "detail": f"第{ch}章估值口径相差≥5倍：「{lo['raw']}」 vs 「{hi['raw']}」，疑似混淆融资金额与投后估值",
                })
    ph_by_ch: Dict[int, Dict[int, str]] = {}
    for p in ledgers.get("phases", []):
        ph_by_ch.setdefault(int(p["chapter"]), {})[int(p["phase"])] = str(p["raw"])
    for ch, pmap in ph_by_ch.items():
        if len(pmap) >= 2:
            pairs = " vs ".join(f"「{pmap[k]}」" for k in sorted(pmap))
            issues.append({
                "type": "intra_chapter_phase_conflict",
                "severity": ledger_sev,
                "detail": f"第{ch}章同章项目期数打架：{pairs}",
            })
    for cd in ledgers.get("countdowns", []):
        issues.append({
            "type": "countdown_math_conflict",
            "severity": ledger_sev,
            "detail": f"第{cd['chapter']}章倒计时算术矛盾（同场景混用「还有三天」与「后天」）：{cd['raw']}",
        })


def _check_age_events(mem: Dict[str, object], issues: List[Dict[str, object]], ledger_sev: str = "warning") -> None:
    events = mem.get("age_events")
    if not isinstance(events, list):
        return
    bdays = [e for e in events if e.get("kind") == "18th_birthday"]
    drives = [e for e in events if e.get("kind") == "driving"]
    if not bdays or not drives:
        return
    b = bdays[0]
    b_ym = (int(b["year"]), int(b["month"]))
    for d in drives:
        d_ym = (int(d["year"]), int(d["month"]))
        if d_ym < b_ym:
            issues.append({
                "type": "underage_action_conflict",
                "severity": ledger_sev,
                "detail": (
                    f"年龄与现实常识冲突：第{d['chapter']}章({d_ym[0]}年{d_ym[1]}月)出现驾驶行为「{d['raw']}」，"
                    f"但第{b['chapter']}章({b_ym[0]}年{b_ym[1]}月)才「{b['raw']}」"
                ),
            })


def _check_motifs(mem: Dict[str, object], issues: List[Dict[str, object]]) -> None:
    motifs = mem.get("motifs")
    if not isinstance(motifs, dict):
        return
    for token, info in sorted(motifs.items()):
        total = int(info.get("total", 0))
        chs = info.get("chapters", [])
        if total >= 3 and len(chs) >= 2:
            issues.append({
                "type": "motif_repetition",
                "severity": "warning",
                "detail": f"设定卡/母题跨章高频复读：「{token}」共出现 {total} 次（第{chs}章），建议去重",
            })


def _extract_chapter_store_and_props(
    text: str, ch_idx: int, fname: str, ledgers: Dict[str, List[Dict[str, object]]]
) -> None:
    norm = _CJK_LINEWRAP_RE.sub("", text)
    for m in PENDING_STORE_RE.finditer(norm):
        val = int(_parse_cn_number(m.group(1)))
        if val > 0:
            ledgers["pending_stores"].append({"chapter": ch_idx, "file": fname, "num": val, "raw": m.group(0)[:40]})
    for m in ACTIVE_STORE_RE.finditer(norm):
        val = int(_parse_cn_number(m.group(1)))
        if val > 0:
            ledgers["active_stores"].append({"chapter": ch_idx, "file": fname, "num": val, "raw": m.group(0)})
    for m in ESTABLISHED_STORE_RE.finditer(norm):
        raw_n = m.group(1) or m.group(2)
        val = int(_parse_cn_number(raw_n))
        if val > 0:
            ledgers["established_stores"].append({"chapter": ch_idx, "num": val, "raw": m.group(0)})
    for m in BASELINE_STORE_RE.finditer(norm):
        val = int(_parse_cn_number(m.group(1)))
        if val > 0:
            ledgers["baseline_stores"].append({"chapter": ch_idx, "num": val, "raw": m.group(0)})
    if not SWAP_CUE_RE.search(norm):
        for cat, group in (("外套", OUTERWEAR_TYPES), ("摄影器材", CAMERA_TYPES)):
            seen = [lbl for lbl, rx in group if rx.search(norm)]
            if len(seen) >= 2:
                ledgers["prop_shifts"].append({"chapter": ch_idx, "category": cat, "items": seen})


def _check_store_and_props(mem: Dict[str, object], issues: List[Dict[str, object]], ledger_sev: str = "warning") -> None:
    ledgers = mem.get("ledgers")
    if not isinstance(ledgers, dict):
        return
    pend_by_ch: Dict[int, List[Dict[str, object]]] = {}
    for p in ledgers.get("pending_stores", []):
        pend_by_ch.setdefault(int(p["chapter"]), []).append(p)
    for a in ledgers.get("active_stores", []):
        ch, n = int(a["chapter"]), int(a["num"])
        for p in pend_by_ch.get(ch, []):
            if int(p["num"]) == n:
                issues.append({
                    "type": "store_status_conflict",
                    "severity": ledger_sev,
                    "detail": f"第{ch}章门店状态矛盾：「{p['raw']}」尚未开业，同章却称「{a['raw']}」已参与运营",
                })
                break
    est_max_by_ch: Dict[int, int] = {}
    for e in ledgers.get("established_stores", []):
        ch, n = int(e["chapter"]), int(e["num"])
        est_max_by_ch[ch] = max(est_max_by_ch.get(ch, 0), n)
    for b in ledgers.get("baseline_stores", []):
        ch, bn = int(b["chapter"]), int(b["num"])
        prev_max = max((v for k, v in est_max_by_ch.items() if k < ch), default=0)
        if prev_max > bn:
            issues.append({
                "type": "store_ledger_regression",
                "severity": ledger_sev,
                "detail": f"跨章门店基数遗漏：前文已设第{prev_max}家店，第{ch}章盘点却称「{b['raw']}」",
            })
    for ps in ledgers.get("prop_shifts", []):
        issues.append({
            "type": "prop_or_wardrobe_shift",
            "severity": "warning",
            "detail": f"第{ps['chapter']}章同章{ps['category']}无换场交代突变：{' vs '.join(ps['items'])}（请核对是否漏写换装/双机）",
        })


def extract_memory(
    chapters_dir: str,
    chapters_data: Optional[List[Tuple[str, str]]] = None,
) -> Dict[str, object]:
    if __package__:
        from .chapter_discovery import count_visible_chars, discover_chapters
    else:
        from chapter_discovery import count_visible_chars, discover_chapters  # type: ignore
    if chapters_data is None:
        files = discover_chapters(chapters_dir, require_non_empty=True)
        loaded_chapters = [(os.path.basename(fp), _read(fp)) for fp in files]
    else:
        if not chapters_data:
            raise FileNotFoundError(f"目录内未找到有效章节文件: {chapters_dir}")
        loaded_chapters = list(chapters_data)
    characters: Dict[str, Dict[str, object]] = {}
    timeline: List[Dict[str, object]] = []
    items: Dict[str, Dict[str, object]] = {}
    foreshadowing: List[Dict[str, object]] = []
    settings: List[Dict[str, object]] = []
    ledgers: Dict[str, List[Dict[str, object]]] = {"valuations": [], "phases": [], "countdowns": [], "pending_stores": [], "active_stores": [], "established_stores": [], "baseline_stores": [], "prop_shifts": []}
    age_events: List[Dict[str, object]] = []
    motifs: Dict[str, Dict[str, object]] = {}
    last_year: Optional[int] = None
    chapter_sents: Dict[int, List[str]] = {}
    total_visible_chars = 0

    for ch_idx, (fname, text) in enumerate(loaded_chapters, 1):
        total_visible_chars += count_visible_chars(text)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        chapter_sents[ch_idx] = [s.strip() for s in _SENT_SPLIT_NM_RE.split(text) if s.strip()]
        ch_title = lines[0] if lines else fname

        _extract_chapter_characters(text, ch_idx, characters)
        _extract_chapter_timeline(text, ch_idx, fname, ch_title, timeline)
        _extract_chapter_items_and_cues(text, lines, ch_idx, fname, items, foreshadowing, settings)
        ym = _extract_chapter_ym(text, last_year)
        if ym[0] is not None:
            last_year = ym[0]
        _extract_chapter_ledgers(text, ch_idx, fname, ledgers)
        _extract_chapter_store_and_props(text, ch_idx, fname, ledgers)
        _extract_chapter_age_events(text, ch_idx, fname, ym, age_events)
        _extract_chapter_motifs(text, ch_idx, motifs)

    if total_visible_chars == 0:
        raise ValueError(f"章节目录所有文件均为空白（0 字）: {chapters_dir}")
    _resolve_foreshadowing_payoffs(foreshadowing, items, chapter_sents)

    return {
        "version": APP_VERSION,
        "source_dir": os.path.basename(os.path.abspath(chapters_dir)),
        "chapter_count": len(loaded_chapters),
        "characters": characters,
        "timeline": timeline,
        "items": items,
        "foreshadowing": foreshadowing,
        "settings": settings,
        "ledgers": ledgers,
        "age_events": age_events,
        "motifs": motifs,
        "limitations": [
            "未实现: 隐式代词共指消解（如未点名的「他/她」归属）",
            "未实现: 复杂语义关系推理（如隐藏血缘、暗恋或未明写的派系立场）",
            "未实现: 无显性日期/序数词支撑的隐式时间线推演",
        ],
    }

def check_consistency(mem: Dict[str, object], strict_ledgers: bool = False) -> Dict[str, object]:
    issues: List[Dict[str, object]] = []

    # 1. Character name variants (v8.4: honorific/title-safe)
    _check_name_variants(mem, issues)

    # 2. Timeline conflicts (supports both YYYY年M月D日 and yearless M月D日 with cross-year wrap)
    dated = [t for t in mem.get("timeline", []) if t.get("iso_date")]
    for prev, curr in zip(dated, dated[1:]):
        p_t = prev.get("date_tuple")
        c_t = curr.get("date_tuple")
        is_backward = False
        if p_t and c_t:
            py, pm, pd = p_t
            cy, cm, cd = c_t
            if py is not None and cy is not None:
                is_backward = (cy, cm, cd) < (py, pm, pd)
            else:
                if (cm, cd) < (pm, pd):
                    # Natural year rollover (e.g. 12月28日 -> 1月3日) is NOT treated as regression
                    if not (pm >= 11 and cm <= 2):
                        is_backward = True
        else:
            is_backward = str(curr["iso_date"]) < str(prev["iso_date"])
        if is_backward:
            issues.append(
                {
                    "type": "timeline_conflict",
                    "severity": "error",
                    "detail": (
                        f"时间线倒退/矛盾：第{prev['chapter']}章({prev['iso_date']}) → "
                        f"第{curr['chapter']}章({curr['iso_date']})，如非刻意倒叙请核对日期"
                    ),
                }
            )

    # 3. Unresolved foreshadowing
    for fs in mem.get("foreshadowing", []):
        if fs.get("status") == "open":
            issues.append(
                {
                    "type": "unresolved_foreshadowing",
                    "severity": "warning",
                    "detail": f"第{fs['chapter']}章伏笔未在后续章节回收：{fs['cue_sentence']}",
                }
            )

    # 4. Setting conflicts (same entity + same unit with different numeric values)
    seen_settings: Dict[Tuple[str, str], Dict[str, object]] = {}
    for st in mem.get("settings", []):
        key = (str(st["entity"]), str(st["attribute"]))
        if key in seen_settings and seen_settings[key]["value"] != st["value"]:
            prev = seen_settings[key]
            issues.append(
                {
                    "type": "setting_conflict",
                    "severity": "error",
                    "detail": (
                        f"设定数值冲突：「{prev['raw']}」(第{prev['chapter']}章) vs "
                        f"「{st['raw']}」(第{st['chapter']}章)"
                    ),
                }
            )
        else:
            seen_settings[key] = st

    # 5-7. v8.4 ledgers, age/commonsense & motif repetition
    ledger_sev = "error" if strict_ledgers else "warning"
    _check_ledgers(mem, issues, ledger_sev=ledger_sev)
    _check_store_and_props(mem, issues, ledger_sev=ledger_sev)
    _check_age_events(mem, issues, ledger_sev=ledger_sev)
    _check_motifs(mem, issues)

    return {
        "issue_count": len(issues),
        "error_count": sum(1 for i in issues if i["severity"] == "error"),
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "issues": issues,
    }


def cmd_extract(args: argparse.Namespace) -> int:
    if not os.path.isdir(args.dir):
        print(f"Error: chapters directory not found or not a directory: {args.dir}", file=sys.stderr)
        return 2
    try:
        mem = extract_memory(args.dir)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(mem, f, ensure_ascii=False, indent=2)
    except (FileNotFoundError, ValueError, OSError, UnicodeDecodeError) as exc:
        print(f"Error: failed to extract memory: {exc}", file=sys.stderr)
        return 2
    print(
        f"Extracted memory from {mem['chapter_count']} chapters -> {args.out} "
        f"(chars={len(mem['characters'])}, timeline={len(mem['timeline'])}, "
        f"items={len(mem['items'])}, foreshadowing={len(mem['foreshadowing'])}, settings={len(mem['settings'])})"
    )
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    try:
        mem = json.loads(_read(args.memory))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"Error: cannot load memory JSON ({args.memory}): {exc}", file=sys.stderr)
        return 2
    if not isinstance(mem, dict):
        print(f"Error: memory JSON root must be an object (dict): {args.memory}", file=sys.stderr)
        return 2
    for field, expected in (("characters", dict), ("timeline", list), ("items", dict), ("foreshadowing", list), ("settings", list)):
        if field in mem and not isinstance(mem[field], expected):
            print(f"Error: memory JSON field `{field}` must be {expected.__name__}: {args.memory}", file=sys.stderr)
            return 2
    try:
        report = check_consistency(mem, strict_ledgers=bool(getattr(args, "strict_ledgers", False)))
    except (TypeError, KeyError, AttributeError, ValueError) as exc:
        print(f"Error: malformed memory JSON structure ({args.memory}): {exc}", file=sys.stderr)
        return 2
    strict = bool(getattr(args, "strict", False))
    exit_code = 1 if (strict and report["error_count"] > 0) else 0
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return exit_code
    print(f"=== NOVEL MEMORY // CONSISTENCY CHECK ({args.memory}) ===")
    print(f"检出问题总数: {report['issue_count']} (错误: {report['error_count']}, 警告: {report['warning_count']})")
    for idx, i in enumerate(report["issues"], 1):
        print(f"[{idx}] [{i['severity'].upper()}] {i['type']}: {i['detail']}")
    return exit_code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="novel-memory", description=f"Deterministic novel memory & consistency checker ({APP_VERSION}).")
    parser.add_argument("--version", action="version", version=f"%(prog)s {APP_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)
    p_ext = sub.add_parser("extract", help="Extract structured memory JSON from chapter .txt files.")
    p_ext.add_argument("--dir", required=True)
    p_ext.add_argument("--out", required=True)
    p_ext.set_defaults(func=cmd_extract)

    p_chk = sub.add_parser("check", help="Run consistency checks on memory JSON.")
    p_chk.add_argument("--memory", required=True)
    p_chk.add_argument("--json", action="store_true")
    p_chk.add_argument("--strict-ledgers", action="store_true", help="Promote heuristic ledger warnings to blocking errors.")
    p_chk.add_argument("--strict", action="store_true", help="Exit with code 1 only when error_count > 0.")
    p_chk.set_defaults(func=cmd_check)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    if __package__:
        from .chapter_discovery import configure_utf8_stdio as _cfg_utf8
    else:
        from chapter_discovery import configure_utf8_stdio as _cfg_utf8
    _cfg_utf8()
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
