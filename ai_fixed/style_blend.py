#!/usr/bin/env python3
"""WRITSEAL Executable Bone-Flesh-Flavor (骨·肉·味) Multi-Author Style Blend Engine.

Pure Python >= 3.10 standard library, zero external dependencies.
Upgrades 骨·肉·味 from prompt-only advice to an executable, conflict-arbitrated 16D blend
contract and draft auditor:
  - 骨 (bone / structure & sentence cadence): avg_sentence_len, sentence_length_cv,
    short_burst_ratio, long_sentence_ratio, action_tail_para_ratio
  - 肉 (flesh / scene texture & interaction): dialogue_ratio, sensory_density,
    material_color_anchor_per_1k, lexical_diversity
  - 味 (flavor / register, rhetoric & tone): causal_connector_per_1k, emotion_label_per_1k,
    narrator_explanation_ratio, colloquial_marker_per_1k, classical_archaic_per_1k,
    exclam_question_per_1k, metaphor_simile_per_1k
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from typing import Any, Dict, List, Optional, Tuple

if __package__:
    from . import brief_compiler, chapter_discovery, outline_recommender, style_contract
else:
    import brief_compiler  # type: ignore[no-redef]
    import chapter_discovery  # type: ignore[no-redef]
    import outline_recommender  # type: ignore[no-redef]
    import style_contract  # type: ignore[no-redef]

MAX_BLEND_FILE_BYTES = 10 * 1024 * 1024  # 10 MB regular-file safety cap
VALID_PRESSURES = ("normal", "high")

ROLE_LABELS_CN: Dict[str, str] = {
    "bone": "骨（叙事结构与句法骨架）",
    "flesh": "肉（场景细节与人物互动）",
    "flavor": "味（语言腔调与修辞底色）",
}

ROLE_OWNED_METRICS: Dict[str, Tuple[str, ...]] = {
    "bone": (
        "avg_sentence_len",
        "sentence_length_cv",
        "short_burst_ratio",
        "long_sentence_ratio",
        "action_tail_para_ratio",
    ),
    "flesh": (
        "dialogue_ratio",
        "sensory_density",
        "material_color_anchor_per_1k",
        "lexical_diversity",
    ),
    "flavor": (
        "causal_connector_per_1k",
        "emotion_label_per_1k",
        "narrator_explanation_ratio",
        "colloquial_marker_per_1k",
        "classical_archaic_per_1k",
        "exclam_question_per_1k",
        "metaphor_simile_per_1k",
    ),
}

METRIC_OWNER_ROLE: Dict[str, str] = {
    metric: role for role, metrics in ROLE_OWNED_METRICS.items() for metric in metrics
}

ROLE_FALLBACK_ORDER: Dict[str, Tuple[str, ...]] = {
    "bone": ("bone", "flesh", "flavor"),
    "flesh": ("flesh", "bone", "flavor"),
    "flavor": ("flavor", "flesh", "bone"),
}

# Deterministic scene-mode adjustments applied to merged 16D targets
SCENE_MODE_TARGET_RULES: Dict[str, List[Tuple[str, str, float, str]]] = {
    "balanced": [],
    "climax": [],
    "transition": [
        ("sensory_density", "scale_min", 0.5, "过渡场放宽感官密度下限至 50%"),
        ("material_color_anchor_per_1k", "scale_min", 0.5, "过渡场放宽物象锚点下限至 50%"),
        ("metaphor_simile_per_1k", "scale_min", 0.5, "过渡场放宽比喻下限至 50%"),
        ("action_tail_para_ratio", "scale_min", 0.75, "过渡场放宽动作收尾段占比下限至 75%"),
    ],
    "dialogue": [
        ("dialogue_ratio", "raise_max", 0.65, "对白场放宽对白占比上限至至少 0.65"),
        ("avg_sentence_len", "scale_min", 0.75, "对白场放宽句长下限至 75%"),
    ],
    "action": [
        ("avg_sentence_len", "scale_min", 0.75, "动作场允许更短句长（下限放宽至 75%）"),
        ("sensory_density", "scale_min", 0.7, "动作场放宽慢节奏感官下限至 70%"),
    ],
}


def validate_pressure(pressure: str) -> str:
    val = str(pressure).lower().strip()
    if val not in VALID_PRESSURES:
        raise ValueError(f"非法 pressure：{pressure!r}（仅支持 normal / high）")
    return val


def _bounds_conflict(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    lo_a = -1e9 if a.get("min") is None else float(a["min"])
    lo_b = -1e9 if b.get("min") is None else float(b["min"])
    hi_a = 1e9 if a.get("max") is None else float(a["max"])
    hi_b = 1e9 if b.get("max") is None else float(b["max"])
    return max(lo_a, lo_b) > min(hi_a, hi_b) + 1e-9


def _collect_near_kin_warnings(
    bone: str, flesh: str, flavor: str, contracts: Dict[str, Dict[str, Any]]
) -> List[str]:
    warnings: List[str] = []
    covered_pairs: set[frozenset[str]] = set()
    triple = (bone, flesh, flavor)
    triple_set = set(triple)
    for (a, b), msg in outline_recommender.NEAR_KIN_RULES.items():
        if a in triple_set and b in triple_set:
            pair = frozenset((a, b))
            if pair not in covered_pairs:
                warnings.append(msg)
                covered_pairs.add(pair)
    for i, a in enumerate(triple):
        nb_a = set(contracts[a].get("confusable_neighbors") or [])
        rule_a = str(contracts[a].get("differentiation_rule") or "").strip()
        for b in triple[i + 1:]:
            pair = frozenset((a, b))
            if pair in covered_pairs:
                continue
            nb_b = set(contracts[b].get("confusable_neighbors") or [])
            if b in nb_a or a in nb_b:
                rule_b = str(contracts[b].get("differentiation_rule") or "").strip()
                rule = rule_a if b in nb_a and rule_a else (rule_b or rule_a)
                warnings.append(f"近亲防串味（{a} + {b}）：{rule}")
                covered_pairs.add(pair)
    return warnings


def _arbitrate_targets(
    role_authors: Dict[str, str],
    contracts: Dict[str, Dict[str, Any]],
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, str], Dict[str, bool], List[Dict[str, Any]]]:
    merged: Dict[str, Dict[str, Any]] = {}
    owners: Dict[str, str] = {}
    is_native: Dict[str, bool] = {}
    conflicts: List[Dict[str, Any]] = []

    for metric in style_contract.MECHANISM_16D_KEYS:
        primary_role = METRIC_OWNER_ROLE[metric]
        order = ROLE_FALLBACK_ORDER[primary_role]
        defined = [
            (r, role_authors[r], contracts[role_authors[r]]["mechanism_targets"][metric])
            for r in order
            if metric in (contracts[role_authors[r]].get("mechanism_targets") or {})
        ]
        if not defined:
            continue
        win_role, win_author, win_bounds = defined[0]
        merged[metric] = dict(win_bounds)
        owners[metric] = win_role
        is_native[metric] = (win_role == primary_role)
        for other_role, other_author, other_bounds in defined[1:]:
            if _bounds_conflict(win_bounds, other_bounds):
                conflicts.append({
                    "metric": metric,
                    "label": str(win_bounds.get("label", metric)),
                    "winner_role": win_role,
                    "winner_author": win_author,
                    "winner_bounds": {k: v for k, v in win_bounds.items() if k in ("min", "max")},
                    "overridden_role": other_role,
                    "overridden_author": other_author,
                    "overridden_bounds": {k: v for k, v in other_bounds.items() if k in ("min", "max")},
                    "reason": f"{ROLE_LABELS_CN[win_role]}主控该维度，{other_author}（{other_role}）冲突区间自动让位。",
                })
    return merged, owners, is_native, conflicts


def _apply_scene_mode_adjustments(
    targets: Dict[str, Dict[str, Any]], scene_mode: str
) -> List[Dict[str, Any]]:
    applied: List[Dict[str, Any]] = []
    for metric, op, val, reason in SCENE_MODE_TARGET_RULES.get(scene_mode, []):
        if metric not in targets:
            continue
        b = targets[metric]
        if op == "scale_min" and b.get("min") is not None:
            old_v = float(b["min"])
            new_v = round(old_v * val, 4)
            if new_v < old_v:
                b["min"] = new_v
                applied.append({"metric": metric, "bound": "min", "from": old_v, "to": new_v, "reason": reason})
        elif op == "raise_max" and b.get("max") is not None:
            old_v = float(b["max"])
            if val > old_v:
                b["max"] = val
                applied.append({"metric": metric, "bound": "max", "from": old_v, "to": val, "reason": reason})
    return applied


def _pairwise_defined_distance(a: str, b: str, contracts: Dict[str, Dict[str, Any]], custom_contracts: Optional[Sequence[str]] = None, allow_override: bool = False) -> float:
    keys = sorted(
        set((contracts[a].get("mechanism_targets") or {}).keys())
        | set((contracts[b].get("mechanism_targets") or {}).keys())
    )
    return style_contract.compute_12d_distance(
        style_contract.contract_target_centroid(a, custom_contracts=custom_contracts, allow_override=allow_override),
        style_contract.contract_target_centroid(b, custom_contracts=custom_contracts, allow_override=allow_override),
        keys=keys or list(style_contract.MECHANISM_16D_KEYS),
        cap=3.0,
    )


def compile_blend_contract(
    bone: str,
    flesh: str,
    flavor: str,
    *,
    scene_mode: str = "balanced",
    custom_contracts: Optional[Sequence[str]] = None,
    allow_override: bool = False,
) -> Dict[str, Any]:
    """Compile a conflict-arbitrated 16D Bone-Flesh-Flavor contract for 3 distinct authors."""
    contracts = style_contract.load_style_contracts(custom_contracts, allow_override=allow_override)
    role_authors = {"bone": str(bone).strip(), "flesh": str(flesh).strip(), "flavor": str(flavor).strip()}
    for role, author in role_authors.items():
        if author not in contracts:
            raise ValueError(f"未知作家（{role}）：{author}")
    if len(set(role_authors.values())) < 3:
        raise ValueError("骨、肉、味三位作家必须互不相同，禁止重复叠挂同一作家。")
    sm = str(scene_mode).strip().lower()
    if sm not in brief_compiler.SCENE_MODE_PROFILES:
        raise ValueError(f"非法 scene_mode：{scene_mode}（可选：{', '.join(brief_compiler.SCENE_MODE_PROFILES)}）")

    merged_targets, metric_owners, is_native, conflicts = _arbitrate_targets(role_authors, contracts)
    scene_adjustments = _apply_scene_mode_adjustments(merged_targets, sm)
    near_kin = _collect_near_kin_warnings(
        role_authors["bone"], role_authors["flesh"], role_authors["flavor"], contracts
    )

    traps: List[str] = []
    trap_owners: Dict[str, List[Dict[str, str]]] = {}
    for role in ("bone", "flesh", "flavor"):
        author = role_authors[role]
        for t in contracts[author].get("anti_style_traps") or []:
            if not t:
                continue
            if t not in trap_owners:
                traps.append(t)
                trap_owners[t] = []
            trap_owners[t].append({"role": role, "author": author})

    role_coverage_warnings: List[str] = []
    roles_meta: Dict[str, Dict[str, Any]] = {}
    for r in ("bone", "flesh", "flavor"):
        owned = [m for m, own in metric_owners.items() if own == r]
        native = [m for m in owned if is_native.get(m, False)]
        fallback = [m for m in owned if not is_native.get(m, False)]
        if not native:
            role_coverage_warnings.append(
                f"{ROLE_LABELS_CN[r]}={role_authors[r]} 在主控域原生定义维度为 0（当前仅承接 fallback 维度），建议换位。"
            )
        roles_meta[r] = {
            "role_label": ROLE_LABELS_CN[r],
            "author": role_authors[r],
            "tag": contracts[role_authors[r]].get("tag", ""),
            "evidence_subtier": contracts[role_authors[r]].get("evidence_subtier", "B2_copyright_technique_only"),
            "owned_metrics": owned,
            "native_metrics": native,
            "fallback_metrics": fallback,
        }

    d_bf = _pairwise_defined_distance(role_authors["bone"], role_authors["flesh"], contracts, custom_contracts, allow_override)
    d_bv = _pairwise_defined_distance(role_authors["bone"], role_authors["flavor"], contracts, custom_contracts, allow_override)
    d_fv = _pairwise_defined_distance(role_authors["flesh"], role_authors["flavor"], contracts, custom_contracts, allow_override)
    mean_sep = round((d_bf + d_bv + d_fv) / 3.0, 4)
    harmony = round(
        max(0.0, min(100.0, 78.0 + min(22.0, mean_sep * 16.0) - len(conflicts) * 4.0 - len(near_kin) * 5.0 - len(role_coverage_warnings) * 6.0)),
        1,
    )

    return {
        "schema_version": "writseal.style_blend_contract.v1",
        "blend_name": f"{role_authors['bone']}骨 + {role_authors['flesh']}肉 + {role_authors['flavor']}味",
        "roles": roles_meta,
        "scene_mode": sm,
        "scene_profile": dict(brief_compiler.SCENE_MODE_PROFILES[sm]),
        "scene_mode_adjustments": scene_adjustments,
        "mechanism_targets": merged_targets,
        "metric_owners": metric_owners,
        "conflicts_resolved": conflicts,
        "near_kin_warnings": near_kin,
        "role_coverage_warnings": role_coverage_warnings,
        "anti_style_traps": traps,
        "anti_style_trap_owners": trap_owners,
        "role_separation_16d": {"bone_flesh": d_bf, "bone_flavor": d_bv, "flesh_flavor": d_fv, "mean": mean_sep},
        "blend_harmony_score": harmony,
    }


def render_blend_prompt(
    bone: str,
    flesh: str,
    flavor: str,
    *,
    pressure: str = "high",
    scene_mode: str = "balanced",
    compiled_blend: Optional[Dict[str, Any]] = None,
    custom_contracts: Optional[Sequence[str]] = None,
    allow_override: bool = False,
) -> str:
    """Render an executable Bone-Flesh-Flavor prompt with conflict arbitration & scene valve."""
    norm_pressure = validate_pressure(pressure)
    blend = compiled_blend if compiled_blend is not None else compile_blend_contract(bone, flesh, flavor, scene_mode=scene_mode, custom_contracts=custom_contracts, allow_override=allow_override)
    contracts = style_contract.load_style_contracts(custom_contracts, allow_override=allow_override)
    is_high = norm_pressure == "high"
    header = (
        f"【强压骨肉味融合契约：{blend['blend_name']}（{blend['scene_profile']['label']}）】"
        if is_high
        else f"【骨肉味融合契约：{blend['blend_name']}】"
    )
    lines = [
        header,
        f"冲突裁决总栈：{brief_compiler.RULE_PRECEDENCE_STACK}",
        f"场景浓度阀：{blend['scene_profile']['label']}（{blend['scene_profile']['restraint_rule']}）",
        "三位主控分工：",
    ]
    overridden_by_role: Dict[str, List[str]] = {"bone": [], "flesh": [], "flavor": []}
    for c in blend.get("conflicts_resolved") or []:
        orole = c.get("overridden_role")
        if orole in overridden_by_role:
            overridden_by_role[orole].append(str(c.get("label") or c.get("metric") or ""))
    for r in ("bone", "flesh", "flavor"):
        a = blend["roles"][r]["author"]
        must_do = (contracts[a].get("prompt_rules") or {}).get("must_do") or []
        if overridden_by_role[r]:
            yielded = "、".join(dict.fromkeys(overridden_by_role[r]))
            target_ref = "下方融合硬红线" if is_high else "主控角色裁决区间"
            core = f"{contracts[a].get('tag', a)}（仅保留本角色主控技法；{yielded}已让位于{target_ref}）"
        else:
            core = must_do[0] if must_do else contracts[a].get("tag", "")
        lines.append(f"  - {ROLE_LABELS_CN[r]} = {a}：{core}")
    if is_high and blend["mechanism_targets"]:
        lines.append(f"融合硬数值红线：{style_contract.format_target_summary(blend['mechanism_targets'])}")
    if blend["scene_mode_adjustments"]:
        lines.append("场景阈值微调：")
        for adj in blend["scene_mode_adjustments"]:
            lines.append(f"  - {adj['metric']}.{adj['bound']}: {adj['from']} -> {adj['to']}（{adj['reason']}）")
    if blend["conflicts_resolved"]:
        lines.append("已自动裁决的区间冲突（以主控角色为准）：")
        for c in blend["conflicts_resolved"]:
            lines.append(f"  - {c['label']}：{c['reason']}")
    if blend["near_kin_warnings"]:
        lines.append("近亲防串味分工：")
        for w in blend["near_kin_warnings"]:
            lines.append(f"  - {w}")
    if blend["role_coverage_warnings"]:
        lines.append("角色覆盖预警：")
        for w in blend["role_coverage_warnings"]:
            lines.append(f"  - {w}")
    if is_high and blend["anti_style_traps"]:
        lines.append(f"三家联合假仿写黑名单：{' / '.join(blend['anti_style_traps'][:12])}")
    return "\n".join(lines)


def _check_per_owner_targets(
    blend: Dict[str, Any],
    vec: Dict[str, float],
    para_diags: List[Dict[str, Any]],
    contracts: Dict[str, Dict[str, Any]],
    default_templates: Dict[str, str],
) -> Tuple[List[Dict[str, Any]], int, int, Dict[str, Tuple[int, int]]]:
    """Check each metric using its real owner_author and that owner's directive_templates."""
    all_violations: List[Dict[str, Any]] = []
    passed_total = 0
    checks_total = 0
    per_role_counts: Dict[str, Tuple[int, int]] = {"bone": (0, 0), "flesh": (0, 0), "flavor": (0, 0)}
    for role in ("bone", "flesh", "flavor"):
        author = blend["roles"][role]["author"]
        role_targets = {
            m: blend["mechanism_targets"][m]
            for m in blend["roles"][role]["owned_metrics"]
            if m in blend["mechanism_targets"]
        }
        if not role_targets:
            continue
        templates = dict(default_templates)
        templates.update(contracts[author].get("directive_templates") or {})
        vs, p_cnt, t_cnt = style_contract.check_mechanism_targets(
            author, vec, para_diags, role_targets, templates
        )
        for v in vs:
            v["owner_role"] = role
            v["owner_author"] = author
        all_violations.extend(vs)
        passed_total += p_cnt
        checks_total += t_cnt
        per_role_counts[role] = (p_cnt, t_cnt)
    return all_violations, passed_total, checks_total, per_role_counts


def audit_blend_contract(
    text: str,
    bone: str,
    flesh: str,
    flavor: str,
    *,
    pressure: str = "normal",
    scene_mode: str = "balanced",
    custom_contracts: Optional[Sequence[str]] = None,
    allow_override: bool = False,
) -> Dict[str, Any]:
    """Audit a draft against the compiled 16D Bone-Flesh-Flavor contract with per-role compliance."""
    norm_pressure = validate_pressure(pressure)
    blend = compile_blend_contract(bone, flesh, flavor, scene_mode=scene_mode, custom_contracts=custom_contracts, allow_override=allow_override)
    extracted = style_contract.extract_mechanism_12d(text)
    if extracted["cjk_chars"] <= 0:
        raise ValueError("待审计正文为空或不含有效中文字符，无法执行骨肉味契约审计。")

    bundle = style_contract.load_contracts_bundle()
    contracts = style_contract.load_style_contracts(custom_contracts, allow_override=allow_override)
    vec = extracted["vector_16d"]
    violations, passed_checks, total_checks, per_role_counts = _check_per_owner_targets(
        blend, vec, extracted["paragraph_diagnostics"], contracts, bundle.get("default_directive_templates") or {}
    )

    # Check anti-style traps per real owning role (no hardcoded flavor attribution)
    role_trap_hits: Dict[str, List[str]] = {"bone": [], "flesh": [], "flavor": []}
    for trap in blend["anti_style_traps"]:
        if trap and trap in (text or ""):
            for entry in blend["anti_style_trap_owners"].get(trap, []):
                role_trap_hits[entry["role"]].append(trap)
    role_comp: Dict[str, Dict[str, Any]] = {}
    for role in ("bone", "flesh", "flavor"):
        author = blend["roles"][role]["author"]
        hits = role_trap_hits[role]
        p_m, t_m = per_role_counts[role]
        total_checks += 1
        if hits:
            violations.append({
                "code": "STYLE_BLEND_ANTI_PATTERN",
                "metric": "anti_style_traps",
                "owner_role": role,
                "owner_author": author,
                "matched_traps": hits,
                "offending_paragraphs": [],
                "rewrite_directive": f"命中{author}（{role}）假仿写黑名单（{', '.join(hits)}）：整句删改，改用具体动作或物象。",
            })
            r_passed, r_total = p_m, t_m + 1
        else:
            passed_checks += 1
            r_passed, r_total = p_m + 1, t_m + 1
        role_comp[role] = {
            "author": author,
            "passed": r_passed,
            "total": r_total,
            "compliance_rate": round(r_passed / r_total, 4) if r_total else 1.0,
        }

    defined_keys = list(blend["mechanism_targets"].keys()) or list(style_contract.MECHANISM_16D_KEYS)
    dist_target = style_contract.compute_targets_hinge_distance(vec, blend["mechanism_targets"], cap=3.0)
    dist_generic = style_contract.compute_12d_distance(
        vec, style_contract.GENERIC_AI_CENTROID, keys=defined_keys, cap=3.0
    )

    is_high = norm_pressure == "high"
    base_rate = (passed_checks / total_checks) if total_checks else 1.0
    dist_collapsed = dist_target >= dist_generic
    rate_collapsed = base_rate < 0.50
    if is_high and (dist_collapsed or rate_collapsed):
        total_checks += 1
        final_rate = (passed_checks / total_checks) if total_checks else 1.0
        if dist_collapsed and rate_collapsed:
            reason_txt = f"综合达标率仅 {final_rate:.0%} 且未脱离通用 AI 基线（距通用AI={dist_generic}，距融合契约={dist_target}）"
        elif dist_collapsed:
            reason_txt = f"当前正文综合达标率 {final_rate:.0%}，但未脱离通用 AI 基线（距通用AI={dist_generic}，距融合契约={dist_target}）"
        else:
            reason_txt = f"当前正文综合达标率仅 {final_rate:.0%}（低于 50% 强压门槛；距通用AI={dist_generic}，距融合契约={dist_target}）"
        violations.append({
            "code": "STYLE_GENERIC_COLLAPSE",
            "metric": "generic_ai_separation",
            "owner_role": "global",
            "owner_author": blend["blend_name"],
            "distance_to_target": dist_target,
            "distance_to_generic_ai": dist_generic,
            "offending_paragraphs": [],
            "rewrite_directive": f"强压融合失败：{reason_txt}，请按骨肉味主控红线重铸。",
        })

    cal_model = style_contract.load_calibrator_model()
    ai_prob = style_contract.predict_generic_ai_prob(vec, cal_model)
    dom_sel = style_contract.select_calibrator_threshold(text, cal_model)
    return {
        "schema_version": "writseal.style_blend_audit.v1",
        "blend_name": blend["blend_name"],
        "pressure": norm_pressure,
        "scene_mode": blend["scene_mode"],
        "scene_mode_adjustments": blend["scene_mode_adjustments"],
        "passed": len(violations) == 0,
        "passed_checks": passed_checks,
        "total_checks": total_checks,
        "compliance_rate": round(passed_checks / total_checks, 4) if total_checks else 1.0,
        "role_compliance": role_comp,
        "blend_harmony_score": blend["blend_harmony_score"],
        "distance_to_target_16d": dist_target,
        "distance_to_generic_ai_16d": dist_generic,
        "conflicts_resolved": blend["conflicts_resolved"],
        "near_kin_warnings": blend["near_kin_warnings"],
        "role_coverage_warnings": blend["role_coverage_warnings"],
        "generic_ai_prob": ai_prob,
        "calibrator_advisory_only": True,
        "calibrator_domain": dom_sel["domain"],
        "calibrator_threshold": dom_sel["threshold"],
        "calibrator_threshold_source": dom_sel["threshold_source"],
        "calibrator_domain_fallback": dom_sel["domain_fallback"],
        "calibrator_advisory_flagged": bool(ai_prob is not None and ai_prob >= dom_sel["threshold"]),
        "vector_16d": vec,
        "violations": violations,
    }


def _resolve_preset(preset_id: str) -> Tuple[str, str, str]:
    key = str(preset_id).strip().lower()
    if not key:
        raise ValueError("预设名称不能为空。")
    exact = [p for p in outline_recommender.PRESET_COMBOS if str(p["id"]).lower() == key]
    if exact:
        p = exact[0]
        return str(p["bone"]), str(p["flesh"]), str(p["flavor"])
    matches = [p for p in outline_recommender.PRESET_COMBOS if key in str(p["id"]).lower()]
    if len(matches) == 1:
        p = matches[0]
        return str(p["bone"]), str(p["flesh"]), str(p["flavor"])
    if len(matches) > 1:
        ids = ", ".join(str(p["id"]) for p in matches)
        raise ValueError(f"预设名称存在歧义（{preset_id}），匹配到多个预设：{ids}")
    raise ValueError(f"未找到预设配方：{preset_id}")


def resolve_blend_spec(
    *,
    blend_preset: Optional[str] = None,
    bone: Optional[str] = None,
    flesh: Optional[str] = None,
    flavor: Optional[str] = None,
) -> Optional[Tuple[str, str, str]]:
    """Resolve optional (--blend-preset | --bone --flesh --flavor) arguments with strict validation."""
    has_preset = blend_preset is not None
    manual = (bone, flesh, flavor)
    has_any_manual = any(x is not None for x in manual)
    if not has_preset and not has_any_manual:
        return None
    if has_preset and has_any_manual:
        raise ValueError("不能同时指定 --blend-preset 与 --bone/--flesh/--flavor，请二选一。")
    if has_preset:
        return _resolve_preset(str(blend_preset))
    if not all(x is not None and bool(str(x).strip()) for x in manual):
        raise ValueError("使用骨肉味融合必须同时提供 --bone --flesh --flavor 三位非空作家（或改用 --blend-preset）。")
    return str(bone).strip(), str(flesh).strip(), str(flavor).strip()


def _read_safe_regular_text(path: str, max_bytes: int = MAX_BLEND_FILE_BYTES) -> str:
    chapter_discovery.ensure_no_symlink_in_path(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"目标路径不是普通文件：{path}")
        if st.st_size > max_bytes:
            raise ValueError(f"文件体积超过上限（{st.st_size} > {max_bytes} 字节）：{path}")
        buf = bytearray()
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise ValueError(f"文件体积超过上限（>{max_bytes} 字节）：{path}")
    finally:
        os.close(fd)
    return bytes(buf).decode("utf-8")


def _validate_cli_flags(args: argparse.Namespace) -> Optional[str]:
    has_preset = getattr(args, "preset", None) is not None
    has_manual = any(getattr(args, k, None) is not None for k in ("bone", "flesh", "flavor"))
    has_file = getattr(args, "file", None) is not None
    if getattr(args, "list_presets", False):
        if has_preset or has_manual or has_file or getattr(args, "print_prompt", False) or getattr(args, "strict", False):
            return "--list-presets 不能与 --preset/--bone/--flesh/--flavor/--file/--print-prompt/--strict 同时使用。"
        return None
    if has_preset and has_manual:
        return "不能同时指定 --preset 与 --bone/--flesh/--flavor，请二选一。"
    if getattr(args, "print_prompt", False) and (has_file or getattr(args, "strict", False)):
        return "--print-prompt 不能与 --file 或 --strict 同时使用。"
    if getattr(args, "strict", False) and not (has_file and str(args.file).strip()):
        return "--strict 仅在提供 --file 审计正文时生效。"
    return None


def cmd_style_blend(args: argparse.Namespace) -> int:
    chapter_discovery.configure_utf8_stdio()
    flag_err = _validate_cli_flags(args)
    if flag_err:
        print(f"参数冲突：{flag_err}", file=sys.stderr)
        return 2
    if getattr(args, "list_presets", False):
        presets = [
            {"id": p["id"], "name": p["name"], "bone": p["bone"], "flesh": p["flesh"], "flavor": p["flavor"]}
            for p in outline_recommender.PRESET_COMBOS
        ]
        print(json.dumps({"count": len(presets), "presets": presets}, ensure_ascii=False, indent=2))
        return 0
    try:
        resolved = resolve_blend_spec(
            blend_preset=getattr(args, "preset", None),
            bone=getattr(args, "bone", None),
            flesh=getattr(args, "flesh", None),
            flavor=getattr(args, "flavor", None),
        )
        if resolved is None:
            raise ValueError("请提供 --bone --flesh --flavor 或 --preset（或使用 --list-presets 查看预设）。")
        bone, flesh, flavor = resolved
        pressure = getattr(args, "pressure", "normal")
        scene_mode = getattr(args, "scene_mode", "balanced")
        cc = getattr(args, "custom_contract", None) or []
        ao = bool(getattr(args, "allow_override_builtin", False))
        if getattr(args, "print_prompt", False):
            prompt = render_blend_prompt(bone, flesh, flavor, pressure=pressure, scene_mode=scene_mode, custom_contracts=cc, allow_override=ao)
            if args.json:
                print(json.dumps({"blend_name": f"{bone.strip()}骨 + {flesh.strip()}肉 + {flavor.strip()}味", "pressure": pressure, "scene_mode": scene_mode, "prompt": prompt}, ensure_ascii=False, indent=2))
            else:
                print(prompt)
            return 0
        if not args.file:
            print(json.dumps(compile_blend_contract(bone, flesh, flavor, scene_mode=scene_mode, custom_contracts=cc, allow_override=ao), ensure_ascii=False, indent=2))
            return 0
        text = _read_safe_regular_text(str(args.file))
        report = audit_blend_contract(text, bone, flesh, flavor, pressure=pressure, scene_mode=scene_mode, custom_contracts=cc, allow_override=ao)
    except (ValueError, FileNotFoundError, UnicodeDecodeError, OSError) as exc:
        print(f"骨肉味融合执行失败：{exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        rc = report["role_compliance"]
        print(
            f"骨肉味契约：{report['blend_name']}（{report['pressure']} / {report['scene_mode']}）| "
            f"总达标率：{report['compliance_rate']:.0%} | 骨={rc['bone']['compliance_rate']:.0%} "
            f"肉={rc['flesh']['compliance_rate']:.0%} 味={rc['flavor']['compliance_rate']:.0%} | "
            f"和谐度：{report['blend_harmony_score']}"
        )
        for v in report["violations"]:
            print(f"  - [{v['owner_role']}:{v['owner_author']}][{v['code']}] {v['rewrite_directive']}")
    if getattr(args, "strict", False) and not report["passed"]:
        return 1
    return 0


def add_blend_subparsers(sub: Any) -> None:
    preset_count = len(outline_recommender.PRESET_COMBOS)
    p = sub.add_parser(
        "style-blend",
        help="Compile contract JSON (default), print prompt (--print-prompt), or audit draft (--file) for a 3-author Bone-Flesh-Flavor blend. Valid authors: `writseal style-contract --list-authors`.",
    )
    p.add_argument("--bone", default=None, help="Bone author (叙事结构与句法骨架; requires --flesh and --flavor, all 3 distinct; mutually exclusive with --preset).")
    p.add_argument("--flesh", default=None, help="Flesh author (场景细节与人物互动; mutually exclusive with --preset).")
    p.add_argument("--flavor", default=None, help="Flavor author (语言腔调与修辞底色; mutually exclusive with --preset).")
    p.add_argument("--preset", default=None, help="Preset combo ID (mutually exclusive with --bone/--flesh/--flavor).")
    p.add_argument("--list-presets", action="store_true", help=f"List all {preset_count} built-in golden Bone-Flesh-Flavor presets as JSON.")
    p.add_argument("--pressure", choices=list(VALID_PRESSURES), default="normal", help="Contract pressure: normal (remind-only targets) or high (adds hard numeric redlines, joint anti-style blacklist, and anti-generic collapse check).")
    p.add_argument("--scene-mode", choices=list(brief_compiler.SCENE_MODE_PROFILES.keys()), default="balanced", help="Scene intensity valve (adjusts 16D targets deterministically).")
    p.add_argument("--file", default=None, help="Path to a UTF-8 regular .txt/.md draft file to audit (<=10MB, no symlinks).")
    p.add_argument("--print-prompt", action="store_true", help="Print the compiled Bone-Flesh-Flavor prompt (mutually exclusive with --file/--strict).")
    p.add_argument("--custom-contract", action="append", default=[], help="Optional custom 16D contract JSON from `writseal style-compile` (repeatable).")
    p.add_argument("--allow-override-builtin", action="store_true", help="Allow a custom contract to override a built-in author name.")
    p.add_argument("--strict", action="store_true", help="Exit 1 if blend contract violations are found (requires --file).")
    p.add_argument("--json", action="store_true", help="Emit JSON output (applies to --file audit and --print-prompt; --list-presets and contract compile always emit JSON).")
    p.set_defaults(func=cmd_style_blend)

_validate_pressure = validate_pressure
