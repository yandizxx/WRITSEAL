#!/usr/bin/env python3
"""Deterministic chapter-level entity, relation, transfer, and event extraction for WRITSEAL."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

if __package__:
    from .chapter_discovery import count_visible_chars
    from . import novel_memory
else:
    from chapter_discovery import count_visible_chars  # type: ignore
    import novel_memory  # type: ignore

MAX_EVENTS_PER_CHAPTER: int = 3
MAX_EVENT_CHARS: int = 120
SENTENCE_SPLIT_RE = re.compile(r"[\n。！？!?]+")
NUMERIC_EVENT_RE = re.compile(r"\d+(?:\.\d+)?(?:万|亿|元|家|岁|年|月|日|天|次|层|米)")
ALLOWED_ENTITY_TYPES = frozenset({"character", "item", "location"})
TRANSFER_VERB_RE = re.compile(r"(?:交给|递给|送给|转给|留给|还给)")
CLAUSE_SPLIT_RE = re.compile(r"[，,；;：:]+")
TRANSFER_NEGATION_RE = re.compile(r"(?:根本没有|没有打算|并未打算|没有|并未|不曾|拒绝|不会|不要|不能|没|未|别)[^，,；;：:]{0,30}")
DIALOGUE_CUE_RE = re.compile(r"(?:说道|问道|答道|低声问|冷声道|笑道|怒道|告诉|回道|问|说|答|「|“|\")")
POSSESS_VERB_RE = re.compile(r"(?:拿着|握着|戴着|拎着|揣着|掏出|递给|交给|送给|收起|带着|放下|留下|取出|买下|抓着|抱着|背着|提着|藏着|拿|握|戴|拎|揣|掏|递|交|带|放|留|取|买|抓|抱|背|提|藏)")
LOCATED_VERB_RE = re.compile(r"(?:走进|来到|到达|回到|站在|坐在|留在|离开|赶到|去了|进入|踏入|住在|躲进|冲进|在)")

LOCATION_SUFFIXES = (
    "公证处", "办公室", "咖啡馆", "派出所", "实验室", "会议室", "候车室", "医院",
    "茶馆", "仓库", "书店", "码头", "机场", "车站", "酒店", "酒馆", "饭店", "公司",
    "大厦", "广场", "公园", "学校", "学院", "诊所", "药房", "银行", "工厂", "作坊",
    "副舱", "主舱", "货舱", "船舱", "机舱", "舰桥", "密室", "暗室", "大殿", "正殿",
    "宫殿", "山门", "山庄", "客栈", "寺庙", "官衙", "衙门", "军营", "城楼", "堡垒",
    "基地", "控制室",
)
LOCATION_SUFFIX_ALT = "|".join(sorted(LOCATION_SUFFIXES, key=len, reverse=True))
LOCATION_PREFIX_FORBIDDEN = "的得地看骂开说等想听打做拿放找去来把被让给向对与跟在是有没不也就都还又再很最太更"
LOCATION_RE = re.compile(
    rf"(?:走进|来到|到达|回到|站在|坐在|留在|离开|赶到|去了|进入|踏入|住在|躲进|冲进|在)"
    rf"(?:这间|那间|这座|那座|这家|那家)?((?:(?![{LOCATION_PREFIX_FORBIDDEN}])[\u4e00-\u9fff]){{0,4}}(?:{LOCATION_SUFFIX_ALT}))"
)
LOCATION_STOP_PREFIXES = ("一个", "这里", "那里", "某个", "这家", "那家", "自己", "他们", "我们")
SummarizerFn = Callable[[int, str, str], Dict[str, Any]]


def compute_chapter_digest(text: str) -> str:
    """Return deterministic SHA-256 hex digest of UTF-8 chapter text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


ENTITY_VERB_TAILS = novel_memory.NAME_VERB_TAILS | set("拿提拎扛放合开关带推拉握赶离进出抽写冷掏还愣喊却才并曾忽突")
NON_PERSON_BIGRAMS = frozenset({
    "马上", "万一", "高声", "黄昏", "周围", "白纸", "钱包", "毛巾", "方桌", "周末", "周日",
    "高楼", "石阶", "常常", "陆续", "何必", "何时", "文字", "文章", "顾客", "和平", "安全",
    "问题", "文件", "公司", "明天", "昨天", "今天", "时候", "时间", "东西", "南北", "方向",
    "方法", "方便", "清楚", "明白", "简单", "普通", "正常", "突然", "果然", "居然", "竟然",
    "当然", "虽然", "但是", "如果", "因为", "所以", "不过", "而且", "或者", "还是", "已经",
    "一直", "一起", "一定", "一般", "一点", "一下", "一边", "一面", "大家", "人们", "众人",
    "别人", "自己", "对方", "旁边", "里面", "外面", "上面", "下面", "前面", "后面", "中间",
    "门口", "窗外", "房间", "大厅", "老家", "手里", "心里", "眼里", "嘴里", "脸上", "身上",
    "头上", "脚下", "刚才", "刚刚", "完全", "实在", "其实", "甚至", "只是", "只有", "只要",
    "方才", "胡说", "何况", "何等", "何故", "何处", "何人", "常言", "白日", "黄金", "白银",
    "马车", "马匹", "石头", "石桥", "高处", "高墙", "万里", "万岁", "林木", "江山", "江湖",
    "金银", "钱财", "田地", "花草",
})
_ADV_MOD = r"(?:忽然|突然|连忙|赶紧|立刻|直接|并未|没有|特意|刻意|独自|含泪|高声|低声|冷声|缓缓|轻轻|静静|慢慢|再次|依然|仍)?"
EXTRA_CHAR_ACTION_RE = re.compile(
    r"(?:^|[^\u4e00-\u9fff]|[和与跟让叫]|看着|看见|见到|望着)"
    rf"([{novel_memory.COMMON_SURNAMES}][\u4e00-\u9fff]{{1,2}}?)"
    + _ADV_MOD
    + r"(?:说|道|问|答|站|坐|走|推|拉|把|拿|握|盯|看|摸|回|在|将|递|接|笑|叹|摇|点|转身|靠|蹲|提|赶|离|进|出|抽|写|带|并肩|查明|得知|发现|却说|遇害|身亡|去世|中弹|受伤|瞒着|隐瞒|守灵|潜入|立誓|反目|结盟|收殓)"
)
ROLE_PREFIX_CHAR_RE = re.compile(
    r"(?:老将军|大将军|将军|御史|丞相|尚书|太守|知府|大人|侍卫|门生|幕僚|谋士|太子|王爷|侯爷|国师|刺史|县令|都督|"
    r"剑修|刀修|体修|散修|同门|师兄|师姐|师弟|师妹|师父|师尊|掌门|长老|宗主|真人|道长|仙子|公子|少侠|大侠|"
    r"刑警|法医|警官|侦探|局长|队长|副队长|探长|律师|法官|检察官|医生|医师|护士|教授|院长|主任|记者|编辑|主管|总监|老板|经理|"
    r"舰长|船长|副舰长|导航员|领航员|工程师|技术员|研究员|博士|指挥官|中校|上校|少校|上尉|中尉|少尉|特工|黑客)"
    rf"([{novel_memory.COMMON_SURNAMES}][\u4e00-\u9fff]{{1,2}}?)"
    r"(?=$|[^\u4e00-\u9fff]|[与和跟在把将对向从被给让叫说问答走站坐推拉看盯摸回笑叹摇点守含病力潜发瞒并没未忽突悄冷低高缓轻静独直立连赶仍已还才却特刻故暗再])"
)
PAIRED_CHAR_RE = re.compile(
    r"(?:^|[^\u4e00-\u9fff])"
    rf"([{novel_memory.COMMON_SURNAMES}][\u4e00-\u9fff]{{1,2}}?)"
    r"[与和跟]"
    rf"([{novel_memory.COMMON_SURNAMES}][\u4e00-\u9fff]{{1,2}}?)"
    r"(?=在|于|并肩|结盟|立誓|反目|决裂|联手|合作|同行|交谈|争执|对峙|相见|重逢|一同|一起|共同|商议|约定|密谈|交手)"
)
CHAR_RECIPIENT_RE = re.compile(
    rf"(?:交给|递给|送给|转给|留给|还给)([{novel_memory.COMMON_SURNAMES}][\u4e00-\u9fff]{{1,2}})(?:$|[^\u4e00-\u9fff]|[的了着过])"
)
EXTRA_TRACKED_ITEMS = (
    "笔记本", "档案袋", "录音笔", "打火机",
    "反应堆密钥", "密钥", "芯片", "密信", "密旨", "兵符", "玉佩", "令牌",
    "账册", "图纸", "地图", "样本", "权限卡", "圣旨", "剑谱", "灵石",
)


def _normalize_entity_name(raw: str) -> str:
    name = raw.strip()
    if len(name) == 3 and name[-1] in ENTITY_VERB_TAILS:
        name = name[:-1]
    return name


def _iter_character_spans(text: str) -> List[Tuple[Tuple[int, int], str]]:
    """Yield (span, raw_name) pairs across all deterministic character cues."""
    hits: List[Tuple[Tuple[int, int], str]] = []
    single_rxs = (
        novel_memory.NAME_WITH_ACTION_RE,
        EXTRA_CHAR_ACTION_RE,
        ROLE_PREFIX_CHAR_RE,
        CHAR_RECIPIENT_RE,
        novel_memory.TITLE_NAME_RE,
        novel_memory.VOCATIVE_RE,
    )
    for rx in single_rxs:
        for m in rx.finditer(text):
            hits.append(((m.start(1), m.end(1)), m.group(1)))
    for m in PAIRED_CHAR_RE.finditer(text):
        hits.append(((m.start(1), m.end(1)), m.group(1)))
        hits.append(((m.start(2), m.end(2)), m.group(2)))
    return hits


def _extract_typed_entities(
    text: str,
    extra_locations: Optional[Sequence[str]] = None,
) -> Tuple[Dict[str, int], Dict[str, str]]:
    """Extract deterministic typed entities (character / item / location) for a chapter."""
    counts: Dict[str, int] = {}
    etypes: Dict[str, str] = {}

    seen_char_spans: Set[Tuple[int, int]] = set()
    for span, raw_name in _iter_character_spans(text):
        if span in seen_char_spans:
            continue
        name = _normalize_entity_name(raw_name)
        if len(name) < 2 or name in novel_memory.STOP_NAMES or name in NON_PERSON_BIGRAMS:
            continue
        seen_char_spans.add(span)
        counts[name] = counts.get(name, 0) + 1
        etypes[name] = "character"

    for item in (*novel_memory.TRACKED_ITEMS, *EXTRA_TRACKED_ITEMS):
        occ = text.count(item)
        if occ > 0:
            counts[item] = counts.get(item, 0) + occ
            etypes.setdefault(item, "item")

    matched_extra_locs: List[str] = []
    for custom_loc in (extra_locations or ()):
        loc = str(custom_loc).strip()
        if not loc:
            continue
        occ = text.count(loc)
        if occ > 0:
            matched_extra_locs.append(loc)
            counts[loc] = counts.get(loc, 0) + occ
            etypes[loc] = "location"

    for m in LOCATION_RE.finditer(text):
        loc = m.group(1).strip()
        if len(loc) < 2 or len(loc) > 6:
            continue
        if any(loc.startswith(pref) for pref in LOCATION_STOP_PREFIXES):
            continue
        if loc in novel_memory.STOP_NAMES or etypes.get(loc) in {"character", "item"}:
            continue
        if any(loc in ex for ex in matched_extra_locs):
            continue
        counts[loc] = counts.get(loc, 0) + 1
        etypes[loc] = "location"

    ordered_counts = dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
    return ordered_counts, etypes


def _extract_entities(text: str) -> Dict[str, int]:
    """Backward-compatible wrapper returning combined entity mention counts."""
    counts, _ = _extract_typed_entities(text)
    return counts


def _select_transfer_items(clause: str, clause_items: List[str], v_start: int) -> List[str]:
    if len(clause_items) <= 1:
        return clause_items
    ba_pos = clause.rfind("把", 0, v_start)
    if ba_pos == -1:
        ba_pos = clause.rfind("将", 0, v_start)
    if ba_pos != -1:
        scoped = [it for it in clause_items if ba_pos < clause.rfind(it, 0, v_start) < v_start]
        if scoped:
            return scoped
    pre_items = [(clause.rfind(it, 0, v_start), it) for it in clause_items if clause.rfind(it, 0, v_start) != -1]
    if pre_items:
        return [max(pre_items, key=lambda x: x[0])[1]]
    post_items = [(clause.find(it, v_start), it) for it in clause_items if clause.find(it, v_start) != -1]
    return [min(post_items, key=lambda x: x[0])[1]] if post_items else clause_items


def _extract_sentence_transfers(
    sent: str,
    present_chars: List[str],
    present_items: List[str],
) -> List[Tuple[str, str, str]]:
    """Extract clause-scoped directional (giver, receiver, item) transfers, skipping negated/interrogative clauses."""
    if len(present_chars) < 2 or not present_items:
        return []
    if sent.rstrip().endswith(("?", "？")):
        return []
    found: List[Tuple[str, str, str]] = []
    seen: Set[Tuple[str, str, str]] = set()
    carry_subject: Optional[str] = None
    for raw_clause in CLAUSE_SPLIT_RE.split(sent):
        clause = raw_clause.strip()
        if not clause or "?" in clause or "？" in clause or "是否" in clause:
            continue
        clause_chars = [c for c in present_chars if c in clause]
        clause_items = [it for it in present_items if it in clause]
        for m in TRANSFER_VERB_RE.finditer(clause):
            v_start, v_end = m.start(), m.end()
            if TRANSFER_NEGATION_RE.search(clause[:v_start]):
                continue
            pre_chars = [(clause.rfind(c, 0, v_start), c) for c in clause_chars if clause.rfind(c, 0, v_start) != -1]
            post_chars = [(clause.find(c, v_end), c) for c in clause_chars if clause.find(c, v_end) != -1]
            giver = max(pre_chars, key=lambda x: x[0])[1] if pre_chars else carry_subject
            if not giver or not post_chars or not clause_items:
                continue
            receiver = min(post_chars, key=lambda x: x[0])[1]
            if giver == receiver:
                continue
            for it in _select_transfer_items(clause, clause_items, v_start):
                triple = (giver, receiver, it)
                if triple not in seen:
                    seen.add(triple)
                    found.append(triple)
        if clause_chars:
            carry_subject = min(clause_chars, key=lambda c: clause.find(c))
    return found


def _bump_chapter_edge(
    edge_map: Dict[Tuple[str, str, str], Dict[str, Any]],
    src_n: str,
    rtype: str,
    tgt_n: str,
    item: str = "",
    evidence: str = "",
    conf: str = "medium",
) -> None:
    rec = edge_map.setdefault(
        (src_n, rtype, tgt_n),
        {"source": src_n, "relation": rtype, "target": tgt_n, "weight": 0, "confidence": conf},
    )
    rec["weight"] += 1
    if item:
        its = rec.setdefault("items", [])
        if item not in its:
            its.append(item)
    if evidence and not rec.get("evidence"):
        rec["evidence"] = evidence[:60]


def _record_clause_possesses_and_locations(
    edge_map: Dict[Tuple[str, str, str], Dict[str, Any]],
    sent: str,
    present_chars: List[str],
    present_items: List[str],
    transferred_items: Set[str],
    locs: List[str],
) -> None:
    carry_subject: Optional[str] = None
    for raw_clause in CLAUSE_SPLIT_RE.split(sent):
        clause = raw_clause.strip()
        if not clause:
            continue
        clause_chars = [c for c in present_chars if c in clause]
        active_chars = clause_chars if clause_chars else ([carry_subject] if carry_subject else [])
        m_poss = POSSESS_VERB_RE.search(clause) if (present_items and active_chars) else None
        if m_poss and not re.search(r"(?:哪里|哪儿|在哪)", clause):
            for it in present_items:
                if it in transferred_items or it not in clause:
                    continue
                if TRANSFER_NEGATION_RE.search(clause[: m_poss.start()]):
                    continue
                it_pos = clause.find(it)
                owner = min(
                    active_chars,
                    key=lambda c: (0 if clause.find(c) <= it_pos else 1, abs(it_pos - clause.find(c))),
                )
                _bump_chapter_edge(edge_map, owner, "possesses", it, evidence=sent, conf="medium")
        m_loc = LOCATED_VERB_RE.search(clause) if (locs and active_chars) else None
        if m_loc and not TRANSFER_NEGATION_RE.search(clause[: m_loc.start()]):
            for loc in [l for l in locs if l in clause]:
                for ch_name in active_chars:
                    _bump_chapter_edge(edge_map, ch_name, "located_at", loc, evidence=sent, conf="high")
        if clause_chars:
            carry_subject = min(clause_chars, key=lambda c: clause.find(c))


def _record_sentence_relations(
    edge_map: Dict[Tuple[str, str, str], Dict[str, Any]],
    sent: str,
    present_chars: List[str],
    items: List[str],
    locs: List[str],
) -> None:
    if len(present_chars) >= 2:
        has_dialogue = bool(DIALOGUE_CUE_RE.search(sent))
        for i, src_c in enumerate(present_chars):
            for tgt_c in present_chars[i + 1:]:
                _bump_chapter_edge(edge_map, src_c, "co_occurs", tgt_c, conf="medium")
                if has_dialogue:
                    _bump_chapter_edge(edge_map, src_c, "dialogue_with", tgt_c, evidence=sent, conf="high")

    present_items = [it for it in items if it in sent]
    transferred_items: Set[str] = set()
    for giver, receiver, it in _extract_sentence_transfers(sent, present_chars, present_items):
        _bump_chapter_edge(edge_map, giver, "transferred_to", receiver, item=it, evidence=sent, conf="high")
        transferred_items.add(it)

    _record_clause_possesses_and_locations(edge_map, sent, present_chars, present_items, transferred_items, locs)


def _extract_chapter_relations(
    text: str,
    entity_types: Dict[str, str],
) -> List[Dict[str, Any]]:
    """Extract deterministic sentence-level relations: co_occurs, dialogue_with, transferred_to, possesses, located_at."""
    chars = [n for n, t in entity_types.items() if t == "character"]
    items = [n for n, t in entity_types.items() if t == "item"]
    locs = [n for n, t in entity_types.items() if t == "location"]
    if not chars:
        return []
    edge_map: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for raw_sent in SENTENCE_SPLIT_RE.split(text):
        sent = raw_sent.strip()
        if len(sent) < 4:
            continue
        present_chars = sorted({c for c in chars if c in sent})
        if present_chars:
            _record_sentence_relations(edge_map, sent, present_chars, items, locs)
    return sorted(edge_map.values(), key=lambda r: (-r["weight"], r["relation"], r["source"], r["target"]))


def _extract_time_anchors(text: str) -> List[str]:
    seen: List[str] = []
    for m in novel_memory.TIME_ANCHOR_RE.finditer(text):
        tok = m.group(1).strip()
        if tok and tok not in seen:
            seen.append(tok)
    return seen


def _extract_key_events(
    text: str,
    entities: Dict[str, int],
    time_anchors: List[str],
    max_events: int = MAX_EVENTS_PER_CHAPTER,
) -> List[str]:
    """Select up to `max_events` high-signal sentences in narrative order."""
    if max_events <= 0:
        return []
    raw_sents = [s.strip() for s in SENTENCE_SPLIT_RE.split(text) if s.strip()]
    if not raw_sents:
        return []
    scored: List[Tuple[float, int, str]] = []
    entity_names = list(entities.keys())
    for idx, sent in enumerate(raw_sents):
        if len(sent) < 8:
            continue
        ent_hits = sum(1 for name in entity_names if name in sent)
        time_hits = sum(1 for anc in time_anchors if anc in sent)
        num_hits = len(NUMERIC_EVENT_RE.findall(sent))
        len_bonus = 0.5 if 15 <= len(sent) <= MAX_EVENT_CHARS else 0.0
        score = 2.0 * ent_hits + 2.0 * time_hits + 1.5 * num_hits + len_bonus
        if idx == 0:
            score += 0.25
        scored.append((score, idx, sent))
    if not scored:
        fallback = raw_sents[0]
        return [fallback[:MAX_EVENT_CHARS]]
    scored.sort(key=lambda item: (-item[0], item[1]))
    if max_events >= 3 and len(scored) >= 3 and len(raw_sents) >= 3:
        n_s = len(raw_sents)
        b1, b2 = max(1, n_s // 3), max(2, (2 * n_s) // 3)
        picked: List[Tuple[float, int, str]] = []
        used_idx: Set[int] = set()
        for lo, hi in ((0, b1), (b1, b2), (b2, n_s)):
            cand = next((it for it in scored if lo <= it[1] < hi and it[1] not in used_idx), None)
            if cand is not None:
                picked.append(cand)
                used_idx.add(cand[1])
        for it in scored:
            if len(picked) >= max_events:
                break
            if it[1] not in used_idx:
                picked.append(it)
                used_idx.add(it[1])
        chosen = sorted(picked[:max_events], key=lambda item: item[1])
    else:
        chosen = sorted(scored[:max_events], key=lambda item: item[1])
    events: List[str] = []
    for _, _, sent in chosen:
        clipped = sent if len(sent) <= MAX_EVENT_CHARS else sent[: MAX_EVENT_CHARS - 1] + "…"
        events.append(clipped)
    return events


def _merge_custom_entities(
    res: Dict[str, Any],
    base_entities: Dict[str, int],
    base_entity_types: Dict[str, str],
) -> Tuple[Dict[str, int], Dict[str, str]]:
    raw_types = res.get("entity_types")
    declared_types: Dict[str, str] = {}
    if raw_types is not None:
        if not isinstance(raw_types, dict):
            raise ValueError("Custom summarizer `entity_types` must be a dict.")
        for tk, tv in raw_types.items():
            if not isinstance(tk, str) or not tk.strip() or tv not in ALLOWED_ENTITY_TYPES:
                raise ValueError(f"Custom summarizer `entity_types` invalid entry: {tk!r} -> {tv!r}")
            declared_types[tk.strip()] = tv

    entities = dict(base_entities)
    entity_types = dict(base_entity_types)
    entity_types.update(declared_types)
    extra_ents = res.get("entities")
    if extra_ents is not None:
        if not isinstance(extra_ents, dict):
            raise ValueError("Custom summarizer `entities` must be a dict mapping entity name to positive int.")
        for raw_k, v in extra_ents.items():
            if not isinstance(raw_k, str) or not raw_k.strip() or not isinstance(v, int) or isinstance(v, bool) or v <= 0:
                raise ValueError(f"Custom summarizer `entities` invalid entry: {raw_k!r} -> {v!r}")
            k = raw_k.strip()
            if k not in entity_types:
                raise ValueError(
                    f"Custom summarizer added untyped entity {k!r}; declare it in `entity_types` ({sorted(ALLOWED_ENTITY_TYPES)})."
                )
            entities[k] = max(entities.get(k, 0), v)
    orphan_types = [tk for tk in declared_types if tk not in entities]
    if orphan_types:
        raise ValueError(f"Custom summarizer `entity_types` declared unknown entities not in `entities`: {orphan_types}")
    return dict(sorted(entities.items(), key=lambda kv: (-kv[1], kv[0]))), entity_types


def _apply_custom_summarizer(
    summarizer: SummarizerFn,
    chapter_index: int,
    file_name: str,
    text: str,
    base_entities: Dict[str, int],
    base_entity_types: Dict[str, str],
    base_anchors: List[str],
    max_events: int,
) -> Tuple[Dict[str, int], Dict[str, str], List[str], List[str]]:
    res = summarizer(chapter_index, file_name, text)
    if not isinstance(res, dict):
        raise ValueError("Custom summarizer must return a dict.")
    events_raw = res.get("key_events", [])
    if not isinstance(events_raw, list) or not all(isinstance(x, str) for x in events_raw):
        raise ValueError("Custom summarizer `key_events` must be a list of strings.")
    events = [] if max_events <= 0 else [x.strip()[:MAX_EVENT_CHARS] for x in events_raw if x.strip()][:max_events]

    entities, entity_types = _merge_custom_entities(res, base_entities, base_entity_types)
    anchors = list(base_anchors)
    extra_anchors = res.get("time_anchors")
    if extra_anchors is not None:
        if not isinstance(extra_anchors, list) or not all(isinstance(a, str) for a in extra_anchors):
            raise ValueError("Custom summarizer `time_anchors` must be a list of strings.")
        for a in extra_anchors:
            if a.strip() and a.strip() not in anchors:
                anchors.append(a.strip())
    return entities, entity_types, anchors, events


def map_chapter(
    chapter_index: int,
    file_name: str,
    text: str,
    max_events: int = MAX_EVENTS_PER_CHAPTER,
    summarizer: Optional[SummarizerFn] = None,
    extra_locations: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Map a single chapter into a compact, deterministic semantic summary & relation record."""
    digest = compute_chapter_digest(text)
    entities, entity_types = _extract_typed_entities(text, extra_locations=extra_locations)
    time_anchors = _extract_time_anchors(text)
    if summarizer is not None:
        entities, entity_types, time_anchors, key_events = _apply_custom_summarizer(
            summarizer, chapter_index, file_name, text, entities, entity_types, time_anchors, max_events
        )
        mode = "custom"
    else:
        key_events = _extract_key_events(text, entities, time_anchors, max_events=max_events)
        mode = "extractive"
    relations = _extract_chapter_relations(text, entity_types)
    return {
        "chapter": chapter_index,
        "file": file_name,
        "sha256": digest,
        "char_count": count_visible_chars(text),
        "summary_mode": mode,
        "entities": entities,
        "entity_types": entity_types,
        "relations": relations,
        "time_anchors": time_anchors,
        "key_events": key_events,
    }


