#!/usr/bin/env python3
"""Optional Local-ML Perplexity & Burstiness Analyzer for WRITSEAL (v2.14.0).

Pure Python >= 3.10 standard library, zero external runtime dependencies.
Connects ONLY to local loopback inference servers (Ollama / llama.cpp / LM Studio on
127.0.0.1 / localhost / ::1) with a strict loopback-only firewall so unpublished
manuscripts NEVER leave the author's machine.

Also supports deterministic offline replay via `--logprobs-json` for CI & unit tests.
All outputs are strictly non-blocking (`advisory_only=True`).
"""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from .chapter_discovery import ensure_no_symlink_in_path, read_chapter_text
    from .config_loader import get_package_version
else:
    from chapter_discovery import ensure_no_symlink_in_path, read_chapter_text  # type: ignore
    from config_loader import get_package_version  # type: ignore

LOCAL_ML_SCHEMA_VERSION: str = "1.0"
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"
DEFAULT_MODEL: str = "qwen2.5:7b"
MIN_TOKENS_FOR_PPL: int = 16
MAX_LOCAL_RESPONSE_BYTES: int = 16 * 1024 * 1024
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_SENT_END_TOKENS = frozenset({"。", "！", "？", "!", "?", "\n"})

DEFAULT_PPL_THRESHOLD: float = 12.0
DEFAULT_BURST_CV_THRESHOLD: float = 0.35


def load_local_ml_calibration(path: str) -> Dict[str, Any]:
    """Load a saved local-ml calibration JSON (ppl_threshold, burstiness_cv_threshold)."""
    target = Path(path)
    ensure_no_symlink_in_path(target)
    if not target.is_file():
        raise FileNotFoundError(f"local-ml 校准文件不存在: {path}")
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "ppl_threshold" not in data or "burstiness_cv_threshold" not in data:
        raise ValueError("local-ml 校准文件缺少 `ppl_threshold` 或 `burstiness_cv_threshold` 字段。")
    return data


def calibrate_local_ml_thresholds(
    human_records: Sequence[Tuple[float, float]],
    ai_records: Sequence[Tuple[float, float]],
    max_fpr: float = 0.02,
    model_name: str = DEFAULT_MODEL,
) -> Dict[str, Any]:
    """Grid-search optimal (ppl_threshold, burstiness_cv_threshold) maximizing AI recall under FPR <= max_fpr."""
    if not human_records or not ai_records:
        raise ValueError("校准需要至少 1 条人类样本与 1 条 AI 样本的 (perplexity, burstiness_cv) 观测值。")
    ppl_grid = [round(6.0 + i * 1.0, 2) for i in range(25)]
    cv_grid = [round(0.20 + i * 0.03, 2) for i in range(15)]
    best: Optional[Dict[str, Any]] = None
    n_h, n_a = float(len(human_records)), float(len(ai_records))
    for p_thr in ppl_grid:
        for c_thr in cv_grid:
            fp = sum(1 for p, c in human_records if p <= p_thr and c <= c_thr)
            fpr = fp / n_h
            if fpr > max_fpr:
                continue
            tp = sum(1 for p, c in ai_records if p <= p_thr and c <= c_thr)
            rec = tp / n_a
            prec = tp / max(1.0, float(tp + fp))
            f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
            cand = {
                "ppl_threshold": p_thr,
                "burstiness_cv_threshold": c_thr,
                "tp": tp,
                "fp": fp,
                "recall": round(rec, 4),
                "precision": round(prec, 4),
                "f1": round(f1, 4),
                "fpr": round(fpr, 4),
            }
            if best is None or (cand["f1"], cand["recall"], -cand["fpr"]) > (best["f1"], best["recall"], -best["fpr"]):
                best = cand
    if best is None:
        best = {
            "ppl_threshold": DEFAULT_PPL_THRESHOLD,
            "burstiness_cv_threshold": DEFAULT_BURST_CV_THRESHOLD,
            "tp": 0,
            "fp": 0,
            "recall": 0.0,
            "precision": 0.0,
            "f1": 0.0,
            "fpr": 0.0,
        }
    return {
        "schema_version": LOCAL_ML_SCHEMA_VERSION,
        "version": f"v{get_package_version()}",
        "model": model_name,
        "max_fpr_constraint": max_fpr,
        "human_samples": len(human_records),
        "ai_samples": len(ai_records),
        **best,
    }



class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        raise ValueError(f"出于零上传安全策略，本地推理接口禁止 HTTP 重定向（{code} -> {newurl}）。")


def validate_loopback_url(base_url: str) -> str:
    """Strictly enforce loopback-only local URLs (127.0.0.1 / localhost / ::1) to guarantee zero upload."""
    raw = (base_url or "").strip().rstrip("/")
    if not raw:
        raise ValueError("本地模型服务地址不能为空。")
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"本地模型服务协议必须为 http 或 https，实际为: {parsed.scheme!r}")
    host = (parsed.hostname or "").strip().lower()
    if host not in LOOPBACK_HOSTS:
        raise ValueError(
            f"零上传防火墙拦截：local-ml 仅允许本机回环地址（127.0.0.1 / localhost / ::1），拒绝远端主机 {host!r}。"
        )
    if parsed.username or parsed.password:
        raise ValueError("本地模型服务 URL 禁止包含内嵌凭证。")
    return raw


def _segment_sentence_nlls(
    tokens: Sequence[str],
    nlls: Sequence[float],
) -> List[float]:
    """Group token NLLs into sentence-level perplexities for burstiness calculation."""
    sent_ppls: List[float] = []
    cur: List[float] = []
    for tok, nll in zip(tokens, nlls):
        cur.append(nll)
        if any(ch in tok for ch in _SENT_END_TOKENS) and len(cur) >= 3:
            sent_ppls.append(math.exp(min(sum(cur) / float(len(cur)), 20.0)))
            cur = []
    if len(cur) >= 3:
        sent_ppls.append(math.exp(min(sum(cur) / float(len(cur)), 20.0)))
    return sent_ppls


def compute_perplexity_metrics(
    tokens: Sequence[str],
    token_logprobs: Sequence[Optional[float]],
    model_name: str = DEFAULT_MODEL,
    backend: str = "offline_replay",
    calibration: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Compute exact perplexity, sentence-level burstiness CV, and surprise ratios from token logprobs."""
    clean_toks: List[str] = []
    nlls: List[float] = []
    for tok, lp in zip(tokens, token_logprobs):
        if lp is None or isinstance(lp, bool) or not isinstance(lp, (int, float)):
            continue
        val = float(lp)
        if not math.isfinite(val) or val > 0.0:
            continue
        clean_toks.append(str(tok))
        nlls.append(-val)

    n = len(nlls)
    if n < MIN_TOKENS_FOR_PPL:
        return {
            "schema_version": LOCAL_ML_SCHEMA_VERSION,
            "version": f"v{get_package_version()}",
            "advisory_only": True,
            "model": model_name,
            "backend": backend,
            "token_count": n,
            "min_tokens": MIN_TOKENS_FOR_PPL,
            "mean_nll": None,
            "perplexity": None,
            "ppl_burstiness_cv": None,
            "high_surprise_ratio": None,
            "smooth_token_ratio": None,
            "band": "insufficient_tokens",
            "triggered": False,
            "explanation_zh": f"有效 token 数 {n} < {MIN_TOKENS_FOR_PPL}，local-ml 困惑度暂不判分。",
        }

    mean_nll = sum(nlls) / float(n)
    ppl = math.exp(min(mean_nll, 20.0))
    sent_ppls = _segment_sentence_nlls(clean_toks, nlls)
    if len(sent_ppls) >= 2:
        mu = sum(sent_ppls) / float(len(sent_ppls))
        var = sum((x - mu) ** 2 for x in sent_ppls) / float(len(sent_ppls))
        burst_cv = math.sqrt(var) / mu if mu > 0 else 0.0
    else:
        burst_cv = 0.0

    high_surprise = sum(1 for x in nlls if x > 4.0) / float(n)
    smooth_ratio = sum(1 for x in nlls if x < 1.0) / float(n)

    ppl_thr = float((calibration or {}).get("ppl_threshold", DEFAULT_PPL_THRESHOLD))
    cv_thr = float((calibration or {}).get("burstiness_cv_threshold", DEFAULT_BURST_CV_THRESHOLD))
    if ppl <= ppl_thr and burst_cv <= cv_thr:
        band = "low_ppl_flat_ai_risk"
        triggered = True
        desc = f"低困惑度(PPL={ppl:.2f})且句级突发性偏平(Burstiness CV={burst_cv:.2f})，呈现平滑生成特征（仅供参考）。"
    elif ppl <= (ppl_thr + 8.0) and burst_cv <= (cv_thr + 0.10):
        band = "moderate"
        triggered = False
        desc = f"中等困惑度(PPL={ppl:.2f})与突发性(CV={burst_cv:.2f})，建议结合 Layer 1/1.5 综合判断。"
    else:
        band = "high_burstiness_human_like"
        triggered = False
        desc = f"高惊喜度或强句级突发性(PPL={ppl:.2f}, Burstiness CV={burst_cv:.2f})，偏自然真人表达分布。"

    return {
        "schema_version": LOCAL_ML_SCHEMA_VERSION,
        "version": f"v{get_package_version()}",
        "advisory_only": True,
        "model": model_name,
        "backend": backend,
        "token_count": n,
        "mean_nll": round(mean_nll, 4),
        "perplexity": round(ppl, 4),
        "sentence_count": len(sent_ppls),
        "ppl_burstiness_cv": round(burst_cv, 4),
        "high_surprise_ratio": round(high_surprise, 4),
        "smooth_token_ratio": round(smooth_ratio, 4),
        "band": band,
        "triggered": triggered,
        "explanation_zh": desc,
    }


def _post_local_json(url: str, payload: Dict[str, Any], timeout_sec: float = 30.0) -> Dict[str, Any]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirectHandler())
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with opener.open(req, timeout=timeout_sec) as resp:
            chunk = resp.read(MAX_LOCAL_RESPONSE_BYTES + 1)
            if len(chunk) > MAX_LOCAL_RESPONSE_BYTES:
                raise ValueError(f"本地推理响应体超过上限 ({MAX_LOCAL_RESPONSE_BYTES} 字节)，已中止读取。")
            raw = chunk.decode("utf-8", errors="replace")
    except urllib.error.URLError as exc:
        raise ConnectionError(
            f"无法连接本地推理服务 {url}（{exc.reason}）。请确认本地 Ollama / llama.cpp 服务已启动（如 `ollama serve`）。"
        ) from exc
    return json.loads(raw)


def _extract_logprobs_from_response(data: Dict[str, Any]) -> Tuple[List[str], List[Optional[float]]]:
    """Extract (tokens, token_logprobs) from OpenAI-compat /v1/completions or Ollama /api/generate."""
    choices = data.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        lp = choices[0].get("logprobs") or {}
        if isinstance(lp, dict) and isinstance(lp.get("tokens"), list) and isinstance(lp.get("token_logprobs"), list):
            return [str(t) for t in lp["tokens"]], list(lp["token_logprobs"])
    olp = data.get("logprobs")
    if isinstance(olp, list) and olp:
        toks = [str(item.get("token", "")) for item in olp if isinstance(item, dict)]
        lps = [item.get("logprob") for item in olp if isinstance(item, dict)]
        return toks, lps
    raise ValueError("本地模型响应未包含 token logprobs 字段（请升级 Ollama >= 0.12 或启用 llama.cpp /v1/completions）。")


def query_local_perplexity(
    text: str,
    base_url: str = DEFAULT_OLLAMA_URL,
    model: str = DEFAULT_MODEL,
    backend: str = "auto",
    timeout_sec: float = 30.0,
    calibration: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Query a local loopback Ollama / OpenAI-compatible server for token logprobs and compute PPL."""
    clean_url = validate_loopback_url(base_url)
    if not (text or "").strip():
        raise ValueError("待测文本不能为空。")
    if backend not in ("auto", "openai_compat", "ollama"):
        raise ValueError(f"不支持的 backend: {backend!r}（仅支持 auto | openai_compat | ollama）。")

    if backend in ("auto", "openai_compat"):
        try:
            data = _post_local_json(
                f"{clean_url}/v1/completions",
                {"model": model, "prompt": text, "max_tokens": 0, "echo": True, "logprobs": 1},
                timeout_sec=timeout_sec,
            )
            toks, lps = _extract_logprobs_from_response(data)
            return compute_perplexity_metrics(toks, lps, model_name=model, backend="openai_compat", calibration=calibration)
        except (ValueError, ConnectionError, urllib.error.HTTPError):
            if backend == "openai_compat":
                raise

    data = _post_local_json(
        f"{clean_url}/api/generate",
        {"model": model, "prompt": text, "raw": True, "stream": False, "logprobs": True, "options": {"num_predict": 0}},
        timeout_sec=timeout_sec,
    )
    toks, lps = _extract_logprobs_from_response(data)
    return compute_perplexity_metrics(toks, lps, model_name=model, backend="ollama", calibration=calibration)


def analyze_logprobs_file(path: str, calibration: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Deterministically analyze a saved token-logprobs JSON file offline (for CI & replay)."""
    target = Path(path)
    ensure_no_symlink_in_path(target)
    if not target.is_file():
        raise FileNotFoundError(f"logprobs JSON 文件不存在: {path}")
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("tokens"), list) or not isinstance(data.get("token_logprobs"), list):
        raise ValueError("logprobs JSON 必须包含 `tokens` 与 `token_logprobs` 数组。")
    return compute_perplexity_metrics(
        data["tokens"],
        data["token_logprobs"],
        model_name=str(data.get("model") or "offline_replay"),
        backend="offline_replay",
        calibration=calibration,
    )


def run_local_ml_cli(
    file_path: Optional[str] = None,
    text: Optional[str] = None,
    logprobs_json: Optional[str] = None,
    base_url: str = DEFAULT_OLLAMA_URL,
    model: str = DEFAULT_MODEL,
    backend: str = "auto",
    as_json: bool = False,
) -> int:
    """Direct CLI entrypoint for `writseal local-ml`."""
    try:
        if logprobs_json:
            res = analyze_logprobs_file(logprobs_json)
        else:
            if text is not None:
                raw_text = text
            elif file_path:
                ensure_no_symlink_in_path(Path(file_path))
                raw_text = read_chapter_text(file_path)
            else:
                raw_text = ""
            res = query_local_perplexity(raw_text, base_url=base_url, model=model, backend=backend)
    except (FileNotFoundError, ValueError, ConnectionError, OSError, json.JSONDecodeError, urllib.error.HTTPError) as exc:
        print(f"local-ml 本地困惑度分析错误：{exc}", file=__import__("sys").stderr)
        return 2

    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(
            f"=== WRITSEAL // LOCAL-ML PERPLEXITY ({res['version']}, {res['backend']}, model={res['model']}) ===\n"
            f"Tokens={res['token_count']} | PPL={res['perplexity']} | Burstiness CV={res['ppl_burstiness_cv']} | "
            f"Band={res['band']}\n  {res['explanation_zh']}"
        )
    return 0
