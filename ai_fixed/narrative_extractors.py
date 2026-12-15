#!/usr/bin/env python3
"""Item, character, location, causal, relationship, and knowledge state extractors for narrative_state."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

if __package__:
    from . import semantic_memory
    from .state_schema import is_figurative_expression
else:
    import semantic_memory  # type: ignore
    from state_schema import is_figurative_expression  # type: ignore


def _ns():
    if __package__:
        from . import narrative_state
        return narrative_state
    import narrative_state  # type: ignore
    return narrative_state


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

        if _ns().ITEM_REAPPEARED_RE.search(clause) and not _ns().NEGATED_ITEM_REAPPEAR_RE.search(clause):
            rec["current_state"] = "reappeared"
            if clause_chars:
                rec["current_owner"] = clause_chars[-1]
            _ns()._append_transition(rec, ch_idx, fname, "reappeared", sent, "high", actor=rec["current_owner"])
            continue

        if _ns().ITEM_DESTROYED_RE.search(clause) and not _ns().NEGATED_ITEM_LOSS_RE.search(clause):
            rec["current_state"] = "destroyed"
            rec["current_owner"] = None
            _ns()._append_transition(rec, ch_idx, fname, "destroyed", sent, "high")
            continue

        if _ns().ITEM_LOST_RE.search(clause) and not _ns().NEGATED_ITEM_LOSS_RE.search(clause):
            rec["current_state"] = "lost"
            rec["current_owner"] = None
            _ns()._append_transition(rec, ch_idx, fname, "lost", sent, "high")
            continue

        if _ns().ITEM_ACTIVE_USE_RE.search(clause) and not _ns()._WHERE_QUERY_RE.search(clause):
            actor = clause_chars[0] if clause_chars else None
            if not is_flashback and last_tr is not None:
                if prev_state == "destroyed":
                    _ns()._record_advisory(
                        advisories, "item_used_after_destroyed", item, ch_idx, fname,
                        f"道具「{item}」在 Ch.{last_tr['chapter']} 已标记毁坏，但在 Ch.{ch_idx} 非回忆语境下再次被使用。",
                        sent, last_tr, "high",
                    )
                elif prev_state == "lost":
                    _ns()._record_advisory(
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
                    _ns()._record_advisory(
                        advisories, "item_used_by_former_owner", item, ch_idx, fname,
                        f"道具「{item}」在 Ch.{last_tr['chapter']} 已由 {actor} 转交给 {rec['current_owner']}，但 Ch.{ch_idx} 仍由 {actor} 使用。",
                        sent, last_tr, "high",
                    )
            if not is_flashback and prev_state in {"unknown", "reappeared"}:
                rec["current_state"] = "acquired"
                if actor:
                    rec["current_owner"] = actor
                _ns()._append_transition(rec, ch_idx, fname, "acquired", sent, "medium", actor=actor)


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
    if is_flashback or _ns().HYPOTHETICAL_THREAT_RE.search(sent):
        return
    sent_items = [it for it in known_items if it in sent]
    if not sent_items:
        return
    sent_chars = _ns()._canonical_mentions(sent, known_chars, alias_map)
    if alias_map:
        pat_al, tok_al = _ns()._compile_mention_matcher(tuple(sorted(set(known_chars))), tuple(sorted(alias_map.items())))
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
                _ns()._record_advisory(
                    advisories, "item_used_after_destroyed", it, ch_idx, fname,
                    f"道具「{it}」在 Ch.{last_tr['chapter']} 已标记毁坏，但在 Ch.{ch_idx} 非回忆语境下再次被转交使用。",
                    sent, last_tr, "high",
                )
                transferred_items.add(it)
                continue
            if prev_state == "lost" and last_tr is not None:
                _ns()._record_advisory(
                    advisories, "item_used_after_lost", it, ch_idx, fname,
                    f"道具「{it}」在 Ch.{last_tr['chapter']} 已标记遗失，但在 Ch.{ch_idx} 未见找回即被转交使用。",
                    sent, last_tr, "medium",
                )
                transferred_items.add(it)
                continue
            rec["current_state"] = "transferred"
            rec["current_owner"] = receiver
            _ns()._append_transition(rec, ch_idx, fname, "transferred", sent, "high", actor=giver, target=receiver)
            transferred_items.add(it)

    carry_char: Optional[str] = None
    for raw_clause in semantic_memory.CLAUSE_SPLIT_RE.split(sent):
        clause = raw_clause.strip()
        if not clause:
            continue
        clause_chars = _ns()._canonical_mentions(clause, known_chars, alias_map)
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
    if in_quote and _ns().QUOTE_THREAT_RE.search(scope[: max(0, dead_pos)]):
        return None

    m_kill = _ns().KILL_ACTION_RE.search(scope)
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
        m_wit = _ns().WITNESS_CUE_RE.search(scope[: max(0, dead_pos)])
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
    if _ns().KINSHIP_SHIFT_RE.search(tail):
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
    if _ns().CHAR_LEARN_RE.search(clause) or _ns().CHAR_HIDE_RE.search(clause):
        stance = "concealed" if _ns().CHAR_HIDE_RE.search(clause) else "known"
        for fk in clause_facts:
            if not any(f["fact"] == fk for f in rec["knowledge_facts"]):
                rec["knowledge_facts"].append(
                    {"fact": fk, "stance": stance, "chapter": ch_idx, "file": fname, "evidence": _ns()._clip(sent)}
                )
    elif _ns().CHAR_DENY_KNOWLEDGE_RE.search(clause):
        for fk in clause_facts:
            prior_fact = next(
                (f for f in rec["knowledge_facts"] if f["fact"] == fk and int(f["chapter"]) < ch_idx), None
            )
            if prior_fact is not None:
                _ns()._record_advisory(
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
    m_dead = None if is_figurative_expression(clause) else _ns().CHAR_DECEASED_RE.search(clause)
    m_kill = None if is_figurative_expression(clause) else _ns().KILL_ACTION_RE.search(clause)
    m_inj = _ns().CHAR_INJURED_RE.search(clause)
    m_act = _ns().CHAR_ACTIVE_ACTION_RE.search(clause)
    m_role = _ns().CHAR_ROLE_RE.search(clause)

    if (m_dead or m_kill) and not _ns().NEGATED_DEATH_RE.search(clause) and not is_hypothetical:
        actor = _resolve_deceased_target(
            clause, active_chars, m_dead or m_kill, alias_map, fb_actor, sent=sent, clause_offset=clause_offset
        )
        if actor:
            rec = _ensure_char_record(char_states, actor)
            rec["vital_status"] = "deceased"
            _ns()._append_transition(rec, ch_idx, fname, "deceased", sent, "high")
    elif m_inj and not is_hypothetical:
        actor = _nearest_left_char(clause, active_chars, m_inj.start(), alias_map, fallback=fb_actor)
        if actor:
            rec = _ensure_char_record(char_states, actor)
            if rec["vital_status"] != "deceased":
                rec["vital_status"] = "injured"
                _ns()._append_transition(rec, ch_idx, fname, "injured", sent, "medium")
    elif m_act:
        actor = _nearest_left_char(clause, active_chars, m_act.start(), alias_map, fallback=fb_actor)
        if actor and actor not in reported_dead_in_sent:
            rec = _ensure_char_record(char_states, actor)
            dead_trs = [t for t in rec["transitions"] if t.get("state") == "deceased"]
            first_dead = dead_trs[0] if dead_trs else None
            if rec["vital_status"] == "deceased" and first_dead is not None and ch_idx > int(first_dead["chapter"]):
                reported_dead_in_sent.add(actor)
                _ns()._record_advisory(
                    advisories, "deceased_character_active", actor, ch_idx, fname,
                    f"角色「{actor}」在 Ch.{first_dead['chapter']} 已标记身亡，但在 Ch.{ch_idx} 非回忆语境下再次活跃行动。",
                    sent, first_dead, "high",
                )
    if m_role and not is_hypothetical:
        role_actor = _nearest_left_char(clause, active_chars, m_role.start(), alias_map, fallback=fb_actor)
        if role_actor:
            rec = _ensure_char_record(char_states, role_actor)
            rec["role"] = m_role.group(0)
            _ns()._append_transition(rec, ch_idx, fname, f"role:{m_role.group(0)}", sent, "medium")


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
    sent_chars = _ns()._canonical_mentions(sent, known_chars, alias_map)
    if not sent_chars:
        return
    fact_tokens = [tok for tok in (*known_items, *known_locs) if tok in sent]
    is_hypothetical = bool(_ns().HYPOTHETICAL_THREAT_RE.search(sent))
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
        clause_chars = _ns()._canonical_mentions(clause, known_chars, alias_map)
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
            m_kverb = _ns().CHAR_LEARN_RE.search(clause) or _ns().CHAR_HIDE_RE.search(clause) or _ns().CHAR_DENY_KNOWLEDGE_RE.search(clause)
            k_pos = m_kverb.start() if m_kverb else len(clause)
            know_actor = _nearest_left_char(clause, active_chars, k_pos, alias_map, fallback=fb_actor)
            if know_actor:
                _update_character_knowledge(
                    ch_idx, fname, clause, sent, know_actor, _ensure_char_record(char_states, know_actor), fact_tokens, advisories
                )
        if clause_chars:
            cand_carry, c_pos, c_end = _nearest_left_char_span(clause, clause_chars, len(clause), alias_map, fallback=clause_chars[0])
            if cand_carry and c_end != -1 and _ns().KINSHIP_SHIFT_RE.search(clause[c_end:]):
                carry_char = None
            else:
                carry_char = cand_carry


def _ensure_loc_record(loc_states: Dict[str, Dict[str, Any]], loc: str) -> Dict[str, Any]:
    return loc_states.setdefault(loc, {"entity": loc, "current_state": "open", "transitions": []})


def _check_location_clause(
    ch_idx: int,
    fname: str,
    clause: str,
    sent: str,
    loc: str,
    has_actor: bool,
    loc_states: Dict[str, Dict[str, Any]],
    advisories: List[Dict[str, Any]],
) -> None:
    ns = _ns()
    rec = _ensure_loc_record(loc_states, loc)
    prev_state = rec["current_state"]
    last_tr = rec["transitions"][-1] if rec["transitions"] else None
    neg_loc = bool(ns.NEGATED_LOC_RE.search(clause))

    if ns.LOC_OPEN_RE.search(clause) and not ns.NEGATED_LOC_REOPEN_RE.search(clause) and not neg_loc:
        rec["current_state"] = "open"
        ns._append_transition(rec, ch_idx, fname, "open", sent, "high")
    elif ns.LOC_DESTROYED_RE.search(clause) and not neg_loc:
        rec["current_state"] = "destroyed"
        ns._append_transition(rec, ch_idx, fname, "destroyed", sent, "high")
    elif ns.LOC_CLOSED_RE.search(clause) and not neg_loc:
        rec["current_state"] = "closed"
        ns._append_transition(rec, ch_idx, fname, "closed", sent, "high")
    elif ns.LOC_OCCUPIED_RE.search(clause) and not neg_loc:
        rec["current_state"] = "occupied"
        ns._append_transition(rec, ch_idx, fname, "occupied", sent, "medium")
    elif (
        has_actor
        and prev_state in {"destroyed", "closed"}
        and last_tr is not None
        and ch_idx > int(last_tr["chapter"])
        and ns.LOC_CASUAL_ENTRY_RE.search(clause)
        and not ns.LOC_RUINS_INSPECT_RE.search(clause)
    ):
        adv_type = "location_entered_after_destroyed" if prev_state == "destroyed" else "location_entered_after_closed"
        ns._record_advisory(
            advisories, adv_type, loc, ch_idx, fname,
            f"地点「{loc}」在 Ch.{last_tr['chapter']} 已标记为 {prev_state}，但 Ch.{ch_idx} 人物仍常规进入该地点。",
            sent, last_tr, "medium",
        )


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
    if is_flashback or _ns().HYPOTHETICAL_THREAT_RE.search(sent):
        return
    sent_locs = [l for l in known_locs if l in sent]
    if not sent_locs:
        return
    carry_char: Optional[str] = None
    for raw_clause in semantic_memory.CLAUSE_SPLIT_RE.split(sent):
        clause = raw_clause.strip()
        if not clause:
            continue
        clause_chars = _ns()._canonical_mentions(clause, known_chars, alias_map)
        has_actor = bool(clause_chars or carry_char)
        for loc in [l for l in sent_locs if l in clause]:
            _check_location_clause(ch_idx, fname, clause, sent, loc, has_actor, loc_states, advisories)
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
    m = _ns().CAUSAL_SPLIT_RE.search(sent)
    if m is None:
        return
    cause = _ns().CAUSAL_PREFIX_RE.sub("", sent[: m.start()]).strip("，,；;：: ")
    effect = sent[m.end() :].strip("，,；;：: ")
    if len(cause) < 3 or len(effect) < 3:
        return
    clipped_eff = _ns()._clip(effect, 60)
    neg_cue = bool(_ns()._CAUSAL_NEG_RE.search(clipped_eff))
    for prev in event_timeline:
        if prev.get("relation") != "caused_by" or int(prev["chapter"]) >= ch_idx:
            continue
        prev_eff = str(prev.get("effect", ""))
        prev_neg = bool(_ns()._CAUSAL_NEG_RE.search(prev_eff))
        if neg_cue != prev_neg:
            clean_a = _ns()._CAUSAL_STRIP_RE.sub("", prev_eff)
            clean_b = _ns()._CAUSAL_STRIP_RE.sub("", clipped_eff)
            if len(clean_a) >= 6 and len(clean_b) >= 6 and (clean_a in clean_b or clean_b in clean_a):
                event_timeline.append({
                    "chapter": ch_idx,
                    "file": fname,
                    "relation": "contradicts",
                    "cue": m.group(0),
                    "prior_chapter": prev["chapter"],
                    "prior_effect": prev_eff,
                    "effect": clipped_eff,
                    "evidence": _ns()._clip(sent, 80),
                    "confidence": "medium",
                })
                _ns()._record_advisory(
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
        "cause": _ns()._clip(cause, 60),
        "effect": clipped_eff,
        "evidence": _ns()._clip(sent, 80),
        "confidence": "high" if _ns().CAUSAL_PREFIX_RE.search(sent[: m.start()]) else "medium",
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
    explicit_chars = _ns()._canonical_mentions(sent, known_chars, alias_map)
    explicit_items = [it for it in known_items if it in sent]
    resolved = sent
    used_coref = False

    if not explicit_chars and last_char and _ns().PRONOUN_CHAR_SUBJ_RE.search(resolved):
        resolved = _ns().PRONOUN_CHAR_SUBJ_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{last_char}", resolved, count=1)
        used_coref = True
    if not explicit_items and last_item and _ns().PRONOUN_ITEM_RE.search(resolved):
        resolved = _ns().PRONOUN_ITEM_RE.sub(lambda _: last_item, resolved, count=1)
        used_coref = True

    next_char = explicit_chars[0] if len(explicit_chars) == 1 else (None if len(explicit_chars) >= 2 else last_char)
    next_item = explicit_items[0] if len(explicit_items) == 1 else (None if len(explicit_items) >= 2 else last_item)
    return resolved, used_coref, next_char, next_item


def _mentions_in_text_order(text: str, names: Sequence[str], alias_map: Dict[str, str]) -> List[str]:
    return _ns()._canonical_mentions(text, names, alias_map)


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
    if is_flashback or _ns().HYPOTHETICAL_THREAT_RE.search(sent):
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
        for pat, st in ((_ns().REL_BETRAY_RE, "betrayed"), (_ns().REL_HOSTILE_RE, "hostile"), (_ns().REL_RECONCILE_RE, "reconciled"), (_ns().REL_ALLY_RE, "ally")):
            m = pat.search(clause)
            if m:
                cue_match, new_state = m, st
                break
        if not new_state or cue_match is None:
            continue
        if _ns().NEGATED_REL_RE.search(clause[: cue_match.start()]):
            continue
        a, b = sorted(carry_pair[:2])
        pair_key = f"{a}<->{b}"
        rec = rel_states.setdefault(pair_key, {"pair": [a, b], "current_state": "neutral", "transitions": []})
        prev_state = rec["current_state"]
        last_tr = rec["transitions"][-1] if rec["transitions"] else None
        if new_state == "ally" and prev_state in {"hostile", "betrayed"} and last_tr is not None and ch_idx > int(last_tr["chapter"]):
            _ns()._record_advisory(
                advisories, "relationship_jump", pair_key, ch_idx, fname,
                f"角色关系「{pair_key}」在 Ch.{last_tr['chapter']} 处于 {prev_state} 状态，未经和解即在 Ch.{ch_idx} 直接进入结盟合作。",
                sent, last_tr, "medium",
            )
        elif new_state == "hostile" and prev_state == "ally" and last_tr is not None and ch_idx > int(last_tr["chapter"]):
            _ns()._record_advisory(
                advisories, "relationship_jump", pair_key, ch_idx, fname,
                f"角色关系「{pair_key}」在 Ch.{last_tr['chapter']} 处于结盟状态，未经背叛或冲突铺垫即在 Ch.{ch_idx} 直接反目成仇。",
                sent, last_tr, "medium",
            )
        rec["current_state"] = new_state
        _ns()._append_transition(rec, ch_idx, fname, new_state, sent, "high")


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
    if is_flashback or _ns().HYPOTHETICAL_THREAT_RE.search(sent):
        return
    chars = _ns()._canonical_mentions(sent, known_chars, alias_map)
    topics = [t for t in list(known_items) + list(known_locs) if t in sent]
    if not chars or not topics:
        return

    m_hide = _ns().HIDE_FROM_RE.search(sent)
    if m_hide and not _ns().NEGATED_HIDE_RE.search(sent[: m_hide.start()]):
        target_raw = (m_hide.group(1) or m_hide.group(2) or "").strip()
        targets = _ns()._canonical_mentions(target_raw, known_chars, alias_map)
        for tgt in targets:
            for topic in topics:
                hidden_from[(tgt, topic)] = {
                    "chapter": ch_idx,
                    "file": fname,
                    "evidence": _ns()._clip(sent),
                    "topic": topic,
                }
        return

    m_learn = _ns().CHAR_LEARN_RE.search(sent)
    learner = _nearest_left_char(sent, chars, m_learn.start(), alias_map) if m_learn else None
    m_leak = _ns().LEAK_SPEAK_RE.search(sent)
    speaker = _nearest_left_char(sent, chars, m_leak.start(), alias_map) if m_leak else None
    for ch in chars:
        for topic in topics:
            key = (ch, topic)
            if key not in hidden_from:
                continue
            prior = hidden_from[key]
            if m_learn and learner == ch and not _ns().CHAR_DENY_KNOWLEDGE_RE.search(sent):
                hidden_from.pop(key, None)
                continue
            if (
                ch_idx > int(prior["chapter"])
                and m_leak
                and speaker == ch
                and not _ns().CHAR_DENY_KNOWLEDGE_RE.search(sent)
            ):
                _ns()._record_advisory(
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


