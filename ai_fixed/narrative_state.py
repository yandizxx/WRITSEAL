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
    from .state_schema import extract_known_entities, is_figurative_expression
    from .config_loader import get_package_version
else:
    import semantic_memory  # type: ignore
    from state_schema import extract_known_entities, is_figurative_expression  # type: ignore
    from config_loader import get_package_version  # type: ignore

APP_VERSION: str = f"v{get_package_version()}"
NARRATIVE_STATE_SCHEMA_VERSION: str = "1.1"

FLASHBACK_RE = re.compile(
    r"(?:回忆起|回忆|想起|当年|从前|曾记得|梦里|梦见|恍惚间|仿佛看见|如果当时|要是当年|照片里|旧照片|遗物里)"
)
PRESENT_RETURN_RE = re.compile(r"(?:回到现实|睁开眼|回过神|拉回现实|如今|此时此刻|随后|接着)")
NEGATED_DEATH_RE = re.compile(r"(?:没死|没有死|未死|死不了|差点死|险些丧命|险些身亡|死里逃生|假死|并未身亡|没有遇害|并未遇害|(?:没|没有|并未|未曾|差点|险些)[^，,；;：:]{0,6}(?:打死|杀死|刺死|捅死|毒死|掐死|勒死|枪杀|射杀|击毙|害死|弄死|砍死|撞死|处决|干掉))")
NEGATED_ITEM_REAPPEAR_RE = re.compile(
    r"(?:并没有|并未|没有|未能|从未|始终没|始终没有|一直没|一直没有|再也没|还没|还未|无法|未能)[^，。！？；\n]{0,4}"
    r"(?:找回|寻回|失而复得|修好|修复|重铸|完好如初|重新出现|重新拿到|重新获得|拿回|取回)"
)
NEGATED_ITEM_LOSS_RE = re.compile(
    r"(?:没|没有|并未|未曾|差点|险些|幸好没|好在没)[^，,；;：:]{0,6}(?:丢|弄丢|遗失|烧毁|摔碎|砸碎|毁掉|撕毁|撕碎|被偷|被抢|失窃)"
)
NEGATED_LOC_RE = re.compile(
    r"(?:没|没有|并未|未曾|差点|险些|幸好没|好在没)[^，,；;：:]{0,6}(?:倒闭|查封|停业|封锁|关闭|废弃|烧毁|坍塌|倒塌|炸毁|拆毁|拆除)"
)
NEGATED_LOC_REOPEN_RE = re.compile(
    r"(?:并没有|并未|没有|未能|从未|始终没|始终没有|一直没|一直没有|再也没|还没|还未|尚未|无法|没|未)[^，,；;：:]{0,6}"
    r"(?:重新开业|重启|解封|重建|恢复营业)"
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
    return extract_known_entities(scoped_mem, anchor_ch=anchor_ch)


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



if __package__:
    from .narrative_extractors import (
        _check_item_clause,
        _ensure_char_record,
        _ensure_item_record,
        _ensure_loc_record,
        _extract_causal_events,
        _is_inside_open_quote,
        _mentions_in_text_order,
        _nearest_left_char,
        _nearest_left_char_span,
        _nearest_right_char,
        _process_character_clause,
        _resolve_deceased_target,
        _resolve_pronoun_sentence,
        _update_character_knowledge,
        _update_character_states,
        _update_item_states,
        _update_knowledge_boundary,
        _update_location_states,
        _update_relationship_states,
    )
else:
    from narrative_extractors import (  # type: ignore
        _check_item_clause,
        _ensure_char_record,
        _ensure_item_record,
        _ensure_loc_record,
        _extract_causal_events,
        _is_inside_open_quote,
        _mentions_in_text_order,
        _nearest_left_char,
        _nearest_left_char_span,
        _nearest_right_char,
        _process_character_clause,
        _resolve_deceased_target,
        _resolve_pronoun_sentence,
        _update_character_knowledge,
        _update_character_states,
        _update_item_states,
        _update_knowledge_boundary,
        _update_location_states,
        _update_relationship_states,
    )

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
