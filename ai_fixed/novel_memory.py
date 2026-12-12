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

COMMON_SURNAMES = "林陈周王李张赵刘孙吴郑黄徐朱马胡郭何高罗梁宋谢唐韩曹许邓萧冯程袁沈曾彭吕苏卢蒋蔡贾丁魏薛叶阎余潘杜戴夏钟汪田任姜范方石姚谭廖邹熊金陆郝孔白崔康毛邱秦江史顾侯邵孟龙万段雷钱汤尹黎易常武乔贺赖龚文"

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
    return CN_NUM_MAP.get(s, -1)


def _extract_chapter_characters(
    text: str, ch_idx: int, characters: Dict[str, Dict[str, object]]
) -> None:
    ch_chars = set()
    for rx in (NAME_WITH_ACTION_RE, TITLE_NAME_RE, VOCATIVE_RE):
        for m in rx.finditer(text):
            cand = m.group(1)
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
        ent = re.sub(r"^(?:发现|看到|得知|原来|其实|听闻|走进|离开|来到|到了|听说|记得|查明|确认|这栋|这座|那栋|那座)", "", ent)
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
    neg_re = re.compile(r"(?:没再提起|从未再提|没有再提|未再提及|始终没提|始终未提|再也没提|忘了)")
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


def extract_memory(chapters_dir: str) -> Dict[str, object]:
    files = sorted(
        (p for p in glob.glob(os.path.join(chapters_dir, "*.txt")) if os.path.isfile(p)),
        key=lambda p: [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", os.path.basename(p))],
    )
    characters: Dict[str, Dict[str, object]] = {}
    timeline: List[Dict[str, object]] = []
    items: Dict[str, Dict[str, object]] = {}
    foreshadowing: List[Dict[str, object]] = []
    settings: List[Dict[str, object]] = []
    chapter_sents: Dict[int, List[str]] = {}

    for ch_idx, fpath in enumerate(files, 1):
        fname = os.path.basename(fpath)
        text = _read(fpath)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        chapter_sents[ch_idx] = [s.strip() for s in re.split(r'[\n。！？!?]', text) if s.strip()]
        ch_title = lines[0] if lines else fname

        _extract_chapter_characters(text, ch_idx, characters)
        _extract_chapter_timeline(text, ch_idx, fname, ch_title, timeline)
        _extract_chapter_items_and_cues(text, lines, ch_idx, fname, items, foreshadowing, settings)

    _resolve_foreshadowing_payoffs(foreshadowing, items, chapter_sents)

    return {
        "version": APP_VERSION,
        "source_dir": os.path.basename(os.path.abspath(chapters_dir)),
        "chapter_count": len(files),
        "characters": characters,
        "timeline": timeline,
        "items": items,
        "foreshadowing": foreshadowing,
        "settings": settings,
        "limitations": [
            "未实现: 隐式代词共指消解（如未点名的「他/她」归属）",
            "未实现: 复杂语义关系推理（如隐藏血缘、暗恋或未明写的派系立场）",
            "未实现: 无显性日期/序数词支撑的隐式时间线推演",
        ],
    }

def check_consistency(mem: Dict[str, object]) -> Dict[str, object]:
    issues: List[Dict[str, object]] = []

    # 1. Character name variants (same surname, same length == 2 or 3, edit distance == 1)
    names = sorted(mem.get("characters", {}).keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            if len(a) == len(b) and len(a) >= 2 and a[0] == b[0]:
                diffs = sum(1 for x, y in zip(a, b) if x != y)
                if diffs == 1:
                    issues.append(
                        {
                            "type": "name_variant",
                            "severity": "warning",
                            "detail": f"疑似人名笔误/变体：「{a}」(第{mem['characters'][a]['chapters']}章) vs 「{b}」(第{mem['characters'][b]['chapters']}章)",
                        }
                    )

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
    except (OSError, UnicodeDecodeError) as exc:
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
        report = check_consistency(mem)
    except (TypeError, KeyError, AttributeError, ValueError) as exc:
        print(f"Error: malformed memory JSON structure ({args.memory}): {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    print(f"=== NOVEL MEMORY // CONSISTENCY CHECK ({args.memory}) ===")
    print(f"检出问题总数: {report['issue_count']} (错误: {report['error_count']}, 警告: {report['warning_count']})")
    for idx, i in enumerate(report["issues"], 1):
        print(f"[{idx}] [{i['severity'].upper()}] {i['type']}: {i['detail']}")
    return 0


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
    p_chk.set_defaults(func=cmd_check)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
