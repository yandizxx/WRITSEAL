#!/usr/bin/env python3
"""Zero-context structural evaluator engine for WRITSEAL (stdlib-only).

Implements the empirically calibrated Card-09 protocol in code:
- Offline default (--dry-run): bundles deterministic preflight + calibrated 5-rule prompt.
- Optional BYOK live mode (--provider openai|anthropic|gemini): executes a single-turn
  stateless review with no-redirect SSRF guard, strict schema validation, and
  deterministic verbatim quote verification.
"""

import argparse
import json
import re
import sys
import urllib.error
from typing import Any, Dict, List, Optional, Tuple

if __package__:
    from . import llm_client
    from . import novel_memory
    from . import review_ledger
    from . import sepia_lint
    from . import structure_probe
    from .config_loader import ConfigValidationError, get_package_version
else:
    import llm_client  # type: ignore
    import novel_memory  # type: ignore
    import review_ledger  # type: ignore
    import sepia_lint  # type: ignore
    import structure_probe  # type: ignore
    from config_loader import ConfigValidationError, get_package_version  # type: ignore

APP_VERSION: str = f"v{get_package_version()}"
LOCAL_HTTP_HOSTS = llm_client.LOCAL_HTTP_HOSTS
_NoRedirectHandler = llm_client._NoRedirectHandler
_is_blocked_ip = llm_client._is_blocked_ip
_validate_url = llm_client.validate_url
_check_resolved_host_ips = llm_client.check_resolved_host_ips
_validate_model_name = llm_client.validate_model_name
_parse_provider_reply = llm_client.parse_provider_reply

ALLOWED_VERDICTS = frozenset({"PASS", "REVISE"})
ALLOWED_CATEGORIES = frozenset({
    "protagonist_cost",
    "antagonist_flat",
    "intrusive_narration",
    "brand_or_motif_stacking",
    "continuity_ledger_conflict",
})
CATEGORY_ALIASES: Dict[str, str] = {
    "protagonist_cost": "protagonist_cost",
    "主角代价缺失": "protagonist_cost",
    "主角代价缺失（过渡章豁免）": "protagonist_cost",
    "antagonist_flat": "antagonist_flat",
    "反派扁平工具人": "antagonist_flat",
    "反派降智": "antagonist_flat",
    "intrusive_narration": "intrusive_narration",
    "越界旁白与提前泄压": "intrusive_narration",
    "越界旁白": "intrusive_narration",
    "brand_or_motif_stacking": "brand_or_motif_stacking",
    "生活方式品牌堆砌与设定卡复读": "brand_or_motif_stacking",
    "品牌堆砌": "brand_or_motif_stacking",
    "continuity_ledger_conflict": "continuity_ledger_conflict",
    "跨章及单章内时间线、年龄常识与台账自相矛盾": "continuity_ledger_conflict",
    "台账自相矛盾": "continuity_ledger_conflict",
    "时间线冲突": "continuity_ledger_conflict",
}

QUOTE_MIN_CHARS = 8
QUOTE_MAX_CHARS = 80
SHORT_LINE_MIN_CHARS = 4

OUTPUT_SCHEMA_HINT = (
    '{"verdict": "PASS" | "REVISE", "is_transition_chapter": true | false, '
    '"summary": "一句话总评", "findings": [{"category": '
    '"protagonist_cost" | "antagonist_flat" | "intrusive_narration" | '
    '"brand_or_motif_stacking" | "continuity_ledger_conflict", '
    '"quote": "原样摘抄8-80字原文连续片段（建议15-30字）", "diagnosis": "一句话硬伤诊断", "fix": "局部修改方向"}]}'
)

OUTPUT_SCHEMA_WITH_RUBRIC_HINT = (
    OUTPUT_SCHEMA_HINT[:-1]
    + ', "structural_scores": {"theme_explicit_1_5": 1, "ending_tidy_1_5": 1, '
    + '"moral_ambiguity_1_5": 1, "externalized_char_1_5": 1, '
    + '"recontext_depth_1_5": 1, "world_situated_1_5": 1}}'
)

CARD09_CALIBRATED_RULES = """1. 【protagonist_cost / 主角代价缺失（过渡章豁免）】：非过渡章若主角全能顺风、拒资或冲突后当场天降补偿/大单且无真实代价则报出；若本章属日常过渡、铺垫或信息收集章，禁止强行制造假冲突。
2. 【antagonist_flat / 反派扁平工具人】：对手或反派是否为了衬托主角而降智、违背专业常识（如当着客户面自曝其短），缺乏成立的自身利益动机与理性反制？
3. 【intrusive_narration / 越界旁白与提前泄压】：段中或章末是否出现替代动作展示、替主角发好人卡、直接点破情绪转折或急于温情一键清零的解释句？
4. 【brand_or_motif_stacking / 生活方式品牌堆砌与设定卡复读】：单场戏出现 ≥2 个非工作/剧情必需的穿搭或生活方式品牌、跨场复读完整型号，或机械复读精确身高差/固定外貌互动模板？
5. 【continuity_ledger_conflict / 跨章及单章内时间线、年龄常识与台账自相矛盾】：跨章或同章内是否存在年龄与现实常识冲突、日期/估值/门店口径打架或道具突变？"""


def _safe_str(val: Any) -> str:
    return "" if val is None else str(val).strip()


def _normalize_for_match(text: str) -> str:
    return re.sub(r"[\s「」『』“”\"'‘’]+", "", text)


def _normalize_category(raw_cat: Any) -> Optional[str]:
    key = str(raw_cat or "").strip()
    if key in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[key]
    low = key.lower()
    return CATEGORY_ALIASES.get(low)


def _build_short_line_set(text: str) -> set:
    lines = set()
    for ln in text.splitlines():
        s = ln.strip()
        if s:
            lines.add(_normalize_for_match(s))
            for sent in re.split(r"(?<=[。！？!?])", s):
                st = sent.strip()
                if st:
                    lines.add(_normalize_for_match(st))
    return lines


def _check_quote_bounds(quote: str, norm_q: str, short_lines: set) -> Optional[str]:
    qlen = len(quote)
    if qlen < SHORT_LINE_MIN_CHARS or qlen > QUOTE_MAX_CHARS:
        return "quote_length_out_of_range"
    if qlen < QUOTE_MIN_CHARS and norm_q not in short_lines:
        return "quote_length_out_of_range"
    return None


def verify_findings_against_text(
    text: str, raw_findings: Any, max_findings: int = 5
) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """Deterministically verify every LLM category & quote against source text."""
    if not isinstance(raw_findings, list):
        return [], []
    norm_source = _normalize_for_match(text)
    short_lines = _build_short_line_set(text)
    verified: List[Dict[str, str]] = []
    dropped: List[Dict[str, str]] = []
    for item in raw_findings:
        if not isinstance(item, dict):
            dropped.append({
                "category": "",
                "quote": "",
                "diagnosis": "",
                "fix": "",
                "raw_item": repr(item)[:120],
                "drop_reason": "invalid_finding_item",
            })
            continue
        raw_cat = _safe_str(item.get("category"))
        norm_cat = _normalize_category(raw_cat)
        quote = _safe_str(item.get("quote"))
        norm_q = _normalize_for_match(quote)
        cleaned = {
            "category": norm_cat or raw_cat,
            "quote": quote,
            "diagnosis": _safe_str(item.get("diagnosis")),
            "fix": _safe_str(item.get("fix")),
        }
        if norm_cat is None:
            dropped.append({**cleaned, "drop_reason": "invalid_category"})
            continue
        len_err = _check_quote_bounds(quote, norm_q, short_lines)
        if len_err is not None:
            dropped.append({**cleaned, "drop_reason": len_err})
            continue
        if norm_q and norm_q in norm_source:
            if len(verified) < max_findings:
                verified.append(cleaned)
        else:
            dropped.append({**cleaned, "drop_reason": "quote_not_found_in_source"})
    return verified, dropped


def _validate_eval_schema(parsed: Any) -> Tuple[str, bool, List[Any], str]:
    """Validate top-level Evaluator JSON schema strictly."""
    if not isinstance(parsed, dict):
        raise ValueError("Evaluator Schema 校验失败: 根节点必须为 JSON 对象")
    raw_verdict = parsed.get("verdict")
    if not isinstance(raw_verdict, str) or raw_verdict.strip().upper() not in ALLOWED_VERDICTS:
        raise ValueError(f"Evaluator Schema 校验失败: verdict 必须为 PASS 或 REVISE，实际为 {raw_verdict!r}")
    raw_trans = parsed.get("is_transition_chapter", False)
    if not isinstance(raw_trans, bool):
        raise ValueError(f"Evaluator Schema 校验失败: is_transition_chapter 必须为布尔值，实际为 {raw_trans!r}")
    raw_findings = parsed.get("findings", [])
    if not isinstance(raw_findings, list):
        raise ValueError("Evaluator Schema 校验失败: findings 必须为数组")
    summary = _safe_str(parsed.get("summary"))
    return raw_verdict.strip().upper(), raw_trans, raw_findings, summary


def _extract_structural_scores(parsed: Dict[str, Any]) -> Dict[str, int]:
    """Extract optional 1-5 StoryScope structural scores from an evaluator JSON object."""
    raw = parsed.get("structural_scores")
    src = raw if isinstance(raw, dict) else parsed
    out: Dict[str, int] = {}
    for field in structure_probe.STRUCTURAL_RUBRIC_FIELDS:
        val = src.get(field)
        if isinstance(val, int) and not isinstance(val, bool) and 1 <= val <= 5:
            out[field] = val
    return out


def _load_memory_issues(memory_path: Optional[str]) -> List[Dict[str, Any]]:
    if not memory_path:
        return []
    raw = json.loads(sepia_lint.read_text(memory_path))
    if not isinstance(raw, dict):
        raise ValueError(f"memory JSON 根节点必须是对象: {memory_path}")
    rep = novel_memory.check_consistency(raw)
    issues = list(rep.get("issues", []))
    issues.sort(key=lambda x: 0 if x.get("severity") == "error" else 1)
    return issues


def build_review_prompt(
    text: str,
    preflight: Dict[str, Any],
    style_guidance: Optional[Dict[str, Any]] = None,
    include_structural_rubric: bool = False,
) -> str:
    """Build a stateless zero-context review prompt incorporating deterministic preflight."""
    lines = [
        "你是一位冷面、克制的文学审校编辑。这是你第一次看到这份稿件，没有前置写作历史，只对文本本身负责。",
        "请通读下方正文，严格只检查以下 5 类结构性硬伤（零硬伤直接 verdict=PASS，严禁硬凑毛病）：",
        CARD09_CALIBRATED_RULES,
    ]
    if style_guidance is not None:
        lines.append(f"【文风轨道焦点（{style_guidance['label']}）】：{style_guidance['focus']}")
    bd = preflight.get("advisory", {}).get("brand_density", {})
    if bd.get("triggered"):
        lines.append(f"【本地确定性预检提示】：{bd.get('message', '')}")
    mem_issues = preflight.get("memory_issues", [])
    if mem_issues:
        brief = "；".join(str(i.get("detail", "")) for i in mem_issues[:5])
        lines.append(f"【本地跨章台账异常参考】：{brief}")
    sem_ctx = _safe_str(preflight.get("semantic_context"))
    if sem_ctx:
        lines.append(f"【本地跨章语义图谱与活跃实体参考】：\n{sem_ctx}")
    state_adv = _safe_str(preflight.get("narrative_state_advisories"))
    if state_adv:
        lines.append(f"【本地跨章叙事状态与潜在矛盾提示（仅供参考，需结合正文核实）】：\n{state_adv}")
    schema_hint = OUTPUT_SCHEMA_WITH_RUBRIC_HINT if include_structural_rubric else OUTPUT_SCHEMA_HINT
    if include_structural_rubric:
        lines.append(structure_probe.STRUCTURAL_RUBRIC_PROMPT)
    lines.extend([
        f"请严格只输出一段合法 JSON（不要 Markdown 代码块或多余文字），字段格式：{schema_hint}",
        "注意：quote 字段必须原样摘抄正文中的连续片段（8-80字，建议15-30字；短对白可整行原样摘抄），未在原文出现的引文会被系统直接丢弃。",
        "【正文】：",
        text.strip(),
    ])
    return "\n".join(lines)


def _extract_json_block(raw_text: str) -> Dict[str, Any]:
    cleaned = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.S)
    candidate = fence.group(1) if fence else cleaned
    decoder = json.JSONDecoder()
    pos = 0
    while True:
        idx = candidate.find("{", pos)
        if idx == -1:
            break
        try:
            parsed, _ = decoder.raw_decode(candidate, idx)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
        pos = idx + 1
    raise ValueError("Evaluator LLM response contains no valid JSON object")


def _call_provider_api(
    provider: str, model: str, prompt: str, base_url: Optional[str] = None, timeout: int = 60, allow_proxy: bool = False
) -> str:
    prov = provider.lower().strip()
    if prov not in {"openai", "anthropic", "gemini"}:
        raise ValueError(f"不支持的 provider: `{provider}`（可选 openai / anthropic / gemini）")
    text, _ = llm_client.call_chat_completion(
        provider=prov,
        model=model,
        user_prompt=prompt,
        base_url=base_url,
        temperature=0.1,
        max_tokens=1500,
        timeout=timeout,
        allow_proxy=allow_proxy,
    )
    return text


def evaluate_manuscript(
    text: str,
    source_label: str = "<inline-text>",
    style: Optional[str] = None,
    memory_path: Optional[str] = None,
    config_override: Optional[str] = None,
    dry_run: bool = True,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    config: Optional[Any] = None,
    allow_proxy: bool = False,
    include_structural_rubric: bool = False,
) -> Dict[str, Any]:
    """Run deterministic preflight + optional stateless live structural evaluation."""
    cfg = config if config is not None else sepia_lint.load_runtime_config(config_override)
    style_guidance = sepia_lint.resolve_style_guidance(style, config=cfg)
    hits = sepia_lint.scan_text(text, config=cfg)
    advisory = {"brand_density": sepia_lint.scan_lifestyle_brand_advisory(text, config=cfg)}
    memory_issues = _load_memory_issues(memory_path)
    preflight = {
        "core_hit_count": len(hits),
        "advisory": advisory,
        "memory_issues": memory_issues,
    }
    review_prompt = build_review_prompt(text, preflight, style_guidance=style_guidance, include_structural_rubric=include_structural_rubric)

    if dry_run or not provider:
        return {
            "version": APP_VERSION,
            "mode": "dry_run",
            "source": source_label,
            "deterministic_preflight": preflight,
            **({"style_guidance": style_guidance} if style_guidance is not None else {}),
            "schema": OUTPUT_SCHEMA_WITH_RUBRIC_HINT if include_structural_rubric else OUTPUT_SCHEMA_HINT,
            "review_prompt": review_prompt,
        }

    if not model:
        raise ValueError("在线审校模式必须提供 --model")
    raw_reply = _call_provider_api(provider, model, review_prompt, base_url=base_url, allow_proxy=allow_proxy)
    parsed = _extract_json_block(raw_reply)
    raw_verdict, is_trans, raw_findings, summary = _validate_eval_schema(parsed)
    all_verified, dropped = verify_findings_against_text(text, raw_findings, max_findings=len(raw_findings) + 1)
    verified = all_verified[:5]
    truncated_count = max(0, len(all_verified) - len(verified))
    inconclusive_reason = ""
    if raw_verdict == "REVISE":
        verdict = "REVISE" if verified else "EVAL_INCONCLUSIVE"
        if not verified:
            inconclusive_reason = "revise_without_verified_findings"
    elif verified:
        verdict = "EVAL_INCONCLUSIVE"
        inconclusive_reason = "pass_with_verified_findings"
    elif dropped:
        verdict = "EVAL_INCONCLUSIVE"
        inconclusive_reason = "pass_with_dropped_findings"
    else:
        verdict = "PASS"
    return {
        "version": APP_VERSION,
        "mode": "live",
        "source": source_label,
        "provider": provider,
        "model": model,
        "verdict": verdict,
        "raw_verdict": raw_verdict,
        **({"inconclusive_reason": inconclusive_reason} if inconclusive_reason else {}),
        "is_transition_chapter": is_trans,
        "summary": summary,
        "verified_findings": verified,
        "truncated_count": truncated_count,
        "hallucinated_dropped": dropped,
        "deterministic_preflight": preflight,
        **({"structural_scores": _extract_structural_scores(parsed)} if include_structural_rubric else {}),
        **({"style_guidance": style_guidance} if style_guidance is not None else {}),
    }




def _parse_provider_specs(raw_specs: Any) -> List[Tuple[str, str]]:
    items = raw_specs.split(",") if isinstance(raw_specs, str) else list(raw_specs)
    parsed: List[Tuple[str, str]] = []
    for raw in items:
        s = str(raw).strip()
        if not s:
            continue
        if ":" not in s:
            raise ValueError(f"--providers 项格式必须为 provider:model，实际为: {s!r}")
        prov, mod = s.split(":", 1)
        prov, mod = prov.strip().lower(), mod.strip()
        if prov not in {"openai", "anthropic", "gemini"} or not mod:
            raise ValueError(f"不支持的 provider:model 组合: {s!r}")
        parsed.append((prov, mod))
    if not parsed:
        raise ValueError("--providers 至少需要一个有效的 provider:model 项")
    return parsed


def evaluate_multi_provider(
    text: str,
    providers: Any,
    source_label: str = "<inline-text>",
    style: Optional[str] = None,
    memory_path: Optional[str] = None,
    config_override: Optional[str] = None,
    base_url: Optional[str] = None,
    config: Optional[Any] = None,
    allow_proxy: bool = False,
    include_structural_rubric: bool = False,
) -> Dict[str, Any]:
    """Run optional multi-provider review with deterministic verbatim quote verification & disagreement report."""
    if __package__:
        from . import evidence_aggregator
    else:
        import evidence_aggregator  # type: ignore

    specs = _parse_provider_specs(providers)
    if base_url and len({p for p, _ in specs}) > 1:
        raise ValueError("异构多供应商模式不支持共用单一 --base-url，请仅对同构供应商使用 --base-url。")
    cfg = config if config is not None else sepia_lint.load_runtime_config(config_override)
    style_guidance = sepia_lint.resolve_style_guidance(style, config=cfg)
    hits = sepia_lint.scan_text(text, config=cfg)
    advisory = {"brand_density": sepia_lint.scan_lifestyle_brand_advisory(text, config=cfg)}
    memory_issues = _load_memory_issues(memory_path)
    preflight = {
        "core_hit_count": len(hits),
        "advisory": advisory,
        "memory_issues": memory_issues,
    }
    review_prompt = build_review_prompt(
        text, preflight, style_guidance=style_guidance, include_structural_rubric=include_structural_rubric
    )

    core_anchors = [str(h.get("matched", "")).strip() for h in hits if len(str(h.get("matched", "")).strip()) >= 4]
    mem_anchors = [str(m.get("detail", "")).strip() for m in memory_issues if len(str(m.get("detail", "")).strip()) >= 4]
    core_cats = {"intrusive_narration", "cliche", "ai_cliche"}
    mem_cats = {"continuity_ledger_conflict", "continuity_error", "logic_contradiction", "timeline_conflict", "setting_contradiction"}
    model_results: List[Dict[str, Any]] = []
    for prov, mod in specs:
        model_id = f"{prov}:{mod}"
        try:
            raw_reply = _call_provider_api(prov, mod, review_prompt, base_url=base_url, allow_proxy=allow_proxy)
            parsed = _extract_json_block(raw_reply)
            raw_verdict, _, raw_findings, summary = _validate_eval_schema(parsed)
            enriched: List[Any] = []
            for rf in raw_findings:
                if isinstance(rf, dict):
                    q_txt = str(rf.get("quote", "")).strip()
                    cat_l = _normalize_category(str(rf.get("category", ""))) or str(rf.get("category", "")).strip().lower()
                    backed = False
                    if q_txt and cat_l in core_cats:
                        backed = any(a in q_txt for a in core_anchors)
                    elif q_txt and cat_l in mem_cats:
                        backed = any(a in q_txt or q_txt in a for a in mem_anchors)
                    enriched.append({**rf, "deterministic_backed": backed})
                else:
                    enriched.append(rf)
            model_results.append({
                "model_id": model_id,
                "status": "ok",
                "verdict": raw_verdict,
                "summary": summary,
                "findings": enriched,
                **({"structural_scores": _extract_structural_scores(parsed)} if include_structural_rubric else {}),
            })
        except Exception as exc:
            model_results.append({
                "model_id": model_id,
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
            })

    agg = evidence_aggregator.aggregate_reviews(text, model_results)
    return {
        "version": APP_VERSION,
        "mode": "multi_live",
        "source": source_label,
        "providers": [f"{p}:{m}" for p, m in specs],
        "deterministic_preflight": preflight,
        **({"style_guidance": style_guidance} if style_guidance is not None else {}),
        **agg,
    }


def _apply_ledger_and_manifest(
    text: str,
    result: Dict[str, Any],
    ledger_path: Optional[str],
    manifest_path: Optional[str],
) -> Dict[str, Any]:
    out = dict(result)
    mode = out.get("mode")
    if ledger_path and mode in {"live", "multi_live"}:
        ledger = review_ledger.load_arbitration_ledger(ledger_path)
        if mode == "multi_live":
            out = review_ledger.apply_arbitration_ledger(out, ledger)
        else:
            wrapped = {
                **out,
                "confirmed_issues": list(out.get("verified_findings") or []),
                "potential_issues": [],
            }
            applied = review_ledger.apply_arbitration_ledger(wrapped, ledger)
            out["verified_findings"] = applied["confirmed_issues"]
            out["arbitrated_exemptions"] = applied["arbitrated_exemptions"]
            out["exempted_count"] = applied["exempted_count"]
            out["calibration_stats"] = applied["calibration_stats"]
            out["verdict"] = applied["verdict"]
            out["verdict_adjusted_by_arbitration"] = applied["verdict_adjusted_by_arbitration"]
    if manifest_path:
        manifest_in = (
            out
            if mode == "multi_live"
            else {**out, "confirmed_issues": list(out.get("verified_findings") or []), "potential_issues": []}
        )
        manifest = review_ledger.build_review_manifest(
            source_text=text,
            aggregated_report=manifest_in,
            prompt_text=str(out.get("review_prompt", "")),
            metadata={"mode": mode, "source": out.get("source", "")},
        )
        review_ledger.save_review_manifest(manifest, manifest_path)
        out["manifest_id"] = manifest["manifest_id"]
        out["manifest_path"] = manifest_path
    return out


def cmd_evaluate(args: argparse.Namespace) -> int:
    providers_spec = getattr(args, "providers", None)
    single_prov = getattr(args, "provider", None)
    is_dry = bool(getattr(args, "dry_run", False)) or (not bool(single_prov) and not bool(providers_spec))
    try:
        if single_prov and providers_spec:
            raise ValueError("--provider 与 --providers 互斥，请仅指定其中一项。")
        parsed_multi = _parse_provider_specs(providers_spec) if providers_spec else None
        text, source_label = sepia_lint._resolve_input_text(args)
        if providers_spec and not bool(getattr(args, "dry_run", False)):
            result = evaluate_multi_provider(
                text=text,
                providers=providers_spec,
                source_label=source_label,
                style=getattr(args, "style", None),
                memory_path=getattr(args, "memory", None),
                config_override=getattr(args, "config", None),
                base_url=getattr(args, "base_url", None),
                config=getattr(args, "_runtime_config", None),
                allow_proxy=bool(getattr(args, "allow_proxy", False)),
                include_structural_rubric=bool(getattr(args, "structural_rubric", False)),
            )
        else:
            result = evaluate_manuscript(
                text=text,
                source_label=source_label,
                style=getattr(args, "style", None),
                memory_path=getattr(args, "memory", None),
                config_override=getattr(args, "config", None),
                dry_run=is_dry,
                provider=getattr(args, "provider", None),
                model=getattr(args, "model", None),
                base_url=getattr(args, "base_url", None),
                config=getattr(args, "_runtime_config", None),
                allow_proxy=bool(getattr(args, "allow_proxy", False)),
                include_structural_rubric=bool(getattr(args, "structural_rubric", False)),
            )
            if parsed_multi:
                result["providers"] = [f"{p}:{m}" for p, m in parsed_multi]
        result = _apply_ledger_and_manifest(
            text=text,
            result=result,
            ledger_path=getattr(args, "arbitration_ledger", None),
            manifest_path=getattr(args, "save_manifest", None),
        )
    except (ValueError, RuntimeError, OSError, urllib.error.URLError, json.JSONDecodeError, ConfigValidationError, KeyError, TypeError) as exc:
        print(f"审校错误：{exc}", file=sys.stderr)
        return 2

    strict = bool(getattr(args, "strict", False))
    should_fail = (
        strict
        and result.get("mode") in {"live", "multi_live"}
        and result.get("verdict") in {"REVISE", "EVAL_INCONCLUSIVE", "INCONCLUSIVE"}
    )
    if getattr(args, "json", False):
        sepia_lint._emit_json(result)
        return 1 if should_fail else 0

    print(f"=== WRITSEAL // STRUCTURAL EVALUATOR ({source_label}) ===")
    if result["mode"] == "dry_run":
        print("模式: 离线预检与零上下文审校包 (--dry-run)")
        print(f"本地确定性预检: 核心套话={result['deterministic_preflight']['core_hit_count']} | 品牌提示={result['deterministic_preflight']['advisory']['brand_density']['triggered']}")
        print("\n--- 可直接复制到新空白窗口的审校指令 ---\n")
        print(result["review_prompt"])
        return 0

    if result.get("mode") == "multi_live":
        reason_part = f" ({result['inconclusive_reason']})" if result.get("inconclusive_reason") else ""
        print(
            f"多模型聚合结论: {result['verdict']}{reason_part} | 成功={result['succeeded_count']}/{result['provider_count']} | "
            f"确认病灶={len(result['confirmed_issues'])} | 潜在病灶={len(result['potential_issues'])} | "
            f"分歧={len(result['model_disagreements'])} | 丢弃幻觉={result['dropped_count']}"
        )
        for idx, item in enumerate(result.get("confirmed_issues", []), 1):
            print(f"[CONFIRMED-{idx}] 【{item['category']}】({','.join(item['supported_by'])}) 「{item['quote']}」")
            print(f"    诊断: {item['diagnosis']} | 建议: {item['fix']}")
        for idx, item in enumerate(result.get("potential_issues", []), 1):
            print(f"[POTENTIAL-{idx}] 【{item['category']}】({','.join(item['supported_by'])}) 「{item['quote']}」")
            print(f"    诊断: {item['diagnosis']} | 建议: {item['fix']}")
        for idx, dis in enumerate(result.get("model_disagreements", []), 1):
            print(f"[DISAGREEMENT-{idx}] {dis.get('type')}: {dis.get('models') or dis.get('verdicts')}")
        return 1 if should_fail else 0
    print(f"结论: {result['verdict']} | 过渡章: {result['is_transition_chapter']} | 有效病灶: {len(result['verified_findings'])} | 丢弃幻觉/无效项: {len(result['hallucinated_dropped'])}")
    if result.get("summary"):
        print(f"总评: {result['summary']}")
    for idx, f in enumerate(result["verified_findings"], 1):
        print(f"[{idx}] 【{f['category']}】「{f['quote']}」")
        print(f"    诊断: {f['diagnosis']} | 建议: {f['fix']}")
    return 1 if should_fail else 0


def register_evaluate_subparser(sub: Any, handler: Any) -> None:
    """Register `evaluate` subcommand on sepia-lint parser."""
    p_ev = sub.add_parser("evaluate", help="Zero-context structural evaluator (offline --dry-run bundle or BYOK live with quote anti-hallucination gate).")
    grp_ev = p_ev.add_mutually_exclusive_group(required=True)
    grp_ev.add_argument("--file", help="Path to UTF-8/GBK manuscript file.")
    grp_ev.add_argument("--text", help="Inline manuscript text string.")
    p_ev.add_argument("--config", help="Optional path to custom JSON config override.")
    p_ev.add_argument("--memory", help="Optional path to novel-memory JSON for ledger context.")
    p_ev.add_argument("--style", help="Optional style track or author name (subtraction|structural|<author>).")
    p_ev.add_argument("--dry-run", action="store_true", help="Offline mode: emit zero-context review bundle without calling any API.")
    p_ev.add_argument("--structural-rubric", action="store_true", help="Append optional StoryScope 6-dimension structural rubric (1-5) to review prompt.")
    p_ev.add_argument("--provider", choices=["openai", "anthropic", "gemini"], help="Optional BYOK LLM provider for stateless live evaluation (single-model default).")
    p_ev.add_argument("--providers", help="Optional comma-separated provider:model list for multi-model evidence-aggregated review (e.g. openai:gpt-4o,anthropic:claude-3-5-sonnet,gemini:gemini-2.5-pro).")
    p_ev.add_argument("--model", help="Model name when using --provider.")
    p_ev.add_argument("--base-url", help="Optional custom HTTPS or loopback API endpoint URL.")
    p_ev.add_argument("--allow-proxy", action="store_true", help="Explicitly allow HTTP_PROXY/HTTPS_PROXY (disabled by default for SSRF safety).")
    p_ev.add_argument("--save-manifest", default=None, help="Optional path to save a reproducible review manifest JSON.")
    p_ev.add_argument("--arbitration-ledger", default=None, help="Optional path to human arbitration ledger JSON to replay exemptions before --strict gating.")
    p_ev.add_argument("--strict", action="store_true", help="Exit 1 when live/multi-live evaluation returns REVISE, EVAL_INCONCLUSIVE, or INCONCLUSIVE.")
    p_ev.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_ev.set_defaults(func=handler)
