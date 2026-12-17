#!/usr/bin/env python3
"""WRITSEAL Pre-Write Context Compiler (`writseal brief`, v3.3.2).

Pure Python >= 3.10 standard library, zero external dependencies, 100% local & offline.
Compiles a deterministic, zero-future-leakage pre-write context brief for Chapter N
from Chapters 1..(N-1), unifying Narrative State 2.0 forbidden guards, unresolved
foreshadowing, Top-K semantic context, continuity bridge, and optional style lock.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import (
        semantic_memory,
        sepia_lint,
        style_profile,
    )
    from .chapter_discovery import discover_chapters, ensure_no_symlink_in_path, read_chapter_text
    from .config_loader import ConfigValidationError, get_package_version
else:
    import semantic_memory  # type: ignore
    import sepia_lint  # type: ignore
    import style_profile  # type: ignore
    from chapter_discovery import discover_chapters, ensure_no_symlink_in_path, read_chapter_text  # type: ignore
    from config_loader import ConfigValidationError, get_package_version  # type: ignore

BRIEF_SCHEMA_VERSION = "1.0"
DEFAULT_TAIL_CHARS = 240
DEFAULT_SCENE_MODE = "balanced"
MAX_STYLE_SECTION_CHARS = 600
RULE_PRECEDENCE_STACK = "剧情推进与结构完整 > 连续性硬禁区 > 人物对话自然 > 去 AI 套话 > 大师修辞"
SCENE_MODE_PROFILES: Dict[str, Dict[str, Any]] = {
    "balanced": {
        "mode": "balanced",
        "label": "平衡默认",
        "style_intensity": "50%",
        "max_checklist_items": 3,
        "restraint_rule": "常规节拍保持自然流畅，避免每句炫技；仅在情绪转折处适度使用指定文风。",
    },
    "transition": {
        "mode": "transition",
        "label": "过渡/交代场",
        "style_intensity": "20%",
        "max_checklist_items": 1,
        "restraint_rule": "过渡场严禁强行硬拗比喻、刻意断行或高浓度抒情；只保叙事顺滑、信息清晰与零 AI 套话。",
    },
    "dialogue": {
        "mode": "dialogue",
        "label": "对白/博弈场",
        "style_intensity": "50%",
        "max_checklist_items": 2,
        "restraint_rule": "以人物口语腔调与潜台词为主，叙述退后；禁止在对话间隙堆砌冗长心理剖析。",
    },
    "action": {
        "mode": "action",
        "label": "动作/冲突场",
        "style_intensity": "40%",
        "max_checklist_items": 2,
        "restraint_rule": "短句与具体动词推进物理动作，禁止慢节奏感官堆砌与大段抽象心理独白。",
    },
    "climax": {
        "mode": "climax",
        "label": "情绪爆点/高光场",
        "style_intensity": "80%",
        "max_checklist_items": 3,
        "restraint_rule": "允许在 1–2 个核心节拍释放大师标志性笔法与意象，打完即收，不拖泥带水。",
    },
}


def _resolve_scene_mode(scene_mode: Optional[str]) -> Dict[str, Any]:
    if scene_mode is None:
        return dict(SCENE_MODE_PROFILES[DEFAULT_SCENE_MODE])
    if not isinstance(scene_mode, str) or not scene_mode.strip():
        allowed = ", ".join(SCENE_MODE_PROFILES)
        raise ValueError(f"scene_mode 必须为非空字符串且仅支持 {allowed}，实际为: {scene_mode!r}")
    key = scene_mode.strip().lower()
    if key not in SCENE_MODE_PROFILES:
        allowed = ", ".join(SCENE_MODE_PROFILES)
        raise ValueError(f"scene_mode 仅支持 {allowed}，实际为: {scene_mode!r}")
    return dict(SCENE_MODE_PROFILES[key])


def _parse_unreliable_arg(raw: Optional[str]) -> Optional[List[int]]:
    if not raw:
        return None
    out: List[int] = []
    for part in str(raw).split(","):
        s = part.strip()
        if not s:
            continue
        val = int(s)
        if val < 1:
            raise ValueError(f"--unreliable-chapters 章节号必须 >= 1，实际为: {val}")
        out.append(val)
    return sorted(set(out)) if out else None


def _build_style_lock(
    author_profile_path: Optional[str],
    style: Optional[str],
    scene_mode: Optional[str] = None,
    blend_spec: Optional[Tuple[str, str, str]] = None,
    custom_contracts: Optional[Sequence[str]] = None,
    allow_override: bool = False,
) -> Dict[str, Any]:
    cfg = sepia_lint.load_runtime_config(None)
    core_rules = getattr(cfg, "rule_patterns", None) or getattr(cfg, "core_rules", None) or getattr(cfg, "rules", None) or []
    scene_profile = _resolve_scene_mode(scene_mode)
    lock: Dict[str, Any] = {
        "core_rule_count": len(core_rules),
        "precedence_stack": RULE_PRECEDENCE_STACK,
        "scene_mode": scene_profile,
        "style_guidance": None,
        "author_profile": None,
    }
    if style and blend_spec is not None:
        raise ValueError("不能同时指定 --style 与骨肉味融合参数（--blend-preset / --bone --flesh --flavor）。")
    if style:
        if custom_contracts:
            if __package__:
                from . import style_contract as _sc
            else:
                import style_contract as _sc  # type: ignore[no-redef]
            merged_c = _sc.load_style_contracts(custom_contracts=custom_contracts, allow_override=allow_override)
            c_entry = merged_c.get(style)
            if isinstance(c_entry, dict) and c_entry.get("evidence_subtier") == "A_user_calibrated":
                pr = c_entry.get("prompt_rules") or {}
                lock["style_guidance"] = {
                    "requested": style,
                    "track": style,
                    "label": "自定义 16D 文风合约",
                    "focus": str(c_entry.get("tag") or ""),
                    "checklist": list(pr.get("must_do") or [])[:4],
                }
            else:
                lock["style_guidance"] = sepia_lint.resolve_style_guidance(style, config=cfg)
        else:
            lock["style_guidance"] = sepia_lint.resolve_style_guidance(style, config=cfg)
    if blend_spec is not None:
        if __package__:
            from . import style_blend as _sb
        else:
            import style_blend as _sb  # type: ignore[no-redef]
        b_auth, f_auth, v_auth = blend_spec
        compiled = _sb.compile_blend_contract(
            b_auth, f_auth, v_auth, scene_mode=scene_profile["mode"],
            custom_contracts=custom_contracts, allow_override=allow_override,
        )
        lock["style_blend"] = {
            "blend_name": compiled["blend_name"],
            "bone": b_auth,
            "flesh": f_auth,
            "flavor": v_auth,
            "scene_mode": compiled["scene_mode"],
            "blend_harmony_score": compiled["blend_harmony_score"],
            "conflicts_resolved": compiled["conflicts_resolved"],
            "near_kin_warnings": compiled["near_kin_warnings"],
            "role_coverage_warnings": compiled["role_coverage_warnings"],
            "prompt": _sb.render_blend_prompt(
                b_auth, f_auth, v_auth, pressure="high", scene_mode=scene_profile["mode"],
                compiled_blend=compiled, custom_contracts=custom_contracts, allow_override=allow_override,
            ),
        }
    if author_profile_path:
        prof = style_profile.load_style_profile(author_profile_path)
        lock["author_profile"] = {
            "source_dir": prof.get("source_dir", ""),
            "sample_count": prof.get("sample_count", 0),
            "sentence_length_cv": prof.get("sentence_length_cv"),
            "sentence_length_entropy": prof.get("sentence_length_entropy"),
            "dialogue_ratio": prof.get("dialogue_ratio"),
            "sensory_density": prof.get("sensory_density"),
            "narrator_explanation_ratio": prof.get("narrator_explanation_ratio"),
            "lexical_diversity": prof.get("lexical_diversity"),
        }
    return lock


def _extract_tail_excerpt(text: str, tail_chars: int) -> str:
    if tail_chars <= 0:
        return ""
    cleaned = "\n".join(ln.strip() for ln in text.splitlines() if ln.strip())
    if len(cleaned) <= tail_chars:
        return cleaned
    return "……" + cleaned[-tail_chars:]


def _collect_memory_highlights(mem: Dict[str, Any]) -> Dict[str, Any]:
    timeline = mem.get("timeline") or []
    last_time = timeline[-1] if isinstance(timeline, list) and timeline else None
    raw_fs = mem.get("foreshadowing") or []
    unresolved_cues: List[Dict[str, Any]] = []
    if isinstance(raw_fs, list):
        for item in raw_fs:
            if isinstance(item, dict) and item.get("status") != "paid_off" and not item.get("resolved"):
                unresolved_cues.append({
                    "chapter": item.get("chapter"),
                    "cue": str(item.get("cue_sentence") or item.get("cue") or item.get("text") or "")[:120],
                })
    ledgers = mem.get("ledgers") or {}
    ledger_counts = {k: len(v) for k, v in ledgers.items() if isinstance(v, list) and v} if isinstance(ledgers, dict) else {}
    return {
        "latest_timeline_anchor": last_time,
        "ledger_entry_counts": ledger_counts,
        "unresolved_memory_cues": unresolved_cues[:8],
    }


def _render_style_section(style_lock: Dict[str, Any]) -> List[str]:
    sm = style_lock.get("scene_mode") if isinstance(style_lock.get("scene_mode"), dict) else SCENE_MODE_PROFILES[DEFAULT_SCENE_MODE]
    max_items = int(sm.get("max_checklist_items", 3))
    lines = ["## 4. 文风锁定与去 AI 味护栏"]
    lines.append(f"- 冲突裁决优先级：{style_lock.get('precedence_stack') or RULE_PRECEDENCE_STACK}")
    lines.append(f"- 场景浓度阀：`{sm.get('mode', DEFAULT_SCENE_MODE)}`（{sm.get('label', '平衡默认')} · 浓度 {sm.get('style_intensity', '50%')}）— {sm.get('restraint_rule', '')}")
    lines.append(f"- 核心确定性门禁：{style_lock.get('core_rule_count', 22)} 条高频 AI 套话规则（起草保骨架，写后运行 `writseal check` 刀口精修）。")
    ap = style_lock.get("author_profile")
    if isinstance(ap, dict):
        lines.append(
            f"- 6D 作者文风基线（{ap.get('sample_count', 0)} 篇）："
            f"句长CV={ap.get('sentence_length_cv')} | 句长熵={ap.get('sentence_length_entropy')} | "
            f"对话比={ap.get('dialogue_ratio')} | 感官={ap.get('sensory_density')} | "
            f"解释比={ap.get('narrator_explanation_ratio')} | TTR={ap.get('lexical_diversity')}"
        )
    sg = style_lock.get("style_guidance")
    if isinstance(sg, dict):
        req = sg.get("requested") or sg.get("track") or "custom"
        lbl = sg.get("label") or sg.get("track") or ""
        lines.append(f"- 指定文风：`{req}`（{lbl}）" if lbl else f"- 指定文风：`{req}`")
        if sg.get("focus") and sm.get("mode") != "transition":
            lines.append(f"  - 核心抓手：{str(sg['focus'])[:80]}")
        for item in (sg.get("checklist") or [])[:max_items]:
            lines.append(f"  - 约束：{str(item)[:70]}")
    sb = style_lock.get("style_blend")
    if isinstance(sb, dict):
        lines.append(f"- 骨肉味融合契约：`{sb.get('blend_name', '')}`（和谐度 {sb.get('blend_harmony_score')}）")
        for pln in str(sb.get("prompt") or "").splitlines():
            if pln.strip():
                lines.append(f"  {pln}")
    limit = 2200 if isinstance(sb, dict) else MAX_STYLE_SECTION_CHARS
    pinned_tail = [ln for ln in lines if "三家联合假仿写黑名单" in ln]
    body_lines = [ln for ln in lines if "三家联合假仿写黑名单" not in ln]
    reserve = sum(len(ln) + 1 for ln in pinned_tail)
    body_limit = max(0, limit - reserve)
    out: List[str] = []
    used = 0
    for ln in body_lines:
        sep = 1 if out else 0
        if out and used + sep + len(ln) > body_limit:
            break
        out.append(ln)
        used += sep + len(ln)
    out.extend(pinned_tail)
    return out


def render_brief_markdown(brief: Dict[str, Any]) -> str:
    """Render a deterministic, copy-paste-ready Markdown pre-write prompt block."""
    nxt = brief["next_chapter"]
    inc = brief["included_chapters"]
    exc = brief["excluded_future_chapters"]
    scope_str = f"第 1–{inc} 章（共 {inc} 章" if inc > 0 else "无（共 0 章"
    lines: List[str] = [
        f"# WRITSEAL 写前上下文简报 — 第 {nxt} 章",
        f"> 版本：{brief['version']} | 纳入前文：{scope_str}；严格隔离未来章节：{exc} 章）",
        "",
    ]
    if inc == 0:
        lines.append("当前为首章创作（无前文历史状态），仅加载文风锁定与核心去 AI 味护栏。")
        lines.append("")
        lines.extend(_render_style_section(brief["style_lock"]))
        return "\n".join(lines).strip() + "\n"

    lines.append("## 1. 硬性连续性禁区（禁止违背）")
    dec = brief["forbidden_deceased_characters"]
    unusable = brief["forbidden_unusable_items"]
    lines.append(f"- 已身亡角色（禁止活体出场/说话，回忆或梦境需显式标明）：{'、'.join(dec) if dec else '无'}")
    lines.append(f"- 已损毁/遗失道具（禁止直接完好使用）：{'、'.join(unusable) if unusable else '无'}")
    if brief["active_state_advisories"]:
        lines.append("- 前文待核查状态提示：")
        for adv in brief["active_state_advisories"][:5]:
            lines.append(f"  - [{adv.get('type', 'state')}] {adv.get('message') or adv.get('detail') or adv.get('evidence') or adv}")
    lines.append("")

    lines.append("## 2. 未回收伏笔与语义上下文")
    dangling = brief["dangling_foreshadowing"]
    if dangling:
        for d in dangling[:6]:
            lines.append(f"- [伏笔未回收] {d.get('message') or d.get('cue') or d}")
    else:
        lines.append("- 当前无悬空状态伏笔告警。")
    if brief["semantic_context"]:
        lines.append("")
        lines.append("```text")
        lines.append(brief["semantic_context"].strip())
        lines.append("```")
    lines.append("")

    bridge = brief["recent_chapter_bridge"]
    lines.append("## 3. 上一章收尾衔接桥")
    lines.append(f"- 衔接来源：第 {bridge['chapter_index']} 章 `{bridge['chapter_name']}`（{bridge['char_count']} 字）")
    if bridge["tail_excerpt"]:
        lines.append(f"- 末尾原文锚点：{bridge['tail_excerpt']}")
    lines.append("")
    lines.extend(_render_style_section(brief["style_lock"]))
    return "\n".join(lines).strip() + "\n"


def _build_empty_brief_payload(
    chapters_dir: str,
    target_next: int,
    available: int,
    excluded_future: int,
    focus: Optional[str],
    style_lock: Dict[str, Any],
    version_tag: str,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "schema_version": BRIEF_SCHEMA_VERSION,
        "version": version_tag,
        "source_dir": os.path.basename(os.path.abspath(chapters_dir)),
        "next_chapter": target_next,
        "available_chapters": available,
        "included_chapters": 0,
        "excluded_future_chapters": excluded_future,
        "missing_prior_chapters": 0,
        "focus": focus or "",
        "forbidden_deceased_characters": [],
        "forbidden_unusable_items": [],
        "character_statuses": {},
        "item_statuses": {},
        "dangling_foreshadowing": [],
        "active_state_advisories": [],
        "memory_highlights": {"latest_timeline_anchor": None, "ledger_entry_counts": {}, "unresolved_memory_cues": []},
        "semantic_context": "",
        "recent_chapter_bridge": {"chapter_index": 0, "chapter_name": "", "char_count": 0, "tail_excerpt": ""},
        "style_lock": style_lock,
    }
    payload["prompt_markdown"] = render_brief_markdown(payload)
    return payload


def _extract_prior_chapter_state(
    chapters_dir: str,
    prior_data: List[Tuple[str, str]],
    prior_count: int,
    focus: Optional[str],
    top_k: int,
    unreliable_chapters: Optional[List[int]],
) -> Dict[str, Any]:
    filtered_unrel = [c for c in (unreliable_chapters or []) if 1 <= c <= prior_count] or None
    _, last_text = prior_data[-1]
    query_parts = [focus.strip()] if (focus and focus.strip()) else []
    query_parts.append(last_text[-400:])
    if __package__:
        from . import novel_state_core
    else:
        import novel_state_core  # type: ignore
    unified = novel_state_core.audit_chapters_unified(
        prior_data,
        include_v1_state=True,
        chapters_dir=chapters_dir,
        top_k=top_k,
        query_text="\n".join(query_parts),
        unreliable_chapters=filtered_unrel,
    )
    sem = unified["_v1_semantic_graph"]
    st = unified["_v1_narrative_state"]
    ns2 = unified["_v2_narrative_state"]
    mem = unified["_v1_novel_memory"]
    snaps = ns2.get("chapter_snapshots") or []
    latest = snaps[-1] if snaps else {}
    char_statuses = dict(latest.get("character_statuses") or {})
    item_statuses = dict(latest.get("item_statuses") or {})
    return {
        "forbidden_deceased_characters": sorted(name for name, s in char_statuses.items() if s == "deceased"),
        "forbidden_unusable_items": sorted(name for name, s in item_statuses.items() if s in ("destroyed", "lost")),
        "character_statuses": char_statuses,
        "item_statuses": item_statuses,
        "dangling_foreshadowing": list((ns2.get("foreshadowing") or {}).get("dangling_advisories") or []),
        "active_state_advisories": [
            a for a in (st.get("advisories") or []) if not (a.get("exempted") or a.get("exempted_reason"))
        ][:8],
        "memory_highlights": _collect_memory_highlights(mem),
        "semantic_context": semantic_memory.format_semantic_context(sem.get("context_window") or {}),
    }


def compile_prewrite_brief(
    chapters_dir: str,
    next_chapter: Optional[int] = None,
    focus: Optional[str] = None,
    top_k: int = semantic_memory.DEFAULT_TOP_K,
    tail_chars: int = DEFAULT_TAIL_CHARS,
    author_profile: Optional[str] = None,
    style: Optional[str] = None,
    unreliable_chapters: Optional[List[int]] = None,
    scene_mode: Optional[str] = None,
    blend_preset: Optional[str] = None,
    bone: Optional[str] = None,
    flesh: Optional[str] = None,
    flavor: Optional[str] = None,
    custom_contracts: Optional[Sequence[str]] = None,
    allow_override: bool = False,
) -> Dict[str, Any]:
    """Compile a zero-future-leakage pre-write context brief for `next_chapter`."""
    if focus is not None and not isinstance(focus, str):
        raise ValueError(f"focus 必须为字符串，实际为: {type(focus).__name__}")
    if style is not None and not isinstance(style, str):
        raise ValueError(f"style 必须为字符串，实际为: {type(style).__name__}")
    if author_profile is not None and not isinstance(author_profile, str):
        raise ValueError(f"author_profile 必须为字符串，实际为: {type(author_profile).__name__}")
    if isinstance(top_k, bool) or top_k < 1:
        raise ValueError(f"--top-k 必须为正整数（>= 1），实际为: {top_k}")
    if isinstance(tail_chars, bool) or tail_chars < 0:
        raise ValueError(f"--tail-chars 不能为负数，实际为: {tail_chars}")

    require_non_empty = next_chapter is None or int(next_chapter) > 1
    paths = discover_chapters(chapters_dir, require_non_empty=require_non_empty)
    available = len(paths)
    target_next = (available + 1) if next_chapter is None else int(next_chapter)
    if target_next < 1:
        raise ValueError(f"--next-chapter 必须为正整数（>= 1），实际为: {target_next}")

    prior_count = min(available, max(0, target_next - 1))
    excluded_future = available - prior_count
    blend_spec = None
    if any(x is not None for x in (blend_preset, bone, flesh, flavor)):
        if __package__:
            from . import style_blend as _sb
        else:
            import style_blend as _sb  # type: ignore[no-redef]
        blend_spec = _sb.resolve_blend_spec(blend_preset=blend_preset, bone=bone, flesh=flesh, flavor=flavor)
    style_lock = _build_style_lock(
        author_profile, style, scene_mode=scene_mode, blend_spec=blend_spec,
        custom_contracts=custom_contracts, allow_override=allow_override,
    )
    version_tag = f"v{get_package_version()}"
    if prior_count == 0:
        return _build_empty_brief_payload(
            chapters_dir, target_next, available, excluded_future, focus, style_lock, version_tag
        )

    prior_data: List[Tuple[str, str]] = [
        (os.path.basename(p), read_chapter_text(p)) for p in paths[:prior_count]
    ]
    if sum(len(t.strip()) for _, t in prior_data) == 0:
        raise ValueError(f"前序章节均为空白（0 字）: {chapters_dir}")
    missing_prior_gap = max(0, (target_next - 1) - prior_count)
    last_name, last_text = prior_data[-1]
    extracted = _extract_prior_chapter_state(
        chapters_dir, prior_data, prior_count, focus, top_k, unreliable_chapters
    )
    payload: Dict[str, Any] = {
        "schema_version": BRIEF_SCHEMA_VERSION,
        "version": version_tag,
        "source_dir": os.path.basename(os.path.abspath(chapters_dir)),
        "next_chapter": target_next,
        "available_chapters": available,
        "included_chapters": prior_count,
        "excluded_future_chapters": excluded_future,
        "missing_prior_chapters": missing_prior_gap,
        "focus": focus or "",
        **extracted,
        "recent_chapter_bridge": {
            "chapter_index": prior_count,
            "chapter_name": last_name,
            "char_count": len(last_text),
            "tail_excerpt": _extract_tail_excerpt(last_text, tail_chars),
        },
        "style_lock": style_lock,
    }
    payload["prompt_markdown"] = render_brief_markdown(payload)
    return payload


def run_brief_cli(
    chapters_dir: str,
    next_chapter: Optional[int] = None,
    focus: Optional[str] = None,
    top_k: int = semantic_memory.DEFAULT_TOP_K,
    tail_chars: int = DEFAULT_TAIL_CHARS,
    author_profile: Optional[str] = None,
    style: Optional[str] = None,
    unreliable_chapters: Optional[str] = None,
    scene_mode: Optional[str] = None,
    blend_preset: Optional[str] = None,
    bone: Optional[str] = None,
    flesh: Optional[str] = None,
    flavor: Optional[str] = None,
    custom_contracts: Optional[Sequence[str]] = None,
    allow_override: bool = False,
    out_path: Optional[str] = None,
    as_json: bool = False,
) -> int:
    """CLI entrypoint for `writseal brief` with graceful exit-2 error handling."""
    try:
        unrel = _parse_unreliable_arg(unreliable_chapters)
        brief = compile_prewrite_brief(
            chapters_dir=chapters_dir,
            next_chapter=next_chapter,
            focus=focus,
            top_k=top_k,
            tail_chars=tail_chars,
            author_profile=author_profile,
            style=style,
            unreliable_chapters=unrel,
            scene_mode=scene_mode,
            blend_preset=blend_preset,
            bone=bone,
            flesh=flesh,
            flavor=flavor,
            custom_contracts=custom_contracts,
            allow_override=allow_override,
        )
    except (FileNotFoundError, ValueError, ConfigValidationError, OSError, UnicodeDecodeError) as exc:
        print(f"写前上下文编译错误：{exc}", file=sys.stderr)
        return 2

    rendered = (
        json.dumps(brief, ensure_ascii=False, indent=2, allow_nan=False)
        if as_json
        else brief["prompt_markdown"]
    )
    if out_path:
        try:
            target_out = Path(out_path)
            ensure_no_symlink_in_path(target_out)
            target_out.parent.mkdir(parents=True, exist_ok=True)
            target_out.write_text(rendered, encoding="utf-8")
        except (ValueError, OSError) as exc:
            print(f"写前上下文编译错误：{exc}", file=sys.stderr)
            return 2
    else:
        if hasattr(sys.stdout, "reconfigure"):
            try:
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError, OSError):
                pass
        print(rendered, end="" if not as_json else "\n")
    return 0


def cmd_brief(args: argparse.Namespace) -> int:
    return run_brief_cli(
        chapters_dir=args.dir,
        next_chapter=getattr(args, "next_chapter", None),
        focus=getattr(args, "focus", None),
        top_k=int(getattr(args, "top_k", semantic_memory.DEFAULT_TOP_K)),
        tail_chars=int(getattr(args, "tail_chars", DEFAULT_TAIL_CHARS)),
        author_profile=getattr(args, "author_profile", None),
        style=getattr(args, "style", None),
        unreliable_chapters=getattr(args, "unreliable_chapters", None),
        scene_mode=getattr(args, "scene_mode", None),
        blend_preset=getattr(args, "blend_preset", None),
        bone=getattr(args, "bone", None),
        flesh=getattr(args, "flesh", None),
        flavor=getattr(args, "flavor", None),
        custom_contracts=getattr(args, "custom_contract", None),
        allow_override=bool(getattr(args, "allow_override_builtin", False)),
        out_path=getattr(args, "out", None),
        as_json=bool(getattr(args, "json", False)),
    )


def add_brief_subparser(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser(
        "brief",
        help="Compile a zero-future-leakage pre-write context brief for Chapter N from Chapters 1..(N-1).",
    )
    p.add_argument("--dir", required=True, help="Directory containing .txt/.md chapter files.")
    p.add_argument("--next-chapter", type=int, default=None, help="Target 1-based chapter number N to write next (default: len(chapters)+1).")
    p.add_argument("--focus", default=None, help="Optional character/plot keywords to prioritize in Top-K semantic context.")
    p.add_argument("--top-k", type=int, default=semantic_memory.DEFAULT_TOP_K, help="Max active entities in semantic context (default: 8).")
    p.add_argument("--tail-chars", type=int, default=DEFAULT_TAIL_CHARS, help="Trailing chars from Chapter N-1 for continuity bridge (default: 240).")
    p.add_argument("--author-profile", default=None, help="Optional path to author_profile.json (from `writseal profile`).")
    p.add_argument("--style", default=None, help="Optional style track or master author name.")
    p.add_argument("--blend-preset", default=None, help="Optional Bone-Flesh-Flavor preset ID (mutually exclusive with --style/--bone/--flesh/--flavor).")
    p.add_argument("--bone", default=None, help="Optional Bone author for 3-author blend (requires --flesh and --flavor).")
    p.add_argument("--flesh", default=None, help="Optional Flesh author for 3-author blend (requires --bone and --flavor).")
    p.add_argument("--flavor", default=None, help="Optional Flavor author for 3-author blend (requires --bone and --flesh).")
    p.add_argument("--custom-contract", action="append", default=None, help="Optional path to custom 16D style contract JSON (repeatable).")
    p.add_argument("--allow-override-builtin", action="store_true", help="Allow custom contract to override a built-in author name.")
    p.add_argument(
        "--scene-mode",
        default=DEFAULT_SCENE_MODE,
        help="Scene style intensity dial: balanced (default), transition, dialogue, action, climax.",
    )
    p.add_argument("--unreliable-chapters", default=None, help="Comma-separated 1-based chapter numbers marked as unreliable narrator.")
    p.add_argument("--out", default=None, help="Optional file path to save the compiled Markdown or JSON brief.")
    p.add_argument("--json", action="store_true", help="Emit structured JSON (including prompt_markdown).")
    p.set_defaults(func=cmd_brief)
