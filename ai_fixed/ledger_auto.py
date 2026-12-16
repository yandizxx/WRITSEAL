#!/usr/bin/env python3
"""WRITSEAL Deterministic Ledger Auto-Extraction & Next-Chapter Injection (P1).

Zero external dependencies, pure Python >= 3.10 standard library.
Extracts canonical state deterministically from chapter prose (locations/rooms,
departments, monetary amounts, character actions/decisions, timeline markers,
and unresolved tail hooks) and formats a bounded injection block for the next
chapter so weak models or compressed contexts never lose continuity.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

if __package__:
    from . import chapter_discovery
else:
    import chapter_discovery  # type: ignore[no-redef]

_ZH_DIGIT_MAP = str.maketrans("零〇○O一壹二两贰三叁四肆五伍六陆七柒八捌九玖", "00001122233445566778899")
_ARABIC_TO_ZH = {"0": "零", "1": "一", "2": "二", "3": "三", "4": "四", "5": "五", "6": "六", "7": "七", "8": "八", "9": "九"}
_ROOM_NO_RE = re.compile(r"(?<!\d)([0-9零〇○O一壹二两贰三叁四肆五伍六陆七柒八捌九玖]{3,4})\s*(?:室|号房|房间|号(?![文令选路地台通公]))")


def normalize_room_digits(token: str) -> str:
    """Normalize Arabic or Chinese digit room codes (e.g. 三〇一 / 三零一 / 301 -> 301)."""
    return str(token or "").strip().translate(_ZH_DIGIT_MAP)


def term_variants(term: str) -> List[str]:
    t = str(term or "").strip()
    variants = [t]
    m = re.match(r"^(\d{3,4})(室|号房|号|房间)?$", t)
    if m:
        digits, suffix = m.group(1), m.group(2) or ""
        zh1 = "".join(_ARABIC_TO_ZH[ch] for ch in digits)
        variants.append(zh1 + suffix)
        if "零" in zh1:
            variants.append(zh1.replace("零", "〇") + suffix)
        if len(digits) == 3 and digits[1] == "0" and digits[2] != "0":
            variants.append(f"{_ARABIC_TO_ZH[digits[0]]}百零{_ARABIC_TO_ZH[digits[2]]}{suffix}")
    return list(dict.fromkeys(variants))


_term_variants = term_variants
_DEPT_RE = re.compile(r"([\u4e00-\u9fff]{2,5}(?:科|处|局|部|室|车间|所|队))")
_PLACE_RE = re.compile(r"([\u4e00-\u9fff]{2,6}(?:楼|厂|街|巷|站|院|馆|铺|店|码头|大院|宿舍))")
_MONEY_RE = re.compile(
    r"(?:\d+(?:\.\d+)?\s*(?:万元|块钱|万|元|块|角|毛)|[一二两三四五六七八九十百千万亿]+\s*(?:万元|块钱|元|角|毛))"
)
_TIMELINE_RE = re.compile(
    r"(?:\d{4}年(?:\d{1,2}月)?(?:\d{1,2}[日号])?|次日(?:清晨|上午|下午|傍晚)?|"
    r"(?:第[一二三四五六七八九十\d]+天)|(?:[一二两三四五六七八九十\d]+)(?:天|日|周|个月|年)(?:前|后)|"
    r"(?:清晨|上午|中午|下午|傍晚|深夜|凌晨)?[一二两三四五六七八九十\d]{1,2}点(?:[一二三四五六七八九十\d]{1,2}分|半)?)"
)
_HOOK_TAIL_RE = re.compile(
    r"(?:[？?]|没说出口|没有回答|没接话|字条|纸条|钥匙|锁芯|敲门|电话响|铃声|背影|脚步声|停电|断电|信封|账本|红章)"
)
_DECISION_VERB_RE = re.compile(
    r"(?:决定|拒绝|拍板|签下|签字|撕掉|退回|锁上|反锁|挂断|拦住|交出|藏起|买下|卖掉|辞职|退学|搬走|改口|答应|推辞)"
)


def _dedup_keep_order(items: Sequence[str], limit: int = 30) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for x in items:
        s = str(x).strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
            if len(out) >= limit:
                break
    return out


def _extract_tail_hook_entry(raw: str, chapter_label: str) -> Optional[Dict[str, Any]]:
    compact = re.sub(r"\s+", "", raw)
    if not compact:
        return None
    tail_hooks = _dedup_keep_order([m.group(0) for m in _HOOK_TAIL_RE.finditer(compact[-260:])], 8)
    if not tail_hooks:
        return None
    parts = [p.strip() for p in re.split(r"[。！？!?\n]+", raw.strip()) if p.strip()]
    if not parts:
        return None
    return {"chapter": chapter_label, "markers": tail_hooks[:4], "tail_excerpt": parts[-1][:60]}


def _merge_character_decisions(
    raw: str, chars: Sequence[str], prev_counts: Dict[str, int]
) -> Dict[str, int]:
    out = dict(prev_counts)
    sents = re.split(r"[。！？!?\n]+", raw)
    for ch_name in chars:
        cnt = sum(1 for sent in sents if ch_name in sent and _DECISION_VERB_RE.search(sent))
        out[ch_name] = int(out.get(ch_name, 0)) + cnt
    return out


def extract_chapter_ledger(
    text: str,
    *,
    chapter_label: str = "ch01",
    prev_ledger: Optional[Dict[str, Any]] = None,
    tracked_characters: Optional[Sequence[str]] = None,
    canonical_facts: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Deterministically extract and merge chapter state into a persistent ledger JSON."""
    raw = text if isinstance(text, str) else ""
    base = json.loads(json.dumps(prev_ledger)) if isinstance(prev_ledger, dict) else {}

    rooms = _dedup_keep_order([f"{normalize_room_digits(m.group(1))}室" for m in _ROOM_NO_RE.finditer(raw)], 20)
    depts = _dedup_keep_order([m.group(1) for m in _DEPT_RE.finditer(raw)], 20)
    places = _dedup_keep_order([m.group(1) for m in _PLACE_RE.finditer(raw)], 20)
    amounts = _dedup_keep_order([m.group(0).strip() for m in _MONEY_RE.finditer(raw)], 25)
    timeline = _dedup_keep_order([m.group(0).strip() for m in _TIMELINE_RE.finditer(raw)], 20)

    hook_entry = _extract_tail_hook_entry(raw, chapter_label)
    chars = list(tracked_characters or base.get("tracked_characters") or [])
    char_decisions = _merge_character_decisions(raw, chars, base.get("character_decisions") or {})

    merged_facts = dict(base.get("canonical_facts") or {})
    if isinstance(canonical_facts, dict):
        merged_facts.update(canonical_facts)

    chapters_seen = list(base.get("chapters_seen") or [])
    if chapter_label not in chapters_seen:
        chapters_seen.append(chapter_label)

    open_hooks = list(base.get("open_hooks") or [])
    if hook_entry is not None:
        open_hooks.append(hook_entry)

    return {
        "schema_version": "writseal.ledger.v1",
        "chapters_seen": chapters_seen,
        "tracked_characters": _dedup_keep_order(chars, 20),
        "canonical_facts": merged_facts,
        "rooms": _dedup_keep_order(list(base.get("rooms") or []) + rooms, 30),
        "departments": _dedup_keep_order(list(base.get("departments") or []) + depts, 30),
        "locations": _dedup_keep_order(list(base.get("locations") or []) + places, 30),
        "amounts": _dedup_keep_order(list(base.get("amounts") or []) + amounts, 40),
        "timeline": _dedup_keep_order(list(base.get("timeline") or []) + timeline, 30),
        "character_decisions": char_decisions,
        "open_hooks": open_hooks[-10:],
    }


def _check_room_conflicts(raw: str, facts: Dict[str, Any]) -> List[Dict[str, Any]]:
    conflicts: List[Dict[str, Any]] = []
    locked_room = normalize_room_digits(str(facts.get("room_no") or ""))
    forbidden_rooms = {normalize_room_digits(str(x)) for x in (facts.get("forbidden_room_nos") or []) if str(x).strip()}
    for m in _ROOM_NO_RE.finditer(raw):
        found_no = normalize_room_digits(m.group(1))
        is_floor_drift = bool(locked_room.isdigit() and found_no.isdigit() and not forbidden_rooms and found_no != locked_room and abs(int(found_no) - int(locked_room)) == 100)
        if found_no in forbidden_rooms or is_floor_drift:
            conflicts.append({
                "type": "room_no_conflict",
                "expected": f"{locked_room}室" if locked_room else "账本锁定门牌",
                "found": m.group(0),
                "message": f"门牌号冲突：正文出现「{m.group(0)}」，账本锁定为「{locked_room or '指定门牌'}」",
            })
    return conflicts


def check_draft_against_ledger(
    text: str,
    ledger: Optional[Dict[str, Any]] = None,
    canonical_facts: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Detect deterministic conflicts between draft text and locked canonical ledger facts.

    Supported canonical_facts formats:
      - {"room_no": "301", "forbidden_room_nos": ["201", "302"]}
      - {"department": "核算科", "forbidden_departments": ["人事科", "后勤科"]}
      - {"forbidden_terms": ["201室", "深圳仲裁"]}
      - {"required_terms": ["301", "核算科"]}
    """
    raw = text if isinstance(text, str) else ""
    facts: Dict[str, Any] = {}
    if isinstance(ledger, dict) and isinstance(ledger.get("canonical_facts"), dict):
        facts.update(ledger["canonical_facts"])
    if isinstance(canonical_facts, dict):
        facts.update(canonical_facts)
    if not facts:
        return []

    conflicts: List[Dict[str, Any]] = _check_room_conflicts(raw, facts)

    locked_dept = str(facts.get("department") or "").strip()
    for bad_dept in (facts.get("forbidden_departments") or []):
        bd = str(bad_dept).strip()
        if bd and bd in raw:
            conflicts.append({
                "type": "department_conflict",
                "expected": locked_dept or "账本锁定科室",
                "found": bd,
                "message": f"科室名称冲突：正文出现「{bd}」，账本锁定为「{locked_dept}」",
            })

    for bad_term in (facts.get("forbidden_terms") or []):
        bt = str(bad_term).strip()
        if bt and bt in raw:
            conflicts.append({
                "type": "forbidden_fact_conflict",
                "expected": "禁止出现该错误设定/漂移项",
                "found": bt,
                "message": f"账本禁入项命中：正文出现「{bt}」",
            })

    for req_term in (facts.get("required_terms") or []):
        rt = str(req_term).strip()
        if rt and not any(v in raw for v in _term_variants(rt)):
            conflicts.append({
                "type": "missing_required_fact",
                "expected": rt,
                "found": "",
                "message": f"缺失账本必含设定：正文未出现「{rt}」",
            })

    return conflicts


def format_ledger_injection(ledger: Dict[str, Any], *, max_chars: int = 900) -> str:
    """Format ledger state as a concise prompt injection block for the next chapter."""
    if not isinstance(ledger, dict):
        return ""
    lines = ["【WRITSEAL 自动注入状态账本（以下事实锁定，严禁篡改或遗忘）】"]
    facts = ledger.get("canonical_facts") or {}
    if facts:
        fact_parts = [f"{k}={v}" for k, v in facts.items() if not str(k).startswith("forbidden_")]
        if fact_parts:
            lines.append("- 锁定事实：" + "；".join(fact_parts))
        forb = []
        for k in ("forbidden_room_nos", "forbidden_departments", "forbidden_terms"):
            forb.extend(str(x) for x in (facts.get(k) or []))
        if forb:
            lines.append("- 严禁写错：" + "、".join(_dedup_keep_order(forb, 12)))
    if ledger.get("rooms"):
        lines.append("- 已出场门牌：" + "、".join(ledger["rooms"][:8]))
    if ledger.get("departments"):
        lines.append("- 已出场科室/单位：" + "、".join(ledger["departments"][:8]))
    if ledger.get("locations"):
        lines.append("- 已出场地点：" + "、".join(ledger["locations"][:8]))
    if ledger.get("amounts"):
        lines.append("- 已有账目金额（延续口径，勿随意凑整）：" + "、".join(ledger["amounts"][:8]))
    if ledger.get("timeline"):
        lines.append("- 时间线锚点：" + "、".join(ledger["timeline"][-6:]))
    hooks = ledger.get("open_hooks") or []
    if hooks:
        last_h = hooks[-1]
        lines.append(f"- 上章未回收钩子（{last_h.get('chapter', '')}）：{last_h.get('tail_excerpt', '')}")
    block = "\n".join(lines)
    return block[:max_chars]


def add_ledger_sync_subparser(subparsers: Any) -> None:
    """Register `writseal ledger-sync` CLI subcommand."""
    p = subparsers.add_parser(
        "ledger-sync",
        help="Deterministically extract chapter state into a persistent ledger JSON and optional next-chapter prompt block.",
    )
    p.add_argument("--chapter", required=True, help="Path to chapter .txt/.md file.")
    p.add_argument("--chapter-label", default=None, help="Optional chapter label (defaults to filename stem).")
    p.add_argument("--prev-ledger", default=None, help="Optional existing ledger JSON to merge forward.")
    p.add_argument("--out-ledger", required=True, help="Output path for updated ledger JSON.")
    p.add_argument("--print-injection", action="store_true", help="Print formatted next-chapter injection block to stdout.")
    p.add_argument("--json", action="store_true", help="Emit updated ledger JSON to stdout.")
    p.set_defaults(func=cmd_ledger_sync)


def cmd_ledger_sync(args: argparse.Namespace) -> int:
    chapter_discovery.configure_utf8_stdio()
    try:
        ch_path = Path(args.chapter)
        chapter_discovery.ensure_no_symlink_in_path(str(ch_path))
        txt = chapter_discovery.read_chapter_text(str(ch_path))
        prev = None
        if args.prev_ledger:
            prev_p = Path(args.prev_ledger)
            chapter_discovery.ensure_no_symlink_in_path(str(prev_p))
            prev = json.loads(prev_p.read_text(encoding="utf-8"))
        label = args.chapter_label or ch_path.stem
        ledger = extract_chapter_ledger(txt, chapter_label=label, prev_ledger=prev)
        out_p = Path(args.out_ledger)
        chapter_discovery.ensure_no_symlink_in_path(str(out_p))
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (FileNotFoundError, ValueError, UnicodeDecodeError, OSError, json.JSONDecodeError) as exc:
        print(f"账本抽取错误：{exc}", file=sys.stderr)
        return 2
    if getattr(args, "print_injection", False):
        print(format_ledger_injection(ledger))
    elif getattr(args, "json", False):
        print(json.dumps(ledger, ensure_ascii=False, indent=2))
    else:
        print(f"账本已更新：{args.out_ledger}（累计章节={len(ledger['chapters_seen'])}，门牌={len(ledger['rooms'])}，金额={len(ledger['amounts'])}）")
    return 0
