#!/usr/bin/env python3
"""Evidence-backed Narrative State Engine for WRITSEAL (v2.4.1).

Pure Python >= 3.10 standard library, offline-first, zero external dependencies.
Tracks 4 deterministic cross-chapter state machines strictly <= target_chapter (zero future leakage):
  1. item_states: acquired / transferred / lost / destroyed / reappeared
  2. character_states: vital_status (alive / injured / deceased) + knowledge_facts
  3. location_states: open / closed / destroyed / occupied
  4. event_timeline: explicit causal links (caused_by) + non-blocking contradiction advisories
All advisories are non-blocking (`severity="advisory"`) and carry verbatim source evidence.
"""

from __future__ import annotations

import functools
from types import MappingProxyType
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

if __package__:
    from . import semantic_memory
    from .semantic_v3 import is_figurative_expression
    from .config_loader import get_package_version
else:
    import semantic_memory  # type: ignore
    from semantic_v3 import is_figurative_expression  # type: ignore
    from config_loader import get_package_version  # type: ignore

APP_VERSION: str = f"v{get_package_version()}"
NARRATIVE_STATE_SCHEMA_VERSION: str = "1.1"

FLASHBACK_RE = re.compile(
    r"(?:回忆起|回忆|想起|当年|从前|曾记得|梦里|梦见|恍惚间|仿佛看见|如果当时|要是当年|照片里|旧照片|遗物里)"
)
PRESENT_RETURN_RE = re.compile(r"(?:回到现实|睁开眼|回过神|拉回现实|如今|此时此刻|随后|接着)")
NEGATED_DEATH_RE = re.compile(r"(?:没死|没有死|未死|死不了|差点死|险些丧命|险些身亡|死里逃生|假死|并未身亡|没有遇害|并未遇害|(?:没|没有|并未|未曾|差点|险些)[^，,；;：:]{0,6}(?:打死|杀死|刺死|捅死|毒死|掐死|勒死|枪杀|射杀|击毙|害死|弄死|砍死|撞死|处决|干掉))")
NEGATED_ITEM_LOSS_RE = re.compile(
    r"(?:没|没有|并未|未曾|差点|险些|幸好没|好在没)[^，,；;：:]{0,6}(?:丢|弄丢|遗失|烧毁|摔碎|砸碎|毁掉|撕毁|撕碎|被偷|被抢|失窃)"
)
NEGATED_LOC_RE = re.compile(
    r"(?:没|没有|并未|未曾|差点|险些|幸好没|好在没)[^，,；;：:]{0,6}(?:倒闭|查封|停业|封锁|关闭|废弃|烧毁|坍塌|倒塌|炸毁|拆毁|拆除)"
)
HYPOTHETICAL_THREAT_RE = re.compile(r"(?:要是|如果|假如|否则|不然|只要敢|肯定|迟早|早晚|一定会|将来|一旦|自然要|只道是|误以为|以为[^，,。；;]{0,6}(?:死了|身亡|去世))")
KINSHIP_SHIFT_RE = re.compile(r"(?:之|的|我家|小的|你|他|她)?(?:妻子|妻|夫人|老婆|夫君|丈夫|父亲|父|老爹|母亲|母|表兄|兄长|兄弟|弟弟|姐姐|妹妹|儿子|女儿|孙子|奴才|小女人)")
QUOTE_THREAT_RE = re.compile(r"(?:你|你们|要|必|定|敢|快|给我|该死|去死|找死)")
KILL_ACTION_RE = re.compile(r"(?:打死|杀死|刺死|捅死|毒死|掐死|勒死|枪杀|射杀|击毙|害死|弄死|砍死|撞死|处决|干掉)(?:了)?")
WITNESS_CUE_RE = re.compile(r"(?:亲眼看见|亲眼看到|目睹|看见|看到|听说|听闻|得知|发现)")

ITEM_DESTROYED_RE = re.compile(r"(?:烧毁|烧成灰|化为灰烬|摔碎|砸碎|毁掉|撕毁|撕碎|融化|碾碎|彻底毁了|沉入海底|沉进江底)")
ITEM_LOST_RE = re.compile(r"(?:弄丢|丢失|遗失|不见了|丢了|掉进|落入|被偷|被抢|失窃|找不到了)")
ITEM_REAPPEARED_RE = re.compile(r"(?:找回|失而复得|重新找到|捡回|挖出|修好|拼好|复原)")
ITEM_ACTIVE_USE_RE = re.compile(r"(?:掏出|拿出|握着|拿着|戴着|举起|翻开|打开|收起|递给|交给|用)")

CHAR_DECEASED_RE = re.compile(r"(?:遇害|身亡|去世|(?<![笑吓气急累饿困烦痛热冷该找去装怕拼坑逼药])死了|毙命|断气|咽下最后一口气|抢救无效|下葬|葬礼|已故)")
CHAR_INJURED_RE = re.compile(r"(?:重伤|受伤|中弹|骨折|昏迷|流血不止|送进抢救室|卧床不起)")
CHAR_ACTIVE_ACTION_RE = re.compile(
    r"(?:说道|问道|答道|笑道|怒道|走进|来到|赶到|推开|拿起|掏出|握着|递给|交给|站在|坐下|转身|离开|说|问)"
)
CHAR_LEARN_RE = re.compile(r"(?:查明了|查明|得知了|得知|发现了|发现|明白了|知晓了|知晓|听说了)")
CHAR_HIDE_RE = re.compile(r"(?:隐瞒了|隐瞒|刻意隐瞒|瞒着)")
CHAR_ROLE_RE = re.compile(r"(?:晋升为|调任为|调任|辞去了|辞去|卸任了|卸任|被撤职|成为|改任)([一-鿿]{2,8})")
CHAR_DENY_KNOWLEDGE_RE = re.compile(r"(?:根本不知道|并不知道|毫不知情|从未听说|完全不知情|一无所知|不知道)")

LOC_DESTROYED_RE = re.compile(r"(?:烧毁|坍塌|倒塌|炸毁|夷为平地|化为废墟|拆毁|拆除)")
LOC_CLOSED_RE = re.compile(r"(?:倒闭|查封|停业|封锁|关闭|废弃|关门歇业)")
LOC_OCCUPIED_RE = re.compile(r"(?:占领|接管|驻守|控制)")
LOC_OPEN_RE = re.compile(r"(?:重新开业|重启|解封|重建|恢复营业)")
LOC_CASUAL_ENTRY_RE = re.compile(r"(?:走进|来到|坐在|住在|坐下|喝茶|办公|用餐|点菜)")
LOC_RUINS_INSPECT_RE = re.compile(r"(?:废墟|残骸|瓦砾|调查|勘查|翻找|搜寻|警戒线)")

CAUSAL_SPLIT_RE = re.compile(r"(?:因此|所以|导致|致使|结果)")
CAUSAL_PREFIX_RE = re.compile(r"(?:因为|由于)")

PRONOUN_CHAR_SUBJ_RE = re.compile(r"(^|[，,；;：:])((?:可|但|于是|接着|随后|只见)?)(他|她)(?!们|人|日|乡|国|处|方|年|时|山)")
NEGATED_REL_RE = re.compile(r"(?:没|没有|并未|未曾|绝不|不会|不可能|拒绝|从未)[^，,；;：:]{0,6}")
NEGATED_HIDE_RE = re.compile(r"(?:不再|没有|并未|未曾|没打算|停止|不必再)[^，,；;：:]{0,6}")
PRONOUN_ITEM_RE = re.compile(r"(?:它|那东西|那件东西)")
UNRELIABLE_MARKER_RE = re.compile(r"(?:<!--\s*writseal:\s*unreliable_narrator\s*-->|\[不可靠叙述\])", re.IGNORECASE)

REL_ALLY_RE = re.compile(r"(?:联手|并肩作战|结盟|成为搭档|互相信任|达成合作|一起合作|合作调查)")
REL_HOSTILE_RE = re.compile(r"(?:反目成仇|彻底决裂|反目|决裂|翻脸|势不两立|结下死仇|追杀|视作仇敌)")
REL_BETRAY_RE = re.compile(r"(?:背叛了|背叛|出卖了|出卖|暗算了|暗算|背后捅刀)")
REL_RECONCILE_RE = re.compile(r"(?:冰释前嫌|重归于好|握手言和|和解了|和解|原谅了)")

HIDE_FROM_RE = re.compile(r"(?:对|向|朝)([^，,。；;]{1,8}?)(?:刻意|特意|故意|暗中)?(?:隐瞒了|隐瞒|瞒着)|(?:刻意|特意|故意|暗中)?瞒着([^，,。；;]{1,8})")
LEAK_SPEAK_RE = re.compile(r"(?:脱口而出|直接说出|说出|提起|揭穿|质问|冷笑道|说道|笑道|早就知道|当然知道)")



def _clip(text: str, limit: int = 80) -> str:
    s = text.strip()
    return s if len(s) <= limit else s[: limit - 1] + "…"


_WHERE_QUERY_RE = re.compile(r"(?:哪里|哪儿|在哪)")
_CAUSAL_NEG_RE = re.compile(r"(?:并未|没有|从未|根本没)")
_CAUSAL_STRIP_RE = re.compile(r"(?:并未|没有|从未|根本没|已经|早就)")
_PARA_BREAK_RE = re.compile(r"\n+")


@functools.lru_cache(maxsize=64)
def _compile_mention_matcher(
    names_key: Tuple[str, ...],
    alias_items: Tuple[Tuple[str, str], ...],
) -> Tuple[Optional[re.Pattern[str]], MappingProxyType]:
    tok_to_canon: Dict[str, str] = {}
    alias_dict = dict(alias_items)
    names_set = {n for n in names_key if n}
    canon_set = {alias_dict.get(n, n) for n in names_set}
    for name in names_key:
        if name:
            tok_to_canon.setdefault(name, alias_dict.get(name, name))
    for alias, canon in alias_items:
        if alias and (canon in canon_set or canon in names_set):
            tok_to_canon.setdefault(alias, canon)
    if not tok_to_canon:
        return None, MappingProxyType(tok_to_canon)
    ordered = sorted(tok_to_canon.keys(), key=len, reverse=True)
    return re.compile("|".join(re.escape(t) for t in ordered)), MappingProxyType(tok_to_canon)


def _canonical_mentions(text: str, names: Sequence[str], alias_map: Dict[str, str]) -> List[str]:
    pat, tok_to_canon = _compile_mention_matcher(tuple(sorted(set(names))), tuple(sorted(alias_map.items())))
    if pat is None:
        return []
    found: List[str] = []
    seen: Set[str] = set()
    for m in pat.finditer(text):
        canon = tok_to_canon[m.group(0)]
        if canon not in seen:
            seen.add(canon)
            found.append(canon)
    return found


def _collect_known_entities(
    semantic_mem: Dict[str, Any],
    anchor_ch: int,
) -> Tuple[List[str], List[str], List[str], Dict[str, str]]:
    scoped_mem = semantic_memory.slice_book_memory_up_to(semantic_mem, anchor_ch)
    sg = scoped_mem.get("semantic_graph") or {}
    alias_map = dict(sg.get("alias_map") or {})
    chars: List[str] = []
    items: List[str] = []
    locs: List[str] = []
    for node in sg.get("nodes") or []:
        past = [int(c) for c in node.get("chapters") or [] if int(c) <= anchor_ch]
        if not past:
            continue
        nid = str(node["id"])
        et = str(node.get("entity_type", "character"))
        if et == "character":
            chars.append(nid)
        elif et == "item":
            items.append(nid)
        elif et == "location":
            locs.append(nid)
    return chars, items, locs, alias_map


def _append_transition(
    bucket: Dict[str, Any],
    ch_idx: int,
    fname: str,
    state: str,
    evidence: str,
    confidence: str = "high",
    actor: Optional[str] = None,
    target: Optional[str] = None,
) -> Dict[str, Any]:
    tr: Dict[str, Any] = {
        "chapter": ch_idx,
        "file": fname,
        "state": state,
        "evidence": _clip(evidence),
        "confidence": confidence,
    }
    if actor:
        tr["actor"] = actor
    if target:
        tr["target"] = target
    bucket["transitions"].append(tr)
    return tr


def _record_advisory(
    advisories: List[Dict[str, Any]],
    adv_type: str,
    entity: str,
    ch_idx: int,
    fname: str,
    detail: str,
    evidence: str,
    prior_tr: Dict[str, Any],
    confidence: str = "high",
) -> None:
    advisories.append({
        "type": adv_type,
        "severity": "advisory",
        "confidence": confidence,
        "entity": entity,
        "chapter": ch_idx,
        "file": fname,
        "detail": detail,
        "evidence": _clip(evidence),
        "prior_chapter": prior_tr["chapter"],
        "prior_file": prior_tr["file"],
        "prior_evidence": prior_tr["evidence"],
    })


def _ensure_item_record(item_states: Dict[str, Dict[str, Any]], item: str) -> Dict[str, Any]:
    return item_states.setdefault(
        item,
        {"entity": item, "current_state": "unknown", "current_owner": None, "transitions": []},
    )


def _check_item_clause(
    ch_idx: int,
    fname: str,
    clause: str,
    sent: str,
    is_flashback: bool,
    clause_chars: List[str],
    clause_items: List[str],
    item_states: Dict[str, Dict[str, Any]],
    advisories: List[Dict[str, Any]],
) -> None:
    for item in clause_items:
        rec = _ensure_item_record(item_states, item)
        prev_state = rec["current_state"]
        last_tr = rec["transitions"][-1] if rec["transitions"] else None

        if ITEM_REAPPEARED_RE.search(clause):
            rec["current_state"] = "reappeared"
            if clause_chars:
                rec["current_owner"] = clause_chars[-1]
            _append_transition(rec, ch_idx, fname, "reappeared", sent, "high", actor=rec["current_owner"])
            continue

        if ITEM_DESTROYED_RE.search(clause) and not NEGATED_ITEM_LOSS_RE.search(clause):
            rec["current_state"] = "destroyed"
            rec["current_owner"] = None
            _append_transition(rec, ch_idx, fname, "destroyed", sent, "high")
            continue

        if ITEM_LOST_RE.search(clause) and not NEGATED_ITEM_LOSS_RE.search(clause):
            rec["current_state"] = "lost"
            rec["current_owner"] = None
            _append_transition(rec, ch_idx, fname, "lost", sent, "high")
            continue

        if ITEM_ACTIVE_USE_RE.search(clause) and not _WHERE_QUERY_RE.search(clause):
            actor = clause_chars[0] if clause_chars else None
            if not is_flashback and last_tr is not None:
                if prev_state == "destroyed":
                    _record_advisory(
                        advisories, "item_used_after_destroyed", item, ch_idx, fname,
                        f"道具「{item}」在 Ch.{last_tr['chapter']} 已标记毁坏，但在 Ch.{ch_idx} 非回忆语境下再次被使用。",
                        sent, last_tr, "high",
                    )
                elif prev_state == "lost":
                    _record_advisory(
                        advisories, "item_used_after_lost", item, ch_idx, fname,
                        f"道具「{item}」在 Ch.{last_tr['chapter']} 已标记遗失，但在 Ch.{ch_idx} 未见找回即被使用。",
                        sent, last_tr, "medium",
                    )
                elif (
                    prev_state == "transferred"
                    and actor
                    and rec.get("current_owner")
                    and actor != rec["current_owner"]
                    and last_tr.get("actor") == actor
                    and ch_idx > int(last_tr["chapter"])
                ):
                    _record_advisory(
                        advisories, "item_used_by_former_owner", item, ch_idx, fname,
                        f"道具「{item}」在 Ch.{last_tr['chapter']} 已由 {actor} 转交给 {rec['current_owner']}，但 Ch.{ch_idx} 仍由 {actor} 使用。",
                        sent, last_tr, "high",
                    )
            if not is_flashback and prev_state in {"unknown", "reappeared"}:
                rec["current_state"] = "acquired"
                if actor:
                    rec["current_owner"] = actor
                _append_transition(rec, ch_idx, fname, "acquired", sent, "medium", actor=actor)


def _update_item_states(
    ch_idx: int,
    fname: str,
    sent: str,
    is_flashback: bool,
    alias_map: Dict[str, str],
    known_chars: List[str],
    known_items: List[str],
    item_states: Dict[str, Dict[str, Any]],
    advisories: List[Dict[str, Any]],
) -> None:
    if is_flashback or HYPOTHETICAL_THREAT_RE.search(sent):
        return
    sent_items = [it for it in known_items if it in sent]
    if not sent_items:
        return
    sent_chars = _canonical_mentions(sent, known_chars, alias_map)
    if alias_map:
        pat_al, tok_al = _compile_mention_matcher(tuple(sorted(set(known_chars))), tuple(sorted(alias_map.items())))
        norm_sent = pat_al.sub(lambda m: tok_al[m.group(0)], sent) if pat_al is not None else sent
    else:
        norm_sent = sent
    transferred_items: Set[str] = set()
    if not is_flashback:
        for giver, receiver, it in semantic_memory._extract_sentence_transfers(norm_sent, sent_chars, sent_items):
            rec = _ensure_item_record(item_states, it)
            prev_state = rec["current_state"]
            last_tr = rec["transitions"][-1] if rec["transitions"] else None
            if prev_state == "destroyed" and last_tr is not None:
                _record_advisory(
                    advisories, "item_used_after_destroyed", it, ch_idx, fname,
                    f"道具「{it}」在 Ch.{last_tr['chapter']} 已标记毁坏，但在 Ch.{ch_idx} 非回忆语境下再次被转交使用。",
                    sent, last_tr, "high",
                )
                transferred_items.add(it)
                continue
            if prev_state == "lost" and last_tr is not None:
                _record_advisory(
                    advisories, "item_used_after_lost", it, ch_idx, fname,
                    f"道具「{it}」在 Ch.{last_tr['chapter']} 已标记遗失，但在 Ch.{ch_idx} 未见找回即被转交使用。",
                    sent, last_tr, "medium",
                )
                transferred_items.add(it)
                continue
            rec["current_state"] = "transferred"
            rec["current_owner"] = receiver
            _append_transition(rec, ch_idx, fname, "transferred", sent, "high", actor=giver, target=receiver)
            transferred_items.add(it)

    carry_char: Optional[str] = None
    for raw_clause in semantic_memory.CLAUSE_SPLIT_RE.split(sent):
        clause = raw_clause.strip()
        if not clause:
            continue
        clause_chars = _canonical_mentions(clause, known_chars, alias_map)
        active_chars = clause_chars if clause_chars else ([carry_char] if carry_char else [])
        clause_items = [it for it in sent_items if it in clause and it not in transferred_items]
        if clause_items:
            _check_item_clause(
                ch_idx, fname, clause, sent, is_flashback, active_chars, clause_items, item_states, advisories
            )
        if clause_chars:
            carry_char = clause_chars[0]


def _ensure_char_record(char_states: Dict[str, Dict[str, Any]], name: str) -> Dict[str, Any]:
    return char_states.setdefault(
        name,
        {"entity": name, "vital_status": "alive", "role": None, "knowledge_facts": [], "transitions": []},
    )


def _nearest_left_char_span(
    clause: str,
    active_chars: Sequence[str],
    match_start: int,
    alias_map: Dict[str, str],
    fallback: Optional[str] = None,
) -> Tuple[Optional[str], int, int]:
    best_key = (-1, -1)
    best_span = (-1, -1)
    best_char: Optional[str] = None
    candidates: List[Tuple[str, str]] = [(c, c) for c in active_chars]
    for alias, canon in alias_map.items():
        if canon in active_chars:
            candidates.append((alias, canon))
    for surface, canon in candidates:
        if not surface:
            continue
        pos = clause.rfind(surface, 0, match_start)
        while pos != -1:
            end = pos + len(surface)
            if end < len(clause) and clause[end] == "的":
                pos = clause.rfind(surface, 0, pos)
                continue
            key = (end, len(surface))
            if key > best_key:
                best_key = key
                best_span = (pos, end)
                best_char = canon
            break
    if best_char is not None:
        return best_char, best_span[0], best_span[1]
    return fallback, -1, -1


def _nearest_left_char(
    clause: str,
    active_chars: Sequence[str],
    match_start: int,
    alias_map: Dict[str, str],
    fallback: Optional[str] = None,
) -> Optional[str]:
    char, _, _ = _nearest_left_char_span(clause, active_chars, match_start, alias_map, fallback=fallback)
    return char


def _nearest_right_char(
    clause: str,
    active_chars: Sequence[str],
    match_end: int,
    alias_map: Dict[str, str],
) -> Optional[str]:
    best_pos = len(clause) + 1
    best_char: Optional[str] = None
    candidates: List[Tuple[str, str]] = [(c, c) for c in active_chars]
    for alias, canon in alias_map.items():
        if canon in active_chars:
            candidates.append((alias, canon))
    for surface, canon in candidates:
        if not surface:
            continue
        pos = clause.find(surface, match_end)
        if pos != -1 and pos < best_pos:
            best_pos = pos
            best_char = canon
    return best_char


def _is_inside_open_quote(sent: str, clause: str, match_start: int, clause_offset: Optional[int] = None) -> Tuple[bool, int]:
    """Return (in_quote, local_quote_start_in_clause) for speaker-bleed isolation."""
    local_prefix = clause[:match_start]
    c_pos = sent.find(clause) if clause_offset is None else clause_offset
    prior = sent[:c_pos] if c_pos > 0 else ""
    local_open = max(local_prefix.rfind("“"), local_prefix.rfind("「"))
    local_close = max(local_prefix.rfind("”"), local_prefix.rfind("」"))
    if local_open != -1 and local_open > local_close:
        return True, local_open + 1
    full_prefix = prior + local_prefix
    if (full_prefix.count("“") + full_prefix.count("「")) > (full_prefix.count("”") + full_prefix.count("」")):
        return True, 0
    if full_prefix.count('"') % 2 == 1:
        last_local_q = local_prefix.rfind('"')
        return True, (last_local_q + 1 if last_local_q != -1 else 0)
    return False, 0


def _resolve_deceased_target(
    clause: str,
    active_chars: Sequence[str],
    m_dead: re.Match,
    alias_map: Dict[str, str],
    fb_actor: Optional[str],
    sent: str = "",
    clause_offset: Optional[int] = None,
) -> Optional[str]:
    in_quote, q_start = _is_inside_open_quote(sent or clause, clause, m_dead.start(), clause_offset=clause_offset)
    scope = clause[q_start:] if q_start > 0 else clause
    eff_fb = None if in_quote else fb_actor
    offset = q_start if q_start > 0 else 0
    dead_pos = m_dead.start() - offset
    if in_quote and QUOTE_THREAT_RE.search(scope[: max(0, dead_pos)]):
        return None

    m_kill = KILL_ACTION_RE.search(scope)
    actor: Optional[str] = None
    if m_kill:
        if "被" in scope[: m_kill.start()]:
            bei_pos = scope.rfind("被", 0, m_kill.start())
            actor = _nearest_left_char(scope, active_chars, bei_pos, alias_map, fallback=eff_fb)
            check_span = scope[: bei_pos]
        else:
            ba_pos = max(scope.rfind("把", 0, m_kill.start()), scope.rfind("将", 0, m_kill.start()))
            if ba_pos != -1:
                actor = _nearest_right_char(scope[: m_kill.start()], active_chars, ba_pos + 1, alias_map)
                check_span = scope[ba_pos + 1 : m_kill.start()]
            else:
                actor = _nearest_right_char(scope, active_chars, m_kill.end(), alias_map)
                check_span = scope[m_kill.end() :]
    else:
        m_wit = WITNESS_CUE_RE.search(scope[: max(0, dead_pos)])
        if m_wit:
            sub = scope[m_wit.end() : max(0, dead_pos)]
            actor = _nearest_left_char(sub, active_chars, len(sub), alias_map, fallback=None)
            check_span = sub
        else:
            actor = _nearest_left_char(scope, active_chars, max(0, dead_pos), alias_map, fallback=eff_fb)
            check_span = scope[: max(0, dead_pos)]

    if not actor:
        return None
    surfaces = [actor] + [al for al, cn in alias_map.items() if cn == actor]
    best_end = -1
    for sf in surfaces:
        p_idx = check_span.rfind(sf)
        if p_idx != -1 and p_idx + len(sf) > best_end:
            best_end = p_idx + len(sf)
    tail = check_span[best_end:] if best_end != -1 else check_span
    if KINSHIP_SHIFT_RE.search(tail):
        return None
    return actor


def _update_character_knowledge(
    ch_idx: int,
    fname: str,
    clause: str,
    sent: str,
    actor: str,
    rec: Dict[str, Any],
    fact_tokens: List[str],
    advisories: List[Dict[str, Any]],
) -> None:
    clause_facts = [tok for tok in fact_tokens if tok in clause]
    if not clause_facts:
        return
    if CHAR_LEARN_RE.search(clause) or CHAR_HIDE_RE.search(clause):
        stance = "concealed" if CHAR_HIDE_RE.search(clause) else "known"
        for fk in clause_facts:
            if not any(f["fact"] == fk for f in rec["knowledge_facts"]):
                rec["knowledge_facts"].append(
                    {"fact": fk, "stance": stance, "chapter": ch_idx, "file": fname, "evidence": _clip(sent)}
                )
    elif CHAR_DENY_KNOWLEDGE_RE.search(clause):
        for fk in clause_facts:
            prior_fact = next(
                (f for f in rec["knowledge_facts"] if f["fact"] == fk and int(f["chapter"]) < ch_idx), None
            )
            if prior_fact is not None:
                _record_advisory(
                    advisories, "knowledge_contradiction", actor, ch_idx, fname,
                    f"角色「{actor}」在 Ch.{prior_fact['chapter']} 已查明/得知「{fk}」，但 Ch.{ch_idx} 宣称不知情。",
                    sent, prior_fact, "medium",
                )


def _process_character_clause(
    ch_idx: int,
    fname: str,
    clause: str,
    sent: str,
    active_chars: Sequence[str],
    fb_actor: Optional[str],
    alias_map: Dict[str, str],
    is_hypothetical: bool,
    reported_dead_in_sent: Set[str],
    char_states: Dict[str, Dict[str, Any]],
    advisories: List[Dict[str, Any]],
    clause_offset: Optional[int] = None,
) -> None:
    m_dead = None if is_figurative_expression(clause) else CHAR_DECEASED_RE.search(clause)
    m_kill = None if is_figurative_expression(clause) else KILL_ACTION_RE.search(clause)
    m_inj = CHAR_INJURED_RE.search(clause)
    m_act = CHAR_ACTIVE_ACTION_RE.search(clause)
    m_role = CHAR_ROLE_RE.search(clause)

    if (m_dead or m_kill) and not NEGATED_DEATH_RE.search(clause) and not is_hypothetical:
        actor = _resolve_deceased_target(
            clause, active_chars, m_dead or m_kill, alias_map, fb_actor, sent=sent, clause_offset=clause_offset
        )
        if actor:
            rec = _ensure_char_record(char_states, actor)
            rec["vital_status"] = "deceased"
            _append_transition(rec, ch_idx, fname, "deceased", sent, "high")
    elif m_inj and not is_hypothetical:
        actor = _nearest_left_char(clause, active_chars, m_inj.start(), alias_map, fallback=fb_actor)
        if actor:
            rec = _ensure_char_record(char_states, actor)
            if rec["vital_status"] != "deceased":
                rec["vital_status"] = "injured"
                _append_transition(rec, ch_idx, fname, "injured", sent, "medium")
    elif m_act:
        actor = _nearest_left_char(clause, active_chars, m_act.start(), alias_map, fallback=fb_actor)
        if actor and actor not in reported_dead_in_sent:
            rec = _ensure_char_record(char_states, actor)
            dead_trs = [t for t in rec["transitions"] if t.get("state") == "deceased"]
            first_dead = dead_trs[0] if dead_trs else None
            if rec["vital_status"] == "deceased" and first_dead is not None and ch_idx > int(first_dead["chapter"]):
                reported_dead_in_sent.add(actor)
                _record_advisory(
                    advisories, "deceased_character_active", actor, ch_idx, fname,
                    f"角色「{actor}」在 Ch.{first_dead['chapter']} 已标记身亡，但在 Ch.{ch_idx} 非回忆语境下再次活跃行动。",
                    sent, first_dead, "high",
                )
    if m_role and not is_hypothetical:
        role_actor = _nearest_left_char(clause, active_chars, m_role.start(), alias_map, fallback=fb_actor)
        if role_actor:
            rec = _ensure_char_record(char_states, role_actor)
            rec["role"] = m_role.group(0)
            _append_transition(rec, ch_idx, fname, f"role:{m_role.group(0)}", sent, "medium")


def _update_character_states(
    ch_idx: int,
    fname: str,
    sent: str,
    is_flashback: bool,
    alias_map: Dict[str, str],
    known_chars: List[str],
    known_items: List[str],
    known_locs: List[str],
    char_states: Dict[str, Dict[str, Any]],
    advisories: List[Dict[str, Any]],
) -> None:
    if is_flashback:
        return
    sent_chars = _canonical_mentions(sent, known_chars, alias_map)
    if not sent_chars:
        return
    fact_tokens = [tok for tok in (*known_items, *known_locs) if tok in sent]
    is_hypothetical = bool(HYPOTHETICAL_THREAT_RE.search(sent))
    reported_dead_in_sent: Set[str] = set()
    carry_char: Optional[str] = None
    search_from = 0
    for raw_clause in semantic_memory.CLAUSE_SPLIT_RE.split(sent):
        clause = raw_clause.strip()
        if not clause:
            continue
        c_offset = sent.find(clause, search_from)
        if c_offset != -1:
            search_from = c_offset + len(clause)
        clause_chars = _canonical_mentions(clause, known_chars, alias_map)
        active_chars = clause_chars if clause_chars else ([carry_char] if carry_char else [])
        if not active_chars:
            continue
        fb_actor = None if clause_chars else carry_char
        _process_character_clause(
            ch_idx, fname, clause, sent, active_chars, fb_actor, alias_map,
            is_hypothetical, reported_dead_in_sent, char_states, advisories,
            clause_offset=c_offset if c_offset != -1 else None,
        )
        if fact_tokens:
            m_kverb = CHAR_LEARN_RE.search(clause) or CHAR_HIDE_RE.search(clause) or CHAR_DENY_KNOWLEDGE_RE.search(clause)
            k_pos = m_kverb.start() if m_kverb else len(clause)
            know_actor = _nearest_left_char(clause, active_chars, k_pos, alias_map, fallback=fb_actor)
            if know_actor:
                _update_character_knowledge(
                    ch_idx, fname, clause, sent, know_actor, _ensure_char_record(char_states, know_actor), fact_tokens, advisories
                )
        if clause_chars:
            cand_carry, c_pos, c_end = _nearest_left_char_span(clause, clause_chars, len(clause), alias_map, fallback=clause_chars[0])
            if cand_carry and c_end != -1 and KINSHIP_SHIFT_RE.search(clause[c_end:]):
                carry_char = None
            else:
                carry_char = cand_carry


def _ensure_loc_record(loc_states: Dict[str, Dict[str, Any]], loc: str) -> Dict[str, Any]:
    return loc_states.setdefault(loc, {"entity": loc, "current_state": "open", "transitions": []})


def _update_location_states(
    ch_idx: int,
    fname: str,
    sent: str,
    is_flashback: bool,
    known_chars: List[str],
    known_locs: List[str],
    alias_map: Dict[str, str],
    loc_states: Dict[str, Dict[str, Any]],
    advisories: List[Dict[str, Any]],
) -> None:
    if is_flashback or HYPOTHETICAL_THREAT_RE.search(sent):
        return
    sent_locs = [l for l in known_locs if l in sent]
    if not sent_locs:
        return
    carry_char: Optional[str] = None
    for raw_clause in semantic_memory.CLAUSE_SPLIT_RE.split(sent):
        clause = raw_clause.strip()
        if not clause:
            continue
        clause_chars = _canonical_mentions(clause, known_chars, alias_map)
        has_actor = bool(clause_chars or carry_char)
        for loc in [l for l in sent_locs if l in clause]:
            rec = _ensure_loc_record(loc_states, loc)
            prev_state = rec["current_state"]
            last_tr = rec["transitions"][-1] if rec["transitions"] else None

            if LOC_OPEN_RE.search(clause):
                rec["current_state"] = "open"
                _append_transition(rec, ch_idx, fname, "open", sent, "high")
            elif LOC_DESTROYED_RE.search(clause) and not NEGATED_LOC_RE.search(clause):
                rec["current_state"] = "destroyed"
                _append_transition(rec, ch_idx, fname, "destroyed", sent, "high")
            elif LOC_CLOSED_RE.search(clause) and not NEGATED_LOC_RE.search(clause):
                rec["current_state"] = "closed"
                _append_transition(rec, ch_idx, fname, "closed", sent, "high")
            elif LOC_OCCUPIED_RE.search(clause):
                rec["current_state"] = "occupied"
                _append_transition(rec, ch_idx, fname, "occupied", sent, "medium")
            elif (
                has_actor
                and prev_state in {"destroyed", "closed"}
                and last_tr is not None
                and ch_idx > int(last_tr["chapter"])
                and LOC_CASUAL_ENTRY_RE.search(clause)
                and not LOC_RUINS_INSPECT_RE.search(clause)
            ):
                adv_type = "location_entered_after_destroyed" if prev_state == "destroyed" else "location_entered_after_closed"
                _record_advisory(
                    advisories, adv_type, loc, ch_idx, fname,
                    f"地点「{loc}」在 Ch.{last_tr['chapter']} 已标记为 {prev_state}，但 Ch.{ch_idx} 人物仍常规进入该地点。",
                    sent, last_tr, "medium",
                )
        if clause_chars:
            carry_char = clause_chars[0]


def _extract_causal_events(
    ch_idx: int,
    fname: str,
    sent: str,
    is_flashback: bool,
    event_timeline: List[Dict[str, Any]],
    advisories: List[Dict[str, Any]],
) -> None:
    if is_flashback:
        return
    m = CAUSAL_SPLIT_RE.search(sent)
    if m is None:
        return
    cause = CAUSAL_PREFIX_RE.sub("", sent[: m.start()]).strip("，,；;：: ")
    effect = sent[m.end() :].strip("，,；;：: ")
    if len(cause) < 3 or len(effect) < 3:
        return
    clipped_eff = _clip(effect, 60)
    neg_cue = bool(_CAUSAL_NEG_RE.search(clipped_eff))
    for prev in event_timeline:
        if prev.get("relation") != "caused_by" or int(prev["chapter"]) >= ch_idx:
            continue
        prev_eff = str(prev.get("effect", ""))
        prev_neg = bool(_CAUSAL_NEG_RE.search(prev_eff))
        if neg_cue != prev_neg:
            clean_a = _CAUSAL_STRIP_RE.sub("", prev_eff)
            clean_b = _CAUSAL_STRIP_RE.sub("", clipped_eff)
            if len(clean_a) >= 6 and len(clean_b) >= 6 and (clean_a in clean_b or clean_b in clean_a):
                event_timeline.append({
                    "chapter": ch_idx,
                    "file": fname,
                    "relation": "contradicts",
                    "cue": m.group(0),
                    "prior_chapter": prev["chapter"],
                    "prior_effect": prev_eff,
                    "effect": clipped_eff,
                    "evidence": _clip(sent, 80),
                    "confidence": "medium",
                })
                _record_advisory(
                    advisories, "causal_contradiction", "event_timeline", ch_idx, fname,
                    f"因果事件在 Ch.{prev['chapter']} 记为「{prev_eff}」，但 Ch.{ch_idx} 记为「{clipped_eff}」。",
                    sent, prev, "medium",
                )
                break
    event_timeline.append({
        "chapter": ch_idx,
        "file": fname,
        "relation": "caused_by",
        "cue": m.group(0),
        "cause": _clip(cause, 60),
        "effect": clipped_eff,
        "evidence": _clip(sent, 80),
        "confidence": "high" if CAUSAL_PREFIX_RE.search(sent[: m.start()]) else "medium",
    })



def _resolve_pronoun_sentence(
    sent: str,
    is_flashback: bool,
    last_char: Optional[str],
    last_item: Optional[str],
    known_chars: Sequence[str],
    known_items: Sequence[str],
    alias_map: Dict[str, str],
) -> Tuple[str, bool, Optional[str], Optional[str]]:
    """Lightweight single-antecedent cross-sentence pronoun coreference (lambda-safe, flashback-isolated)."""
    if is_flashback:
        return sent, False, last_char, last_item
    explicit_chars = _canonical_mentions(sent, known_chars, alias_map)
    explicit_items = [it for it in known_items if it in sent]
    resolved = sent
    used_coref = False

    if not explicit_chars and last_char and PRONOUN_CHAR_SUBJ_RE.search(resolved):
        resolved = PRONOUN_CHAR_SUBJ_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{last_char}", resolved, count=1)
        used_coref = True
    if not explicit_items and last_item and PRONOUN_ITEM_RE.search(resolved):
        resolved = PRONOUN_ITEM_RE.sub(lambda _: last_item, resolved, count=1)
        used_coref = True

    next_char = explicit_chars[0] if len(explicit_chars) == 1 else (None if len(explicit_chars) >= 2 else last_char)
    next_item = explicit_items[0] if len(explicit_items) == 1 else (None if len(explicit_items) >= 2 else last_item)
    return resolved, used_coref, next_char, next_item


def _mentions_in_text_order(text: str, names: Sequence[str], alias_map: Dict[str, str]) -> List[str]:
    return _canonical_mentions(text, names, alias_map)


def _update_relationship_states(
    ch_idx: int,
    fname: str,
    sent: str,
    is_flashback: bool,
    alias_map: Dict[str, str],
    known_chars: Sequence[str],
    rel_states: Dict[str, Dict[str, Any]],
    advisories: List[Dict[str, Any]],
) -> None:
    if is_flashback or HYPOTHETICAL_THREAT_RE.search(sent):
        return
    sent_chars = _mentions_in_text_order(sent, known_chars, alias_map)
    if len(sent_chars) < 2:
        return
    carry_pair: List[str] = sent_chars[:2]
    for raw_clause in semantic_memory.CLAUSE_SPLIT_RE.split(sent):
        clause = raw_clause.strip()
        if not clause:
            continue
        cl_chars = _mentions_in_text_order(clause, known_chars, alias_map)
        if len(cl_chars) >= 2:
            carry_pair = cl_chars[:2]
        cue_match: Optional[re.Match] = None
        new_state: Optional[str] = None
        for pat, st in ((REL_BETRAY_RE, "betrayed"), (REL_HOSTILE_RE, "hostile"), (REL_RECONCILE_RE, "reconciled"), (REL_ALLY_RE, "ally")):
            m = pat.search(clause)
            if m:
                cue_match, new_state = m, st
                break
        if not new_state or cue_match is None:
            continue
        if NEGATED_REL_RE.search(clause[: cue_match.start()]):
            continue
        a, b = sorted(carry_pair[:2])
        pair_key = f"{a}<->{b}"
        rec = rel_states.setdefault(pair_key, {"pair": [a, b], "current_state": "neutral", "transitions": []})
        prev_state = rec["current_state"]
        last_tr = rec["transitions"][-1] if rec["transitions"] else None
        if new_state == "ally" and prev_state in {"hostile", "betrayed"} and last_tr is not None and ch_idx > int(last_tr["chapter"]):
            _record_advisory(
                advisories, "relationship_jump", pair_key, ch_idx, fname,
                f"角色关系「{pair_key}」在 Ch.{last_tr['chapter']} 处于 {prev_state} 状态，未经和解即在 Ch.{ch_idx} 直接进入结盟合作。",
                sent, last_tr, "medium",
            )
        elif new_state == "hostile" and prev_state == "ally" and last_tr is not None and ch_idx > int(last_tr["chapter"]):
            _record_advisory(
                advisories, "relationship_jump", pair_key, ch_idx, fname,
                f"角色关系「{pair_key}」在 Ch.{last_tr['chapter']} 处于结盟状态，未经背叛或冲突铺垫即在 Ch.{ch_idx} 直接反目成仇。",
                sent, last_tr, "medium",
            )
        rec["current_state"] = new_state
        _append_transition(rec, ch_idx, fname, new_state, sent, "high")


def _update_knowledge_boundary(
    ch_idx: int,
    fname: str,
    sent: str,
    is_flashback: bool,
    alias_map: Dict[str, str],
    known_chars: Sequence[str],
    known_items: Sequence[str],
    known_locs: Sequence[str],
    hidden_from: Dict[Tuple[str, str], Dict[str, Any]],
    advisories: List[Dict[str, Any]],
) -> None:
    if is_flashback or HYPOTHETICAL_THREAT_RE.search(sent):
        return
    chars = _canonical_mentions(sent, known_chars, alias_map)
    topics = [t for t in list(known_items) + list(known_locs) if t in sent]
    if not chars or not topics:
        return

    m_hide = HIDE_FROM_RE.search(sent)
    if m_hide and not NEGATED_HIDE_RE.search(sent[: m_hide.start()]):
        target_raw = (m_hide.group(1) or m_hide.group(2) or "").strip()
        targets = _canonical_mentions(target_raw, known_chars, alias_map)
        for tgt in targets:
            for topic in topics:
                hidden_from[(tgt, topic)] = {
                    "chapter": ch_idx,
                    "file": fname,
                    "evidence": _clip(sent),
                    "topic": topic,
                }
        return

    m_learn = CHAR_LEARN_RE.search(sent)
    learner = _nearest_left_char(sent, chars, m_learn.start(), alias_map) if m_learn else None
    m_leak = LEAK_SPEAK_RE.search(sent)
    speaker = _nearest_left_char(sent, chars, m_leak.start(), alias_map) if m_leak else None
    for ch in chars:
        for topic in topics:
            key = (ch, topic)
            if key not in hidden_from:
                continue
            prior = hidden_from[key]
            if m_learn and learner == ch and not CHAR_DENY_KNOWLEDGE_RE.search(sent):
                hidden_from.pop(key, None)
                continue
            if (
                ch_idx > int(prior["chapter"])
                and m_leak
                and speaker == ch
                and not CHAR_DENY_KNOWLEDGE_RE.search(sent)
            ):
                _record_advisory(
                    advisories,
                    "knowledge_boundary_leak",
                    ch,
                    ch_idx,
                    fname,
                    f"角色「{ch}」在 Ch.{prior['chapter']} 被明确隐瞒了关于「{topic}」的信息，未见得知过程却在 Ch.{ch_idx} 直接提及/知晓。",
                    sent,
                    prior,
                    "medium",
                )
                hidden_from.pop(key, None)


def build_narrative_state(
    chapters_data: Sequence[Tuple[str, str]],
    semantic_mem: Dict[str, Any],
    target_chapter: Optional[int] = None,
    unreliable_chapters: Optional[Sequence[int]] = None,
) -> Dict[str, Any]:
    """Build deterministic evidence-backed state machines (items/chars/locs/relations/causal) <= target_chapter."""
    total = len(chapters_data)
    if total == 0:
        return {
            "schema_version": NARRATIVE_STATE_SCHEMA_VERSION,
            "version": APP_VERSION,
            "target_chapter": 0,
            "item_states": {},
            "character_states": {},
            "location_states": {},
            "relationship_states": {},
            "event_timeline": [],
            "unreliable_chapters": [],
            "advisories": [],
            "advisory_count": 0,
            "exempted_advisory_count": 0,
        }
    anchor_ch = total if target_chapter is None else max(1, min(int(target_chapter), total))
    known_chars, known_items, known_locs, alias_map = _collect_known_entities(semantic_mem, anchor_ch)
    unreliable_set: Set[int] = {int(c) for c in (unreliable_chapters or [])}

    item_states: Dict[str, Dict[str, Any]] = {}
    char_states: Dict[str, Dict[str, Any]] = {}
    loc_states: Dict[str, Dict[str, Any]] = {}
    rel_states: Dict[str, Dict[str, Any]] = {}
    hidden_from: Dict[Tuple[str, str], Dict[str, Any]] = {}
    event_timeline: List[Dict[str, Any]] = []
    advisories: List[Dict[str, Any]] = []

    for ch_idx, (fname, text) in enumerate(chapters_data[:anchor_ch], 1):
        if UNRELIABLE_MARKER_RE.search(text):
            unreliable_set.add(ch_idx)
        for raw_para in _PARA_BREAK_RE.split(text):
            para = raw_para.strip()
            if len(para) < 4:
                continue
            para_flashback = False
            last_char: Optional[str] = None
            last_item: Optional[str] = None
            for raw_sent in semantic_memory.SENTENCE_SPLIT_RE.split(para):
                sent = raw_sent.strip()
                if len(sent) < 4:
                    continue
                if PRESENT_RETURN_RE.search(sent):
                    para_flashback = False
                if FLASHBACK_RE.search(sent):
                    para_flashback = True
                is_flashback = para_flashback
                resolved_sent, used_coref, last_char, last_item = _resolve_pronoun_sentence(
                    sent, is_flashback, last_char, last_item, known_chars, known_items, alias_map
                )
                adv_before = len(advisories)
                _update_item_states(
                    ch_idx, fname, resolved_sent, is_flashback, alias_map, known_chars, known_items, item_states, advisories
                )
                _update_character_states(
                    ch_idx, fname, resolved_sent, is_flashback, alias_map, known_chars, known_items, known_locs, char_states, advisories
                )
                _update_location_states(
                    ch_idx, fname, resolved_sent, is_flashback, known_chars, known_locs, alias_map, loc_states, advisories
                )
                _update_relationship_states(
                    ch_idx, fname, resolved_sent, is_flashback, alias_map, known_chars, rel_states, advisories
                )
                _update_knowledge_boundary(
                    ch_idx, fname, resolved_sent, is_flashback, alias_map, known_chars, known_items, known_locs, hidden_from, advisories
                )
                _extract_causal_events(ch_idx, fname, sent, is_flashback, event_timeline, advisories)
                if used_coref:
                    for new_adv in advisories[adv_before:]:
                        new_adv["coref_resolved"] = True
                        new_adv["evidence"] = _clip(sent)
                        if new_adv["confidence"] == "high":
                            new_adv["confidence"] = "medium"

    exempted_count = 0
    for adv in advisories:
        if int(adv["chapter"]) in unreliable_set or int(adv.get("prior_chapter", -1)) in unreliable_set:
            adv["exempted_reason"] = "unreliable_narrator"
            adv["confidence"] = "low"
            exempted_count += 1

    conf_rank = {"high": 0, "medium": 1, "low": 2}
    advisories.sort(key=lambda a: (1 if a.get("exempted_reason") else 0, conf_rank.get(a["confidence"], 2), a["chapter"], a["type"], a["entity"]))
    return {
        "schema_version": NARRATIVE_STATE_SCHEMA_VERSION,
        "version": APP_VERSION,
        "target_chapter": anchor_ch,
        "item_states": item_states,
        "character_states": char_states,
        "location_states": loc_states,
        "relationship_states": rel_states,
        "event_timeline": event_timeline,
        "unreliable_chapters": sorted(unreliable_set),
        "advisories": advisories,
        "advisory_count": len(advisories) - exempted_count,
        "total_advisory_count": len(advisories),
        "exempted_advisory_count": exempted_count,
    }


def format_narrative_state_advisories(state_report: Dict[str, Any], max_items: int = 5, include_exempted: bool = False) -> str:
    """Format top N active (non-exempted) narrative state advisories for Evaluator preflight."""
    raw_advs = state_report.get("advisories") or []
    advs = raw_advs if include_exempted else [a for a in raw_advs if not a.get("exempted_reason")]
    if not advs or max_items <= 0:
        return ""
    lines: List[str] = []
    for idx, a in enumerate(advs[:max_items], 1):
        lines.append(
            f"{idx}. [{a['confidence'].upper()}] {a['type']} ({a['entity']}): {a['detail']} "
            f"[前文 Ch.{a['prior_chapter']}: 「{a['prior_evidence']}」 | 当前 Ch.{a['chapter']}: 「{a['evidence']}」]"
        )
    return "\n".join(lines)
