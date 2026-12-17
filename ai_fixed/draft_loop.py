#!/usr/bin/env python3
"""WRITSEAL Generate-Check-Rewrite Closed Loop (P0, Direction C+B, Stability Hardened).

Zero external dependencies, pure Python >= 3.10 standard library.
Separates deterministic diagnostic frontend (`audit_draft_against_spec` / `writseal draft-diff`,
100% offline) from optional BYOK closed-loop backend (`run_draft_loop` / `writseal draft-loop`).

Hardened gates:
- Interval word-count gate (`target_cjk_min=4500`, `target_cjk_max=5500`) + bounded per-round
  expansion cap feedback to prevent runaway inflation.
- Fuzzy Arabic/Chinese room-number matching via `ledger_auto` (`301`/`三零一`/`三〇一`).
- `SYSTEM_LEAKAGE` interceptor blocking leaked prompt/system headers in generated prose.
- Optional `--lint-clean` (Layer 1 cliché cleanup) and optional 6D style fingerprint
  distance feedback (`--style-fingerprint` / `--enforce-style`).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import brief_compiler, chapter_discovery, ledger_auto, llm_client, sepia_lint, structure_probe, style_blend, style_contract, style_fingerprint
else:
    import brief_compiler  # type: ignore[no-redef]
    import chapter_discovery  # type: ignore[no-redef]
    import ledger_auto  # type: ignore[no-redef]
    import llm_client  # type: ignore[no-redef]
    import sepia_lint  # type: ignore[no-redef]
    import structure_probe  # type: ignore[no-redef]
    import style_blend  # type: ignore[no-redef]
    import style_contract  # type: ignore[no-redef]
    import style_fingerprint  # type: ignore[no-redef]

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_SENT_SPLIT_RE = re.compile(r"[。！？!?\n]+")
_HOOK_TAIL_RE = re.compile(
    r"(?:[？?]|没说出口|没有回答|没接话|字条|纸条|钥匙|锁芯|敲门|电话响|铃声|背影|脚步声|停电|断电|信封|账本|红章|转身|沉默)"
)
_DECISION_VERB_RE = re.compile(
    r"(?:决定|拒绝|拍板|签下|签字|撕掉|退回|锁上|反锁|挂断|拦住|交出|藏起|买下|卖掉|辞职|退学|搬走|改口|答应|推辞|按下|合上|推开)"
)
_SYSTEM_LEAKAGE_RE = re.compile(
    r"(?:【WRITSEAL|【硬性底线】|【确定性差值清单|【结构化差值清单|【上一章硬账本】|【返工要求】|【待修订草稿】|【必含场景节拍】|"
    r"【强压骨肉味融合契约|【骨肉味融合契约|【强压文风硬契约|【目标文风契约|【强压大师文风契约|【大师文风契约|===\s*[^\n]{0,20}账本[^\n]{0,20}===|"
    r"CHAR_DEFICIT|CHAR_OVERFLOW|LEDGER_CONFLICT|MISSING_BEAT|SYSTEM_LEAKAGE|"
    r"STYLE_GENERIC_COLLAPSE|STYLE_BLEND_ANTI_PATTERN|STYLE_ANTI_PATTERN|"
    r"<SYSTEM_MESSAGE>|(?:^|\n)\s*(?:System|SYSTEM)\s*[:：])"
)


def count_cjk_chars(text: str) -> int:
    return len(_CJK_RE.findall(text or ""))


def detect_system_leakage(text: str) -> List[str]:
    """Detect leaked system/prompt scaffolding markers inside generated prose."""
    return list(dict.fromkeys(m.group(0).strip() for m in _SYSTEM_LEAKAGE_RE.finditer(text or "")))


def _check_required_beats(text: str, required_beats: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    missing: List[Dict[str, Any]] = []
    for beat in required_beats:
        if not isinstance(beat, dict):
            continue
        kws = [str(k).strip() for k in (beat.get("keywords") or []) if str(k).strip()]
        if kws and not any(any(v in text for v in ledger_auto.term_variants(kw)) for kw in kws):
            missing.append({
                "id": str(beat.get("id") or ""),
                "label": str(beat.get("label") or ""),
                "expected_keywords": kws[:5],
            })
    return missing


def _count_character_decisions(text: str, decision_characters: Sequence[str]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    sents = _SENT_SPLIT_RE.split(text or "")
    for name in decision_characters:
        nm = str(name).strip()
        if nm:
            counts[nm] = sum(1 for s in sents if nm in s and _DECISION_VERB_RE.search(s))
    return counts


def _has_tail_hook(text: str, hook_keywords: Sequence[str] = ()) -> bool:
    compact = re.sub(r"\s+", "", text or "")
    if not compact:
        return False
    tail = compact[-260:]
    if any(str(kw).strip() in tail for kw in hook_keywords if str(kw).strip()):
        return True
    return bool(_HOOK_TAIL_RE.search(tail))


def _resolve_blend_tuple(
    author: Optional[str],
    blend: Optional[Tuple[str, str, str]] = None,
    blend_preset: Optional[str] = None,
    bone: Optional[str] = None,
    flesh: Optional[str] = None,
    flavor: Optional[str] = None,
) -> Optional[Tuple[str, str, str]]:
    resolved = blend if blend is not None else style_blend.resolve_blend_spec(
        blend_preset=blend_preset, bone=bone, flesh=flesh, flavor=flavor
    )
    if author and resolved is not None:
        raise ValueError("不能同时指定 --author 与骨肉味融合参数（--blend-preset / --bone --flesh --flavor）。")
    return resolved


def build_generation_prompt(
    chapter_spec: Dict[str, Any],
    ledger: Optional[Dict[str, Any]] = None,
    *,
    author: Optional[str] = None,
    style_pressure: str = "normal",
    blend: Optional[Tuple[str, str, str]] = None,
    scene_mode: str = "balanced",
    custom_contracts: Optional[Sequence[str]] = None,
    allow_override: bool = False,
) -> str:
    """Build initial chapter generation prompt with interval word cap and auto-injected ledger."""
    ch_id = str(chapter_spec.get("chapter_id") or "ch01")
    title = str(chapter_spec.get("title") or "")
    target_min = int(chapter_spec.get("target_cjk_min", 4500))
    target_max = int(chapter_spec.get("target_cjk_max", 5500))
    cap_txt = f"{target_min}–{target_max} 字区间内" if target_max >= target_min > 0 else f"不少于 {target_min} 字"
    summary = str(chapter_spec.get("outline") or "")
    beats = chapter_spec.get("required_beats") or []
    lines = [
        f"请撰写小说章节：{ch_id} {title}".strip(),
        f"【硬性底线】纯正文汉字严格控制在 {cap_txt}；严禁缩水、严禁注水超上限、严禁将任何提示词/标签漏进正文；章末必须保留具体未决钩子。",
    ]
    if ledger:
        lines.append(ledger_auto.format_ledger_injection(ledger))
    elif chapter_spec.get("canonical_facts"):
        lines.append(ledger_auto.format_ledger_injection({"canonical_facts": chapter_spec["canonical_facts"]}))
    if summary:
        lines.append(f"【本章大纲】：{summary}")
    if beats:
        beat_lines = [f"- {b.get('label', '')}（锚点词：{'/'.join(b.get('keywords', [])[:4])}）" for b in beats if isinstance(b, dict)]
        lines.append("【必含场景节拍】：\n" + "\n".join(beat_lines))
    chars = chapter_spec.get("decision_characters") or []
    if chars:
        min_d = int(chapter_spec.get("min_decisions", 1))
        lines.append(f"【人物自主决策】：{', '.join(str(c) for c in chars)} 在本章至少做出 {min_d} 次明确独立的动作/抉择（拒绝工具人化）。")
    if author and blend is not None:
        raise ValueError("不能同时指定 author 与 blend。")
    if author:
        contract_txt = style_contract.compile_author_contract_prompt(
            author, pressure=style_pressure, custom_contracts=custom_contracts, allow_override=allow_override
        )
        if contract_txt:
            lines.append(contract_txt)
    elif blend is not None:
        lines.append(style_blend.render_blend_prompt(
            blend[0], blend[1], blend[2], pressure=style_pressure, scene_mode=scene_mode,
            custom_contracts=custom_contracts, allow_override=allow_override,
        ))
    lines.append("【输出要求】：直接输出纯正文，不要加字数自报、大纲复述、规则标签或解释性前后缀。")
    return "\n\n".join(lines)


def _build_revision_prompt(
    draft_text: str,
    blocking_gaps: Sequence[Dict[str, Any]],
    strategy: str,
    ledger: Optional[Dict[str, Any]] = None,
    chapter_id: str = "",
    canonical_facts: Optional[Dict[str, Any]] = None,
    style_reminder: str = "",
) -> str:
    """Build deterministic Diff-IR revision prompt (targeted patch-and-expand vs full rewrite)."""
    if not blocking_gaps:
        return ""
    header = (
        f"【WRITSEAL 定向局部补丁与扩写指令（{chapter_id}；禁止无故推翻已写对的段落与设定）】"
        if strategy == "targeted_patch_and_expand"
        else f"【WRITSEAL 重写指令（{chapter_id}；当前草稿偏离门禁过大，请保留核心大纲重写）】"
    )
    lines = [header, "【确定性差值清单（必须逐项闭合）】："]
    for idx, gap in enumerate(blocking_gaps, 1):
        lines.append(f"{idx}. [{gap['code']}] {gap['instruction']}")
    if ledger:
        lines.append(ledger_auto.format_ledger_injection(ledger))
    elif canonical_facts:
        lines.append(ledger_auto.format_ledger_injection({"canonical_facts": canonical_facts}))
    if style_reminder:
        lines.append(style_reminder)
    lines.extend([
        "【返工要求】：直接输出修订后的完整章节纯正文，严禁在正文中残留任何指令标题、错误码或字数自报。",
        "【待修订草稿】：",
        draft_text.strip(),
    ])
    return "\n\n".join(lines)


def _evaluate_style_fingerprint(
    raw: str,
    style_fp_vec: Optional[Dict[str, float]],
    enforce_style: bool,
    max_style_distance: float,
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    if not isinstance(style_fp_vec, dict):
        return None, None
    try:
        text_vec = style_fingerprint.extract_fingerprint_6d([raw])
    except ValueError:
        return None, None
    dist_rep = style_fingerprint.compute_fingerprint_distance(text_vec, style_fp_vec)
    gap = None
    if enforce_style and dist_rep["distance"] > max_style_distance and dist_rep["style_feedback"]:
        gap = {
            "code": "STYLE_FINGERPRINT_DRIFT",
            "distance": dist_rep["distance"],
            "instruction": f"文风 6D 指纹偏离目标（距离 {dist_rep['distance']} > {max_style_distance}）：{dist_rep['style_feedback']}。",
        }
    return dist_rep, gap


def _evaluate_style_contract(
    raw: str,
    author: Optional[str],
    enforce_style: bool,
    style_pressure: str = "normal",
    custom_contracts: Optional[Sequence[str]] = None,
    allow_override: bool = False,
) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    if not author:
        return None, []
    rep = style_contract.audit_style_contract(
        raw, author, pressure=style_pressure, custom_contracts=custom_contracts, allow_override=allow_override
    )
    gaps: List[Dict[str, Any]] = []
    active_enforce = enforce_style or (str(style_pressure).lower().strip() == "high")
    if active_enforce and not rep.get("contract_found"):
        gaps.append({
            "code": "UNKNOWN_AUTHOR_CONTRACT",
            "metric": "author",
            "offending_paragraphs": [],
            "instruction": f"未知作家文风契约「{author}」，请改用内置 36 位作家名或通过 --custom-contract 传入自定义契约。",
        })
    elif active_enforce and rep.get("contract_found") and not rep.get("passed", True):
        for v in rep.get("violations") or []:
            gaps.append({
                "code": v["code"],
                "metric": v.get("metric"),
                "offending_paragraphs": v.get("offending_paragraphs", []),
                "instruction": v["rewrite_directive"],
            })
    return rep, gaps


def _evaluate_style_blend(
    raw: str,
    blend: Optional[Tuple[str, str, str]],
    enforce_style: bool,
    style_pressure: str = "normal",
    scene_mode: str = "balanced",
    custom_contracts: Optional[Sequence[str]] = None,
    allow_override: bool = False,
) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    if blend is None:
        return None, []
    norm_p = style_blend.validate_pressure(style_pressure)
    if count_cjk_chars(raw) <= 0:
        compiled = style_blend.compile_blend_contract(
            blend[0], blend[1], blend[2], scene_mode=scene_mode,
            custom_contracts=custom_contracts, allow_override=allow_override,
        )
        if enforce_style or norm_p == "high":
            return None, [{
                "code": "STYLE_BLEND_EMPTY_DRAFT",
                "metric": "cjk_chars",
                "owner_role": "global",
                "owner_author": compiled["blend_name"],
                "offending_paragraphs": [],
                "instruction": f"[global:{compiled['blend_name']}] 待审计正文为空或不含有效中文字符，无法满足强压骨肉味契约。",
            }]
        return None, []
    rep = style_blend.audit_blend_contract(
        raw, blend[0], blend[1], blend[2], pressure=style_pressure, scene_mode=scene_mode,
        custom_contracts=custom_contracts, allow_override=allow_override,
    )
    gaps: List[Dict[str, Any]] = []
    active_enforce = enforce_style or (str(style_pressure).lower().strip() == "high")
    if active_enforce and not rep.get("passed", True):
        for v in rep.get("violations") or []:
            gaps.append({
                "code": v["code"],
                "metric": v.get("metric"),
                "owner_role": v.get("owner_role"),
                "owner_author": v.get("owner_author"),
                "offending_paragraphs": v.get("offending_paragraphs", []),
                "instruction": f"[{v.get('owner_role', 'blend')}:{v.get('owner_author', '')}] {v['rewrite_directive']}",
            })
    return rep, gaps


def _collect_length_and_leakage_gaps(
    cjk_chars: int, target_min: int, target_max: int, leaks: List[str]
) -> List[Dict[str, Any]]:
    gaps: List[Dict[str, Any]] = []
    if leaks:
        gaps.append({
            "code": "SYSTEM_LEAKAGE",
            "leaked_markers": leaks[:5],
            "instruction": f"正文混入系统/提示词泄漏标记（{'、'.join(leaks[:5])}），必须彻底删除，仅保留纯小说正文。",
        })
    if cjk_chars < target_min:
        deficit = target_min - cjk_chars
        upper_cap = min(max(deficit + 300, 400), target_max - cjk_chars) if target_max > cjk_chars else (deficit + 300)
        cap_note = f"终稿不得超过 {target_max} 字，" if target_max >= target_min > 0 else ""
        gaps.append({
            "code": "CHAR_DEFICIT",
            "deficit": deficit,
            "max_recommended_add": max(deficit, upper_cap),
            "instruction": (
                f"当前纯汉字 {cjk_chars} 字，低于门禁 {target_min} 字，还差 {deficit} 字；"
                f"本轮净增请严格控制在 +{deficit}~+{max(deficit, upper_cap)} 字内（{cap_note}严禁翻倍注水）。"
            ),
        })
    elif target_max > 0 and target_max >= target_min and cjk_chars > target_max:
        overflow = cjk_chars - target_max
        gaps.append({
            "code": "CHAR_OVERFLOW",
            "overflow": overflow,
            "instruction": f"当前纯汉字 {cjk_chars} 字，超过上限 {target_max} 字（超出 {overflow} 字）；请压缩冗余描写与重复对白删减约 {overflow} 字，禁止删除锁定设定与大纲节拍。",
        })
    return gaps


def _collect_spec_gaps(
    conflicts: Sequence[Dict[str, Any]],
    missing_beats: Sequence[Dict[str, Any]],
    require_hook: bool,
    hook_present: bool,
    decision_chars: Sequence[str],
    total_decisions: int,
    min_decisions: int,
    lint_clean: bool,
    lint_hits: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    gaps: List[Dict[str, Any]] = []
    for c in conflicts:
        gaps.append({
            "code": "LEDGER_CONFLICT",
            "detail": c,
            "instruction": f"{c['message']}；请仅修正冲突段落，锁定正确设定「{c['expected']}」。",
        })
    for b in missing_beats:
        gaps.append({
            "code": "MISSING_BEAT",
            "detail": b,
            "instruction": f"缺失大纲必含节拍「{b['label']}」，请插入对应场景并自然落入锚点词（{'/'.join(b['expected_keywords'])}）。",
        })
    if require_hook and not hook_present:
        gaps.append({
            "code": "MISSING_HOOK",
            "instruction": "章末 260 字内未检测到明确未决钩子，请改写结尾保留具体悬念/问题/动作中断，删除强行和解或总结句。",
        })
    if decision_chars and total_decisions < min_decisions:
        gaps.append({
            "code": "LOW_CHARACTER_DECISIONS",
            "found": total_decisions,
            "required": min_decisions,
            "instruction": f"指定角色（{'、'.join(decision_chars)}）独立决策数仅 {total_decisions} 次（要求 ≥{min_decisions} 次），请补写具体拒绝、拍板、签字或反制动作。",
        })
    if lint_clean and lint_hits:
        matched_words = list(dict.fromkeys(str(h.get("matched", "")) for h in lint_hits if h.get("matched")))[:6]
        gaps.append({
            "code": "LINT_CLICHE_HITS",
            "hit_count": len(lint_hits),
            "instruction": f"检测到 {len(lint_hits)} 处 AI 套话命中（{'、'.join(matched_words)}），请局部改写为具体动作与器物细节。",
        })
    return gaps


def audit_draft_against_spec(
    draft_text: str,
    chapter_spec: Dict[str, Any],
    ledger: Optional[Dict[str, Any]] = None,
    *,
    lint_clean: bool = False,
    style_fp_vec: Optional[Dict[str, float]] = None,
    author: Optional[str] = None,
    style_pressure: str = "normal",
    enforce_style: bool = False,
    max_style_distance: float = 1.2,
    blend: Optional[Tuple[str, str, str]] = None,
    scene_mode: str = "balanced",
    custom_contracts: Optional[Sequence[str]] = None,
    allow_override: bool = False,
) -> Dict[str, Any]:
    """Deterministically audit a chapter draft against outline spec + ledger (zero API)."""
    raw = draft_text if isinstance(draft_text, str) else ""
    target_min = max(0, int(chapter_spec.get("target_cjk_min", 4500)))
    default_max = max(target_min + 1000, 5500) if target_min > 0 else 0
    target_max = max(0, int(chapter_spec.get("target_cjk_max", default_max)))
    cjk_chars = count_cjk_chars(raw)
    leaks = detect_system_leakage(raw)

    conflicts = ledger_auto.check_draft_against_ledger(
        raw, ledger=ledger, canonical_facts=chapter_spec.get("canonical_facts")
    )
    missing_beats = _check_required_beats(raw, chapter_spec.get("required_beats") or [])
    require_hook = bool(chapter_spec.get("require_hook", True))
    hook_present = _has_tail_hook(raw, chapter_spec.get("hook_keywords") or ())

    decision_chars = list(chapter_spec.get("decision_characters") or [])
    min_decisions = max(0, int(chapter_spec.get("min_decisions", 1))) if decision_chars else 0
    decision_counts = _count_character_decisions(raw, decision_chars)
    total_decisions = sum(decision_counts.values())

    lint_hits = sepia_lint.scan_text(raw)
    struct_adv = structure_probe.analyze_chapter_structure(raw)
    style_rep, style_gap = _evaluate_style_fingerprint(raw, style_fp_vec, enforce_style, max_style_distance)
    if author and blend is not None:
        raise ValueError("不能同时指定 author 与 blend。")
    contract_rep, contract_gaps = _evaluate_style_contract(
        raw, author, enforce_style, style_pressure, custom_contracts=custom_contracts, allow_override=allow_override
    )
    blend_rep, blend_gaps = _evaluate_style_blend(
        raw, blend, enforce_style, style_pressure, scene_mode, custom_contracts=custom_contracts, allow_override=allow_override
    )

    blocking_gaps = _collect_length_and_leakage_gaps(cjk_chars, target_min, target_max, leaks)
    blocking_gaps.extend(_collect_spec_gaps(
        conflicts, missing_beats, require_hook, hook_present,
        decision_chars, total_decisions, min_decisions, lint_clean, lint_hits,
    ))
    if style_gap is not None:
        blocking_gaps.append(style_gap)
    blocking_gaps.extend(contract_gaps)
    blocking_gaps.extend(blend_gaps)

    passed = len(blocking_gaps) == 0
    strategy = "none" if passed else ("full_rewrite" if (target_min > 0 and cjk_chars < int(target_min * 0.4)) else "targeted_patch_and_expand")
    ch_id = str(chapter_spec.get("chapter_id") or "ch01")
    return {
        "schema_version": "writseal.draft_diff.v1",
        "chapter_id": ch_id,
        "passed": passed,
        "patch_strategy": strategy,
        "metrics": {
            "cjk_chars": cjk_chars,
            "target_cjk_min": target_min,
            "target_cjk_max": target_max,
            "char_deficit": max(0, target_min - cjk_chars),
            "char_overflow": max(0, cjk_chars - target_max) if (target_max > 0 and target_max >= target_min) else 0,
            "system_leakage_count": len(leaks),
            "ledger_conflict_count": len(conflicts),
            "missing_beat_count": len(missing_beats),
            "hook_present": hook_present,
            "character_decisions": decision_counts,
            "total_character_decisions": total_decisions,
            "sepia_lint_hits": len(lint_hits),
            "sentence_length_cv": struct_adv.get("sentence_length_cv"),
        },
        "blocking_gaps": blocking_gaps,
        "structure_advisory": struct_adv,
        **({"style_fingerprint_report": style_rep} if style_rep is not None else {}),
        **({"style_contract_report": contract_rep} if contract_rep is not None else {}),
        **({"style_blend_report": blend_rep} if blend_rep is not None else {}),
        "revision_prompt": _build_revision_prompt(
            raw, blocking_gaps, strategy, ledger=ledger, chapter_id=ch_id,
            canonical_facts=chapter_spec.get("canonical_facts"),
            style_reminder=(style_contract.compile_author_contract_prompt(author, pressure=style_pressure, custom_contracts=custom_contracts, allow_override=allow_override) if author else ""),
        ),
    }


def run_draft_loop(
    chapter_spec: Dict[str, Any],
    ledger: Optional[Dict[str, Any]] = None,
    *,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    max_rounds: int = 3,
    dry_run: bool = False,
    allow_proxy: bool = False,
    lint_clean: bool = False,
    style_fp_vec: Optional[Dict[str, float]] = None,
    author: Optional[str] = None,
    style_pressure: str = "normal",
    enforce_style: bool = False,
    blend: Optional[Tuple[str, str, str]] = None,
    scene_mode: str = "balanced",
    custom_contracts: Optional[Sequence[str]] = None,
    allow_override: bool = False,
    generator_fn: Optional[Callable[[str, int], str]] = None,
) -> Dict[str, Any]:
    """Run generate -> deterministic audit -> targeted revision loop up to `max_rounds`."""
    rounds_cap = max(1, int(max_rounds))
    init_prompt = build_generation_prompt(
        chapter_spec, ledger=ledger, author=author, style_pressure=style_pressure,
        blend=blend, scene_mode=scene_mode, custom_contracts=custom_contracts, allow_override=allow_override,
    )
    if dry_run or (generator_fn is None and not provider):
        return {
            "schema_version": "writseal.draft_loop.v1",
            "mode": "dry_run",
            "chapter_id": str(chapter_spec.get("chapter_id") or "ch01"),
            "max_rounds": rounds_cap,
            "initial_prompt": init_prompt,
        }

    if generator_fn is None:
        if not model:
            raise ValueError("在线闭环模式必须提供 --model")
        prov = str(provider).lower().strip()

        def _live_gen(prompt: str, _round_idx: int) -> str:
            txt, _ = llm_client.call_chat_completion(
                provider=prov, model=model, user_prompt=prompt, base_url=base_url,
                temperature=0.7, max_tokens=8192, timeout=180, allow_proxy=allow_proxy,
            )
            return txt

        gen_fn = _live_gen
    else:
        gen_fn = generator_fn

    history: List[Dict[str, Any]] = []
    prompt = init_prompt
    current_draft = ""
    last_audit: Dict[str, Any] = {}
    for r_idx in range(1, rounds_cap + 1):
        current_draft = gen_fn(prompt, r_idx)
        last_audit = audit_draft_against_spec(
            current_draft, chapter_spec, ledger=ledger,
            lint_clean=lint_clean, style_fp_vec=style_fp_vec, author=author, style_pressure=style_pressure, enforce_style=enforce_style, blend=blend, scene_mode=scene_mode,
            custom_contracts=custom_contracts, allow_override=allow_override,
        )
        history.append({
            "round": r_idx,
            "passed": last_audit["passed"],
            "patch_strategy": last_audit["patch_strategy"],
            "cjk_chars": last_audit["metrics"]["cjk_chars"],
            "blocking_gap_count": len(last_audit["blocking_gaps"]),
            "gap_codes": [g["code"] for g in last_audit["blocking_gaps"]],
        })
        if last_audit["passed"]:
            break
        prompt = last_audit["revision_prompt"]

    updated_ledger = ledger_auto.extract_chapter_ledger(
        current_draft,
        chapter_label=str(chapter_spec.get("chapter_id") or "ch01"),
        prev_ledger=ledger,
        tracked_characters=chapter_spec.get("decision_characters"),
        canonical_facts=chapter_spec.get("canonical_facts"),
    )
    return {
        "schema_version": "writseal.draft_loop.v1",
        "mode": "live" if generator_fn is None else "custom_generator",
        "chapter_id": str(chapter_spec.get("chapter_id") or "ch01"),
        "passed": bool(last_audit.get("passed", False)),
        "exhausted_max_rounds": not bool(last_audit.get("passed", False)),
        "rounds_executed": len(history),
        "max_rounds": rounds_cap,
        "history": history,
        "final_audit": last_audit,
        "final_draft": current_draft,
        "updated_ledger": updated_ledger,
        "next_chapter_injection": ledger_auto.format_ledger_injection(updated_ledger),
    }


def _load_style_fp_vec(path_str: Optional[str]) -> Optional[Dict[str, float]]:
    if not path_str:
        return None
    p = Path(path_str)
    chapter_discovery.ensure_no_symlink_in_path(str(p))
    obj = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(obj, dict) and isinstance(obj.get("vector_6d"), dict):
        return {k: float(v) for k, v in obj["vector_6d"].items()}
    raise ValueError(f"无效的文风指纹 JSON（缺少 vector_6d）: {path_str}")


def add_draft_loop_subparsers(subparsers: Any) -> None:
    """Register `writseal draft-diff` and `writseal draft-loop` subcommands."""
    p_diff = subparsers.add_parser(
        "draft-diff",
        help="Offline deterministic audit of a chapter draft against outline spec + ledger, emitting Diff-IR and revision prompt.",
    )
    p_diff.add_argument("--draft", required=True, help="Path to chapter draft .txt/.md file.")
    p_diff.add_argument("--spec", required=True, help="Path to chapter spec JSON (or multi-chapter outline JSON with --chapter-id).")
    p_diff.add_argument("--chapter-id", default=None, help="Chapter ID to select when --spec contains a `chapters` list.")
    p_diff.add_argument("--ledger", default=None, help="Optional persistent ledger JSON path.")
    p_diff.add_argument("--lint-clean", action="store_true", help="Include Layer 1 sepia-lint cliché hits in blocking revision gaps.")
    p_diff.add_argument("--author", default=None, help="Optional master author contract (all 36 WRITSEAL authors supported).")
    p_diff.add_argument("--blend-preset", default=None, help="Optional Bone-Flesh-Flavor preset ID (mutually exclusive with --author/--bone/--flesh/--flavor).")
    p_diff.add_argument("--bone", default=None, help="Optional Bone author for 3-author blend (requires --flesh and --flavor).")
    p_diff.add_argument("--flesh", default=None, help="Optional Flesh author for 3-author blend (requires --bone and --flavor).")
    p_diff.add_argument("--flavor", default=None, help="Optional Flavor author for 3-author blend (requires --bone and --flesh).")
    p_diff.add_argument("--scene-mode", choices=list(brief_compiler.SCENE_MODE_PROFILES.keys()), default="balanced", help="Scene intensity valve for blend contracts (balanced|transition|dialogue|action|climax).")
    p_diff.add_argument("--custom-contract", action="append", default=None, help="Optional path to custom 16D style contract JSON (repeatable).")
    p_diff.add_argument("--allow-override-builtin", action="store_true", help="Allow custom contract to override a built-in author name.")
    p_diff.add_argument("--style-pressure", choices=["normal", "high"], default="normal", help="Style pressure: normal (remind-only unless --enforce-style) or high (hard quantitative enforcement).")
    p_diff.add_argument("--style-fingerprint", default=None, help="Optional 6D style fingerprint JSON for drift scoring.")
    p_diff.add_argument("--enforce-style", action="store_true", help="Treat high 6D style fingerprint drift as a blocking revision gap.")
    p_diff.add_argument("--json", action="store_true", help="Emit full Diff-IR JSON.")
    p_diff.add_argument("--strict", action="store_true", help="Exit 1 when blocking gaps remain.")
    p_diff.set_defaults(func=cmd_draft_diff)

    p_loop = subparsers.add_parser(
        "draft-loop",
        help="Run generate-check-rewrite closed loop (offline --dry-run or BYOK --provider deepseek|openai|anthropic|gemini).",
    )
    p_loop.add_argument("--spec", required=True, help="Path to chapter spec JSON (or outline JSON with --chapter-id).")
    p_loop.add_argument("--chapter-id", default=None, help="Chapter ID to select when --spec contains a `chapters` list.")
    p_loop.add_argument("--ledger", default=None, help="Optional input ledger JSON path.")
    p_loop.add_argument("--out-dir", default=None, help="Optional output directory for final draft, audit JSON, and updated ledger.")
    p_loop.add_argument("--provider", default=None, help="Optional BYOK provider (deepseek|openai|anthropic|gemini|openai_compatible).")
    p_loop.add_argument("--model", default=None, help="Model name for live loop (e.g. deepseek-chat).")
    p_loop.add_argument("--base-url", default=None, help="Optional custom API base URL.")
    p_loop.add_argument("--max-rounds", type=int, default=3, help="Max generate/revise rounds (default: 3).")
    p_loop.add_argument("--lint-clean", action="store_true", help="Include Layer 1 sepia-lint cliché hits in blocking revision gaps.")
    p_loop.add_argument("--author", default=None, help="Optional master author contract (all 36 WRITSEAL authors supported).")
    p_loop.add_argument("--blend-preset", default=None, help="Optional Bone-Flesh-Flavor preset ID (mutually exclusive with --author/--bone/--flesh/--flavor).")
    p_loop.add_argument("--bone", default=None, help="Optional Bone author for 3-author blend (requires --flesh and --flavor).")
    p_loop.add_argument("--flesh", default=None, help="Optional Flesh author for 3-author blend (requires --bone and --flavor).")
    p_loop.add_argument("--flavor", default=None, help="Optional Flavor author for 3-author blend (requires --bone and --flesh).")
    p_loop.add_argument("--scene-mode", choices=list(brief_compiler.SCENE_MODE_PROFILES.keys()), default="balanced", help="Scene intensity valve for blend contracts (balanced|transition|dialogue|action|climax).")
    p_loop.add_argument("--custom-contract", action="append", default=None, help="Optional path to custom 16D style contract JSON (repeatable).")
    p_loop.add_argument("--allow-override-builtin", action="store_true", help="Allow custom contract to override a built-in author name.")
    p_loop.add_argument("--style-pressure", choices=["normal", "high"], default="normal", help="Style pressure: normal or high (auto-enforces quantitative style contract + anti-generic collapse gate).")
    p_loop.add_argument("--style-fingerprint", default=None, help="Optional 6D style fingerprint JSON for drift scoring.")
    p_loop.add_argument("--enforce-style", action="store_true", help="Treat high 6D style fingerprint drift as a blocking revision gap.")
    p_loop.add_argument("--dry-run", action="store_true", help="Print initial generation prompt with ledger injection without calling any API.")
    p_loop.add_argument("--allow-proxy", action="store_true", help="Allow system HTTP proxy in BYOK calls.")
    p_loop.add_argument("--strict", action="store_true", help="Exit 1 if closed loop ends without passing.")
    p_loop.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_loop.set_defaults(func=cmd_draft_loop)


def _load_ledger_json(ledger_path: Path) -> Dict[str, Any]:
    data = json.loads(chapter_discovery.read_chapter_text(str(ledger_path)))
    if not isinstance(data, dict):
        raise ValueError("ledger JSON 根节点必须是对象")
    return data


def _safe_chapter_stem(chapter_id: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(chapter_id or "chapter")).strip(".")
    if not stem or ".." in stem:
        raise ValueError(f"非法 chapter_id：{chapter_id!r}")
    return stem


def _load_chapter_spec(spec_path: Path, chapter_id: Optional[str]) -> Dict[str, Any]:
    raw = json.loads(chapter_discovery.read_chapter_text(str(spec_path)))
    if isinstance(raw, dict) and isinstance(raw.get("chapters"), list):
        chapters = raw["chapters"]
        target = next((c for c in chapters if str(c.get("chapter_id")) == chapter_id), chapters[0] if (not chapter_id and chapters) else None)
        if target is None:
            raise ValueError(f"未在大纲中找到 chapter_id={chapter_id!r}")
        merged = dict(target)
        if raw.get("canonical_facts") and "canonical_facts" not in merged:
            merged["canonical_facts"] = raw["canonical_facts"]
        return merged
    if isinstance(raw, dict):
        return raw
    raise ValueError("chapter spec JSON 根节点必须是对象")


def cmd_draft_diff(args: argparse.Namespace) -> int:
    chapter_discovery.configure_utf8_stdio()
    try:
        draft_p = Path(args.draft)
        chapter_discovery.ensure_no_symlink_in_path(str(draft_p))
        draft_txt = chapter_discovery.read_chapter_text(str(draft_p))
        spec = _load_chapter_spec(Path(args.spec), getattr(args, "chapter_id", None))
        ledger = _load_ledger_json(Path(args.ledger)) if args.ledger else None
        fp_vec = _load_style_fp_vec(getattr(args, "style_fingerprint", None))
        blend = _resolve_blend_tuple(getattr(args, "author", None), blend_preset=getattr(args, "blend_preset", None), bone=getattr(args, "bone", None), flesh=getattr(args, "flesh", None), flavor=getattr(args, "flavor", None))
        res = audit_draft_against_spec(
            draft_txt, spec, ledger=ledger,
            lint_clean=bool(getattr(args, "lint_clean", False)),
            style_fp_vec=fp_vec,
            author=getattr(args, "author", None),
            style_pressure=str(getattr(args, "style_pressure", "normal")),
            enforce_style=bool(getattr(args, "enforce_style", False)),
            blend=blend,
            scene_mode=str(getattr(args, "scene_mode", "balanced")),
            custom_contracts=getattr(args, "custom_contract", None),
            allow_override=bool(getattr(args, "allow_override_builtin", False)),
        )
    except (FileNotFoundError, ValueError, UnicodeDecodeError, OSError, json.JSONDecodeError) as exc:
        print(f"草稿质检错误：{exc}", file=sys.stderr)
        return 2
    if getattr(args, "json", False):
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        m = res["metrics"]
        print(f"=== WRITSEAL DRAFT DIFF ({res['chapter_id']}) ===")
        print(f"通过: {res['passed']} | 策略: {res['patch_strategy']} | 汉字: {m['cjk_chars']}/{m['target_cjk_min']}-{m['target_cjk_max']} | 泄漏: {m['system_leakage_count']} | 账本冲突: {m['ledger_conflict_count']} | 缺节拍: {m['missing_beat_count']}")
        if res["revision_prompt"]:
            print("\n" + res["revision_prompt"])
    return 1 if (getattr(args, "strict", False) and not res["passed"]) else 0


def cmd_draft_loop(args: argparse.Namespace) -> int:
    chapter_discovery.configure_utf8_stdio()
    try:
        spec = _load_chapter_spec(Path(args.spec), getattr(args, "chapter_id", None))
        ledger = _load_ledger_json(Path(args.ledger)) if args.ledger else None
        fp_vec = _load_style_fp_vec(getattr(args, "style_fingerprint", None))
        blend = _resolve_blend_tuple(getattr(args, "author", None), blend_preset=getattr(args, "blend_preset", None), bone=getattr(args, "bone", None), flesh=getattr(args, "flesh", None), flavor=getattr(args, "flavor", None))
        res = run_draft_loop(
            spec, ledger=ledger, provider=args.provider, model=args.model,
            base_url=args.base_url, max_rounds=args.max_rounds, dry_run=bool(args.dry_run),
            allow_proxy=bool(args.allow_proxy), lint_clean=bool(getattr(args, "lint_clean", False)),
            style_fp_vec=fp_vec, author=getattr(args, "author", None), style_pressure=str(getattr(args, "style_pressure", "normal")), enforce_style=bool(getattr(args, "enforce_style", False)),
            blend=blend, scene_mode=str(getattr(args, "scene_mode", "balanced")),
            custom_contracts=getattr(args, "custom_contract", None),
            allow_override=bool(getattr(args, "allow_override_builtin", False)),
        )
        if args.out_dir and res.get("mode") != "dry_run":
            out_d = Path(args.out_dir)
            chapter_discovery.ensure_no_symlink_in_path(str(out_d))
            out_d.mkdir(parents=True, exist_ok=True)
            cid = _safe_chapter_stem(res["chapter_id"])
            resolved_out = out_d.resolve()
            draft_path = out_d / f"{cid}.txt"
            ledger_name = f"{cid}.ledger.json" if res.get("passed") else f"{cid}.failed_ledger.json"
            ledger_path = out_d / ledger_name
            report_path = out_d / f"{cid}.loop_report.json"
            for target_p in (draft_path, ledger_path, report_path):
                chapter_discovery.ensure_no_symlink_in_path(target_p)
                if target_p.parent.resolve() != resolved_out:
                    raise ValueError(f"chapter_id 输出路径越界：{res['chapter_id']!r}")
            chapter_discovery.write_safe_utf8(draft_path, res["final_draft"])
            chapter_discovery.write_safe_utf8(ledger_path, json.dumps(res["updated_ledger"], ensure_ascii=False, indent=2) + "\n")
            chapter_discovery.write_safe_utf8(
                report_path,
                json.dumps({k: v for k, v in res.items() if k != "final_draft"}, ensure_ascii=False, indent=2) + "\n",
            )
    except (FileNotFoundError, ValueError, RuntimeError, OSError, json.JSONDecodeError) as exc:
        print(f"闭环生成错误：{exc}", file=sys.stderr)
        return 2
    if getattr(args, "json", False):
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif res.get("mode") == "dry_run":
        print(res["initial_prompt"])
    else:
        print(f"闭环结束：{res['chapter_id']} | passed={res['passed']} | rounds={res['rounds_executed']}/{res['max_rounds']}")
    if getattr(args, "strict", False) and res.get("mode") != "dry_run" and not res.get("passed", True):
        return 1
    return 0
