#!/usr/bin/env python3
"""WRITSEAL Unified Multi-Layer Heuristic AI Risk Assessment Engine (`writseal detect`).

Pure Python >= 3.10 standard library, zero external dependencies, 100% local & offline.
Fuses deterministic core checks with an optional non-blocking statistical probe and
explicit interpretation guardrails:
  - Layer 1   : Deterministic 22-rule Core cliché density (`sepia_lint`, 0/95 human guard)
  - Layer 1.5 : Optional non-blocking v3.3 pure paired sparse char 2/3-gram L2 logistic probe
                (`stylo_blend=0.0`, `psych_wrap_boost=0.0`; 19 features diagnostic-only)
  - Layer 2   : Optional loopback-only local Ollama/llama.cpp perplexity & burstiness
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

if __package__:
    from . import flat_sketch_classifier, local_ml_perplexity, sepia_lint
    from .chapter_discovery import ensure_no_symlink_in_path, read_chapter_text
    from .config_loader import ConfigValidationError, get_package_version
else:
    import flat_sketch_classifier  # type: ignore
    import local_ml_perplexity  # type: ignore
    import sepia_lint  # type: ignore
    from chapter_discovery import ensure_no_symlink_in_path, read_chapter_text  # type: ignore
    from config_loader import ConfigValidationError, get_package_version  # type: ignore

DETECTOR_SCHEMA_VERSION = "1.0"

INTERPRETATION_GUARDRAILS: Dict[str, str] = {
    "risk_score_not_ai_probability": "风险分数（ai_risk_score / probability）仅表示文本与训练语料中 AI 分布的统计相似度，不等于该文本由 AI 生成的后验概率。",
    "statistical_features_not_literary_quality": "19 维统计特征仅反映句长、用词与信息熵分布，不等于文学质量或审美高低。",
    "high_risk_not_proof_of_ai_use": "模型高风险告警不等于作者使用了 AI（特定文风或未见题材亦可能误报），不可作为学术不端或抄袭的唯一裁决依据。",
    "low_risk_not_proof_of_human_authorship": "低风险或 clean 结论不等于人工创作证明（深度人工润色或零套话模型生成文本仍可能漏报）。",
}


def _layer1_risk_score(meter: Dict[str, Any], hit_count: int) -> float:
    state = meter.get("state")
    if state == "review_recommended":
        raw_d = float(meter.get("raw_density_per_1k") or 0.0)
        return round(min(0.98, 0.78 + min(raw_d, 20.0) * 0.01), 4)
    if state == "attention" or hit_count >= 1:
        return round(min(0.55, 0.25 + hit_count * 0.08), 4)
    return 0.05


def _layer2_risk_score(l2: Optional[Dict[str, Any]]) -> Optional[float]:
    if not isinstance(l2, dict) or l2.get("perplexity") is None:
        return None
    if l2.get("triggered"):
        return 0.85
    if l2.get("band") == "moderate":
        return 0.45
    return 0.12


def _fuse_layers(
    l1_score: float,
    l1_review: bool,
    l15_prob: Optional[float],
    l15_triggered: bool,
    l2_score: Optional[float],
    l2_triggered: bool,
    l15_threshold: float = 0.60,
    l15_elevated: float = 0.42,
) -> Dict[str, Any]:
    """Heuristic multi-layer fusion respecting retrained Layer 1.5 thresholds."""
    active_layers = ["layer1_core"]
    if l15_prob is not None:
        active_layers.append("layer1_5_statistical")
    if l2_score is not None:
        active_layers.append("layer2_local_ml")

    if l1_review:
        l15_eff = l15_prob if l15_prob is not None else l1_score
        base = max(l1_score, l15_prob if l15_prob is not None else 0.0)
        if l2_score is not None:
            fused = min(0.99, 0.55 * base + 0.25 * (l15_prob if l15_prob is not None else base) + 0.20 * l2_score)
        else:
            fused = min(0.99, max(base, 0.70 * l1_score + 0.30 * l15_eff))
    elif l15_prob is not None and l2_score is not None:
        fused = (0.72 * l2_score + 0.28 * l15_prob) if l2_triggered else (0.55 * l15_prob + 0.45 * l2_score)
    elif l15_prob is not None:
        fused = 0.88 * l15_prob + 0.12 * l1_score
    elif l2_score is not None:
        fused = 0.85 * l2_score + 0.15 * l1_score
    else:
        fused = l1_score

    fused = round(max(0.0, min(1.0, fused)), 4)
    high_thr = max(0.60, float(l15_threshold))
    watch_thr = max(0.40, float(l15_elevated))
    if l1_review or l15_triggered or (l2_triggered and fused >= 0.60) or (l1_score >= 0.40 and fused >= high_thr):
        verdict = "high_ai_risk"
        label_zh = "高 AI 痕迹风险（建议重点润色）"
    elif (l15_prob is not None and l15_prob >= watch_thr) or (l1_score >= 0.35 and fused >= watch_thr) or l2_triggered:
        verdict = "advisory_watch"
        label_zh = "轻度平滑/模板倾向（建议人工抽查）"
    else:
        verdict = "clean"
        label_zh = "未见明显 AI 痕迹（偏自然写作分布）"

    return {
        "ai_risk_score": fused,
        "verdict": verdict,
        "verdict_label_zh": label_zh,
        "active_layers": active_layers,
    }


def detect_ai_prose(
    text: str,
    use_local_ml: bool = False,
    logprobs_json: Optional[str] = None,
    calibration_path: Optional[str] = None,
    base_url: str = local_ml_perplexity.DEFAULT_OLLAMA_URL,
    model: str = local_ml_perplexity.DEFAULT_MODEL,
    backend: str = "auto",
    config_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Run unified Layer 1 + Layer 1.5 v3.3 (+ optional Layer 2 local-ml) AI detection."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("待检测文本不能为空。")

    cfg = sepia_lint.load_runtime_config(config_path)
    sc = sepia_lint.compute_score(text, config=cfg)
    meter = sc.get("meter") or {}
    hits = sc.get("hits") or []
    l1_review = meter.get("state") == "review_recommended"
    l1_score = _layer1_risk_score(meter, len(hits))

    l15 = flat_sketch_classifier.score_flat_sketch(text)
    hotspots = flat_sketch_classifier.scan_paragraph_hotspots(text)

    l2: Optional[Dict[str, Any]] = None
    cal = local_ml_perplexity.load_local_ml_calibration(calibration_path) if calibration_path else None
    if logprobs_json:
        l2 = local_ml_perplexity.analyze_logprobs_file(logprobs_json, calibration=cal)
    elif use_local_ml:
        l2 = local_ml_perplexity.query_local_perplexity(
            text=text, base_url=base_url, model=model, backend=backend, calibration=cal
        )

    l2_score = _layer2_risk_score(l2)
    fused = _fuse_layers(
        l1_score=l1_score,
        l1_review=l1_review,
        l15_prob=l15.get("probability"),
        l15_triggered=bool(l15.get("triggered")),
        l2_score=l2_score,
        l2_triggered=bool(l2.get("triggered")) if isinstance(l2, dict) else False,
        l15_threshold=float(l15.get("threshold", 0.60)),
        l15_elevated=float(l15.get("elevated_threshold", 0.42)),
    )

    return {
        "schema_version": DETECTOR_SCHEMA_VERSION,
        "version": f"v{get_package_version()}",
        "advisory_only": True,
        "cjk_chars": l15["cjk_chars"],
        **fused,
        "layer1_core": {
            "hit_count": len(hits),
            "state": meter.get("state"),
            "risk_score": l1_score,
            "hits": hits[:12],
        },
        "layer1_5_statistical": {
            "probability": l15.get("probability"),
            "band": l15.get("band"),
            "triggered": l15.get("triggered"),
            "top_ai_ngrams": l15.get("top_ai_ngrams") or [],
            "scoring_architecture": l15.get("scoring_architecture"),
            "top_drivers_zh": l15.get("top_drivers_zh"),
            "feature_contributions": (l15.get("feature_contributions") or [])[:6],
        },
        "layer2_local_ml": l2,
        "paragraph_hotspots": hotspots,
        "explainable_evidence": {
            "layer1_cliche_hits": hits[:8],
            "layer1_5_top_ai_ngrams": (l15.get("top_ai_ngrams") or [])[:6],
            "layer1_5_top_stylo_drivers": (l15.get("feature_contributions") or [])[:5],
            "layer1_5_scoring_architecture": l15.get("scoring_architecture"),
            "layer2_perplexity_signal": (
                {"perplexity": l2.get("perplexity"), "burstiness_cv": l2.get("ppl_burstiness_cv"), "band": l2.get("band")}
                if isinstance(l2, dict) else None
            ),
            "paragraph_hotspot_count": len(hotspots),
        },
        "interpretation_guardrails": dict(INTERPRETATION_GUARDRAILS),
    }


def _format_detect_text(res: Dict[str, Any]) -> str:
    l1 = res["layer1_core"]
    l15 = res["layer1_5_statistical"]
    lines = [
        f"=== WRITSEAL // UNIFIED AI DETECTOR ({res['version']}, schema {res['schema_version']}) ===",
        f"Verdict: {res['verdict']} ({res['verdict_label_zh']}) | RiskScore={res['ai_risk_score']:.4f} | CJK={res['cjk_chars']}",
        f"  [Layer 1   Core 22] state={l1['state']} hits={l1['hit_count']} risk={l1['risk_score']:.2f}",
        f"  [Layer 1.5 N-gram ] prob={l15['probability']} band={l15['band']} | {l15['top_drivers_zh']}",
    ]
    l2 = res.get("layer2_local_ml")
    if isinstance(l2, dict):
        lines.append(
            f"  [Layer 2  Local-ML] ppl={l2.get('perplexity')} cv={l2.get('ppl_burstiness_cv')} band={l2.get('band')}"
        )
    hotspots = res.get("paragraph_hotspots") or []
    if hotspots:
        lines.append(f"  [Hotspots] Top {len(hotspots)} high-risk paragraphs:")
        for hs in hotspots[:3]:
            lines.append(f"    - P{hs['paragraph_index']} (p={hs['probability']:.3f}, {hs['band']}): {hs['excerpt']}")
    lines.append("  [Guardrails] 风险分数≠AI生成概率 | 统计特征≠文学质量 | 高风险≠使用AI证据 | 低风险≠人工创作证明")
    return "\n".join(lines)


def run_detect_cli(
    file_path: Optional[str] = None,
    text: Optional[str] = None,
    use_local_ml: bool = False,
    logprobs_json: Optional[str] = None,
    calibration_path: Optional[str] = None,
    base_url: str = local_ml_perplexity.DEFAULT_OLLAMA_URL,
    model: str = local_ml_perplexity.DEFAULT_MODEL,
    backend: str = "auto",
    as_json: bool = False,
) -> int:
    """Direct CLI entrypoint for `writseal detect`."""
    try:
        if text is not None:
            raw_text = text
        elif file_path:
            ensure_no_symlink_in_path(Path(file_path))
            raw_text = read_chapter_text(file_path)
        else:
            raise ValueError("必须提供 `--file` 或 `--text`。")
        res = detect_ai_prose(
            text=raw_text,
            use_local_ml=use_local_ml,
            logprobs_json=logprobs_json,
            calibration_path=calibration_path,
            base_url=base_url,
            model=model,
            backend=backend,
        )
    except (FileNotFoundError, ValueError, ConnectionError, ConfigValidationError, OSError, UnicodeDecodeError) as exc:
        print(f"AI 检出分析错误：{exc}", file=sys.stderr)
        return 2

    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print(_format_detect_text(res))
    return 0


def cmd_detect(args: argparse.Namespace) -> int:
    return run_detect_cli(
        file_path=getattr(args, "file", None),
        text=getattr(args, "text", None),
        use_local_ml=bool(getattr(args, "local_ml", False)),
        logprobs_json=getattr(args, "logprobs_json", None),
        calibration_path=getattr(args, "calibration", None),
        base_url=getattr(args, "url", local_ml_perplexity.DEFAULT_OLLAMA_URL),
        model=getattr(args, "model", local_ml_perplexity.DEFAULT_MODEL),
        backend=getattr(args, "backend", "auto"),
        as_json=bool(getattr(args, "json", False)),
    )


def add_detect_subparser(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser(
        "detect",
        help="Unified multi-layer AI prose detector (Layer 1 Core + Layer 1.5 sparse N-gram + optional Layer 2 local-ml + paragraph hotspots).",
    )
    grp = p.add_mutually_exclusive_group(required=True)
    grp.add_argument("--file", default=None, help="Path to a local chapter .txt/.md file.")
    grp.add_argument("--text", default=None, help="Inline Chinese text to evaluate.")
    p.add_argument("--local-ml", action="store_true", help="Also query local loopback Ollama/llama.cpp for Layer 2 perplexity & burstiness.")
    p.add_argument("--logprobs-json", default=None, help="Optional saved token-logprobs JSON for offline Layer 2 replay.")
    p.add_argument("--calibration", default=None, help="Optional local_ml_calibration.json generated by `writseal local-ml`.")
    p.add_argument("--url", default=local_ml_perplexity.DEFAULT_OLLAMA_URL, help="Loopback-only Ollama/llama.cpp base URL.")
    p.add_argument("--model", default=local_ml_perplexity.DEFAULT_MODEL, help="Local Ollama/llama.cpp model name.")
    p.add_argument("--backend", choices=["auto", "openai_compat", "ollama"], default="auto")
    p.add_argument("--json", action="store_true", help="Emit structured JSON output.")
    p.set_defaults(func=cmd_detect)
